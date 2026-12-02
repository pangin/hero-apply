"""교육 프로그램과 그 커리큘럼."""

from django.db import models


class Course(models.Model):
    """신청을 받는 교육 프로그램 하나."""

    class Format(models.TextChoices):
        VISIT = "VISIT", "찾아가는 교육"
        COURSEWARE = "COURSEWARE", "온라인 코스웨어"

    title = models.CharField("교육명", max_length=100)
    # 주소에 숫자 id 대신 쓴다. 교육명을 고쳐도 주소가 바뀌지 않는다.
    slug = models.SlugField(
        "주소용 이름", unique=True, help_text="주소에 쓰는 영문 이름. 예: ai-hero"
    )
    tagline = models.CharField("한 줄 소개", max_length=200)
    description = models.TextField("상세 소개")
    target = models.CharField("대상", max_length=100, help_text="예: 중·고등학생")
    format = models.CharField("교육 형태", max_length=20, choices=Format.choices)
    # 계산에 쓰지 않고 그대로 보여 주는 문구라서 숫자로 쪼개지 않았다.
    duration_text = models.CharField(
        "수업 시간", max_length=100, help_text="예: 6교시 (2·3·4교시로 조정 가능)"
    )
    image = models.ImageField("대표 이미지", upload_to="courses/")
    # 작성 중인 교육을 숨길 때, 그리고 신청이 걸려 있어 지울 수 없는 교육을 내릴 때 쓴다.
    is_published = models.BooleanField("공개", default=False)
    display_order = models.PositiveSmallIntegerField(
        "노출 순서", default=0, help_text="숫자가 작을수록 앞에 보인다."
    )
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)
    updated_at = models.DateTimeField("고친 시각", auto_now=True)

    class Meta:
        verbose_name = "교육"
        verbose_name_plural = "교육"
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return self.title


class CurriculumItem(models.Model):
    """커리큘럼의 항목 하나(교시 또는 주제).

    교육 테이블의 글 한 칸에 넣지 않고 행으로 둔 것은, 순서가 겹치지 않게 DB가 막아 주고
    운영자가 admin에서 한 줄씩 고칠 수 있게 하기 위해서다.
    """

    # 커리큘럼은 교육의 일부라서 교육이 없어지면 함께 지운다.
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="curriculum_items", verbose_name="교육"
    )
    # 만든 순서(id)에 기대지 않고 번호를 직접 둔다. 중간에 끼워 넣거나 순서를 바꿀 수 있다.
    order = models.PositiveSmallIntegerField("순서")
    title = models.CharField("주제", max_length=100)
    description = models.TextField("활동 설명", blank=True)

    class Meta:
        verbose_name = "커리큘럼 항목"
        verbose_name_plural = "커리큘럼"
        ordering = ["course", "order"]
        constraints = [
            # 한 교육 안에 같은 순서가 둘 있을 수 없다.
            models.UniqueConstraint(
                fields=["course", "order"], name="uniq_curriculum_order_per_course"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.order}. {self.title}"
