from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from common.exceptions import ApiError

from .models import User


# region: auth_serializers
class SignupSerializer(serializers.ModelSerializer):
    # 장고의 자동 '중복 검사'가 먼저 끼어들지 못하게 칸을 직접 선언해요 (우리 오류 형식으로 답하려고)
    email = serializers.EmailField()
    nickname = serializers.CharField(max_length=20)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "nickname", "password"]

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise ApiError("EMAIL_TAKEN", "이미 가입된 이메일이에요.", 409)
        return value

    def validate_nickname(self, value):
        if User.objects.filter(nickname=value).exists():
            raise ApiError("NICKNAME_TAKEN", "이미 쓰고 있는 닉네임이에요.", 409)
        return value

    def validate_password(self, value):
        validate_password(value)  # settings의 검증기: 8자 이상, 흔한 비밀번호·숫자만 금지
        return value

    def create(self, data):
        return User.objects.create_user(**data)


class LoginSerializer(TokenObtainPairSerializer):
    """로그인하면 access·refresh에 user 정보를 덧붙여 돌려줘요."""

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = {"id": self.user.id, "nickname": self.user.nickname}
        return data


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "nickname"]
        read_only_fields = ["id", "email"]
        extra_kwargs = {"nickname": {"validators": []}}  # 중복 검사는 아래에서 우리 방식으로

    def validate_nickname(self, value):
        if User.objects.filter(nickname=value).exclude(pk=self.instance.pk).exists():
            raise ApiError("NICKNAME_TAKEN", "이미 쓰고 있는 닉네임이에요.", 409)
        return value


class PasswordConfirm(serializers.Serializer):
    """되돌리기 어려운 일은 로그인한 채 자리를 비운 사이에 남이 할 수 없게 비밀번호를 다시 물어요."""

    current_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["user"].check_password(value):
            raise ApiError("WRONG_PASSWORD", "지금 쓰는 비밀번호가 맞지 않아요.")
        return value


class PasswordChange(PasswordConfirm):
    password = serializers.CharField(write_only=True)

    def validate_password(self, value):
        validate_password(value, self.context["user"])
        return value


# endregion
