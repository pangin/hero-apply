"""교육 소개 페이지와 신청 페이지.

스크립트가 하는 일(제출, 오류 표시, 완료 화면)은 여기서 확인하지 못한다. 서버가 그려 주는
틀이 스크립트와 API가 기대하는 모양인지를 확인한다.
"""

import json
import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from django.utils import timezone

from apps.applications import validation_messages
from apps.applications.models import POSTAL_CODE_PATTERN, Application
from apps.courses.models import CurriculumItem

pytestmark = pytest.mark.django_db

STATIC_REFERENCE = re.compile(r'(?:href|src)="/static/([^"]+)"')


def html_of(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


@pytest.mark.parametrize("url_name", ["home", "apply", "styleguide", "manage"])
def test_every_static_file_linked_from_a_page_exists(staff_client, course, url_name):
    # 템플릿에 적은 CSS·JS 경로가 틀리면 화면은 뜨지만 스타일이나 동작이 빠진 채로 보인다.
    # 관리 화면은 운영자만 열 수 있어서 운영자로 로그인해 확인한다.
    linked = STATIC_REFERENCE.findall(html_of(staff_client, reverse(url_name)))

    assert len(linked) >= 12
    for path in linked:
        assert finders.find(path), f"{path} 파일이 없다"


class TestLanding:
    def test_home_introduces_the_first_published_course(self, client, make_course):
        make_course(slug="chatgpt-hero", title="챗GPT 히어로", display_order=2)
        make_course(slug="ai-hero", title="인공지능 히어로", display_order=1)

        html = html_of(client, reverse("home"))

        assert '<h1 class="hero__title">인공지능 히어로</h1>' in html
        assert "체험으로 배우는 인공지능 소양 교육" in html
        assert "중·고등학생" in html
        assert "6교시" in html
        assert 'src="/media/courses/ai-hero.webp"' in html
        assert 'alt="인공지능 히어로 대표 이미지"' in html

    def test_apply_button_carries_the_course(self, client, course):
        html = html_of(client, reverse("home"))

        assert f'href="{reverse("apply")}?course=ai-hero"' in html

    def test_curriculum_is_shown_in_order(self, client, course):
        CurriculumItem.objects.create(course=course, order=2, title="인공지능 이해하기")
        CurriculumItem.objects.create(course=course, order=1, title="왜, 인공지능?")

        html = html_of(client, reverse("home"))

        assert html.index("왜, 인공지능?") < html.index("인공지능 이해하기")

    def test_other_published_courses_are_linked(self, client, course, make_course):
        make_course(slug="chatgpt-hero", title="챗GPT 히어로", display_order=2)
        make_course(slug="draft", title="준비 중인 교육", is_published=False, display_order=3)

        html = html_of(client, reverse("home"))

        assert f'href="{reverse("course-landing", args=["chatgpt-hero"])}"' in html
        assert "준비 중인 교육" not in html

    def test_each_course_has_its_own_page(self, client, course, make_course):
        make_course(slug="chatgpt-hero", title="챗GPT 히어로", display_order=2)

        html = html_of(client, reverse("course-landing", args=["chatgpt-hero"]))

        assert '<h1 class="hero__title">챗GPT 히어로</h1>' in html

    def test_unpublished_course_page_is_not_found(self, client, make_course):
        make_course(slug="draft", is_published=False)

        response = client.get(reverse("course-landing", args=["draft"]))

        assert response.status_code == 404

    def test_home_without_any_course_explains_instead_of_failing(self, client):
        html = html_of(client, reverse("home"))

        assert "교육을 준비하고 있습니다" in html

    def test_text_entered_by_operators_is_shown_as_text_not_markup(self, client, make_course):
        # admin에서 입력한 글에 태그가 섞여 있어도 화면에서 실행되지 않아야 한다.
        make_course(title="<script>alert(1)</script>")

        html = html_of(client, reverse("home"))

        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


class TestApplyPage:
    @pytest.mark.parametrize(
        "field",
        [
            "course",
            "name",
            "email",
            "postal_code",
            "address",
            "address_detail",
            "contact_date",
            "privacy_agreed",
        ],
    )
    def test_form_has_a_control_and_an_error_slot_for_each_api_field(self, client, course, field):
        # 스크립트는 API가 돌려준 오류를 "칸 이름-error" 자리에 적는다.
        html = html_of(client, reverse("apply"))

        assert f'name="{field}"' in html
        assert f'id="{field}-error"' in html

    def test_form_is_sent_to_the_application_api(self, client, course):
        html = html_of(client, reverse("apply"))

        assert f'action="{reverse("application-list")}"' in html

    def test_only_published_courses_can_be_chosen(self, client, course, make_course):
        make_course(slug="draft", title="준비 중인 교육", is_published=False)

        html = html_of(client, reverse("apply"))

        assert '<option value="ai-hero">인공지능 히어로</option>' in html
        assert "준비 중인 교육" not in html

    def test_course_chosen_on_the_landing_page_is_preselected(self, client, course):
        html = html_of(client, reverse("apply") + "?course=ai-hero")

        assert '<option value="ai-hero" selected>인공지능 히어로</option>' in html

    def test_unknown_course_in_the_address_is_ignored(self, client, course):
        html = html_of(client, reverse("apply") + "?course=no-such-course")

        assert " selected>" not in html

    def test_calendar_does_not_offer_past_dates(self, client, course):
        html = html_of(client, reverse("apply"))

        assert f'min="{timezone.localdate().isoformat()}"' in html

    def test_page_hands_out_the_csrf_cookie_the_script_needs(self, client, course):
        # 운영자가 로그인한 채로 신청하면 API가 CSRF 토큰을 요구한다.
        response = client.get(reverse("apply"))

        assert "csrftoken" in response.cookies


def control_markup(html, name):
    """입력 요소의 태그 전체를 이름으로 찾아 돌려준다."""
    position = html.index(f'name="{name}"')
    return html[html.rindex("<", 0, position) : html.index(">", position) + 1]


class TestApplyPageChecksInputFirst:
    """화면이 서버로 보내기 전에 입력을 검사한다. 그 기준은 서버의 정의에서 온다."""

    def test_page_carries_the_same_messages_the_api_answers_with(self, client, course):
        html = html_of(client, reverse("apply"))

        opening = '<script id="apply-messages" type="application/json">'
        start = html.index(opening) + len(opening)
        embedded = json.loads(html[start : html.index("</script>", start)])
        assert embedded == validation_messages.FORM_MESSAGES

    def test_every_checked_field_is_marked_required_in_the_markup(self, client, course):
        # 스크립트는 브라우저가 판단한 입력 상태를 쓴다. 필수 표시가 빠지면 빈 칸이 통과한다.
        html = html_of(client, reverse("apply"))

        for name in validation_messages.FORM_MESSAGES:
            assert "required" in control_markup(html, name).split(), name

    def test_postal_code_box_uses_the_format_the_model_enforces(self, client, course):
        html = html_of(client, reverse("apply"))

        assert f'pattern="{POSTAL_CODE_PATTERN}"' in control_markup(html, "postal_code")

    @pytest.mark.parametrize("field", ["name", "postal_code", "address", "address_detail"])
    def test_length_limits_come_from_the_model(self, client, course, field):
        html = html_of(client, reverse("apply"))
        limit = Application._meta.get_field(field).max_length

        assert f'maxlength="{limit}"' in control_markup(html, field)
