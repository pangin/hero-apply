"""신청 관리 화면.

목록을 그리고 고치는 일은 스크립트가 하므로 여기서 확인하지 못한다. 누가 이 화면을 열 수 있는지,
그리고 서버가 그려 주는 틀이 스크립트와 API가 기대하는 모양인지를 확인한다.
"""

import pytest
from django.conf import settings
from django.urls import reverse

from apps.applications.models import Application, ApplicationStatus
from apps.applications.serializers import ApplicationSerializer

pytestmark = pytest.mark.django_db

MANAGE_URL = reverse("manage")
LOGIN_URL = reverse("admin:login")

# 운영자가 API로 고칠 수 있는 필드. 수정 폼에는 이 필드마다 입력 칸이 있어야 한다.
EDITABLE_FIELDS = [
    name for name, field in ApplicationSerializer().fields.items() if not field.read_only
]


def page(staff_client):
    response = staff_client.get(MANAGE_URL)
    assert response.status_code == 200
    return response.content.decode()


class TestAccess:
    def test_visitor_is_sent_to_log_in_and_comes_back_afterwards(self, client):
        response = client.get(MANAGE_URL)

        assert response.status_code == 302
        assert response["Location"] == f"{LOGIN_URL}?next={MANAGE_URL}"

    def test_logged_in_user_without_staff_role_is_not_let_in(self, client, django_user_model):
        member = django_user_model.objects.create_user(username="member", password="only-for-tests")
        client.force_login(member)

        response = client.get(MANAGE_URL)

        assert response.status_code == 302
        assert response["Location"].startswith(LOGIN_URL)

    def test_staff_can_open_it(self, staff_client):
        assert "신청 관리" in page(staff_client)

    def test_page_itself_carries_no_application_data(self, staff_client, make_application):
        # 신청 데이터는 스크립트가 운영자 전용 API에서 받아 온다. 화면의 HTML에는 담지 않는다.
        make_application(name="김하늘", email="haneul@example.com")

        html = page(staff_client)

        assert "김하늘" not in html
        assert "haneul@example.com" not in html

    def test_page_hands_out_the_csrf_cookie_the_script_needs(self, staff_client):
        response = staff_client.get(MANAGE_URL)

        assert "csrftoken" in response.cookies


class TestLinkToManagePage:
    def test_staff_sees_it_on_public_pages(self, staff_client, course):
        html = staff_client.get(reverse("home")).content.decode()

        assert f'href="{MANAGE_URL}"' in html

    def test_visitor_does_not(self, client, course):
        html = client.get(reverse("home")).content.decode()

        assert MANAGE_URL not in html


class TestFrame:
    """스크립트가 기대하는 틀."""

    def test_script_is_told_where_the_api_is_and_how_long_a_page_is(self, staff_client):
        html = page(staff_client)

        assert f'data-list-url="{reverse("application-list")}"' in html
        assert f'data-counts-url="{reverse("application-status-counts")}"' in html
        assert f'data-page-size="{settings.REST_FRAMEWORK["PAGE_SIZE"]}"' in html

    @pytest.mark.parametrize("status", ApplicationStatus.values)
    def test_every_status_has_a_tab_with_a_place_for_its_count(self, staff_client, status):
        # 탭의 data-status는 목록 API의 ?status= 값으로, data-count는 건수 API의 키로 쓰인다.
        html = page(staff_client)

        assert f'data-status="{status}"' in html
        assert f'data-count="{status}"' in html

    @pytest.mark.parametrize(("value", "label"), ApplicationStatus.choices)
    def test_every_status_can_be_chosen_in_a_row_and_in_the_edit_form(
        self, staff_client, value, label
    ):
        html = page(staff_client)

        # 목록의 한 줄과 수정 폼, 두 곳의 선택 상자
        assert html.count(f'<option value="{value}">{label}</option>') == 2

    def test_editable_fields_are_what_the_test_expects(self):
        # 아래 테스트가 빈 목록으로 통과하는 일이 없게 한다.
        assert "status" in EDITABLE_FIELDS
        assert "admin_memo" in EDITABLE_FIELDS
        assert "created_at" not in EDITABLE_FIELDS

    @pytest.mark.parametrize("field", EDITABLE_FIELDS)
    def test_edit_form_has_a_control_and_an_error_slot_for_each_editable_field(
        self, staff_client, field
    ):
        # 스크립트는 폼의 값을 name 그대로 API에 보내고,
        # 돌아온 오류를 "칸 이름-error" 자리에 적는다.
        html = page(staff_client)

        assert f'name="{field}"' in html
        assert f'id="{field}-error"' in html

    @pytest.mark.parametrize("field", ["name", "postal_code", "address", "address_detail"])
    def test_length_limits_come_from_the_model(self, staff_client, field):
        html = page(staff_client)
        limit = Application._meta.get_field(field).max_length

        assert f'maxlength="{limit}"' in html

    def test_unpublished_course_can_still_be_chosen_when_editing(self, staff_client, make_course):
        # 비공개로 내린 교육에 걸린 신청도 고칠 수 있어야 한다.
        make_course(slug="closed", title="지난 교육", is_published=False)

        html = page(staff_client)

        assert '<option value="closed">지난 교육 (비공개)</option>' in html
