"""교육 공개 API."""

import pytest
from django.urls import reverse

from apps.courses.models import CurriculumItem

pytestmark = pytest.mark.django_db


def test_anyone_can_list_published_courses_in_display_order(api_client, make_course):
    make_course(slug="chatgpt-hero", title="챗GPT 히어로", display_order=2)
    make_course(slug="ai-hero", title="인공지능 히어로", display_order=1)
    make_course(slug="draft", title="준비 중인 교육", is_published=False)

    response = api_client.get(reverse("course-list"))

    assert response.status_code == 200
    assert [course["slug"] for course in response.json()] == ["ai-hero", "chatgpt-hero"]


def test_course_summary_has_what_a_card_needs(api_client, course):
    summary = api_client.get(reverse("course-list")).json()[0]

    assert summary == {
        "slug": "ai-hero",
        "title": "인공지능 히어로",
        "tagline": "체험으로 배우는 인공지능 소양 교육",
        "target": "중·고등학생",
        "format": "VISIT",
        "format_label": "찾아가는 교육",
        "duration_text": "6교시",
        "image": "http://testserver/media/courses/ai-hero.webp",
    }


def test_course_detail_includes_curriculum_in_order(api_client, course):
    CurriculumItem.objects.create(course=course, order=2, title="인공지능 이해하기")
    CurriculumItem.objects.create(course=course, order=1, title="왜, 인공지능?")

    response = api_client.get(reverse("course-detail", args=["ai-hero"]))

    assert response.status_code == 200
    body = response.json()
    assert body["description"] == "인공지능의 원리를 체험으로 배웁니다."
    assert [(item["order"], item["title"]) for item in body["curriculum"]] == [
        (1, "왜, 인공지능?"),
        (2, "인공지능 이해하기"),
    ]


def test_unpublished_course_is_not_found(api_client, make_course):
    make_course(slug="draft", is_published=False)

    response = api_client.get(reverse("course-detail", args=["draft"]))

    assert response.status_code == 404


@pytest.mark.parametrize("method", ["post", "patch", "delete"])
def test_courses_cannot_be_changed_through_the_api(staff_client, course, method):
    # 교육은 admin에서만 고친다. 운영자로 로그인해도 API로는 바꿀 수 없다.
    response = getattr(staff_client, method)(reverse("course-detail", args=["ai-hero"]), {})

    assert response.status_code == 405


def test_api_schema_and_docs_are_served(api_client):
    schema = api_client.get(reverse("api-schema"))
    docs = api_client.get(reverse("api-docs"))

    assert schema.status_code == 200
    paths = schema.content.decode()
    assert "/api/courses/" in paths
    assert "/api/applications/" in paths
    assert docs.status_code == 200
