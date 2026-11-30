"""Django admin에서 신청과 교육을 다루는 화면을 확인한다."""

import pytest
from django.urls import reverse

from apps.applications.models import ApplicationStatus

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:applications_application_changelist"


def run_action(admin_client, action, applications):
    return admin_client.post(
        reverse(CHANGELIST),
        {"action": action, "_selected_action": [application.pk for application in applications]},
        follow=True,
    )


def test_application_list_shows_status_as_a_badge(admin_client, make_application):
    make_application()

    html = admin_client.get(reverse(CHANGELIST)).content.decode()

    assert '<span class="badge badge--received">접수</span>' in html
    # 뱃지 색은 디자인 토큰에서 오므로 두 스타일 파일이 함께 불려야 한다.
    assert "css/tokens.css" in html
    assert "css/components/badge.css" in html


def test_application_list_requires_staff_login(client, make_application):
    response = client.get(reverse(CHANGELIST))

    assert response.status_code == 302
    assert "/admin/login/" in response.url


def test_bulk_action_changes_status_and_records_the_update_time(admin_client, make_application):
    application = make_application()
    updated_before = application.updated_at

    response = run_action(admin_client, "mark_completed", [application])

    application.refresh_from_db()
    assert application.status == ApplicationStatus.COMPLETED
    assert application.updated_at > updated_before
    assert "1건을 &#x27;완료&#x27; 상태로 바꿨습니다." in response.content.decode()


def test_bulk_action_that_breaks_the_duplicate_rule_is_refused_with_a_message(
    admin_client, make_application
):
    completed = make_application(status=ApplicationStatus.COMPLETED)
    make_application()

    response = run_action(admin_client, "mark_reviewing", [completed])

    completed.refresh_from_db()
    assert response.status_code == 200
    assert completed.status == ApplicationStatus.COMPLETED
    assert "처리 중인 신청이 이미 있어 바꾸지 못했습니다" in response.content.decode()


def test_course_form_edits_curriculum_on_the_same_page(admin_client, course):
    html = admin_client.get(
        reverse("admin:courses_course_change", args=[course.pk])
    ).content.decode()

    assert "curriculum_items-TOTAL_FORMS" in html
