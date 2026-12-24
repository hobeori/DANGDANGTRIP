"""댕댕트립 백엔드 설정"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")  # .env 파일이 없어도 에러 없이 넘어가요

# region: settings_env
# 비밀 값은 전부 .env에서 읽어요. 코드에는 '이름'만 있고 '값'은 없어요.

ON_CLOUD_RUN = bool(os.getenv("K_SERVICE"))  # Cloud Run이 자동으로 넣어 주는 값
# 내 컴퓨터에서는 기본으로 켜지고, Cloud Run에서는 설정을 빠뜨려도 꺼져 있어요
DEBUG = os.getenv("DJANGO_DEBUG", "False" if ON_CLOUD_RUN else "True") == "True"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY를 설정하세요.")
    SECRET_KEY = get_random_secret_key()


def env_list(name, default):
    """쉼표로 나눈 값을 목록으로. 빈칸과 빈 항목은 버려요."""
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CORS_ALLOW_HEADERS = (*default_headers, "if-match", "idempotency-key")
# 주소만 적어요. 경로(/DANGDANGTRIP)를 붙이면 장고가 켜지지 않아요
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
FRONTEND_BASE_PATH = os.getenv("FRONTEND_BASE_PATH", "/")  # GitHub Pages는 /저장소이름/
# 배포한 서버에서는 관리자 화면을 아예 열지 않아요. 비밀번호를 대입해 볼 문을 없애는 거예요
ADMIN_ENABLED = os.getenv("DJANGO_ADMIN_ENABLED", str(DEBUG)) == "True"

KMA_SERVICE_KEY = os.getenv("KMA_SERVICE_KEY", "")
KTO_SERVICE_KEY = os.getenv("KTO_SERVICE_KEY", "")
GMS_KEY = os.getenv("GMS_KEY", "")
GMS_BASE_URL = os.getenv("GMS_BASE_URL", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
# endregion

# region: settings_rules
# 숫자를 코드 곳곳에 박지 않고 여기 한곳에 모아요 (기획서 4.3)
RECO_RULES = {
    "weights": {"preference": 30, "weather": 25, "distance": 20, "review": 15, "info": 10},
    "radii": [1, 2, 3, 5],
}
WEATHER_RULES = {"rain_pop": 60, "cold_tmp": 0}
POLICY_STALE_YEARS = 2  # 이보다 오래된 자료는 '확인 필요'
AI_EDIT_DAILY_LIMIT = 5  # 코스 1개당 하루 AI 바꾸기 횟수
DEMO_EMAIL = os.getenv("DEMO_EMAIL") or "rehearsal@example.test"
DEMO_RAIN = os.getenv("DEMO_RAIN", "False") == "True"
AI_DAILY_CALLS = 300  # 서비스 전체의 하루 AI 호출. 넘으면 자정까지 점수순으로 추천해요
REPORTER_MIN_DAYS = 1  # 가입한 지 하루가 안 된 계정의 신고는 자동 숨김에 세지 않아요
AI_BUDGET = {"seconds": 8, "calls": 3, "tokens": 3000}
DEMO_WEATHER = os.getenv("DEMO_WEATHER", "False") == "True"
# endregion

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "accounts",
    "dogs",
    "places",
    "courses",
    "ai",
    "weather",
    "community",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",  # 맨 위에 둬야 해요
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # 배포한 관리자 화면의 CSS를 내보내요
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
# region: settings_db
# DATABASE_URL이 있으면 Supabase(PostgreSQL), 없으면 지금까지처럼 SQLite 파일을 써요
DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL:
    # conn_max_age=0: 연결을 붙잡아 두는 일은 Supabase의 pooler가 맡아요
    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=0)}
    DATABASES["default"].setdefault("OPTIONS", {}).setdefault("sslmode", "require")
    # Transaction pooler는 요청마다 연결이 바뀔 수 있어 서버 커서를 쓸 수 없어요
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
elif ON_CLOUD_RUN:
    # Cloud Run의 파일은 재시작하면 사라져요. SQLite로 조용히 켜지지 않게 막아요
    raise ImproperlyConfigured("DATABASE_URL을 설정하세요.")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / os.getenv("DJANGO_DB_NAME", "db.sqlite3"),
            "OPTIONS": {"transaction_mode": "IMMEDIATE"},
        }
    }
# endregion
# 횟수 제한을 메모리에 적어 둬요. 기본값(300개)이면 오래된 기록이 금방 밀려나 제한이 풀려요
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 10000},
    }
}
FIXTURE_DIRS = [BASE_DIR / "fixtures"]
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # collectstatic이 모아 두는 곳 (Docker 이미지 안)
MEDIA_URL = "media/"  # 회원이 올린 강아지 사진. 개발 서버에서만 장고가 직접 내보내요
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# region: settings_storage
# SUPABASE_URL이 있으면 강아지 사진을 Supabase Storage에, 없으면 내 컴퓨터의 media 폴더에 둬요
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
if SUPABASE_URL:
    from botocore.config import Config

    SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "dog-photos")
    missing = [k for k in ("SUPABASE_S3_ACCESS_KEY", "SUPABASE_S3_SECRET_KEY") if not os.getenv(k)]
    if missing:
        raise ImproperlyConfigured(f"{', '.join(missing)}를 설정하세요.")
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "endpoint_url": f"{SUPABASE_URL}/storage/v1/s3",
            "region_name": os.getenv("SUPABASE_REGION", "ap-northeast-2"),
            "bucket_name": SUPABASE_BUCKET,
            "access_key": os.environ["SUPABASE_S3_ACCESS_KEY"],
            "secret_key": os.environ["SUPABASE_S3_SECRET_KEY"],
            # 화면에는 누구나 볼 수 있는 공개 주소를 줘요. 파일 이름은 추측할 수 없는 무작위 글자예요
            "custom_domain": (
                SUPABASE_URL.split("://", 1)[-1] + f"/storage/v1/object/public/{SUPABASE_BUCKET}"
            ),
            "client_config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        },
    }
# endregion

# region: settings_deploy
if not DEBUG:
    # HTTPS는 Cloud Run이 풀어서 넘겨줘요. 이 표시가 없으면 장고가 http로 착각해요
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000  # 브라우저가 1년 동안 https로만 접속하게

LOGGING = {  # DEBUG가 꺼져 있어도 오류 내용을 Cloud Run 로그에서 볼 수 있게
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
# endregion

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# region: settings_drf
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",  # 접속 주소마다
        "login_email": "10/min",  # 이메일마다
        "signup": "10/min",
        "password": "10/min",  # 회원마다 비밀번호 바꾸기와 탈퇴를 합쳐서
        "recommend": "3/min",
        "community": "30/hour",  # 회원마다 후기, 댓글, 코스 올리기를 합쳐서
        "report": "10/day",  # 회원마다
    },
    "NUM_PROXIES": 1,  # 접속자 주소는 Cloud Run이 붙인 마지막 값만 믿어요 (횟수 제한 우회 방지)
}

if not DEBUG:  # 배포한 서버는 JSON만 돌려줘요. 브라우저용 API 시험 화면은 개발할 때만
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ["rest_framework.renderers.JSONRenderer"]

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,  # 갱신할 때 refresh도 새로 발급
    "BLACKLIST_AFTER_ROTATION": True,  # 이전 refresh는 못 쓰게
}
# endregion
