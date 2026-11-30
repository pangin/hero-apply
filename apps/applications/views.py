import logging

from django.db import transaction
from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, BasePermission, IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import AnonRateThrottle, BaseThrottle

from apps.applications.filters import ApplicationFilter
from apps.applications.models import Application, ApplicationStatus
from apps.applications.serializers import ApplicationCreateSerializer, ApplicationSerializer
from apps.applications.services import sheets
from apps.applications.tasks import enqueue_application_received_mail

logger = logging.getLogger(__name__)


class ApplicationCreateThrottle(AnonRateThrottle):
    """로그인하지 않은 요청자가 신청을 넣을 수 있는 횟수를 IP별로 제한한다.

    누구나 쓸 수 있는 쓰기 API라서 같은 곳에서 반복해 넣는 요청을 막는다.
    횟수는 설정의 DEFAULT_THROTTLE_RATES["application_create"]에서 정한다.
    """

    scope = "application_create"

    def allow_request(self, request: Request, view: object) -> bool:
        try:
            return super().allow_request(request, view)
        except Exception:
            # 횟수는 캐시(운영에서는 Redis)에 센다. 캐시에 문제가 생겼을 때 요청을 막으면
            # 신청을 한 건도 받지 못한다. 제한이 잠시 풀리는 쪽을 택하고 기록을 남긴다.
            logger.exception("신청 횟수 제한을 확인하지 못해 이번 요청은 제한 없이 받았습니다.")
            return True


class ApplicationViewSet(viewsets.ModelViewSet):
    """신청 접수(POST)는 누구나 할 수 있고, 조회·수정·삭제는 staff만 할 수 있다.

    신청 목록에는 이름, 이메일, 주소가 들어 있어서 로그인한 운영자에게만 보여 준다.
    """

    queryset = Application.objects.select_related("course")
    # 전체를 바꿔 쓰는 PUT은 받지 않는다. 운영자의 수정은 일부만 고치는 PATCH로 충분하다.
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = ApplicationFilter
    search_fields = ["name", "email"]
    ordering_fields = ["created_at", "contact_date"]
    ordering = ["-created_at", "-id"]

    def get_permissions(self) -> list[BasePermission]:
        if self.action == "create":
            return [AllowAny()]
        return [IsAdminUser()]

    def get_throttles(self) -> list[BaseThrottle]:
        if self.action == "create":
            return [ApplicationCreateThrottle()]
        return []

    def get_serializer_class(self) -> type[BaseSerializer]:
        if self.action == "create":
            return ApplicationCreateSerializer
        return ApplicationSerializer

    def perform_create(self, serializer: BaseSerializer) -> None:
        application = serializer.save()
        # 접수 확인 메일은 저장이 DB에 확정된 뒤에 대기열에 넣는다. 저장이 되돌려졌는데 메일만
        # 나가는 일도, 작업이 아직 확정되지 않은 신청을 찾지 못하는 일도 생기지 않는다.
        transaction.on_commit(lambda: enqueue_application_received_mail(application.pk))

    @extend_schema(
        parameters=[
            OpenApiParameter("search", str, description="이름이나 이메일에 들어 있는 글자")
        ],
        responses=inline_serializer(
            name="ApplicationStatusCounts",
            fields={status: serializers.IntegerField() for status in ApplicationStatus.values},
        ),
    )
    # 검색어만 적용한다. 상태로 거르면 고른 상태 하나의 건수만 남기 때문이다.
    @action(detail=False, url_path="status-counts", filter_backends=[SearchFilter])
    def status_counts(self, request: Request) -> Response:
        """상태별 신청 건수. 관리자 화면이 상태 탭 옆에 보여 준다.

        검색어가 있으면 그 결과 안에서 센다. 목록 API는 지금 고른 상태의 건수만 알려 주므로,
        탭마다 몇 건인지 보여 주려면 따로 세어야 한다.
        """
        counted = dict(
            self.filter_queryset(self.get_queryset())
            # 기본 정렬이 묶는 기준에 끼어들지 않게 지운다.
            .order_by()
            .values_list("status")
            .annotate(Count("id"))
        )
        return Response({status: counted.get(status, 0) for status in ApplicationStatus.values})

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="ApplicationExportResult",
                fields={"count": serializers.IntegerField(), "url": serializers.URLField()},
            ),
            502: OpenApiResponse(
                description="Google 스프레드시트에 쓰지 못했다. detail에 이유가 있다."
            ),
            503: OpenApiResponse(description="내보내기가 설정되어 있지 않다."),
        },
    )
    @action(detail=False, methods=["post"], url_path="export")
    def export(self, request: Request) -> Response:
        """모든 신청을 Google 스프레드시트로 내보낸다. 시트의 내용을 지금의 DB 내용으로 바꿔 쓴다.

        목록을 거르는 조건과 상관없이 전체를 내보낸다. 일부만 내보내면 시트에 남아 있는 것이
        전부인지 알 수 없게 된다.
        """
        try:
            result = sheets.export_applications()
        except sheets.SheetsNotConfiguredError:
            return Response(
                {
                    "detail": "Google 스프레드시트 내보내기가 설정되어 있지 않습니다. "
                    "설정 방법은 docs/google-sheets-setup.md에 있습니다."
                },
                # 503: 서버가 이 기능을 쓸 준비가 되어 있지 않다.
                status=503,
            )
        except sheets.SheetsExportError as error:
            # 502: 우리 서버는 정상인데, 그 뒤의 Google이 요청을 처리하지 못했다.
            return Response({"detail": str(error)}, status=502)
        return Response({"count": result.count, "url": result.url})
