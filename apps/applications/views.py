from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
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


class ApplicationCreateThrottle(AnonRateThrottle):
    """로그인하지 않은 요청자가 신청을 넣을 수 있는 횟수를 IP별로 제한한다.

    누구나 쓸 수 있는 쓰기 API라서 같은 곳에서 반복해 넣는 요청을 막는다.
    횟수는 설정의 DEFAULT_THROTTLE_RATES["application_create"]에서 정한다.
    """

    scope = "application_create"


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
