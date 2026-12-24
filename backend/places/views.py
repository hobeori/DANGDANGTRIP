from math import isfinite

import django_filters
from django.db.models import Q
from django.http import Http404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from common.exceptions import ApiError
from courses.serializers import Conditions
from courses.services import planning
from places.services.checker import usable

from .models import Place
from .regions import CAPITAL_REGION
from .serializers import CheckQuerySerializer, PlaceSerializer
from .services.adapters import facts_from_place
from .services.checker import Request, check_place, open_at_visit
from .services.inquiry import inquiry_text


class PlaceFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(field_name="name", lookup_expr="icontains")
    sigungu = django_filters.CharFilter(method="filter_district")
    bounds = django_filters.CharFilter(method="filter_bounds")

    def filter_district(self, queryset, name, value):
        return queryset.filter(Q(sigungu=value) | Q(sigungu__startswith=value + " "))

    def filter_bounds(self, queryset, name, value):
        """지도에 보이는 네모 안의 장소. '남쪽,서쪽,북쪽,동쪽' 순서의 위도·경도예요."""
        try:
            south, west, north, east = (float(v) for v in value.split(","))
        except ValueError:
            south = west = north = east = float("nan")
        valid = all(isfinite(v) for v in (south, west, north, east))
        if not (valid and -90 <= south < north <= 90 and -180 <= west < east <= 180):
            raise ApiError("VALIDATION_ERROR", "지도 범위를 확인해 주세요.")
        return queryset.filter(lat__range=(south, north), lng__range=(west, east))

    class Meta:
        model = Place
        fields = ["kind", "sido", "sigungu"]


# region: place_list
class PlaceViewSet(viewsets.ReadOnlyModelViewSet):
    """검색은 DB만 봐요. 외부 서비스가 멈춰도 동작해요 (설계 원칙 5)."""

    queryset = Place.objects.filter(is_active=True).select_related("policy").order_by("id")
    serializer_class = PlaceSerializer
    lookup_value_regex = r"\d+"
    permission_classes = [AllowAny]
    filterset_class = PlaceFilter

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise ApiError("PLACE_NOT_FOUND", "장소를 찾을 수 없어요.", 404)

    def _condition(self, request):
        q = CheckQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        v = q.validated_data
        return Request(
            visit_date=v.get("date", timezone.localdate()),
            today=timezone.localdate(),
            visit_time=v["time"],
            area=v["area"],
            stale_years=None,  # 오래된 자료도 늘 함께 보여 준다
        )

    def list(self, request, *args, **kwargs):
        cond = self._condition(request)
        if not {"date", "time"} & request.query_params.keys():
            # 이름과 지역만으로 찾을 때는 지금 문을 닫은 곳도 결과에서 빼지 않는다.
            cond.visit_time = None
        wanted = set(request.query_params.get("status", "ok,check").split(","))
        if not wanted <= {"ok", "check", "no"}:
            raise ApiError("VALIDATION_ERROR", "검색할 판정 조건을 확인해 주세요.")
        rows = []
        for place in self.filter_queryset(self.get_queryset()):
            res = check_place(facts_from_place(place), cond)
            if res.status in wanted:
                rows.append((place, res))
        page = self.paginate_queryset(rows)
        data = [
            {
                **PlaceSerializer(p).data,
                "check": {"status": r.status, "reasons": r.reasons, "badges": r.badges},
            }
            for p, r in page
        ]
        return self.get_paginated_response(data)

    # endregion

    # region: place_check
    @action(detail=True, methods=["get"], url_path="check")
    def check(self, request, pk=None):
        return Response(self.check_data(self.get_object(), self._condition(request)))

    @staticmethod
    def check_data(place, cond):
        facts = facts_from_place(place)
        res = check_place(facts, cond)
        policy = getattr(place, "policy", None)
        return {
            "place_id": place.id,
            "status": res.status,
            "requested_area": cond.area,
            "visit_time": cond.visit_time,
            "reasons": res.reasons,
            "badges": res.badges,
            "open_at_visit": open_at_visit(facts, cond),
            "policy": (
                {
                    "pet_allowed": policy.pet_allowed,
                    "area": policy.area,
                    "raw_policy": policy.raw_policy,
                    "source": place.source,
                    "verified_at": policy.verified_at,
                }
                if policy
                else None
            ),
        }

    # endregion

    def retrieve(self, request, *args, **kwargs):
        place = self.get_object()
        result = self.check_data(place, self._condition(request))
        policy = result.pop("policy")
        return Response(
            {
                **PlaceSerializer(place).data,
                "check": result,
                "policy": policy,
                "hours": place.hours,
                "open_hours_raw": place.open_hours_raw,
                "closed_days_raw": place.closed_days_raw,
                "supplies": [
                    {"code": s.item.code, "name": s.item.name}
                    for s in place.supplies.select_related("item")
                ],
            }
        )

    @action(detail=True)
    def inquiry(self, request, pk=None):
        place = self.get_object()
        return Response(
            {"place_id": place.id, "text": inquiry_text(place, self._condition(request))}
        )

    @action(detail=True, methods=["get"])
    def nearby(self, request, pk=None):
        place = self.get_object()
        cond = self._condition(request)
        cond.base = planning.coord(place)
        query = planning.nearby(self.get_queryset().exclude(kind=place.kind), place, 1)
        options = [planning.score(p, cond) for p in planning.with_ratings(query)]
        selected = planning.rank(c for c in options if usable(c.result))[:3]
        return Response({"results": [planning.as_place(c) for c in selected]})

    @action(detail=False, methods=["get"])
    def recommendations(self, request):
        cond = self._condition(request)
        query = {
            "region": request.query_params.get("region", CAPITAL_REGION),
            "visit_date": cond.visit_date,
            "start_time": cond.visit_time,
            "area": cond.area,
            "tags": request.query_params.getlist("tag"),
            "include_unverified": request.query_params.get("include_unverified", "true"),
        }
        serializer = Conditions(data=query)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        options = planning.bases(data)
        ranked = []
        for c in options:
            kinds = {
                p.kind
                for p in planning.pool(data, c.place)
                if usable(p.result, data["include_unverified"])
            }
            ranked.append({**planning.as_place(c), "nearby_kinds": len(kinds)})
        ranked.sort(key=lambda p: -p["nearby_kinds"])
        return Response({"results": ranked[:3]})
