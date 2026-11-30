"""신청자에게 보내는 메일.

무엇을 어떤 내용으로 보낼지를 여기서 정한다.
언제 보낼지는 부르는 쪽(tasks.py, reminders.py)이 정한다.
"""

from datetime import date
from functools import cache

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from apps.applications.models import Application
from apps.web import design_tokens

# 메일에 쓰는 색. 화면과 같은 디자인 토큰(static/css/tokens.css)에서 값을 읽어 온다.
# 메일 프로그램은 CSS 변수와 외부 스타일시트를 지원하지 않는 경우가 많아서, 화면처럼 변수로
# 연결하지 못하고 값을 꺼내 태그마다 적어 준다. 토큰을 바꾸면 메일의 색도 함께 바뀐다.
# 왼쪽은 메일 템플릿에서 부르는 이름, 오른쪽은 토큰 이름이다.
THEME_TOKENS = {
    "page": "color-bg-subtle",
    "surface": "color-surface",
    "border": "color-border",
    "text": "color-text",
    "muted": "color-text-muted",
    "primary": "color-primary",
    "on_primary": "color-text-on-primary",
    "primary_subtle": "color-primary-subtle",
    "primary_text": "color-primary-text",
}

WEEKDAYS = "월화수목금토일"


def send_application_received(application: Application) -> None:
    """신청이 접수됐음을 알린다."""
    _send(
        application,
        subject=f"[히어로스쿨] {application.course.title} 신청이 접수되었습니다",
        template="application_received",
    )


def send_contact_reminder(application: Application) -> None:
    """연락 가능 날짜가 다가왔음을 알린다."""
    day = application.contact_date
    _send(
        application,
        subject=f"[히어로스쿨] {day.month}월 {day.day}일에 연락드릴 예정입니다",
        template="contact_reminder",
    )


def _send(application: Application, *, subject: str, template: str) -> None:
    """글자만 있는 본문과 HTML 본문을 함께 보낸다.

    HTML을 보여 주지 않는 메일 프로그램은 글자 본문을 쓴다.
    보내지 못하면 예외가 그대로 나간다. 다시 시도할지는 부르는 쪽이 정한다.
    """
    context = {
        "application": application,
        "course": application.course,
        "contact_day": _korean_date(application.contact_date),
        "theme": _theme(application.status),
    }
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string(f"mail/{template}.txt", context),
        to=[application.email],
    )
    message.attach_alternative(render_to_string(f"mail/{template}.html", context), "text/html")
    message.send()


def _korean_date(day: date) -> str:
    """2026년 12월 1일 화요일. 서버의 언어 설정에 기대지 않고 직접 만든다."""
    return f"{day.year}년 {day.month}월 {day.day}일 {WEEKDAYS[day.weekday()]}요일"


def _theme(status: str) -> dict[str, str]:
    """메일 한 통에 쓸 색. 상태 뱃지는 화면의 뱃지와 같은 색을 쓴다."""
    tokens = _tokens()
    theme = {name: design_tokens.resolve(tokens, token) for name, token in THEME_TOKENS.items()}
    theme["status_bg"] = design_tokens.resolve(tokens, f"color-status-{status.lower()}-bg")
    theme["status_text"] = design_tokens.resolve(tokens, f"color-status-{status.lower()}-text")
    return theme


@cache
def _tokens() -> dict[str, str]:
    """토큰 파일은 프로세스가 떠 있는 동안 바뀌지 않으므로 한 번만 읽는다."""
    return design_tokens.load_tokens()
