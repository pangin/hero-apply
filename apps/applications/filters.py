import django_filters

from apps.applications.models import Application


class ApplicationFilter(django_filters.FilterSet):
    """신청 목록을 거르는 조건.

    예: ?status=RECEIVED&course=ai-hero&contact_date_from=2026-12-01&contact_date_to=2026-12-07
    """

    course = django_filters.CharFilter(field_name="course__slug")
    contact_date_from = django_filters.DateFilter(field_name="contact_date", lookup_expr="gte")
    contact_date_to = django_filters.DateFilter(field_name="contact_date", lookup_expr="lte")

    class Meta:
        model = Application
        fields = ["status"]
