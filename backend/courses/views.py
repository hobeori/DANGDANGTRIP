from secrets import token_urlsafe

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from common.exceptions import ApiError
from common.permissions import IsOwner
from weather.service import course_weather, demo_enabled, set_demo_rain, weather_for

from . import serializers
from .models import Course, CourseItem
from .services import assistant, planning, saved
from .services.rehearsal import RecommendationThrottle


def validated(cls, data):
    serializer = cls(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class CourseViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = serializers.SaveCourse
    throttle_classes = [RecommendationThrottle]
    throttle_scope = None
    queryset = Course.objects.select_related(
        "preference", "base_place", "owner", "post"
    ).prefetch_related(
        Prefetch("items", queryset=CourseItem.objects.select_related("place__policy"))
    )
    lookup_value_regex = r"\d+"

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise ApiError("COURSE_NOT_FOUND", "코스를 찾을 수 없어요.", 404)

    @action(
        detail=False, methods=["post"], permission_classes=[AllowAny], throttle_scope="recommend"
    )
    def recommendations(self, request):
        data = validated(serializers.Conditions, request.data)
        return Response(assistant.recommend(data, request.data))

    def create(self, request):
        data = validated(serializers.SaveCourse, request.data)
        base = planning.course_places(data["region"]).filter(pk=data["base_place_id"]).first()
        weather = weather_for(base, data["visit_date"]) if base else None
        course, created = saved.save(
            request.user, planning.conditions(data), request.headers.get("Idempotency-Key"), weather
        )
        return Response(
            saved.render(course, weather if created else None), status=201 if created else 200
        )

    def list(self, request):
        query = self.get_queryset().filter(owner=request.user)
        status = request.query_params.get("status")
        if status == "upcoming":
            query = query.filter(visit_date__gte=timezone.localdate()).order_by("visit_date", "-pk")
        elif status == "past":
            query = query.filter(visit_date__lt=timezone.localdate()).order_by("-visit_date", "-pk")
        elif status:
            raise ApiError("VALIDATION_ERROR", "예정 또는 지난 코스를 선택해 주세요.")
        else:
            query = query.order_by("-pk")
        page = self.paginate_queryset(query)
        reviews = saved.own_reviews(request.user, page)
        return self.get_paginated_response(
            [
                {
                    "id": c.id,
                    "title": c.title,
                    "visit_date": c.visit_date,
                    "post_id": saved.post_id(c),
                    "items": [
                        {
                            "order": i.order,
                            "time": i.visit_time.strftime("%H:%M"),
                            "place": {"id": i.place_id, "name": i.place.name},
                            "review_id": reviews.get((i.place_id, c.visit_date)),
                        }
                        for i in c.items.all()
                    ],
                }
                for c in page
            ]
        )

    def retrieve(self, request, pk=None):
        return Response(saved.render(self.get_object()))

    def partial_update(self, request, pk=None):
        course = self.get_object()
        course.title = validated(serializers.Title, request.data)["title"]
        course.save(update_fields=["title", "updated_at"])
        return Response(saved.render(course))

    @action(detail=True, methods=["post", "delete"])
    @transaction.atomic
    def share(self, request, pk=None):
        course = self.get_object()
        if request.method == "DELETE":
            course.share_token = None
            course.save(update_fields=["share_token"])
            return Response(status=204)
        if not course.share_token:
            course.share_token = token_urlsafe(24)
            course.save(update_fields=["share_token"])
        origin = request.headers.get("Origin")
        if origin not in settings.CORS_ALLOWED_ORIGINS:
            origin = settings.CORS_ALLOWED_ORIGINS[0]
        return Response(
            {
                "token": course.share_token,
                "share_url": f"{origin}{settings.FRONTEND_BASE_PATH}#/shared/{course.share_token}",
            },
            status=201,
            headers={"Cache-Control": "no-store"},
        )

    @action(detail=True, methods=["post"], url_path="demo-weather")
    def demo_weather(self, request, pk=None):
        if not demo_enabled():
            raise Http404
        course = self.get_object()
        data = validated(serializers.DemoForecast, request.data)
        set_demo_rain(course, data["rain"])
        return Response(course_weather(course))

    @action(detail=True)
    def supplies(self, request, pk=None):
        items = [
            {"order": i.order, "place": {"id": i.place_id}} for i in self.get_object().items.all()
        ]
        return Response(planning.supplies(items))

    @action(detail=True, url_path=r"items/(?P<order>[1-3])/alternatives")
    def alternatives(self, request, pk=None, order=None):
        course = self.get_object()
        params = validated(serializers.AlternativeQuery, request.query_params)
        return Response(
            {"order": int(order), "results": saved.alternatives(course, int(order), **params)}
        )

    @action(detail=True, methods=["put"], url_path=r"items/(?P<order>[1-3])")
    def replace(self, request, pk=None, order=None):
        course = self.get_object()
        self.check_version(course)
        values = validated(serializers.ManualReplacement, request.data)
        base = (
            planning.course_places(saved.settings_for(course)["region"])
            .filter(pk=values["place_id"])
            .first()
            if order == "1"
            else course.base_place
        )
        weather = course_weather(course, base)
        with transaction.atomic():
            locked = self.assert_current(course)
            return Response(saved.replace(locked, int(order), values, weather=weather))

    def check_version(self, course):
        expected = self.request.headers.get("If-Match")
        if expected and expected != saved.version(course):
            raise ApiError(
                "COURSE_CHANGED", "저장된 일정이 바뀌었어요. 새로고침하고 다시 확인해 주세요.", 409
            )

    def assert_current(self, course):
        # PostgreSQL에서 같은 코스를 동시에 고치지 못하게 줄을 세워요 (SQLite는 원래 한 번에 하나)
        Course.objects.select_for_update().filter(pk=course.pk).first()
        locked = self.get_object()
        if course.updated_at != locked.updated_at:
            raise ApiError("COURSE_CHANGED", "일정이 바뀌었어요. 다시 확인해 주세요.", 409)
        return locked

    @action(detail=True, methods=["post"], url_path="ai-edits", throttle_scope="recommend")
    def ai_edits(self, request, pk=None):
        course = self.get_object()
        self.check_version(course)
        message = validated(serializers.EditMessage, request.data)["message"]
        order, values, kwargs = assistant.propose(course, message)
        with transaction.atomic():
            locked = self.assert_current(course)
            assistant.check_limit(locked)
            result = saved.replace(locked, order, values, **kwargs)
            return Response(result, status=201)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def shared_course(request, token):
    course = Course.objects.filter(share_token=token).first()
    if not course:
        raise ApiError("SHARE_NOT_FOUND", "공유가 해제됐거나 주소가 올바르지 않아요.", 404)
    # 공개 응답은 허용한 항목만 구성한다. 이름과 메모, 소유자, 내부 식별자, 요청 조건은 제외한다.
    from places.serializers import PlaceSerializer

    items = []
    previous = None
    for item in course.items.select_related("place__policy"):
        items.append(
            {
                "order": item.order,
                "time": item.visit_time.strftime("%H:%M"),
                "place": PlaceSerializer(item.place).data,
            }
        )
        if previous:
            items[-1]["leg_m"] = round(planning.distance(previous, item.place) * 1000)
        previous = item.place
    return Response(
        {"visit_date": course.visit_date, "items": items}, headers={"Cache-Control": "no-store"}
    )
