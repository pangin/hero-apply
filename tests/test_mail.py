"""접수 확인 메일과 연락 안내 메일.

메일은 실제로 나가지 않고 mail.outbox에 모인다. 작업(Celery)은 대기열 없이 그 자리에서 실행된다.
"""

import re
import threading
from datetime import date, timedelta
from io import StringIO

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.urls import reverse
from django.utils import timezone

from apps.applications import tasks
from apps.applications.models import Application, ApplicationStatus
from apps.applications.services import mail as mail_service
from apps.applications.services import reminders
from apps.web import design_tokens
from config import celery_app

pytestmark = pytest.mark.django_db

LIST_URL = reverse("application-list")
HEX_COLOR = re.compile("#[0-9a-fA-F]{6}")


@pytest.fixture
def today():
    return timezone.localdate()


def korean_date(day):
    return f"{day.year}년 {day.month}월 {day.day}일"


def html_of(message):
    """메일의 HTML 본문."""
    [(content, mimetype)] = message.alternatives
    assert mimetype == "text/html"
    return content


class TestApplicationReceivedMail:
    def test_tells_the_applicant_what_was_received(self, make_application):
        application = make_application()

        mail_service.send_application_received(application)

        [message] = mail.outbox
        assert message.to == ["haneul@example.com"]
        assert message.from_email == settings.DEFAULT_FROM_EMAIL
        assert "인공지능 히어로" in message.subject
        for body in (message.body, html_of(message)):
            assert "김하늘" in body
            assert "인공지능 히어로" in body
            assert str(application.pk) in body
            assert korean_date(application.contact_date) in body

    def test_markup_in_a_name_is_shown_as_text(self, make_application):
        # 이름은 신청자가 적어 낸 값이다. HTML 본문에서 태그로 해석되면 안 된다.
        application = make_application(name="<b>굵게</b> & 친구")

        mail_service.send_application_received(application)

        [message] = mail.outbox
        assert "&lt;b&gt;굵게&lt;/b&gt; &amp; 친구" in html_of(message)
        assert "<b>굵게</b>" not in html_of(message)
        # 글자만 있는 본문에는 적어 낸 그대로 들어간다.
        assert "<b>굵게</b> & 친구" in message.body


class TestMailAfterApplying:
    """신청 접수 API와 접수 확인 메일."""

    @pytest.fixture
    def form(self, course, today):
        return {
            "course": course.slug,
            "name": "김하늘",
            "email": "haneul@example.com",
            "postal_code": "04524",
            "address": "서울특별시 중구 세종대로 110",
            "contact_date": str(today + timedelta(days=3)),
            "privacy_agreed": True,
        }

    def test_mail_is_sent_once_the_application_is_saved_for_good(
        self, api_client, form, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            response = api_client.post(LIST_URL, form, format="json")
            # 저장이 확정되기 전에는 메일이 나가지 않는다.
            assert mail.outbox == []

        assert response.status_code == 201
        assert len(callbacks) == 1
        [message] = mail.outbox
        assert message.to == ["haneul@example.com"]
        assert "접수" in message.subject

    def test_rejected_application_sends_nothing(
        self, api_client, form, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            response = api_client.post(LIST_URL, {**form, "email": "not-an-email"}, format="json")

        assert response.status_code == 400
        assert callbacks == []
        assert mail.outbox == []

    def test_application_is_still_accepted_when_the_queue_is_down(
        self, api_client, form, django_capture_on_commit_callbacks, monkeypatch, caplog
    ):
        # 메일을 대기열에 넣지 못해도 신청은 이미 저장됐다. "접수 실패"로 답하면 안 된다.
        def unreachable(*args, **kwargs):
            raise ConnectionError("대기열에 연결할 수 없다")

        monkeypatch.setattr(tasks.send_application_received_mail, "delay", unreachable)

        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(LIST_URL, form, format="json")

        assert response.status_code == 201
        assert Application.objects.filter(email="haneul@example.com").exists()
        assert mail.outbox == []
        assert "대기열에 넣지 못했습니다" in caplog.text

    def test_task_does_nothing_if_the_application_was_deleted_meanwhile(self):
        tasks.send_application_received_mail(987654321)

        assert mail.outbox == []


RECEIVED = ApplicationStatus.RECEIVED
REVIEWING = ApplicationStatus.REVIEWING
COMPLETED = ApplicationStatus.COMPLETED


class TestWhoGetsAReminder:
    @pytest.mark.parametrize(
        ("days_until_contact", "status", "already_sent", "expected"),
        [
            pytest.param(1, RECEIVED, False, True, id="하루 전"),
            pytest.param(0, RECEIVED, False, True, id="당일(전날 실행이 빠진 경우)"),
            pytest.param(1, REVIEWING, False, True, id="확인중인 신청"),
            pytest.param(2, RECEIVED, False, False, id="이틀 전은 아직 이르다"),
            pytest.param(-1, RECEIVED, False, False, id="날짜가 지났다"),
            pytest.param(1, COMPLETED, False, False, id="완료된 신청"),
            pytest.param(1, RECEIVED, True, False, id="이미 보냈다"),
        ],
    )
    def test_by_contact_date_status_and_whether_it_was_sent(
        self, make_application, today, days_until_contact, status, already_sent, expected
    ):
        make_application(
            contact_date=today + timedelta(days=days_until_contact),
            status=status,
            reminder_sent_at=timezone.now() if already_sent else None,
        )

        result = reminders.send_due_reminders(today)

        assert result == reminders.ReminderResult(sent=int(expected), failed=0)
        assert len(mail.outbox) == int(expected)


class TestSendingReminders:
    def test_reminder_names_the_contact_date(self, make_application, today):
        tomorrow = today + timedelta(days=1)
        make_application(contact_date=tomorrow)

        reminders.send_due_reminders(today)

        [message] = mail.outbox
        assert message.to == ["haneul@example.com"]
        assert f"{tomorrow.month}월 {tomorrow.day}일" in message.subject
        for body in (message.body, html_of(message)):
            assert "김하늘" in body
            assert "인공지능 히어로" in body
            assert korean_date(tomorrow) in body

    def test_second_run_on_the_same_day_sends_nothing(self, make_application, today):
        application = make_application(contact_date=today)
        before = timezone.now()

        first = reminders.send_due_reminders(today)
        second = reminders.send_due_reminders(today)

        assert first.sent == 1
        assert second.sent == 0
        assert len(mail.outbox) == 1
        application.refresh_from_db()
        assert before <= application.reminder_sent_at <= timezone.now()

    def test_sending_a_reminder_does_not_count_as_an_edit(self, make_application, today):
        application = make_application(contact_date=today)
        edited_at = application.updated_at

        reminders.send_due_reminders(today)

        application.refresh_from_db()
        assert application.updated_at == edited_at

    def test_one_failure_does_not_stop_the_others_and_is_retried_next_time(
        self, make_application, today, monkeypatch
    ):
        make_application(email="first@example.com", contact_date=today)
        broken = make_application(email="broken@example.com", contact_date=today)
        make_application(email="third@example.com", contact_date=today)
        really_send = mail_service.send_contact_reminder

        def fail_for_one(application):
            if application.pk == broken.pk:
                raise OSError("메일 서버가 응답하지 않는다")
            really_send(application)

        monkeypatch.setattr(mail_service, "send_contact_reminder", fail_for_one)

        result = reminders.send_due_reminders(today)

        assert result == reminders.ReminderResult(sent=2, failed=1)
        assert sorted(message.to[0] for message in mail.outbox) == [
            "first@example.com",
            "third@example.com",
        ]
        broken.refresh_from_db()
        assert broken.reminder_sent_at is None

        # 다음 실행은 보내지 못한 한 건만 다시 보낸다.
        monkeypatch.setattr(mail_service, "send_contact_reminder", really_send)
        retried = reminders.send_due_reminders(today)

        assert retried == reminders.ReminderResult(sent=1, failed=0)
        assert mail.outbox[-1].to == ["broken@example.com"]

    def test_moving_the_contact_date_after_a_reminder_sends_a_new_one(
        self, make_application, today
    ):
        application = make_application(contact_date=today + timedelta(days=1))
        reminders.send_due_reminders(today)

        # 운영자가 날짜를 뒤로 미룬다. 저장할 때 보낸 기록이 지워진다(models.py).
        new_date = today + timedelta(days=10)
        application.refresh_from_db()
        application.contact_date = new_date
        application.save()

        reminders.send_due_reminders(new_date - timedelta(days=1))

        assert len(mail.outbox) == 2
        assert korean_date(new_date) in mail.outbox[-1].body

    @pytest.mark.django_db(transaction=True)
    def test_application_being_handled_by_another_run_is_skipped(self, make_application, today):
        # beat의 실행과 손으로 돌린 명령이 겹친 상황. 다른 실행이 붙잡고 있는 신청은 기다리지
        # 않고 건너뛴다. 중복 발송은 잠금과 미발송 조건이 막고, 건너뛰기는 기다리는 시간을 없앤다.
        application = make_application(contact_date=today)
        row_is_held = threading.Event()
        may_let_go = threading.Event()

        def another_run():
            try:
                with transaction.atomic():
                    Application.objects.select_for_update().get(pk=application.pk)
                    row_is_held.set()
                    may_let_go.wait(timeout=10)
            finally:
                # 스레드는 자기 DB 연결을 따로 쓴다. 닫지 않으면 테스트 DB를 지울 때 걸린다.
                connection.close()

        thread = threading.Thread(target=another_run)
        thread.start()
        try:
            assert row_is_held.wait(timeout=10)
            result = reminders.send_due_reminders(today)
        finally:
            may_let_go.set()
            thread.join()

        assert result == reminders.ReminderResult(sent=0, failed=0)
        assert mail.outbox == []


class TestSchedule:
    def test_reminders_run_every_morning_at_nine_korean_time(self):
        entry = celery_app.conf.beat_schedule["send-contact-reminders"]

        assert entry["schedule"] == crontab(hour=9, minute=0)
        assert celery_app.conf.timezone == "Asia/Seoul"

    def test_every_scheduled_name_is_a_task_that_exists(self):
        # 이름을 잘못 적으면 beat는 오류 없이 작업을 넣고, worker는 모르는 작업이라며 버린다.
        for entry in celery_app.conf.beat_schedule.values():
            assert entry["task"] in celery_app.tasks

    def test_scheduled_task_sends_what_is_due_today(self, make_application, today):
        make_application(contact_date=today + timedelta(days=1))

        tasks.send_contact_reminders()

        assert len(mail.outbox) == 1


class TestCommand:
    def run(self, *args):
        output = StringIO()
        call_command("send_contact_reminders", *args, stdout=output)
        return output.getvalue()

    def test_sends_what_is_due_today(self, make_application, today):
        make_application(contact_date=today + timedelta(days=1))

        output = self.run()

        assert len(mail.outbox) == 1
        assert "1건을 보냈습니다" in output

    def test_dry_run_shows_targets_without_sending_or_recording(self, make_application, today):
        application = make_application(contact_date=today)

        output = self.run("--dry-run")

        assert mail.outbox == []
        application.refresh_from_db()
        assert application.reminder_sent_at is None
        assert "대상 1건" in output
        assert f"신청 번호 {application.pk}" in output
        # 기록에 남는 출력에는 이름과 이메일을 찍지 않는다.
        assert "김하늘" not in output
        assert "haneul@example.com" not in output

    def test_date_option_picks_targets_as_of_that_day(self, make_application, today):
        later = today + timedelta(days=30)
        make_application(contact_date=later)

        assert "0건을 보냈습니다" in self.run()
        assert "1건을 보냈습니다" in self.run("--date", str(later - timedelta(days=1)))

    def test_failure_is_reported_through_the_exit_status(
        self, make_application, today, monkeypatch
    ):
        make_application(contact_date=today)

        def fail(application):
            raise OSError("메일 서버가 응답하지 않는다")

        monkeypatch.setattr(mail_service, "send_contact_reminder", fail)

        with pytest.raises(CommandError, match="1건을 보내지 못했습니다"):
            self.run()


def hex_colors(text):
    return {color.lower() for color in HEX_COLOR.findall(text)}


class TestMailLooksLikeTheScreens:
    """메일의 HTML 본문은 화면과 같은 디자인 토큰에서 색을 가져온다."""

    @pytest.fixture
    def tokens(self):
        return design_tokens.load_tokens()

    def test_templates_carry_no_colors_of_their_own(self):
        # 색은 services/mail.py가 토큰에서 읽어 넘겨준다. 템플릿에 직접 적어 두면
        # 토큰을 바꿨을 때 메일만 예전 색으로 남는다.
        templates = sorted((settings.BASE_DIR / "templates" / "mail").glob("*.html"))
        assert templates

        for template in templates:
            assert hex_colors(template.read_text(encoding="utf-8")) == set(), template.name

    @pytest.mark.parametrize(
        "send",
        [mail_service.send_application_received, mail_service.send_contact_reminder],
        ids=["접수 확인 메일", "연락 안내 메일"],
    )
    def test_every_color_in_a_mail_is_a_design_token(self, make_application, tokens, send):
        send(make_application())

        used = hex_colors(html_of(mail.outbox[0]))
        token_colors = {value for value in tokens.values() if design_tokens.is_hex_color(value)}
        # 브랜드 색이 실제로 쓰였는지도 함께 본다. 색이 하나도 없으면 아래 비교는 그냥 통과한다.
        assert design_tokens.resolve(tokens, "color-primary") in used
        assert used <= token_colors

    @pytest.mark.parametrize("status", [RECEIVED, REVIEWING])
    def test_status_badge_has_the_same_colors_as_on_the_screens(
        self, make_application, tokens, status
    ):
        application = make_application(status=status)

        mail_service.send_contact_reminder(application)

        [message] = mail.outbox
        html = html_of(message)
        assert design_tokens.resolve(tokens, f"color-status-{status.lower()}-bg") in html
        assert design_tokens.resolve(tokens, f"color-status-{status.lower()}-text") in html
        # 색만으로 구분하지 않도록 상태 이름이 글자로도 들어간다. 글자 본문에도 같다.
        assert application.get_status_display() in html
        assert f"처리 상태: {application.get_status_display()}" in message.body

    def test_date_is_written_with_the_day_of_the_week(self, make_application):
        make_application(contact_date=date(2026, 12, 1))

        mail_service.send_contact_reminder(Application.objects.get())

        [message] = mail.outbox
        assert "2026년 12월 1일 화요일" in message.body
        assert "2026년 12월 1일 화요일" in html_of(message)
