"""Google 스프레드시트로 내보내기.

테스트는 Google에 접속하지 않는다. gspread가 돌려주는 객체를 흉내 낸 것으로 바꿔 끼우고,
우리 코드가 무엇을 어떤 순서로 쓰려고 하는지를 확인한다.
"""

from datetime import date
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse
from gspread.exceptions import APIError, SpreadsheetNotFound, WorksheetNotFound
from gspread.utils import ValueInputOption
from rest_framework.test import APIClient

from apps.applications.models import ApplicationStatus
from apps.applications.services import sheets

pytestmark = pytest.mark.django_db

EXPORT_URL = reverse("application-export")
SHEET_URL = "https://docs.google.com/spreadsheets/d/sheet-id/edit#gid=7"
COLUMN_COUNT = len(sheets.COLUMNS)


class FakeWorksheet:
    """워크시트 흉내. 불린 순서와 넘겨받은 값을 적어 둔다."""

    def __init__(self, rows=1000, cols=26):
        self.row_count = rows
        self.col_count = cols
        self.url = SHEET_URL
        self.calls = []
        self.values = None

    def resize(self, rows=None, cols=None):
        self.calls.append(("resize", rows, cols))
        self.row_count, self.col_count = rows, cols

    def update(self, values, range_name=None, **options):
        self.calls.append(("update", range_name, options))
        self.values = values


class FakeSpreadsheet:
    def __init__(self, worksheet):
        self.existing = worksheet
        self.added = None

    def worksheet(self, title):
        if self.existing is None:
            raise WorksheetNotFound(title)
        return self.existing

    def add_worksheet(self, title, rows, cols):
        self.added = (title, rows, cols)
        self.existing = FakeWorksheet(rows, cols)
        return self.existing


class FakeGoogle:
    """gspread.service_account 자리에 끼운다."""

    def __init__(self):
        self.sheet = FakeWorksheet()
        self.spreadsheet = FakeSpreadsheet(self.sheet)
        self.login = None
        self.opened = None
        self.timeout = None
        self.failure = None

    def service_account(self, filename, scopes):
        self.login = {"filename": filename, "scopes": scopes}
        return self

    def set_timeout(self, timeout):
        self.timeout = timeout

    def open_by_key(self, key):
        if self.failure:
            raise self.failure
        self.opened = key
        return self.spreadsheet


@pytest.fixture
def google(settings, monkeypatch):
    """내보내기가 설정된 상태. Google 대신 흉내 낸 객체가 받는다."""
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = "sheet-id"
    settings.GOOGLE_SERVICE_ACCOUNT_FILE = "/keys/service-account.json"
    fake = FakeGoogle()
    monkeypatch.setattr(sheets.gspread, "service_account", fake.service_account)
    return fake


class FakeResponse:
    """Google이 오류로 답했을 때의 응답 흉내."""

    def __init__(self, code):
        self.status_code = code
        self.text = "error"

    def json(self):
        return {"error": {"code": self.status_code, "message": "error", "status": "ERROR"}}


class TestExport:
    def test_writes_a_header_and_one_row_per_application_newest_first(
        self, google, make_application
    ):
        make_application(name="먼저 신청", email="first@example.com")
        latest = make_application(
            name="나중 신청",
            email="later@example.com",
            postal_code="04524",
            address_detail="3층",
            contact_date=date(2026, 12, 3),
            status=ApplicationStatus.REVIEWING,
            admin_memo="통화 완료",
        )

        result = sheets.export_applications()

        assert result == sheets.ExportResult(count=2, url=SHEET_URL)
        header, first, second = google.sheet.values
        assert header == [title for title, _ in sheets.COLUMNS]
        assert first[header.index("이름")] == "나중 신청"
        assert second[header.index("이름")] == "먼저 신청"
        row = dict(zip(header, first, strict=True))
        assert row["접수 번호"] == latest.pk
        assert row["교육"] == "인공지능 히어로"
        assert row["이메일"] == "later@example.com"
        # 우편번호는 글자로 보낸다. 숫자로 보내면 앞자리 0이 사라진다.
        assert row["우편번호"] == "04524"
        assert row["상세 주소"] == "3층"
        assert row["연락 가능 날짜"] == "2026-12-03"
        assert row["상태"] == "확인중"
        assert row["관리자 메모"] == "통화 완료"
        assert row["안내 메일 발송 시각"] == ""

    def test_values_are_stored_as_typed_so_a_formula_in_a_name_is_not_run(
        self, google, make_application
    ):
        # 신청자가 이름 칸에 수식을 적어 낼 수 있다. 시트가 계산하지 않고 글자 그대로 두게 한다.
        formula = '=HYPERLINK("https://example.com", "눌러 보세요")'
        make_application(name=formula)

        sheets.export_applications()

        [(_, range_name, options)] = [call for call in google.sheet.calls if call[0] == "update"]
        assert range_name == "A1"
        assert options == {"value_input_option": ValueInputOption.raw}
        assert formula in google.sheet.values[1]

    def test_new_content_is_written_before_leftover_rows_are_trimmed(
        self, google, make_application
    ):
        # 지우고 나서 쓰면, 쓰기가 실패했을 때 시트가 빈 채로 남는다.
        make_application()

        sheets.export_applications()

        assert [call[0] for call in google.sheet.calls] == ["update", "resize"]
        assert google.sheet.calls[-1] == ("resize", 2, COLUMN_COUNT)

    def test_sheet_is_enlarged_first_when_it_is_too_small(self, google, make_application):
        # 지난번 내보내기가 한 줄(머리글)짜리로 줄여 놓은 시트에 신청 세 건을 쓰는 경우다.
        google.sheet.row_count, google.sheet.col_count = 1, COLUMN_COUNT
        for number in range(3):
            make_application(email=f"applicant{number}@example.com")

        sheets.export_applications()

        assert google.sheet.calls[0] == ("resize", 4, COLUMN_COUNT)
        assert [call[0] for call in google.sheet.calls] == ["resize", "update", "resize"]

    def test_export_with_no_applications_leaves_only_the_header(self, google):
        result = sheets.export_applications()

        assert result.count == 0
        assert google.sheet.values == [[title for title, _ in sheets.COLUMNS]]

    def test_worksheet_is_created_on_the_first_export(self, google, make_application):
        google.spreadsheet.existing = None
        make_application()

        sheets.export_applications()

        assert google.spreadsheet.added == (sheets.WORKSHEET_TITLE, 2, COLUMN_COUNT)
        assert len(google.spreadsheet.existing.values) == 2

    def test_asks_google_only_for_spreadsheet_access_and_does_not_wait_forever(self, google):
        sheets.export_applications()

        assert google.login == {
            "filename": "/keys/service-account.json",
            "scopes": ["https://www.googleapis.com/auth/spreadsheets"],
        }
        assert google.opened == "sheet-id"
        assert google.timeout == sheets.REQUEST_TIMEOUT

    @pytest.mark.parametrize(
        ("spreadsheet_id", "key_file"),
        [("", ""), ("sheet-id", ""), ("", "/keys/service-account.json")],
    )
    def test_google_is_not_contacted_unless_both_settings_are_present(
        self, settings, monkeypatch, spreadsheet_id, key_file
    ):
        settings.GOOGLE_SHEETS_SPREADSHEET_ID = spreadsheet_id
        settings.GOOGLE_SERVICE_ACCOUNT_FILE = key_file

        def must_not_be_called(*args, **kwargs):
            raise AssertionError("설정이 없는데 Google에 접속하려 했다")

        monkeypatch.setattr(sheets.gspread, "service_account", must_not_be_called)

        with pytest.raises(sheets.SheetsNotConfiguredError):
            sheets.export_applications()

    @pytest.mark.parametrize(
        ("failure", "advice"),
        [
            pytest.param(FileNotFoundError(), "키 파일을 찾을 수 없습니다", id="키 파일이 없다"),
            pytest.param(
                SpreadsheetNotFound(), "스프레드시트를 찾을 수 없습니다", id="ID가 틀렸다"
            ),
            pytest.param(PermissionError(), "편집자로 공유", id="시트를 공유하지 않았다"),
            pytest.param(APIError(FakeResponse(403)), "편집자로 공유", id="API가 거절했다"),
            pytest.param(ValueError("bad key"), "인증하지 못했습니다", id="키 파일이 잘못됐다"),
            pytest.param(APIError(FakeResponse(500)), "잠시 후 다시", id="Google 쪽 오류"),
        ],
    )
    def test_failure_is_explained_in_words_the_operator_can_act_on(self, google, failure, advice):
        google.failure = failure

        with pytest.raises(sheets.SheetsExportError, match=advice):
            sheets.export_applications()


class TestExportApi:
    def test_staff_exports_and_gets_the_sheet_address(self, staff_client, google, make_application):
        make_application()

        response = staff_client.post(EXPORT_URL)

        assert response.status_code == 200
        assert response.json() == {"count": 1, "url": SHEET_URL}
        assert len(google.sheet.values) == 2

    def test_only_staff_can_export(self, api_client, django_user_model, google):
        member = django_user_model.objects.create_user(username="member", password="only-for-tests")
        member_client = APIClient()
        member_client.force_login(member)

        assert api_client.post(EXPORT_URL).status_code == 403
        assert member_client.post(EXPORT_URL).status_code == 403
        assert google.login is None

    def test_export_is_not_triggered_by_a_plain_visit(self, staff_client, google):
        # 주소를 여는 것(GET)만으로 시트가 바뀌면 안 된다.
        assert staff_client.get(EXPORT_URL).status_code == 405
        assert google.login is None

    def test_says_so_when_export_is_not_set_up(self, staff_client):
        response = staff_client.post(EXPORT_URL)

        assert response.status_code == 503
        assert "설정되어 있지 않습니다" in response.json()["detail"]

    def test_passes_on_the_reason_when_google_refuses(self, staff_client, google):
        google.failure = PermissionError()

        response = staff_client.post(EXPORT_URL)

        assert response.status_code == 502
        assert "편집자로 공유" in response.json()["detail"]


class TestExportCommand:
    def test_prints_how_many_were_exported_and_where(self, google, make_application):
        make_application()
        output = StringIO()

        call_command("export_applications", stdout=output)

        assert "1건" in output.getvalue()
        assert SHEET_URL in output.getvalue()

    def test_fails_when_export_is_not_set_up(self):
        with pytest.raises(CommandError, match="설정되어 있지 않습니다"):
            call_command("export_applications")

    def test_fails_with_the_reason_when_google_refuses(self, google):
        google.failure = SpreadsheetNotFound()

        with pytest.raises(CommandError, match="스프레드시트를 찾을 수 없습니다"):
            call_command("export_applications")


def test_manage_page_has_an_export_button_that_knows_where_to_post(staff_client):
    html = staff_client.get(reverse("manage")).content.decode()

    assert f'data-export-url="{EXPORT_URL}"' in html
    assert 'id="export-button"' in html
