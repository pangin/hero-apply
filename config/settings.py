"""프로젝트 설정.

환경마다 달라지는 값(비밀 키, DB 주소, 디버그 여부)은 전부 환경 변수로 받는다.
그래서 설정 파일은 이것 하나이고, 로컬·CI·운영이 같은 코드를 쓴다.
"""

from pathlib import Path

import environ
from celery.schedules import crontab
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

# 메일. 주소 하나로 받는다. 예: smtp://사용자:비밀번호@호스트:587 (TLS는 smtp+tls://)
# 값이 없으면 보내지 않고 터미널에 찍기만 한다. 설정을 빠뜨린 채로 실제 메일이 나가는 일은 없다.
# 변수가 없을 때뿐 아니라 빈 값으로 들어 있을 때도 같은 기본 동작을 한다.
EMAIL_URL = env("EMAIL_URL", default="") or "consolemail://"
# 주소에서 읽어 낸 EMAIL_BACKEND, EMAIL_HOST, EMAIL_PORT 등을 그대로 설정값으로 올린다.
vars().update(environ.Env.email_url_config(EMAIL_URL))
DEFAULT_FROM_EMAIL = env(
    "DEFAULT_FROM_EMAIL", default="히어로스쿨 교육 신청 <no-reply@example.com>"
)
# 메일 서버가 응답하지 않을 때 작업이 끝없이 붙잡혀 있지 않게 한다(초).
EMAIL_TIMEOUT = 10

# Redis. 작업 대기열(Celery)과 요청 횟수 제한의 캐시가 함께 쓴다. 예: redis://호스트:6379/0
REDIS_URL = env("REDIS_URL", default="")
# Redis가 응답하지 않을 때 기다리는 시간(초). 정해 두지 않으면 신청 접수 요청이 Redis를
# 기다리느라 한없이 붙잡힌다. 이 시간이 지나면 Redis 없이 접수를 마친다(views.py, tasks.py).
REDIS_TIMEOUT = 1
if REDIS_URL:
    # 요청 횟수를 모든 웹 프로세스가 같은 곳에 센다.
    # 프로세스마다 따로 세면 워커 수만큼 실제 한도가 늘어난다.
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "socket_connect_timeout": REDIS_TIMEOUT,
                "socket_timeout": REDIS_TIMEOUT,
            },
        }
    }

# Celery. 메일을 요청 처리와 분리해 보내고(worker), 정해진 시각에 안내 메일을 보낸다(beat).
CELERY_BROKER_URL = REDIS_URL or "memory://"
# 대기열에 연결하고 작업을 넣을 때도 같은 시간만 기다린다.
CELERY_BROKER_CONNECTION_TIMEOUT = REDIS_TIMEOUT
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "socket_connect_timeout": REDIS_TIMEOUT,
    "socket_timeout": REDIS_TIMEOUT,
}
# 작업을 넣지 못했을 때 다시 시도하지 않는다. 다시 시도하는 동안 신청자가 기다리게 되므로,
# 접수 확인 메일 한 통을 놓치는 쪽을 택했다. 넣지 못한 것은 기록에 남는다(tasks.py).
CELERY_TASK_PUBLISH_RETRY = False
# 작업의 결과값을 쓰는 곳이 없으므로 저장하지 않는다.
CELERY_TASK_IGNORE_RESULT = True
# "매일 09:00"을 한국 시간으로 해석한다.
CELERY_TIMEZONE = TIME_ZONE
# 대기열(Redis)이 없으면 작업을 그 자리에서 바로 실행한다. 테스트와 CI가 이 방식으로 돈다.
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL
CELERY_BEAT_SCHEDULE = {
    "send-contact-reminders": {
        "task": "apps.applications.tasks.send_contact_reminders",
        # 매일 오전 9시. 하루를 빠뜨려도 다음 날 실행이 이어서 보낸다(services/reminders.py).
        "schedule": crontab(hour=9, minute=0),
    },
}

# Google 스프레드시트로 내보내기(선택 기능). 아래 두 값이 모두 있어야 켜진다.
# 준비하는 방법은 docs/google-sheets-setup.md에 있다.
# 내보낼 스프레드시트의 ID. 주소 https://docs.google.com/spreadsheets/d/<ID>/edit 의 <ID> 부분이다.
GOOGLE_SHEETS_SPREADSHEET_ID = env("GOOGLE_SHEETS_SPREADSHEET_ID", default="")
# 서비스 계정 키(JSON) 파일의 위치. 상대 경로는 프로젝트 폴더를 기준으로 읽는다.
# 이 파일은 비밀번호와 같다. credentials/ 폴더는 Git과 Docker 이미지에 들어가지 않게 해 두었다.
GOOGLE_SERVICE_ACCOUNT_FILE = env("GOOGLE_SERVICE_ACCOUNT_FILE", default="")
if GOOGLE_SERVICE_ACCOUNT_FILE:
    GOOGLE_SERVICE_ACCOUNT_FILE = str(BASE_DIR / GOOGLE_SERVICE_ACCOUNT_FILE)

if not DEBUG:
    # 운영에서는 로드밸런서가 HTTPS를 받아 앱에는 HTTP로 넘긴다.
    # 이 헤더를 보고 원래 요청이 HTTPS였는지 판단한다.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
