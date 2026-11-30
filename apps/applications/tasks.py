"""Celery 작업. 실제 일은 services/가 하고, 여기서는 언제 어떻게 실행할지만 정한다."""

import logging
from smtplib import SMTPException

from celery import shared_task

from apps.applications.models import Application
from apps.applications.services import mail, reminders

logger = logging.getLogger(__name__)


# 메일 서버가 응답하지 않으면 1분, 2분, 4분, 8분, 15분 뒤에 다시 시도한다.
# 30분 안에 메일 서버가 돌아오면 메일이 나가고, 그래도 안 되면 실패로 기록하고 그만둔다.
@shared_task(
    autoretry_for=(SMTPException, OSError),
    max_retries=5,
    retry_backoff=60,
    retry_backoff_max=900,
    # 기다리는 시간을 무작위로 줄이는 기본 동작을 끈다. 위에 적은 간격 그대로 시도한다.
    retry_jitter=False,
)
def send_application_received_mail(application_id: int) -> None:
    """접수 확인 메일을 보낸다. 신청 접수 API가 저장을 마친 뒤에 이 작업을 대기열에 넣는다."""
    application = Application.objects.select_related("course").filter(pk=application_id).first()
    if application is None:
        # 메일을 보내기 전에 운영자가 신청을 지운 경우다.
        return
    mail.send_application_received(application)


@shared_task
def send_contact_reminders() -> None:
    """연락 가능 날짜가 다가온 신청에 안내 메일을 보낸다. beat가 매일 아침 대기열에 넣는다."""
    result = reminders.send_due_reminders()
    logger.info("안내 메일: %d건 보냄, %d건 실패", result.sent, result.failed)


def enqueue_application_received_mail(application_id: int) -> None:
    """접수 확인 메일 작업을 대기열에 넣는다.

    대기열(Redis)에 문제가 있어 넣지 못해도 예외를 내보내지 않는다. 신청은 이미 저장됐으므로,
    메일 때문에 신청자에게 "접수 실패"로 답하면 안 된다. 기록을 남겨 운영자가 알 수 있게 한다.
    """
    try:
        send_application_received_mail.delay(application_id)
    except Exception:
        logger.exception("접수 확인 메일을 대기열에 넣지 못했습니다. 신청 번호 %s", application_id)
