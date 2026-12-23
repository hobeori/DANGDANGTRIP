from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


# region: user_model
class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("이메일이 필요해요")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)  # 비밀번호는 암호화(해시)해서 저장
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)


class User(AbstractUser):
    """이메일로 로그인하는 회원 (기획서 4.5.2 User)"""

    username = None  # 장고 기본 '아이디' 칸은 쓰지 않아요
    email = models.EmailField(unique=True)
    nickname = models.CharField(max_length=20, unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nickname"]  # createsuperuser가 추가로 물어볼 칸
    objects = UserManager()

    def __str__(self):
        return self.email


# endregion


def lock_user(user):
    """같은 회원의 동시 요청을 줄 세워요. 트랜잭션 안에서만 부르고, SQLite에서는 아무 일도 안 해요."""
    User.objects.select_for_update().filter(pk=user.pk).first()
