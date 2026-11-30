"""모델에 걸어 둔 규칙이 DB에서 실제로 지켜지는지 확인한다."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.applications.models import Application, ApplicationStatus
from apps.courses.models import CurriculumItem

pytestmark = pytest.mark.django_db


class TestDuplicateApplication:
    """같은 교육에 처리 중인 신청은 이메일당 한 건이다."""

    def test_database_rejects_second_active_application(self, make_application):
        make_application()

        # 검증 코드를 거치지 않고 바로 저장해도 DB 제약이 막는다.
        with pytest.raises(IntegrityError), transaction.atomic():
            make_application()

    def test_email_differing_only_in_case_is_the_same_applicant(self, make_application):
        make_application(email="haneul@example.com")

        with pytest.raises(IntegrityError), transaction.atomic():
            make_application(email="Haneul@Example.com")

    def test_reapplication_is_allowed_after_completion(self, make_application):
        make_application(status=ApplicationStatus.COMPLETED)

        second = make_application()

        assert second.status == ApplicationStatus.RECEIVED
        assert Application.objects.count() == 2

    def test_same_email_can_apply_to_another_course(self, make_application, make_course):
        make_application()
        other_course = make_course(slug="chatgpt-hero", title="챗GPT 히어로")

        make_application(course=other_course)

        assert Application.objects.count() == 2

    def test_completed_application_cannot_be_reopened_while_another_is_active(
        self, make_application
    ):
        completed = make_application(status=ApplicationStatus.COMPLETED)
        make_application()

        completed.status = ApplicationStatus.REVIEWING
        with pytest.raises(IntegrityError), transaction.atomic():
            completed.save()

    def test_validation_explains_the_duplicate_in_plain_words(self, make_application, course):
        existing = make_application()
        duplicate = Application(
            course=course,
            name="김하늘",
            email=existing.email,
            postal_code="04524",
            address="서울특별시 중구 세종대로 110",
            contact_date=existing.contact_date,
            privacy_agreed_at=timezone.now(),
        )

        with pytest.raises(ValidationError) as error:
            duplicate.full_clean()

        assert "이미 접수되어 처리 중인 신청" in str(error.value)


class TestApplicationFields:
    def test_email_is_stored_trimmed_and_lowercased(self, make_application):
        application = make_application(email="  Haneul@Example.COM ")

        application.refresh_from_db()
        assert application.email == "haneul@example.com"

    def test_postal_code_keeps_its_leading_zero(self, make_application):
        application = make_application(postal_code="01234")

        application.refresh_from_db()
        assert application.postal_code == "01234"

    @pytest.mark.parametrize("postal_code", ["1234", "123456", "12a45", "12-345"])
    def test_postal_code_must_be_five_digits(self, make_application, postal_code):
        application = make_application()
        application.postal_code = postal_code

        with pytest.raises(ValidationError) as error:
            application.full_clean()

        assert "postal_code" in error.value.error_dict

    def test_new_application_starts_as_received(self, make_application):
        assert make_application().status == ApplicationStatus.RECEIVED


class TestReminderReset:
    """연락 가능 날짜가 바뀌면 안내 메일이 새 날짜 기준으로 다시 나가야 한다."""

    def test_changing_contact_date_clears_the_sent_timestamp(self, make_application):
        application = make_application(reminder_sent_at=timezone.now())

        application.contact_date += timedelta(days=7)
        application.save()

        application.refresh_from_db()
        assert application.reminder_sent_at is None

    def test_partial_save_of_contact_date_also_clears_it(self, make_application):
        application = make_application(reminder_sent_at=timezone.now())

        application.contact_date += timedelta(days=7)
        application.save(update_fields=["contact_date"])

        application.refresh_from_db()
        assert application.reminder_sent_at is None

    def test_changing_other_fields_keeps_the_sent_timestamp(self, make_application):
        application = make_application(reminder_sent_at=timezone.now())

        application.status = ApplicationStatus.REVIEWING
        application.admin_memo = "통화 완료"
        application.save()

        application.refresh_from_db()
        assert application.reminder_sent_at is not None

    def test_recording_the_sent_timestamp_is_not_undone(self, make_application):
        # 메일을 보낸 뒤 발송 시각만 저장하는 경우다. 날짜는 그대로이므로 지워지면 안 된다.
        application = make_application()

        application.reminder_sent_at = timezone.now()
        application.save(update_fields=["reminder_sent_at", "updated_at"])

        application.refresh_from_db()
        assert application.reminder_sent_at is not None


class TestCourseRelations:
    def test_course_with_applications_cannot_be_deleted(self, course, make_application):
        make_application()

        with pytest.raises(ProtectedError):
            course.delete()

        assert Application.objects.count() == 1

    def test_deleting_a_course_removes_its_curriculum(self, course):
        CurriculumItem.objects.create(course=course, order=1, title="왜, 인공지능?")

        course.delete()

        assert not CurriculumItem.objects.exists()

    def test_curriculum_order_is_unique_within_a_course(self, course):
        CurriculumItem.objects.create(course=course, order=1, title="왜, 인공지능?")

        with pytest.raises(IntegrityError), transaction.atomic():
            CurriculumItem.objects.create(course=course, order=1, title="인공지능 이해하기")

    def test_same_order_is_allowed_in_another_course(self, course, make_course):
        other_course = make_course(slug="chatgpt-hero", title="챗GPT 히어로")
        CurriculumItem.objects.create(course=course, order=1, title="왜, 인공지능?")

        CurriculumItem.objects.create(course=other_course, order=1, title="챗GPT 완전정복!")

        assert CurriculumItem.objects.count() == 2
