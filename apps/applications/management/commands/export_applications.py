"""신청 목록을 Google 스프레드시트로 내보낸다.

관리자 화면의 "시트로 내보내기" 버튼과 같은 일을 한다. 정해진 시각에 자동으로 내보내고 싶을 때
예약 실행에 걸 수 있다. 준비하는 방법은 docs/google-sheets-setup.md에 있다.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.applications.services import sheets


class Command(BaseCommand):
    help = "모든 신청을 Google 스프레드시트의 '신청목록' 시트에 덮어쓴다."

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            result = sheets.export_applications()
        except sheets.SheetsNotConfiguredError as error:
            raise CommandError(
                "내보내기가 설정되어 있지 않습니다. GOOGLE_SHEETS_SPREADSHEET_ID와 "
                "GOOGLE_SERVICE_ACCOUNT_FILE을 넣어 주세요."
            ) from error
        except sheets.SheetsExportError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"신청 {result.count}건을 내보냈습니다: {result.url}")
