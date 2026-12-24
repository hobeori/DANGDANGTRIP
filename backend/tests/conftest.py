import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User

PASSWORD = "pass-1234-ok"


@pytest.fixture(autouse=True)
def _clear_cache(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"  # 시험용 사진이 실제 사진 폴더에 남지 않게
    settings.STORAGES = {  # Supabase 값이 있어도 시험용 사진은 내 컴퓨터에만
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }
    # 개발 환경에 실서비스 키가 있어도 자동 테스트는 외부 API를 호출하지 않는다.
    settings.GMS_KEY = ""
    settings.KMA_SERVICE_KEY = ""
    settings.KTO_SERVICE_KEY = ""
    settings.DEMO_WEATHER = False
    settings.DEMO_RAIN = False
    cache.clear()  # 로그인 횟수 제한(분당 10회)이 테스트끼리 섞이지 않게


@pytest.fixture
def api():
    return APIClient()


def login_client(email):
    client = APIClient()
    res = client.post("/api/v1/auth/login/", {"email": email, "password": PASSWORD}, format="json")
    client.credentials(HTTP_AUTHORIZATION="Bearer " + res.data["access"])
    return client


def withdraw(client, password=PASSWORD):
    """탈퇴는 비밀번호를 한 번 더 확인한다."""
    return client.delete("/api/v1/users/me/", {"current_password": password}, format="json")


@pytest.fixture
def jihyun(db):
    return User.objects.create_user("jihyun@example.com", PASSWORD, nickname="콩보리맘")


@pytest.fixture
def teo(db):
    return User.objects.create_user("teo@example.com", PASSWORD, nickname="단비아빠")


@pytest.fixture
def jihyun_api(jihyun):
    return login_client("jihyun@example.com")


@pytest.fixture
def teo_api(teo):
    return login_client("teo@example.com")
