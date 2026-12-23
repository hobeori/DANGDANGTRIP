from django.db import transaction
from django.http import Http404
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from accounts.models import lock_user
from common.exceptions import ApiError
from common.permissions import IsOwner

from .models import Dog
from .serializers import DogSerializer

MAX_DOGS = 10


# region: dog_view
class DogViewSet(viewsets.ModelViewSet):
    serializer_class = DogSerializer
    permission_classes = [IsAuthenticated, IsOwner]
    http_method_names = [
        "get",
        "post",
        "patch",
        "delete",
        "head",
        "options",
    ]  # 계약에 없는 PUT은 막아요

    def get_queryset(self):
        qs = Dog.objects.order_by("id")  # 쪽 나누기는 순서가 정해져 있어야 해요
        if (
            self.action == "list"
        ):  # 목록에는 내 강아지만. (남의 상세는 403으로 알려 줘야 해서 목록에서만 거름)
            qs = qs.filter(owner=self.request.user)
        return qs

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise ApiError("DOG_NOT_FOUND", "강아지를 찾을 수 없어요.", 404)

    @transaction.atomic
    def perform_create(self, serializer):
        lock_user(self.request.user)  # 동시에 등록해도 마릿수 제한을 넘지 않게
        if self.request.user.dogs.count() >= MAX_DOGS:
            raise ApiError("DOG_LIMIT", f"강아지는 {MAX_DOGS}마리까지 등록할 수 있어요.", 400)
        serializer.save(owner=self.request.user)  # 주인은 로그인한 사람으로 서버가 정해요


# endregion
