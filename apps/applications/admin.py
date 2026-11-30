from django.contrib import admin, messages
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import SafeString

from apps.applications.models import Application, ApplicationStatus


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "email",
        "course",
        "contact_date",
        "status_badge",
        "reminder_sent_at",
        "created_at",
    ]
    list_filter = ["status", "course", "contact_date"]
    search_fields = ["name", "email"]
    # 목록의 행마다 교육을 따로 조회하지 않도록 한 번에 가져온다.
    list_select_related = ["course"]
    # 시스템이 기록하는 값이라 손으로 고치지 않는다.
    readonly_fields = ["reminder_sent_at", "created_at", "updated_at"]
    actions = ["mark_reviewing", "mark_completed"]

    class Media:
        # 관리자 화면과 같은 상태 뱃지를 쓴다. 색은 디자인 토큰에서 온다.
        css = {"all": ["css/tokens.css", "css/components/badge.css", "css/admin.css"]}

    @admin.display(description="상태", ordering="status")
    def status_badge(self, application: Application) -> SafeString:
        return format_html(
            '<span class="badge badge--{}">{}</span>',
            application.status.lower(),
            application.get_status_display(),
        )

    @admin.action(description="선택한 신청을 '확인중'으로 바꾸기")
    def mark_reviewing(self, request: HttpRequest, queryset: QuerySet[Application]) -> None:
        self._change_status(request, queryset, ApplicationStatus.REVIEWING)

    @admin.action(description="선택한 신청을 '완료'로 바꾸기")
    def mark_completed(self, request: HttpRequest, queryset: QuerySet[Application]) -> None:
        self._change_status(request, queryset, ApplicationStatus.COMPLETED)

    def _change_status(
        self, request: HttpRequest, queryset: QuerySet[Application], status: ApplicationStatus
    ) -> None:
        try:
            with transaction.atomic():
                # update()는 save()를 거치지 않아 고친 시각이 자동으로 바뀌지 않으므로 함께 적는다.
                count = queryset.update(status=status, updated_at=timezone.now())
        except IntegrityError:
            # 완료된 신청을 되돌리려는데, 같은 교육에 같은 이메일로 처리 중인 신청이
            # 이미 있으면 DB 제약에 막힌다.
            self.message_user(
                request,
                "같은 교육에 같은 이메일로 처리 중인 신청이 이미 있어 바꾸지 못했습니다.",
                messages.ERROR,
            )
            return
        self.message_user(request, f"{count}건을 '{status.label}' 상태로 바꿨습니다.")
