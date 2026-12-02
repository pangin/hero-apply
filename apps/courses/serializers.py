from rest_framework import serializers

from apps.courses.models import Course, CurriculumItem


class CurriculumItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurriculumItem
        fields = ["order", "title", "description"]


class CourseSerializer(serializers.ModelSerializer):
    """목록에 쓰는 교육 요약."""

    format_label = serializers.CharField(source="get_format_display", read_only=True)

    class Meta:
        model = Course
        fields = [
            "slug",
            "title",
            "tagline",
            "target",
            "format",
            "format_label",
            "duration_text",
            "image",
        ]


class CourseDetailSerializer(CourseSerializer):
    """교육 한 건의 전체 내용. 커리큘럼을 순서대로 포함한다."""

    curriculum = CurriculumItemSerializer(source="curriculum_items", many=True, read_only=True)

    class Meta(CourseSerializer.Meta):
        fields = [*CourseSerializer.Meta.fields, "description", "curriculum"]
