"""예시 데이터를 넣는 명령이 몇 번을 실행해도 안전한지 확인한다."""

from pathlib import Path

import pytest
from django.core.management import call_command

from apps.applications.models import Application, ApplicationStatus
from apps.courses.models import Course, CurriculumItem

pytestmark = pytest.mark.django_db


def test_seed_courses_creates_published_courses_with_curriculum_and_image():
    call_command("seed_courses")

    assert Course.objects.filter(is_published=True).count() == 2
    ai_hero = Course.objects.get(slug="ai-hero")
    orders = list(ai_hero.curriculum_items.values_list("order", flat=True))
    assert orders == [1, 2, 3, 4, 5, 6]
    assert Path(ai_hero.image.path).is_file()
    assert (ai_hero.image.width, ai_hero.image.height) == (1200, 675)


def test_seed_courses_can_run_again_without_duplicating_or_overwriting():
    call_command("seed_courses")
    # 운영자가 admin에서 교육명을 고친 상황
    Course.objects.filter(slug="ai-hero").update(title="인공지능 히어로 (2027)")

    call_command("seed_courses")

    assert Course.objects.count() == 2
    assert CurriculumItem.objects.count() == 9
    assert Course.objects.get(slug="ai-hero").title == "인공지능 히어로 (2027)"


def test_seed_sample_applications_covers_every_status_once():
    call_command("seed_courses")

    call_command("seed_sample_applications")
    call_command("seed_sample_applications")

    assert Application.objects.count() == 6
    statuses = set(Application.objects.values_list("status", flat=True))
    assert statuses == set(ApplicationStatus.values)


def test_seed_sample_applications_uses_only_reserved_example_addresses():
    # 예시 데이터에 실제 사람의 이메일이 들어가지 않게 한다.
    # example.com은 예시용으로 예약된 도메인이다.
    call_command("seed_courses")

    call_command("seed_sample_applications")

    emails = Application.objects.values_list("email", flat=True)
    assert all(email.endswith("@example.com") for email in emails)


def test_seed_sample_applications_leaves_existing_applications_alone(make_application):
    make_application()

    call_command("seed_sample_applications")

    assert Application.objects.count() == 1


def test_seed_sample_applications_needs_courses_first():
    call_command("seed_sample_applications")

    assert Application.objects.count() == 0
