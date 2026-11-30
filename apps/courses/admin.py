from django.contrib import admin

from apps.courses.models import Course, CurriculumItem


class CurriculumItemInline(admin.TabularInline):
    """교육을 고치는 화면에서 차시를 한 줄씩 함께 고친다."""

    model = CurriculumItem
    extra = 0


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["title", "format", "is_published", "display_order", "updated_at"]
    # 공개 여부와 노출 순서는 목록에서 바로 바꾼다.
    list_editable = ["is_published", "display_order"]
    list_filter = ["format", "is_published"]
    search_fields = ["title", "tagline"]
    inlines = [CurriculumItemInline]
