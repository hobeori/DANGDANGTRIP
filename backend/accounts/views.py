from django.db import transaction
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from common.exceptions import ApiError
from common.throttles import LoginEmailThrottle

from .serializers import LoginSerializer, MeSerializer, SignupSerializer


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


class MeView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_object(self):
        return self.request.user

    @transaction.atomic
    def perform_destroy(self, user):
        """회원 탈퇴 (F05): 계정을 비활성화하고, 강아지는 지우고, 개인정보는 비워요.
        후기·댓글·추천 코스는 남아요(화면에는 '탈퇴한 사용자'로 표시).
        공개한 코스는 원래 코스와 함께 지워져요."""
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
