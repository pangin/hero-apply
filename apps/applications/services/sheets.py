"""신청 목록을 Google 스프레드시트로 내보낸다.

내보낼 때마다 워크시트를 지금의 DB 내용으로 통째로 바꿔 쓴다. 몇 번을 실행해도 결과가 같고,
그사이 고치거나 지운 신청도 그대로 반영된다. 원본은 DB이고 시트는 보는 곳이다.
시트에서 고친 내용은 다음 내보내기 때 덮어쓰이며, DB로 되돌아오지 않는다.

서버는 서비스 계정(프로그램용 Google 계정)으로 Google Sheets API를 부른다.
준비하는 방법은 docs/google-sheets-setup.md에 있다.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import gspread
from django.conf import settings
from django.utils import timezone
from google.auth.exceptions import GoogleAuthError
from gspread.exceptions import APIError, GSpreadException, SpreadsheetNotFound, WorksheetNotFound
from gspread.utils import ValueInputOption

from apps.applications.models import Application

logger = logging.getLogger(__name__)

WORKSHEET_TITLE = "신청목록"
# 스프레드시트를 읽고 쓰는 권한만 요청한다. 시트를 ID로 열기 때문에 Drive 권한은 필요 없다.
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
# Google이 응답하지 않을 때 요청이 한없이 붙잡혀 있지 않게 한다(초).
REQUEST_TIMEOUT = 10


def _moment(value: datetime | None) -> str:
    """시각을 한국 시간의 "2026-11-30 17:20"으로 적는다. 값이 없으면 빈 칸."""
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M") if value else ""


# 시트의 열. 머리글과 그 열에 들어갈 값을 한 쌍으로 적어 둔다. 순서가 곧 열의 순서다.
COLUMNS: list[tuple[str, Callable[[Application], Any]]] = [
    ("접수 번호", lambda application: application.pk),
    ("접수 시각", lambda application: _moment(application.created_at)),
    ("교육", lambda application: application.course.title),
    ("이름", lambda application: application.name),
    ("이메일", lambda application: application.email),
    ("우편번호", lambda application: application.postal_code),
    ("주소", lambda application: application.address),
    ("상세 주소", lambda application: application.address_detail),
    ("연락 가능 날짜", lambda application: application.contact_date.isoformat()),
    ("상태", lambda application: application.get_status_display()),
    ("관리자 메모", lambda application: application.admin_memo),
    ("안내 메일 발송 시각", lambda application: _moment(application.reminder_sent_at)),
]


class SheetsNotConfiguredError(Exception):
    """내보내기에 필요한 설정(스프레드시트 ID, 서비스 계정 키 파일)이 없다."""


class SheetsExportError(Exception):
    """Google 스프레드시트에 쓰지 못했다. 메시지는 운영자에게 그대로 보여 줄 문장이다."""


@dataclass(frozen=True)
class ExportResult:
    count: int
    url: str


def is_configured() -> bool:
    return bool(settings.GOOGLE_SHEETS_SPREADSHEET_ID and settings.GOOGLE_SERVICE_ACCOUNT_FILE)


def export_applications() -> ExportResult:
    """모든 신청을 최신순으로 시트에 쓴다. 쓴 건수와 시트 주소를 돌려준다."""
    if not is_configured():
        raise SheetsNotConfiguredError

    rows = _rows()
    try:
        worksheet = _open_worksheet(rows)
        _write(worksheet, rows)
    except (GSpreadException, GoogleAuthError, OSError, ValueError) as error:
        # 원인은 기록에 남기고, 운영자에게는 무엇을 확인하면 되는지를 알려 준다.
        logger.exception("Google 스프레드시트로 내보내지 못했습니다.")
        raise SheetsExportError(_explain(error)) from error
    return ExportResult(count=len(rows) - 1, url=worksheet.url)


def _rows() -> list[list[Any]]:
    """머리글 한 줄과 신청마다 한 줄."""
    header = [title for title, _ in COLUMNS]
    applications = Application.objects.select_related("course").order_by("-created_at", "-id")
    return [header] + [[value(application) for _, value in COLUMNS] for application in applications]


def _open_worksheet(rows: list[list[Any]]) -> gspread.Worksheet:
    client = gspread.service_account(filename=settings.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    client.set_timeout(REQUEST_TIMEOUT)
    spreadsheet = client.open_by_key(settings.GOOGLE_SHEETS_SPREADSHEET_ID)
    try:
        return spreadsheet.worksheet(WORKSHEET_TITLE)
    except WorksheetNotFound:
        # 처음 내보낼 때는 워크시트를 만든다. 스프레드시트에 있던 다른 시트는 건드리지 않는다.
        return spreadsheet.add_worksheet(WORKSHEET_TITLE, rows=len(rows), cols=len(COLUMNS))


def _write(worksheet: gspread.Worksheet, rows: list[list[Any]]) -> None:
    """새 내용을 먼저 덮어쓰고, 그다음에 남은 예전 줄을 잘라 낸다.

    지우고 나서 쓰는 순서로 하면, 쓰기가 실패했을 때 시트가 빈 채로 남는다.
    """
    row_count, column_count = len(rows), len(COLUMNS)
    # 쓸 자리가 모자라면 먼저 늘린다. 시트의 크기를 넘는 범위에는 쓸 수 없다.
    if worksheet.row_count < row_count or worksheet.col_count < column_count:
        worksheet.resize(
            rows=max(worksheet.row_count, row_count),
            cols=max(worksheet.col_count, column_count),
        )
    # RAW: 값을 적힌 그대로 저장한다. 신청자가 이름 칸에 "=..."으로 시작하는 글을 적어 내도
    # 시트가 수식으로 계산하지 않는다. 우편번호의 앞자리 0도 사라지지 않는다.
    worksheet.update(rows, "A1", value_input_option=ValueInputOption.raw)
    worksheet.resize(rows=row_count, cols=column_count)


def _explain(error: Exception) -> str:
    """실패한 이유를 운영자가 고칠 수 있는 문장으로 바꾼다."""
    if isinstance(error, FileNotFoundError):
        return (
            "서비스 계정 키 파일을 찾을 수 없습니다. GOOGLE_SERVICE_ACCOUNT_FILE을 확인해 주세요."
        )
    if isinstance(error, SpreadsheetNotFound):
        return "스프레드시트를 찾을 수 없습니다. GOOGLE_SHEETS_SPREADSHEET_ID를 확인해 주세요."
    if isinstance(error, PermissionError) or (isinstance(error, APIError) and error.code == 403):
        return (
            "Google이 접근을 거절했습니다. 스프레드시트를 서비스 계정 이메일에 편집자로 "
            "공유했는지, Google Sheets API를 사용 설정했는지 확인해 주세요."
        )
    if isinstance(error, GoogleAuthError | ValueError):
        return "서비스 계정 키로 인증하지 못했습니다. 키 파일이 올바른지 확인해 주세요."
    return "Google 스프레드시트에 쓰지 못했습니다. 잠시 후 다시 시도해 주세요."
