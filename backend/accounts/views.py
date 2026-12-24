from django.db import transaction
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from common.exceptions import ApiError
from common.throttles import LoginEmailThrottle

from .serializers import (
    LoginSerializer,
    MeSerializer,
    PasswordChange,
    PasswordConfirm,
    SignupSerializer,
)


def confirmed(cls, request):
    """비밀번호를 다시 확인한 요청만 통과시켜요."""
    serializer = cls(data=request.data, context={"user": request.user})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def expire_sessions(user):
    """지금까지 나눠 준 refresh를 모두 막아, 다른 기기의 로그인을 끝내요."""
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=t) for t in OutstandingToken.objects.filter(user=user)],
        ignore_conflicts=True,
    )


# region: auth_views
class SignupView(generics.CreateAPIView):
    serializer_class = SignupSerializer
    permission_classes = [AllowAny]
    authentication_classes = []  # 가입할 때는 토큰이 붙어 있어도 보지 않아요
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"  # 가짜 계정을 한꺼번에 만들지 못하게


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle, LoginEmailThrottle]
    throttle_scope = "login"


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()  # 이 refresh는 이제 못 써요
        except TokenError:
            raise ApiError("TOKEN_INVALID", "올바르지 않은 토큰이에요.", 401)
        return Response(status=204)


class PasswordView(APIView):
    """비밀번호를 바꾸면 다른 기기에서는 로그아웃되고, 지금 쓰는 기기는 새 토큰으로 이어 가요."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password"

    @transaction.atomic
    def post(self, request):
        user = request.user
        user.set_password(confirmed(PasswordChange, request)["password"])
        user.save(update_fields=["password"])
        expire_sessions(user)
        refresh = RefreshToken.for_user(user)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh)})


class MeView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_object(self):
        return self.request.user

    def get_throttles(self):
        # 탈퇴는 비밀번호를 확인하므로 비밀번호 바꾸기와 횟수를 함께 세요.
        self.throttle_scope = "password" if self.request.method == "DELETE" else None
        return [ScopedRateThrottle()]

    def destroy(self, request, *args, **kwargs):
        confirmed(PasswordConfirm, request)
        return super().destroy(request, *args, **kwargs)

    @transaction.atomic
    def perform_destroy(self, user):
        """회원 탈퇴 (F05): 계정을 비활성화하고, 강아지는 지우고, 개인정보는 비워요.
        후기·댓글·추천 코스는 남아요(화면에는 '탈퇴한 사용자'로 표시).
        공개한 코스는 원래 코스와 함께 지워져요."""
        expire_sessions(user)
        user.review_set.update(author=None)
        user.comment_set.update(author=None)
        user.recommendedcourse_set.update(author=None)
        user.favorite_set.all().delete()
        user.dogs.all().delete()
        user.courses.all().delete()
        user.email = f"withdrawn-{user.pk}@deleted.invalid"  # 같은 이메일로 다시 가입할 수 있게
        user.nickname = f"탈퇴{user.pk}"
        user.set_unusable_password()
        user.is_active = False
        user.save()


# endregion
