"""교육 신청."""

from typing import Any

from django.core.validators import RegexValidator
from django.db import models

from apps.applications import validation_messages

# 우편번호 형식. 신청 화면의 입력 칸도 이 값을 받아서 같은 형식으로 검사한다.
POSTAL_CODE_PATTERN = r"\d{5}"


class ApplicationStatus(models.TextChoices):
    """신청이 지금 어느 단계에 있는지.

    DB와 API에서 값 자체로 뜻이 읽히도록 숫자가 아닌 글자로 저장한다.
    """

    RECEIVED = "RECEIVED", "접수"
    REVIEWING = "REVIEWING", "확인중"
    COMPLETED = "COMPLETED", "완료"


class Application(models.Model):
    """교육 신청 한 건. 신청자가 폼에 적어 낸 내용을 그대로 담는다.

    신청자는 로그인하지 않고 폼을 한 번 제출할 뿐이라, 신청자를 따로 테이블로 묶지 않았다.
    """

    Status = ApplicationStatus

    # 신청이 걸려 있는 교육을 실수로 지워도 신청 데이터가 함께 사라지지 않게 막는다.
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.PROTECT,
        related_name="applications",
        verbose_name="교육",
    )
    name = models.CharField("이름", max_length=50)
    # 안내 메일을 받는 주소이자, 같은 사람의 중복 신청을 가리는 기준이다.
    email = models.EmailField("이메일")
    # 숫자형으로 두면 01234의 앞자리 0이 사라진다.
    postal_code = models.CharField(
        "우편번호",
        max_length=5,
        validators=[
            RegexValidator(f"^{POSTAL_CODE_PATTERN}$", validation_messages.POSTAL_CODE_INVALID)
        ],
    )
    # 검색으로 채우는 주소와 직접 적는 상세 주소를 나눠 둔다.
    # 지역별로 모아 보거나 우편을 보낼 때 쓴다.
    address = models.CharField("주소", max_length=200)
    address_detail = models.CharField("상세 주소", max_length=100, blank=True)
    # 요구사항도 메일 발송 기준도 "날짜"라서 시각과 시간대가 없는 타입을 썼다.
    contact_date = models.DateField("연락 가능 날짜")
    status = models.CharField(
        "상태", max_length=20, choices=ApplicationStatus.choices, default=ApplicationStatus.RECEIVED
    )
    # 운영자만 보는 칸이다. 신청자에게 돌려주는 응답에는 넣지 않는다.
    admin_memo = models.TextField("관리자 메모", blank=True)
    # 동의했는지(참/거짓)보다 언제 동의했는지가 증빙이 된다.
    privacy_agreed_at = models.DateTimeField("개인정보 동의 시각")
    # 비어 있으면 아직 보내지 않은 것이다. 보냈는지와 언제 보냈는지를 한 칸으로 기록한다.
    reminder_sent_at = models.DateTimeField("안내 메일 발송 시각", null=True, blank=True)
    created_at = models.DateTimeField("접수 시각", auto_now_add=True)
    updated_at = models.DateTimeField("고친 시각", auto_now=True)

    class Meta:
        verbose_name = "신청"
        verbose_name_plural = "신청"
        ordering = ["-created_at", "-id"]
        constraints = [
            # 같은 교육에 처리 중인 신청은 이메일당 한 건이다. 화면에서만 막으면 동시에 들어온
            # 두 요청이 모두 통과하므로 DB가 막는다. 완료된 뒤에는 다시 신청할 수 있다.
            models.UniqueConstraint(
                fields=["course", "email"],
                condition=~models.Q(status=ApplicationStatus.COMPLETED),
                name="uniq_active_application_per_course_email",
                violation_error_message=validation_messages.DUPLICATE_APPLICATION,
            ),
        ]
        indexes = [
            # 관리자 화면의 기본 조회가 "상태별 최신순"이다.
            models.Index(fields=["status", "-created_at"], name="app_status_recent_idx"),
            # 매일 도는 메일 배치가 "아직 보내지 않은 건"을 날짜로 찾는다.
            # 보낸 행은 색인에서 빠지므로 신청이 쌓여도 작게 유지된다.
            models.Index(
                fields=["contact_date"],
                condition=models.Q(reminder_sent_at__isnull=True),
                name="app_unsent_reminder_date_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_status_display()})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        # 대소문자만 다른 주소를 같은 신청자로 보도록 소문자로 통일한다.
        self.email = self.email.strip().lower()
        if self._contact_date_was_changed(kwargs.get("update_fields")):
            # 새 날짜를 기준으로 안내 메일이 다시 나가야 한다.
            self.reminder_sent_at = None
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "reminder_sent_at"}
        super().save(*args, **kwargs)

    def _contact_date_was_changed(self, update_fields: Any) -> bool:
        """이미 안내 메일을 보낸 신청의 연락 가능 날짜가 이번 저장에서 바뀌는지 알려 준다.

        admin, API, 관리자 화면 어디서 고치든 같은 규칙이 적용되도록 저장 시점에 확인한다.
        QuerySet.update()는 save()를 거치지 않으므로 날짜를 바꿀 때는 쓰지 않는다.
        """
        if self.pk is None or self.reminder_sent_at is None:
            return False
        if update_fields is not None and "contact_date" not in update_fields:
            return False
        stored_date = (
            type(self).objects.filter(pk=self.pk).values_list("contact_date", flat=True).first()
        )
        return stored_date is not None and stored_date != self.contact_date
