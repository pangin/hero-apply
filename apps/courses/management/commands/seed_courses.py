"""히어로스쿨의 교육 두 가지를 예시 데이터로 넣는다.

내용은 hero-school.net의 교육 소개를 참고해 다시 썼고, 이미지는 직접 그린 것이다.
"""

from pathlib import Path
from typing import Any

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.courses.models import Course, CurriculumItem

SEED_IMAGES = Path(__file__).resolve().parents[2] / "seed_images"

COURSES: list[dict[str, Any]] = [
    {
        "slug": "ai-hero",
        "title": "인공지능 히어로",
        "tagline": (
            "인공지능의 원리부터 나만의 AI 서비스 기획까지, 체험으로 배우는 인공지능 소양 교육"
        ),
        "description": (
            "게임과 체험 활동으로 인공지능의 기본 원리를 이해하고, 배운 내용을 엮어 "
            "나만의 AI 서비스를 기획해 보는 교육입니다. 인공지능이 바꿀 직업과 사회를 함께 "
            "살펴보며 변화에 대비하는 힘을 기릅니다. 하루 동안 진행하고, 학교 일정에 맞춰 "
            "2·3·4·6교시로 구성할 수 있습니다."
        ),
        "target": "중·고등학생",
        "format": Course.Format.VISIT,
        "duration_text": "6교시 (2·3·4교시로 조정 가능)",
        "display_order": 1,
        "image": "ai-hero.webp",
        "curriculum": [
            (
                "왜, 인공지능?",
                "챗봇을 직접 써 보며 인공지능이 무엇이고 왜 알아야 하는지 살펴봅니다.",
            ),
            ("인공지능 이해하기", "게임과 체험 활동으로 인공지능이 학습하는 원리를 이해합니다."),
            (
                "세상에 나온 인공지능과 빅데이터",
                "데이터를 모으는 활동을 하며 인공지능과 데이터가 어떤 관계인지 알아봅니다.",
            ),
            (
                "AI와 함께 일하는 미래",
                "인공지능이 바꾸는 직업을 살펴보고 미래의 내 모습을 AI 아바타로 만들어 봅니다.",
            ),
            ("일상에 인공지능 더하기", "인공지능과 데이터를 활용한 나만의 서비스를 기획합니다."),
            (
                "인공지능과 함께하는 미래",
                "퓨처스휠을 만들며 인공지능이 사회에 미치는 영향과 윤리를 생각해 봅니다.",
            ),
        ],
    },
    {
        "slug": "chatgpt-hero",
        "title": "챗GPT 히어로",
        "tagline": "버추얼 코치와 1:1로 배우는 생성형 AI 활용법과 윤리",
        "description": (
            "영상 속 버추얼 코치와 미션을 풀어 가며 생성형 AI를 학업과 학교생활에 활용하는 "
            "방법을 익히는 교육입니다. 좋은 질문을 만드는 방법과 AI를 쓸 때 지켜야 할 윤리를 "
            "함께 배웁니다. 강사 출강 없이 스마트 기기로 각자 학습하는 1차시 수업입니다."
        ),
        "target": "중·고등학생",
        "format": Course.Format.COURSEWARE,
        "duration_text": "1차시 (스마트 기기로 개별 학습)",
        "display_order": 2,
        "image": "chatgpt-hero.webp",
        "curriculum": [
            ("챗GPT 완전정복!", "챗GPT의 기본 원리를 배우고 직접 써 봅니다."),
            ("GPT 200% 활용법", "좋은 답을 얻는 질문 방법과 AI를 쓸 때 주의할 점을 익힙니다."),
            ("10대를 위한 챗GPT", "학업과 학교생활의 문제를 AI를 도구 삼아 풀어 봅니다."),
        ],
    },
]


class Command(BaseCommand):
    help = "예시 교육 두 가지를 넣는다. 이미 있는 교육은 건드리지 않으므로 여러 번 실행해도 된다."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        for data in COURSES:
            # 서버를 띄울 때마다 실행되므로, 운영자가 admin에서 고친 내용을 덮어쓰지 않도록
            # 같은 주소 이름의 교육이 이미 있으면 그대로 둔다.
            if Course.objects.filter(slug=data["slug"]).exists():
                self.stdout.write(f"이미 있음: {data['title']}")
                continue
            self._create_course(data)
            self.stdout.write(self.style.SUCCESS(f"추가: {data['title']}"))

    def _create_course(self, data: dict[str, Any]) -> None:
        course = Course(
            slug=data["slug"],
            title=data["title"],
            tagline=data["tagline"],
            description=data["description"],
            target=data["target"],
            format=data["format"],
            duration_text=data["duration_text"],
            display_order=data["display_order"],
            is_published=True,
        )
        with (SEED_IMAGES / data["image"]).open("rb") as image_file:
            # save=True라서 이미지 저장과 함께 교육도 저장된다.
            course.image.save(data["image"], File(image_file), save=True)
        CurriculumItem.objects.bulk_create(
            CurriculumItem(course=course, order=order, title=title, description=description)
            for order, (title, description) in enumerate(data["curriculum"], start=1)
        )
