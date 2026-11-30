"""프로젝트 설정.

환경마다 달라지는 값(비밀 키, DB 주소, 디버그 여부)은 전부 환경 변수로 받는다.
그래서 설정 파일은 이것 하나이고, 로컬·CI·운영이 같은 코드를 쓴다.
"""

from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
# Docker 없이 실행할 때를 위한 것이다.
# 컨테이너에서는 compose가 환경 변수를 넣어 주므로 파일이 없어도 된다.
env_file = BASE_DIR / ".env"
if env_file.exists():
    env.read_env(env_file)

# 기본값을 두지 않는다. 값이 없으면 시작할 때 바로 실패해야 빠뜨린 것을 알 수 있다.
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)

# 저장소에 적혀 있는 개발용 비밀 키는 누구나 볼 수 있는 값이다.
# 운영 모드에서는 그 값으로 시작하지 않는다.
# `django-insecure-`는 Django가 개발용 키에 붙이는 접두사다.
DEVELOPMENT_KEY_PREFIX = "django-insecure-"
if not DEBUG and SECRET_KEY.startswith(DEVELOPMENT_KEY_PREFIX):
    raise ImproperlyConfigured(
        "개발용 SECRET_KEY로는 운영 모드(DEBUG=false)를 시작할 수 없습니다. "
        "환경 변수 SECRET_KEY에 새로 만든 값을 넣으세요."
    )

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "apps.web",
    "apps.courses",
    "apps.applications",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # 정적 파일을 앱 서버가 직접 내보낸다. SecurityMiddleware 바로 다음에 와야 한다.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # 화면 템플릿은 앱마다 흩어 두지 않고 한 폴더에 모은다.
        # 공통 레이아웃과 컴포넌트를 모든 화면이 함께 쓰기 때문이다.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# DATABASE_URL 하나로 받는다. 예: postgres://사용자:비밀번호@호스트:5432/DB이름
DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
# 화면과 메일에 보이는 시각은 한국 시간이고, DB에는 UTC로 저장한다(USE_TZ).
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# 직접 작성한 CSS·JS·이미지가 있는 곳
STATICFILES_DIRS = [BASE_DIR / "static"]
# collectstatic이 위 파일과 admin의 정적 파일을 모아 두는 곳. 운영에서는 여기서 내보낸다.
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # 파일 이름에 내용 해시를 붙여 브라우저 캐시를 길게 잡아도 배포 후 새 파일이 바로 반영된다.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

REST_FRAMEWORK = {
    # 관리자는 Django 로그인 세션으로 인증한다. 화면과 API가 같은 로그인을 쓴다.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # 따로 열어 주지 않은 API는 staff만 쓸 수 있다. 권한 설정을 빠뜨려도 닫힌 쪽으로 틀린다.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAdminUser"],
    # JSON만 주고받는다. 다른 사이트의 HTML 폼은 JSON을 보낼 수 없으므로,
    # 방문자의 브라우저를 빌려 대신 신청을 넣는 폼 요청이 막힌다.
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    # 로그인 없이 쓸 수 있는 신청 접수에 거는 제한. 한 IP에서 보낼 수 있는 횟수다.
    "DEFAULT_THROTTLE_RATES": {
        "application_create": env("APPLICATION_CREATE_RATE", default="10/hour"),
    },
    # 요청자의 IP를 X-Forwarded-For에서 읽을 때 믿을 프록시의 수.
    # 0이면 이 헤더를 무시하고 연결한 쪽의 주소를 쓴다(누구나 헤더를 꾸며 보낼 수 있기 때문이다).
    # 로드밸런서 한 대 뒤에 둘 때는 1로 둔다.
    "NUM_PROXIES": env.int("NUM_PROXIES", default=0),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "교육 신청 API",
    "DESCRIPTION": "교육 정보를 조회하고, 신청을 접수하고 관리하는 API입니다.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# 운영자가 올린 파일(교육 대표 이미지)을 두는 곳. 운영에서는 S3 같은 외부 저장소로 바꾼다.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

if not DEBUG:
    # 운영에서는 로드밸런서가 HTTPS를 받아 앱에는 HTTP로 넘긴다.
    # 이 헤더를 보고 원래 요청이 HTTPS였는지 판단한다.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
