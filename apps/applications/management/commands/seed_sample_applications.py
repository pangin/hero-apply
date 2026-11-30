"""관리자 화면을 살펴볼 수 있도록 가상의 신청 몇 건을 넣는다.

이름은 지어낸 것이고 이메일은 예시용 도메인(example.com), 주소는 시청 같은 공공기관 주소다.
"""

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.applications.models import Application, ApplicationStatus
from apps.courses.models import Course

# (이름, 이메일 앞부분, 우편번호, 주소, 오늘부터 연락 가능 날짜까지의 일수, 상태, 며칠 전 접수)
SAMPLES = [
    ("김하늘", "haneul", "04524", "서울특별시 중구 세종대로 110", 1, "RECEIVED", 0),
    ("이도윤", "doyun", "47545", "부산광역시 연제구 중앙대로 1001", 3, "RECEIVED", 1),
    ("박서연", "seoyeon", "35242", "대전광역시 서구 둔산로 100", 5, "REVIEWING", 2),
    ("최지호", "jiho", "61945", "광주광역시 서구 내방로 111", 8, "REVIEWING", 3),
    ("정유나", "yuna", "41911", "대구광역시 중구 공평로 88", -2, "COMPLETED", 6),
    ("한지우", "jiwoo", "21554", "인천광역시 남동구 정각로 29", -5, "COMPLETED", 9),
]


class Command(BaseCommand):
    help = "가상의 신청 예시를 넣는다. 신청이 한 건이라도 있으면 아무것도 하지 않는다."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if Application.objects.exists():
            self.stdout.write("신청이 이미 있어 예시를 넣지 않습니다.")
            return
        courses = list(Course.objects.all())
        if not courses:
            self.stdout.write("교육이 없어 예시를 넣지 않습니다. seed_courses를 먼저 실행하세요.")
            return

        now = timezone.now()
        today = timezone.localdate()
        for index, (name, email_id, postal_code, address, offset, status, age) in enumerate(
            SAMPLES
        ):
            application = Application.objects.create(
                course=courses[index % len(courses)],
                name=name,
                email=f"{email_id}@example.com",
                postal_code=postal_code,
                address=address,
                contact_date=today + timedelta(days=offset),
                status=ApplicationStatus(status),
                privacy_agreed_at=now - timedelta(days=age),
            )
            # 접수 시각은 저장할 때 자동으로 지금이 되므로, 며칠에 걸쳐 들어온 것처럼 따로 고친다.
            Application.objects.filter(pk=application.pk).update(
                created_at=now - timedelta(days=age)
            )
        self.stdout.write(self.style.SUCCESS(f"신청 예시 {len(SAMPLES)}건을 넣었습니다."))
