from datetime import timedelta

import pytest
from django.utils import timezone

from apps.applications.models import Application
from apps.courses.models import Course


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
