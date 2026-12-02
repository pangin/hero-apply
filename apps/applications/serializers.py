"""신청 API가 받고 돌려주는 값.

신청자가 쓰는 것과 운영자가 쓰는 것을 나눴다. 하나로 두고 일부 필드만 읽기 전용으로 막는 방식은
필드를 추가할 때 막는 것을 빠뜨리기 쉽다. 나눠 두면 신청자용에는 적어 둔 필드만 존재한다.
"""

from datetime import date
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from apps.applications import validation_messages
from apps.applications.models import Application, ApplicationStatus
from apps.courses.models import Course


def missing_value_messages(message: str) -> dict[str, str]:
    """값을 보내지 않았거나 비워 보냈을 때 보여 줄 문장.

    기본 문장("이 필드는 blank일 수 없습니다.")은 신청자가 읽기에 어색해서, 칸마다 무엇을
    해야 하는지를 알려 주는 문장으로 바꾼다. 빠진 경우, 빈 문자열, null을 같은 문장으로 답한다.
    """
    return {"required": message, "blank": message, "null": message}


# 칸마다 보여 줄 문장. 신청자의 폼과 운영자의 수정 화면이 같은 문장으로 안내받는다.
COURSE_MESSAGES = {
    **missing_value_messages(validation_messages.COURSE_REQUIRED),
    "does_not_exist": validation_messages.COURSE_UNAVAILABLE,
}
FIELD_OPTIONS = {
    "name": {"error_messages": missing_value_messages(validation_messages.NAME_REQUIRED)},
    "email": {
        "error_messages": {
            **missing_value_messages(validation_messages.EMAIL_REQUIRED),
            "invalid": validation_messages.EMAIL_INVALID,
        }
    },
    "postal_code": {
        "error_messages": missing_value_messages(validation_messages.POSTAL_CODE_REQUIRED)
    },
    "address": {"error_messages": missing_value_messages(validation_messages.ADDRESS_REQUIRED)},
    "contact_date": {
        "error_messages": {
            **missing_value_messages(validation_messages.CONTACT_DATE_REQUIRED),
            # 날짜로 읽을 수 없는 값(빈 문자열 포함)도 "선택해 주세요"로 안내한다.
            "invalid": validation_messages.CONTACT_DATE_REQUIRED,
        }
    },
}


class ApplicationCreateSerializer(serializers.ModelSerializer):
    """신청자가 폼으로 보내는 값.

    상태는 읽기 전용이고 관리자 메모는 필드가 없으므로, 요청에 넣어 보내도 반영되지 않는다.
    """

    # 공개된 교육에만 신청할 수 있다.
    course = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Course.objects.filter(is_published=True),
        error_messages=COURSE_MESSAGES,
    )
    # 동의 여부는 받기만 하고, 저장할 때는 동의한 시각으로 남긴다.
    privacy_agreed = serializers.BooleanField(
        write_only=True,
        error_messages=missing_value_messages(validation_messages.AGREEMENT_REQUIRED),
    )

    class Meta:
        model = Application
        fields = [
            "id",
            "course",
            "name",
            "email",
            "postal_code",
            "address",
            "address_detail",
            "contact_date",
            "privacy_agreed",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]
        extra_kwargs = FIELD_OPTIONS
        # 중복 검사는 아래 validate()에서 직접 한다. 어느 칸의 문제인지와 문장을 정하기 위해서다.
        validators = []

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_contact_date(self, value: date) -> date:
        # "오늘"은 서버 시각이 아니라 한국 날짜 기준이다(TIME_ZONE).
        if value < timezone.localdate():
            raise serializers.ValidationError(validation_messages.CONTACT_DATE_IN_PAST)
        return value

    def validate_privacy_agreed(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError(validation_messages.AGREEMENT_REQUIRED)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # 대부분의 중복은 여기서 걸러 어느 칸의 문제인지 알려 준다.
        # 동시에 들어온 요청은 이 검사를 함께 통과할 수 있어서, 마지막에는 DB 제약이 막는다.
        already_applied = (
            Application.objects.filter(course=attrs["course"], email=attrs["email"])
            .exclude(status=ApplicationStatus.COMPLETED)
            .exists()
        )
        if already_applied:
            raise serializers.ValidationError(
                {"email": [validation_messages.DUPLICATE_APPLICATION]}
            )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Application:
        validated_data.pop("privacy_agreed")
        validated_data["privacy_agreed_at"] = timezone.now()
        try:
            # DB 오류가 나면 이 블록 안에서 되돌려야 바깥 트랜잭션이 깨지지 않는다.
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError as error:
            raise serializers.ValidationError(
                {"email": [validation_messages.DUPLICATE_APPLICATION]}
            ) from error


class ApplicationSerializer(serializers.ModelSerializer):
    """운영자가 보고 고치는 신청. 시스템이 기록하는 시각들은 읽기 전용이다."""

    # 운영자는 비공개 교육에 걸린 신청도 고칠 수 있다.
    course = serializers.SlugRelatedField(
        slug_field="slug", queryset=Course.objects.all(), error_messages=COURSE_MESSAGES
    )
    course_title = serializers.CharField(source="course.title", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "course",
            "course_title",
            "name",
            "email",
            "postal_code",
            "address",
            "address_detail",
            "contact_date",
            "status",
            "status_label",
            "admin_memo",
            "privacy_agreed_at",
            "reminder_sent_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "privacy_agreed_at",
            "reminder_sent_at",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = FIELD_OPTIONS
        validators = []

    def update(self, instance: Application, validated_data: dict[str, Any]) -> Application:
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError as error:
            # 완료된 신청을 되돌리거나 이메일·교육을 바꿔서, 처리 중인 다른 신청과 겹친 경우다.
            raise serializers.ValidationError(
                {"non_field_errors": [validation_messages.DUPLICATE_APPLICATION]}
            ) from error
