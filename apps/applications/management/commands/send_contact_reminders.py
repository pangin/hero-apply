"""연락 가능 날짜가 다가온 신청에 안내 메일을 보낸다.

평소에는 Celery beat가 매일 아침 같은 일을 한다. 이 명령은 손으로 실행할 때 쓴다.
  - beat가 멈춰 있었던 날의 몫을 보낼 때
  - 누구에게 나갈지 미리 볼 때(--dry-run)
  - 시연이나 확인을 위해 날짜를 바꿔 실행할 때(--date)
"""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.applications.services import reminders


class Command(BaseCommand):
    help = "연락 가능 날짜가 오늘이거나 내일인 신청에 안내 메일을 보낸다."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--date",
            type=date.fromisoformat,
            help="이 날짜를 오늘로 보고 대상을 고른다(YYYY-MM-DD). 기본값은 오늘.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="보내지 않고 대상만 보여 준다.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        today = options["date"] or timezone.localdate()

        if options["dry_run"]:
            due = list(reminders.due_applications(today).select_related("course"))
            for application in due:
                # 기록에 남는 출력이라 이름과 이메일은 찍지 않는다. 번호로 admin에서 찾을 수 있다.
                self.stdout.write(
                    f"신청 번호 {application.pk}: 연락 가능 날짜 {application.contact_date}, "
                    f"{application.course.title}"
                )
            self.stdout.write(f"{today} 기준 대상 {len(due)}건. 보내지 않았습니다.")
            return

        result = reminders.send_due_reminders(today)
        self.stdout.write(f"{today} 기준 안내 메일 {result.sent}건을 보냈습니다.")
        if result.failed:
            # 실패가 있으면 종료 코드로 알린다. 예약 실행에서 실패를 감지할 수 있다.
            raise CommandError(
                f"{result.failed}건을 보내지 못했습니다. 다시 실행하면 그 건만 다시 보냅니다."
            )
