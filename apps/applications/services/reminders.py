"""연락 가능 날짜가 다가온 신청에 안내 메일을 보낸다.

하루에 한 번 실행한다(Celery beat가 매일 아침, 또는 manage.py send_contact_reminders).

보내는 대상은 아래 세 가지를 모두 만족하는 신청이다.
  - 연락 가능 날짜가 오늘이거나 내일이다.
  - 안내 메일을 아직 보내지 않았다(reminder_sent_at이 비어 있다).
  - 완료되지 않았다.

날짜를 "내일 하루"가 아니라 "오늘부터 내일까지"로 잡은 것은, 실행이 하루 빠져도 다음 날의
실행이 당일 건을 보내게 하기 위해서다. 보낸 신청에는 보낸 시각을 적어 두므로, 같은 날 두 번
실행해도 한 번만 나간다.
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.applications.models import Application, ApplicationStatus
from apps.applications.services import mail

logger = logging.getLogger(__name__)

# 연락 가능 날짜의 며칠 전부터 안내 대상으로 볼지. 1이면 전날 아침에 보낸다.
DAYS_BEFORE = 1


@dataclass(frozen=True)
class ReminderResult:
    sent: int
    failed: int


def due_applications(today: date) -> QuerySet[Application]:
    """오늘 기준으로 안내 메일을 보내야 하는 신청."""
    return Application.objects.filter(
        contact_date__range=(today, today + timedelta(days=DAYS_BEFORE)),
        reminder_sent_at__isnull=True,
    ).exclude(status=ApplicationStatus.COMPLETED)


def send_due_reminders(today: date | None = None) -> ReminderResult:
    """대상 신청마다 안내 메일을 보내고 결과를 센다. 한 건이 실패해도 나머지는 계속 보낸다."""
    today = today or timezone.localdate()
    sent = failed = 0
    for application_id in list(due_applications(today).values_list("pk", flat=True)):
        try:
            sent += _send_one(application_id, today)
        except Exception:
            # 메일 서버 오류일 수도, 주소 하나의 문제일 수도 있다. 기록만 남기고 다음 건으로
            # 넘어간다. 이 신청은 보낸 시각이 비어 있는 채로 남아 다음 실행 때 다시 대상이 된다.
            logger.exception("안내 메일을 보내지 못했습니다. 신청 번호 %s", application_id)
            failed += 1
    return ReminderResult(sent=sent, failed=failed)


def _send_one(application_id: int, today: date) -> bool:
    """신청 한 건에 안내 메일을 보낸다. 보냈으면 True, 보낼 필요가 없어졌으면 False.

    한 건을 한 트랜잭션으로 처리한다. 행을 잠근 채로 메일을 보내고 보낸 시각을 적는다.
      - 실행이 겹쳐도(beat와 관리 명령이 동시에 도는 경우) 다른 쪽이 잠근 행은 건너뛰므로
        같은 메일이 두 번 나가지 않는다.
      - 메일을 보내다 실패하면 보낸 시각을 적지 않고 되돌아간다.
    메일은 나갔는데 시각을 적기 직전에 프로세스가 죽으면 다음 실행 때 한 번 더 나갈 수 있다.
    안내가 빠지는 것보다 한 번 더 가는 쪽을 택했다.
    """
    with transaction.atomic():
        application = (
            due_applications(today)
            # 신청 행만 잠근다. 함께 읽어 오는 교육까지 잠그면 그 교육을 고치는 일을 막게 된다.
            .select_for_update(skip_locked=True, of=("self",))
            .select_related("course")
            .filter(pk=application_id)
            .first()
        )
        if application is None:
            # 대상을 고른 뒤에 다른 실행이 먼저 처리했거나, 운영자가 완료로 바꿨거나 지운 경우다.
            return False
        mail.send_contact_reminder(application)
        # save()가 아니라 update()를 쓴다. 메일을 보낸 것은 운영자가 신청을 고친 것이 아니므로
        # "고친 시각"은 그대로 둔다.
        Application.objects.filter(pk=application_id).update(reminder_sent_at=timezone.now())
    return True
