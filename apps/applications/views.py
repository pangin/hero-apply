from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, BasePermission, IsAdminUser
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import AnonRateThrottle, BaseThrottle

from apps.applications.filters import ApplicationFilter
from apps.applications.models import Application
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
