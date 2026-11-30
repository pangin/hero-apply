"""신청자에게 보내는 메일.

무엇을 어떤 내용으로 보낼지를 여기서 정한다.
언제 보낼지는 부르는 쪽(tasks.py, reminders.py)이 정한다.
"""

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from apps.applications.models import Application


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
    context = {"application": application, "course": application.course}
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string(f"mail/{template}.txt", context),
        to=[application.email],
    )
    message.attach_alternative(render_to_string(f"mail/{template}.html", context), "text/html")
    message.send()
