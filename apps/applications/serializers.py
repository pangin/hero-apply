"""신청 API가 받고 돌려주는 값.

신청자가 쓰는 것과 운영자가 쓰는 것을 나눴다. 하나로 두고 일부 필드만 읽기 전용으로 막는 방식은
필드를 추가할 때 막는 것을 빠뜨리기 쉽다. 나눠 두면 신청자용에는 적어 둔 필드만 존재한다.
"""

from datetime import date
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from apps.applications.models import (
    DUPLICATE_APPLICATION_MESSAGE,
    Application,
    ApplicationStatus,
)
from apps.courses.models import Course


class ApplicationCreateSerializer(serializers.ModelSerializer):
    """신청자가 폼으로 보내는 값. 상태와 관리자 메모는 필드가 없으므로 보내도 무시된다."""

    # 공개된 교육에만 신청할 수 있다.
    course = serializers.SlugRelatedField(
        slug_field="slug", queryset=Course.objects.filter(is_published=True)
    )
    # 동의 여부는 받기만 하고, 저장할 때는 동의한 시각으로 남긴다.
    privacy_agreed = serializers.BooleanField(write_only=True)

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
        # 중복 검사는 아래 validate()에서 직접 한다. 어느 칸의 문제인지와 문장을 정하기 위해서다.
        validators = []

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_contact_date(self, value: date) -> date:
        # "오늘"은 서버 시각이 아니라 한국 날짜 기준이다(TIME_ZONE).
        if value < timezone.localdate():
            raise serializers.ValidationError("연락 가능 날짜는 오늘이거나 그 이후여야 합니다.")
        return value

    def validate_privacy_agreed(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("개인정보 수집·이용에 동의해야 신청할 수 있습니다.")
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
            raise serializers.ValidationError({"email": [DUPLICATE_APPLICATION_MESSAGE]})
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Application:
        validated_data.pop("privacy_agreed")
        validated_data["privacy_agreed_at"] = timezone.now()
        try:
            # DB 오류가 나면 이 블록 안에서 되돌려야 바깥 트랜잭션이 깨지지 않는다.
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError as error:
            raise serializers.ValidationError({"email": [DUPLICATE_APPLICATION_MESSAGE]}) from error


class ApplicationSerializer(serializers.ModelSerializer):
    """운영자가 보고 고치는 신청. 시스템이 기록하는 시각들은 읽기 전용이다."""

    course = serializers.SlugRelatedField(slug_field="slug", queryset=Course.objects.all())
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
        validators = []

    def update(self, instance: Application, validated_data: dict[str, Any]) -> Application:
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError as error:
            # 완료된 신청을 되돌리거나 이메일·교육을 바꿔서, 처리 중인 다른 신청과 겹친 경우다.
            raise serializers.ValidationError(
                {"non_field_errors": [DUPLICATE_APPLICATION_MESSAGE]}
            ) from error
