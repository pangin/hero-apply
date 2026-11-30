from django.db.models import QuerySet
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.serializers import BaseSerializer

from apps.courses.models import Course
from apps.courses.serializers import CourseDetailSerializer, CourseSerializer


class CourseViewSet(viewsets.ReadOnlyModelViewSet):
    """공개된 교육의 목록과 상세. 로그인 없이 볼 수 있고, 고치는 일은 admin에서 한다."""

    permission_classes = [AllowAny]
    # 주소에 숫자 id 대신 교육의 주소용 이름을 쓴다. 예: /api/courses/ai-hero/
    lookup_field = "slug"
    # 교육은 몇 개뿐이라 페이지로 나누지 않는다.
    pagination_class = None

    def get_queryset(self) -> QuerySet[Course]:
        # 비공개 교육은 목록에도 상세에도 나오지 않는다.
        courses = Course.objects.filter(is_published=True)
        if self.action == "retrieve":
            courses = courses.prefetch_related("curriculum_items")
        return courses

    def get_serializer_class(self) -> type[BaseSerializer]:
        if self.action == "retrieve":
            return CourseDetailSerializer
        return CourseSerializer
