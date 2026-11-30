from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.models import Application
from apps.courses.models import Course
from config import celery_app


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """테스트에서는 해시가 붙지 않은 정적 파일 경로를 쓴다.

    운영용 저장소는 collectstatic이 만든 파일 목록(manifest)에 있는 파일만 찾을 수 있다.
    테스트는 collectstatic 없이 돌기 때문에, 화면을 그리는 테스트가 그 목록에 의존하지 않도록
    Django 기본 저장소로 바꾼다.
    """
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture(autouse=True)
def _temporary_media_root(settings, tmp_path):
    """테스트가 올리는 파일이 실제 media 폴더에 쌓이지 않게 임시 폴더를 쓴다."""
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def make_course(db):
    """교육을 만든다. 필요한 값만 넘기고 나머지는 기본값을 쓴다."""

    def make(**overrides):
        values = {
            "slug": "ai-hero",
            "title": "인공지능 히어로",
            "tagline": "체험으로 배우는 인공지능 소양 교육",
            "description": "인공지능의 원리를 체험으로 배웁니다.",
            "target": "중·고등학생",
            "format": Course.Format.VISIT,
            "duration_text": "6교시",
            # 파일이 실제로 없어도 경로만으로 저장된다.
            "image": "courses/ai-hero.webp",
            "is_published": True,
            **overrides,
        }
        return Course.objects.create(**values)

    return make


@pytest.fixture
def course(make_course):
    return make_course()


@pytest.fixture
def make_application(course):
    """신청을 만든다. 필요한 값만 넘기고 나머지는 기본값을 쓴다."""

    def make(**overrides):
        values = {
            "course": course,
            "name": "김하늘",
            "email": "haneul@example.com",
            "postal_code": "04524",
            "address": "서울특별시 중구 세종대로 110",
            "contact_date": timezone.localdate() + timedelta(days=3),
            "privacy_agreed_at": timezone.now(),
            **overrides,
        }
        return Application.objects.create(**values)

    return make


@pytest.fixture(autouse=True)
def _no_external_services(settings):
    """테스트는 Redis도 Google도 쓰지 않는다.

    개발용 컨테이너에는 Redis 주소가 들어 있다. 그대로 두면 테스트가 실제 대기열에 작업을 넣고
    실제 캐시를 비우게 되므로, 캐시는 프로세스 안의 것으로 바꾸고 작업은 그 자리에서 실행한다.
    메일은 Django가 테스트 중에는 보내지 않고 mail.outbox에 모은다.
    """
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    # 개발자의 .env에 실제 스프레드시트가 설정돼 있어도 테스트가 거기에 쓰지 않게 한다.
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = ""
    settings.GOOGLE_SERVICE_ACCOUNT_FILE = ""
    # 요청 횟수 제한은 캐시에 기록된다. 앞선 테스트의 기록을 이어받지 않게 비운다.
    cache.clear()

    before = (celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates)
    celery_app.conf.task_always_eager = True
    # 작업 안에서 난 오류가 묻히지 않고 테스트를 실패시키게 한다.
    celery_app.conf.task_eager_propagates = True
    yield
    celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates = before


@pytest.fixture
def api_client():
    """로그인하지 않은 방문자."""
    return APIClient()


@pytest.fixture
def staff_client(django_user_model):
    """로그인한 운영자(staff)."""
    operator = django_user_model.objects.create_user(
        username="operator", password="only-for-tests", is_staff=True
    )
    client = APIClient()
    client.force_login(operator)
    return client
