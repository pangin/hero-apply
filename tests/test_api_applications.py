"""신청 API: 접수는 누구나, 조회·수정·삭제는 운영자만."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.models import Application, ApplicationStatus
from apps.applications.validation_messages import (
    CONTACT_DATE_REQUIRED,
    DUPLICATE_APPLICATION,
    NAME_REQUIRED,
)
from apps.applications.views import ApplicationCreateThrottle

pytestmark = pytest.mark.django_db

LIST_URL = reverse("application-list")
COUNTS_URL = reverse("application-status-counts")


def detail_url(application):
    return reverse("application-detail", args=[application.pk])


def payload(**overrides):
    """신청 폼이 보내는 값. 필요한 값만 바꿔서 쓴다."""
    return {
        "course": "ai-hero",
        "name": "김하늘",
        "email": "haneul@example.com",
        "postal_code": "04524",
        "address": "서울특별시 중구 세종대로 110",
        "address_detail": "1층",
        "contact_date": str(timezone.localdate() + timedelta(days=3)),
        "privacy_agreed": True,
        **overrides,
    }


class TestApply:
    def test_anyone_can_apply(self, api_client, course):
        before = timezone.now()

        response = api_client.post(LIST_URL, payload(), format="json")

        assert response.status_code == 201
        application = Application.objects.get()
        assert response.json()["id"] == application.pk
        assert response.json()["status"] == "RECEIVED"
        assert application.course == course
        assert application.status == ApplicationStatus.RECEIVED
        # 동의 여부는 동의한 시각으로 남는다.
        assert before <= application.privacy_agreed_at <= timezone.now()

    def test_email_is_normalized_before_saving(self, api_client, course):
        api_client.post(LIST_URL, payload(email="  Haneul@Example.COM "), format="json")

        assert Application.objects.get().email == "haneul@example.com"

    def test_response_leaves_out_operator_fields(self, api_client, course):
        body = api_client.post(LIST_URL, payload(), format="json").json()

        assert "admin_memo" not in body
        assert "reminder_sent_at" not in body
        assert "privacy_agreed" not in body

    def test_status_and_memo_sent_by_the_applicant_are_ignored(self, api_client, course):
        # 요청 본문에 관리용 값을 끼워 넣어도 반영되지 않아야 한다.
        tampered = payload(
            status="COMPLETED", admin_memo="승인됨", reminder_sent_at="2020-01-01T00:00:00Z"
        )

        response = api_client.post(LIST_URL, tampered, format="json")

        assert response.status_code == 201
        application = Application.objects.get()
        assert application.status == ApplicationStatus.RECEIVED
        assert application.admin_memo == ""
        assert application.reminder_sent_at is None

    @pytest.mark.parametrize(
        "field", ["course", "name", "email", "postal_code", "address", "contact_date"]
    )
    def test_required_field_is_reported_by_name(self, api_client, course, field):
        incomplete = payload()
        del incomplete[field]

        response = api_client.post(LIST_URL, incomplete, format="json")

        assert response.status_code == 400
        assert field in response.json()
        assert not Application.objects.exists()

    def test_empty_form_gets_a_plain_instruction_for_each_field(self, api_client, course):
        # 화면이 빈 폼을 그대로 보냈을 때다. 신청자가 읽는 문장이므로 무엇을 하면 되는지 알려 준다.
        empty = {
            "course": "",
            "name": "",
            "email": "",
            "postal_code": "",
            "address": "",
            "address_detail": "",
            "contact_date": "",
            "privacy_agreed": False,
        }

        response = api_client.post(LIST_URL, empty, format="json")

        assert response.status_code == 400
        assert response.json() == {
            "course": ["교육을 선택해 주세요."],
            "name": ["이름을 입력해 주세요."],
            "email": ["이메일을 입력해 주세요."],
            "postal_code": ["우편번호를 입력해 주세요."],
            "address": ["주소를 입력해 주세요."],
            "contact_date": ["연락 가능 날짜를 선택해 주세요."],
            "privacy_agreed": ["개인정보 수집·이용에 동의해야 신청할 수 있습니다."],
        }

    def test_malformed_email_is_explained(self, api_client, course):
        response = api_client.post(LIST_URL, payload(email="haneul@"), format="json")

        assert response.json() == {"email": ["이메일 주소 형식이 올바르지 않습니다."]}

    def test_address_detail_is_optional(self, api_client, course):
        without_detail = payload()
        del without_detail["address_detail"]

        response = api_client.post(LIST_URL, without_detail, format="json")

        assert response.status_code == 201

    def test_contact_date_in_the_past_is_rejected(self, api_client, course):
        yesterday = str(timezone.localdate() - timedelta(days=1))

        response = api_client.post(LIST_URL, payload(contact_date=yesterday), format="json")

        assert response.status_code == 400
        assert "contact_date" in response.json()

    def test_contact_date_can_be_today(self, api_client, course):
        today = str(timezone.localdate())

        response = api_client.post(LIST_URL, payload(contact_date=today), format="json")

        assert response.status_code == 201

    @pytest.mark.parametrize("agreed", [False, None])
    def test_privacy_agreement_is_required(self, api_client, course, agreed):
        body = payload()
        if agreed is None:
            del body["privacy_agreed"]
        else:
            body["privacy_agreed"] = agreed

        response = api_client.post(LIST_URL, body, format="json")

        assert response.status_code == 400
        assert "privacy_agreed" in response.json()

    def test_unknown_course_is_rejected(self, api_client, course):
        response = api_client.post(LIST_URL, payload(course="no-such-course"), format="json")

        assert response.status_code == 400
        assert "course" in response.json()

    def test_unpublished_course_cannot_be_applied_to(self, api_client, make_course):
        make_course(slug="draft", is_published=False)

        response = api_client.post(LIST_URL, payload(course="draft"), format="json")

        assert response.status_code == 400
        assert "course" in response.json()

    @pytest.mark.parametrize("postal_code", ["1234", "12a45", "123456"])
    def test_postal_code_must_be_five_digits(self, api_client, course, postal_code):
        response = api_client.post(LIST_URL, payload(postal_code=postal_code), format="json")

        assert response.status_code == 400
        assert "postal_code" in response.json()

    def test_second_application_while_the_first_is_open_is_rejected(self, api_client, course):
        api_client.post(LIST_URL, payload(), format="json")

        response = api_client.post(LIST_URL, payload(email="HANEUL@example.com"), format="json")

        assert response.status_code == 400
        assert response.json() == {"email": [DUPLICATE_APPLICATION]}
        assert Application.objects.count() == 1

    def test_reapplying_after_completion_is_accepted(self, api_client, make_application):
        make_application(status=ApplicationStatus.COMPLETED)

        response = api_client.post(LIST_URL, payload(), format="json")

        assert response.status_code == 201
        assert Application.objects.count() == 2

    def test_only_json_is_accepted(self, api_client, course):
        # 다른 사이트의 HTML 폼이 방문자 대신 신청을 넣는 요청은 이 형식으로 온다.
        response = api_client.post(LIST_URL, payload(), format="multipart")

        assert response.status_code == 415
        assert not Application.objects.exists()

    def test_repeated_requests_from_one_address_are_limited(self, api_client, course, monkeypatch):
        monkeypatch.setattr(
            ApplicationCreateThrottle, "THROTTLE_RATES", {"application_create": "2/hour"}
        )

        codes = [
            api_client.post(
                LIST_URL, payload(email=f"applicant{number}@example.com"), format="json"
            ).status_code
            for number in range(3)
        ]

        assert codes == [201, 201, 429]
        assert Application.objects.count() == 2

    def test_application_is_accepted_when_the_request_counter_is_unavailable(
        self, api_client, course, monkeypatch, caplog
    ):
        # 횟수는 캐시(운영에서는 Redis)에 센다. 캐시가 죽었다고 신청까지 막으면 안 된다.
        class UnavailableCache:
            def get(self, *args, **kwargs):
                raise ConnectionError("캐시에 연결할 수 없다")

        monkeypatch.setattr(ApplicationCreateThrottle, "cache", UnavailableCache())

        response = api_client.post(LIST_URL, payload(), format="json")

        assert response.status_code == 201
        assert "제한 없이 받았습니다" in caplog.text


class TestAccess:
    """신청 목록에는 개인정보가 있다. 운영자가 아니면 볼 수도 고칠 수도 없다."""

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_visitor_cannot_read_or_change_an_application(
        self, api_client, make_application, method
    ):
        application = make_application()

        response = getattr(api_client, method)(detail_url(application), {}, format="json")

        assert response.status_code == 403
        assert Application.objects.filter(pk=application.pk).exists()

    def test_visitor_cannot_list_applications(self, api_client, make_application):
        make_application()

        response = api_client.get(LIST_URL)

        assert response.status_code == 403
        assert "haneul@example.com" not in response.content.decode()

    def test_logged_in_user_without_staff_role_cannot_list(self, django_user_model, course):
        member = django_user_model.objects.create_user(username="member", password="only-for-tests")
        client = APIClient()
        client.force_login(member)

        assert client.get(LIST_URL).status_code == 403

    def test_only_staff_can_read_the_counts(self, api_client, django_user_model, course):
        member = django_user_model.objects.create_user(username="member", password="only-for-tests")
        member_client = APIClient()
        member_client.force_login(member)

        assert api_client.get(COUNTS_URL).status_code == 403
        assert member_client.get(COUNTS_URL).status_code == 403

    def test_change_from_another_site_without_csrf_token_is_rejected(
        self, django_user_model, make_application
    ):
        # 운영자가 로그인한 브라우저를 다른 사이트가 이용해 상태를 바꾸려는 요청을 막는다.
        application = make_application()
        operator = django_user_model.objects.create_user(
            username="operator", password="only-for-tests", is_staff=True
        )
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(operator)

        response = client.patch(detail_url(application), {"status": "COMPLETED"}, format="json")

        assert response.status_code == 403
        application.refresh_from_db()
        assert application.status == ApplicationStatus.RECEIVED


class TestManage:
    def test_staff_sees_newest_first_with_paging(self, staff_client, make_application):
        older = make_application(email="older@example.com")
        newer = make_application(email="newer@example.com")

        body = staff_client.get(LIST_URL).json()

        assert body["count"] == 2
        assert [row["id"] for row in body["results"]] == [newer.pk, older.pk]
        first = body["results"][0]
        assert first["course"] == "ai-hero"
        assert first["course_title"] == "인공지능 히어로"
        assert first["status_label"] == "접수"
        assert "admin_memo" in first

    def test_page_holds_twenty_rows(self, staff_client, make_application):
        for number in range(21):
            make_application(email=f"applicant{number}@example.com")

        body = staff_client.get(LIST_URL).json()

        assert body["count"] == 21
        assert len(body["results"]) == 20
        assert body["next"] is not None

    def test_listing_does_not_query_once_per_row(
        self, staff_client, make_application, django_assert_max_num_queries
    ):
        for number in range(5):
            make_application(email=f"applicant{number}@example.com")

        # 세션, 사용자, 건수, 목록(교육 포함). 행 수가 늘어도 쿼리 수는 같아야 한다.
        with django_assert_max_num_queries(4):
            staff_client.get(LIST_URL)

    def test_filter_by_status(self, staff_client, make_application):
        make_application(email="open@example.com")
        done = make_application(email="done@example.com", status=ApplicationStatus.COMPLETED)

        body = staff_client.get(LIST_URL, {"status": "COMPLETED"}).json()

        assert [row["id"] for row in body["results"]] == [done.pk]

    def test_filter_by_course(self, staff_client, make_application, make_course):
        other_course = make_course(slug="chatgpt-hero", title="챗GPT 히어로")
        make_application()
        in_other = make_application(course=other_course)

        body = staff_client.get(LIST_URL, {"course": "chatgpt-hero"}).json()

        assert [row["id"] for row in body["results"]] == [in_other.pk]

    def test_filter_by_contact_date_range(self, staff_client, make_application):
        today = timezone.localdate()
        make_application(email="soon@example.com", contact_date=today + timedelta(days=1))
        inside = make_application(email="mid@example.com", contact_date=today + timedelta(days=5))
        make_application(email="late@example.com", contact_date=today + timedelta(days=9))

        body = staff_client.get(
            LIST_URL,
            {
                "contact_date_from": str(today + timedelta(days=3)),
                "contact_date_to": str(today + timedelta(days=7)),
            },
        ).json()

        assert [row["id"] for row in body["results"]] == [inside.pk]

    @pytest.mark.parametrize("keyword", ["하늘", "haneul"])
    def test_search_by_name_or_email(self, staff_client, make_application, keyword):
        target = make_application(name="김하늘", email="haneul@example.com")
        make_application(name="이도윤", email="doyun@example.com")

        body = staff_client.get(LIST_URL, {"search": keyword}).json()

        assert [row["id"] for row in body["results"]] == [target.pk]

    def test_staff_changes_status_and_memo(self, staff_client, make_application):
        application = make_application()

        response = staff_client.patch(
            detail_url(application),
            {"status": "REVIEWING", "admin_memo": "12월 3일 오후에 통화하기로 함"},
            format="json",
        )

        assert response.status_code == 200
        assert response.json()["status_label"] == "확인중"
        application.refresh_from_db()
        assert application.status == ApplicationStatus.REVIEWING
        assert application.admin_memo == "12월 3일 오후에 통화하기로 함"

    def test_changing_contact_date_schedules_the_reminder_again(
        self, staff_client, make_application
    ):
        application = make_application(reminder_sent_at=timezone.now())
        new_date = str(application.contact_date + timedelta(days=7))

        response = staff_client.patch(
            detail_url(application), {"contact_date": new_date}, format="json"
        )

        assert response.status_code == 200
        assert response.json()["reminder_sent_at"] is None

    def test_system_timestamps_cannot_be_edited(self, staff_client, make_application):
        application = make_application()
        agreed_at = application.privacy_agreed_at

        staff_client.patch(
            detail_url(application),
            {
                "privacy_agreed_at": "2020-01-01T00:00:00Z",
                "reminder_sent_at": "2020-01-01T00:00:00Z",
            },
            format="json",
        )

        application.refresh_from_db()
        assert application.privacy_agreed_at == agreed_at
        assert application.reminder_sent_at is None

    def test_invalid_status_is_rejected(self, staff_client, make_application):
        application = make_application()

        response = staff_client.patch(detail_url(application), {"status": "DONE"}, format="json")

        assert response.status_code == 400
        assert "status" in response.json()

    def test_operator_is_told_what_to_fix_in_the_same_words_as_applicants(
        self, staff_client, make_application
    ):
        # 관리 화면은 이 문장을 그대로 칸 아래에 보여 준다.
        application = make_application()

        response = staff_client.patch(
            detail_url(application), {"name": "", "contact_date": ""}, format="json"
        )

        assert response.status_code == 400
        assert response.json() == {
            "name": [NAME_REQUIRED],
            "contact_date": [CONTACT_DATE_REQUIRED],
        }

    def test_operator_can_keep_a_contact_date_that_has_passed(self, staff_client, make_application):
        # 지난 날짜를 막는 것은 접수할 때의 규칙이다. 예전 신청에 메모를 남길 때 걸리면 안 된다.
        yesterday = timezone.localdate() - timedelta(days=1)
        application = make_application(contact_date=yesterday)

        response = staff_client.patch(
            detail_url(application),
            {"contact_date": str(yesterday), "admin_memo": "통화 완료"},
            format="json",
        )

        assert response.status_code == 200
        application.refresh_from_db()
        assert application.admin_memo == "통화 완료"

    def test_reopening_a_completed_application_that_collides_is_rejected(
        self, staff_client, make_application
    ):
        completed = make_application(status=ApplicationStatus.COMPLETED)
        make_application()

        response = staff_client.patch(detail_url(completed), {"status": "REVIEWING"}, format="json")

        assert response.status_code == 400
        assert response.json() == {"non_field_errors": [DUPLICATE_APPLICATION]}
        completed.refresh_from_db()
        assert completed.status == ApplicationStatus.COMPLETED

    def test_whole_replacement_with_put_is_not_offered(self, staff_client, make_application):
        application = make_application()

        response = staff_client.put(detail_url(application), payload(), format="json")

        assert response.status_code == 405

    def test_staff_deletes_an_application_for_good(self, staff_client, make_application):
        application = make_application()

        response = staff_client.delete(detail_url(application))

        assert response.status_code == 204
        assert not Application.objects.filter(pk=application.pk).exists()


class TestStatusCounts:
    """관리 화면의 상태 탭 옆에 보여 주는 건수."""

    def test_counts_every_status_including_those_without_applications(
        self, staff_client, make_application
    ):
        make_application(email="first@example.com")
        make_application(email="second@example.com")
        make_application(email="done@example.com", status=ApplicationStatus.COMPLETED)

        response = staff_client.get(COUNTS_URL)

        assert response.status_code == 200
        assert response.json() == {"RECEIVED": 2, "REVIEWING": 0, "COMPLETED": 1}

    def test_counts_within_the_search_result(self, staff_client, make_application):
        make_application(name="김하늘", email="haneul@example.com")
        make_application(
            name="이도윤", email="doyun@example.com", status=ApplicationStatus.REVIEWING
        )

        body = staff_client.get(COUNTS_URL, {"search": "doyun"}).json()

        assert body == {"RECEIVED": 0, "REVIEWING": 1, "COMPLETED": 0}

    def test_chosen_status_does_not_hide_the_other_counts(self, staff_client, make_application):
        # 탭 하나를 골라 둔 채로도 나머지 탭의 건수가 보여야 한다.
        make_application(email="open@example.com")
        make_application(email="done@example.com", status=ApplicationStatus.COMPLETED)

        body = staff_client.get(COUNTS_URL, {"status": "RECEIVED"}).json()

        assert body == {"RECEIVED": 1, "REVIEWING": 0, "COMPLETED": 1}

    def test_counting_takes_one_query_however_many_applications(
        self, staff_client, make_application, django_assert_max_num_queries
    ):
        for number in range(5):
            make_application(email=f"applicant{number}@example.com")

        # 세션, 사용자, 건수
        with django_assert_max_num_queries(3):
            staff_client.get(COUNTS_URL)
