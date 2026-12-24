from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Case, Count, Exists, OuterRef, Prefetch, Q, When
from django.http import Http404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from common.exceptions import ApiError
from common.permissions import IsOwner
from common.throttles import MemberPostThrottle, ReportThrottle
from courses.models import CourseItem
from courses.services import saved
from places.regions import CAPITAL_REGION, CAPITAL_REGIONS
from weather.service import weather_for

from .models import (
    CoursePost,
    Favorite,
    Like,
    RecommendedCourse,
    RecommendedStop,
    Report,
    Review,
)
from .serializers import (
    CommentSerializer,
    CopyInput,
    CourseFilters,
    CoursePostRead,
    CoursePostWrite,
    Filters,
    RecommendedCourseRead,
    RecommendedCourseWrite,
    ReportInput,
    ReviewRead,
    ReviewWrite,
)

READ = ("GET", "HEAD", "OPTIONS")


def cleaned(cls, data, **kwargs):
    serializer = cls(data=data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class ReviewViewSet(viewsets.ModelViewSet):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = ReviewRead
    throttle_classes = [MemberPostThrottle, ReportThrottle]
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.request.method in READ:
            return [AllowAny()]
        if self.action in ("destroy", "partial_update"):
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated()]

    def get_queryset(self):
        match = dict(user_id=self.request.user.pk, review=OuterRef("pk"))
        qs = (
            Review.objects.filter(hidden=False)
            .select_related("author", "place", "course__post")
            .annotate(
                comment_count=Count("comments", distinct=True),
                like_count=Count("like", distinct=True),
                liked=Exists(Like.objects.filter(**match)),
                reported=Exists(Report.objects.filter(**match)),
            )
        )
        if self.action == "list":
            f = cleaned(Filters, self.request.query_params)
            if "place" in f:
                qs = qs.filter(place_id=f["place"])
            if "course" in f:
                qs = qs.filter(course__post=f["course"], course__post__hidden=False)
            if f.get("q"):
                qs = qs.filter(place__name__icontains=f["q"])
            if "size" in f:
                qs = qs.filter(**{"has_" + f["size"]: True})
            if f["multi"]:
                qs = qs.filter(dog_count__gt=1)
            return qs.order_by(f["ordering"], "-pk")
        return qs

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise ApiError("REVIEW_NOT_FOUND", "공개된 후기를 찾을 수 없어요.", 404)

    @transaction.atomic
    def write(self, request, review=None):
        serializer = ReviewWrite(
            review,
            data=request.data,
            partial=review is not None,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        written = serializer.save(author=request.user)
        return Response(
            self.get_serializer(self.get_queryset().get(pk=written.pk)).data,
            status=200 if review else 201,
        )

    def create(self, request):
        return self.write(request)

    @transaction.atomic
    def partial_update(self, request, pk=None):
        return self.write(request, self.get_object())

    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        review = self.get_object()
        context = self.get_serializer_context()
        if request.method == "POST":
            serializer = CommentSerializer(data=request.data, context=context)
            serializer.is_valid(raise_exception=True)
            serializer.save(author=request.user, review=review)
            return Response(serializer.data, status=201)
        page = self.paginate_queryset(review.comments.select_related("author").order_by("-pk"))
        return self.get_paginated_response(CommentSerializer(page, many=True, context=context).data)

    @action(detail=True, methods=["delete"], url_path=r"comments/(?P<comment_id>\d+)")
    def delete_comment(self, request, pk=None, comment_id=None):
        comment = self.get_object().comments.filter(pk=comment_id).first()
        if not comment:
            raise ApiError("COMMENT_NOT_FOUND", "댓글을 찾을 수 없어요.", 404)
        if comment.author_id != request.user.pk:
            raise ApiError("NOT_OWNER", "작성자만 삭제할 수 있어요.", 403)
        comment.delete()
        return Response(status=204)

    def other_review(self):
        review = self.get_object()
        if review.author_id == self.request.user.pk:
            raise ApiError("SELF_REACTION", "다른 사람이 쓴 후기에서만 이용할 수 있어요.", 403)
        return review

    @action(detail=True, methods=["post", "delete"])
    @transaction.atomic
    def like(self, request, pk=None):
        review = self.other_review()
        params = dict(review=review, user=request.user)
        if request.method == "DELETE":
            Like.objects.filter(**params).delete()
            return Response(status=204)
        _, created = Like.objects.get_or_create(**params)
        if not created:
            raise ApiError("ALREADY_LIKED", "이미 좋아요를 눌렀어요.", 409)
        return Response({"like_count": review.like_count + 1}, status=201)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reports(self, request, pk=None):
        review = self.other_review()
        reason = ReportInput(data=request.data)
        reason.is_valid(raise_exception=True)
        _, created = Report.objects.get_or_create(
            review=review, user=request.user, defaults=reason.validated_data
        )
        if not created:
            raise ApiError("ALREADY_REPORTED", "이미 신고한 후기예요.", 409)
        # 새 계정 여러 개로 남의 후기를 숨기지 못하게, 가입한 지 하루가 지난 회원의 신고만 센다.
        joined = timezone.now() - timedelta(days=settings.REPORTER_MIN_DAYS)
        if review.report_set.filter(user__date_joined__lte=joined).count() >= 3:
            review.hidden = True
            review.save(update_fields=["hidden"])
        return Response({"reported": True}, status=201)


class CommunityCourses(viewsets.GenericViewSet):
    """두 가지 코스 목록이 함께 쓰는 권한과 지역·크기 필터."""

    throttle_classes = [MemberPostThrottle]
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.request.method in READ:
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise ApiError("COURSE_NOT_FOUND", "공개된 코스를 찾을 수 없어요.", 404)

    def in_region(self, queryset, sido):
        raise NotImplementedError

    def narrowed(self, queryset, filters):
        if "size" in filters:
            queryset = queryset.filter(**{"has_" + filters["size"]: True})
        return queryset

    def list(self, request):
        filters = cleaned(CourseFilters, request.query_params)
        rows = self.narrowed(self.get_queryset(), filters)
        # 지역 버튼의 개수는 지금 고른 지역과 관계없이 크기와 즐겨찾기 조건만 반영한다.
        counts = {CAPITAL_REGION: rows.count()}
        counts.update({sido: self.in_region(rows, sido).count() for sido in CAPITAL_REGIONS})
        if filters["region"] != CAPITAL_REGION:
            rows = self.in_region(rows, filters["region"])
        page = self.paginate_queryset(rows)
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data["region_counts"] = counts
        return response

    def full(self, pk, status=200):
        """상세 응답은 지도에 필요한 좌표까지 담는다."""
        obj = self.get_queryset().get(pk=pk)
        context = {**self.get_serializer_context(), "full": True}
        return Response(self.serializer_class(obj, context=context).data, status=status)

    def retrieve(self, request, pk=None):
        return self.full(self.get_object().pk)


class CoursePostViewSet(CommunityCourses):
    serializer_class = CoursePostRead

    def in_region(self, queryset, sido):
        return queryset.filter(course__base_place__sido=sido)

    def get_queryset(self):
        public = Q(course__review__hidden=False)
        return (
            CoursePost.objects.filter(hidden=False)
            .select_related("course__owner")
            .prefetch_related(
                Prefetch(
                    "course__items", queryset=CourseItem.objects.select_related("place__policy")
                )
            )
            .annotate(
                review_count=Count("course__review", filter=public),
                rating=Avg("course__review__rating", filter=public),
            )
            # 후기가 있는 코스를 먼저, 그 안에서는 새로 올라온 순서로 보여 준다.
            .order_by(Case(When(review_count__gt=0, then=0), default=1), "-pk")
        )

    def create(self, request):
        serializer = CoursePostWrite(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        return self.full(serializer.save().pk, status=201)

    def destroy(self, request, pk=None):
        post = self.get_object()
        if post.course.owner_id != request.user.pk:
            raise ApiError("NOT_OWNER", "내가 공개한 코스만 내릴 수 있어요.", 403)
        CoursePost.objects.filter(pk=post.pk).delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def copy(self, request, pk=None):
        """순서와 시각만 가져오고, 고른 날짜의 영업과 동반 조건은 저장할 때 다시 확인한다."""
        post = self.get_object()
        day = cleaned(CopyInput, request.data)["visit_date"]
        course = post.course
        items = list(course.items.all())
        data = dict(
            title=course.title,
            region=CAPITAL_REGION,
            base_place_id=course.base_place_id,
            visit_date=day,
            start_time=items[0].visit_time.strftime("%H:%M"),
            tags=[],
            area="any",
            radius_km=course.radius_km,
            include_unverified=True,
            items=[dict(order=i.order, place_id=i.place_id) for i in items],
        )
        weather = weather_for(course.base_place, day)
        copied, created = saved.save(request.user, data, f"community-{post.pk}-{day}", weather)
        return Response(
            {"course_id": copied.pk, "title": copied.title, "visit_date": copied.visit_date},
            status=201 if created else 200,
        )


class RecommendedCourseViewSet(CommunityCourses):
    serializer_class = RecommendedCourseRead

    def get_queryset(self):
        mine = Favorite.objects.filter(user_id=self.request.user.pk, course=OuterRef("pk"))
        return (
            RecommendedCourse.objects.filter(hidden=False)
            .select_related("author")
            .prefetch_related(
                Prefetch("stops", queryset=RecommendedStop.objects.select_related("place__policy"))
            )
            .annotate(favorite=Exists(mine))
            .order_by("-pk")
        )

    def in_region(self, queryset, sido):
        # 여러 지역을 지나는 코스는 지나는 지역마다 보이되 한 목록에 두 번 나오지 않게 한다.
        stops = RecommendedStop.objects.filter(course=OuterRef("pk"), place__sido=sido)
        return queryset.filter(Exists(stops))

    def narrowed(self, queryset, filters):
        queryset = super().narrowed(queryset, filters)
        return queryset.filter(favorite=True) if filters["favorites"] else queryset

    def write(self, request, course=None):
        serializer = RecommendedCourseWrite(
            course,
            data=request.data,
            partial=course is not None,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        written = serializer.save(author=request.user)
        return self.full(written.pk, status=200 if course else 201)

    def own(self):
        course = self.get_object()
        if course.author_id != self.request.user.pk:
            raise ApiError("NOT_OWNER", "내가 올린 코스만 고칠 수 있어요.", 403)
        return course

    def create(self, request):
        return self.write(request)

    def partial_update(self, request, pk=None):
        return self.write(request, self.own())

    def destroy(self, request, pk=None):
        self.own().delete()
        return Response(status=204)

    @action(detail=True, methods=["post", "delete"])
    def favorite(self, request, pk=None):
        """같은 버튼을 두 번 눌러도 결과가 같다."""
        course = self.get_object()
        if request.method == "DELETE":
            Favorite.objects.filter(course=course, user=request.user).delete()
            return Response(status=204)
        _, created = Favorite.objects.get_or_create(course=course, user=request.user)
        return Response({"favorite": True}, status=201 if created else 200)
