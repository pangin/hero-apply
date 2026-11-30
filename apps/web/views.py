from typing import Any

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from apps.applications import validation_messages
from apps.applications.models import POSTAL_CODE_PATTERN, Application, ApplicationStatus
from apps.courses.models import Course
from apps.web import design_tokens


def application_max_lengths() -> dict[str, int]:
    """입력 칸의 글자 수 제한. 모델에 적힌 값을 화면이 그대로 쓴다."""
    return {
        name: Application._meta.get_field(name).max_length
        for name in ("name", "postal_code", "address", "address_detail")
    }


class CourseLandingView(TemplateView):
    """교육 소개 페이지. 주소에 교육 이름이 없으면 맨 앞에 노출하는 교육을 보여 준다."""

    template_name = "courses/landing.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        published = Course.objects.filter(is_published=True)
        slug = kwargs.get("slug")
        # 비공개 교육은 주소를 알아도 볼 수 없다.
        course = published.first() if slug is None else get_object_or_404(published, slug=slug)
        context["course"] = course
        if course is not None:
            context["curriculum_items"] = course.curriculum_items.all()
            context["other_courses"] = published.exclude(pk=course.pk)
        return context


# 신청 폼은 스크립트가 API로 보낸다. 운영자가 로그인한 채로 신청을 넣으면 API가 CSRF 토큰을
# 요구하므로, 이 페이지를 열 때 토큰 쿠키를 항상 내려 준다.
@method_decorator(ensure_csrf_cookie, name="dispatch")
class ApplyView(TemplateView):
    """교육 신청 페이지. 폼의 틀만 그리고, 제출은 static/js/apply.js가 맡는다."""

    template_name = "applications/apply.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        courses = list(Course.objects.filter(is_published=True))
        requested = self.request.GET.get("course")
        context["courses"] = courses
        # 소개 페이지의 신청 버튼을 누르고 왔으면 그 교육을 미리 골라 둔다.
        context["selected_slug"] = next(
            (course.slug for course in courses if course.slug == requested), None
        )
        # 달력에서 지난 날짜를 고르지 못하게 한다.
        context["today"] = timezone.localdate().isoformat()
        # 화면이 입력을 먼저 검사할 때 쓰는 기준. 문장, 형식, 글자 수를 서버의 정의에서 그대로
        # 가져오므로 화면과 API가 어긋나지 않는다. 화면의 검사를 통과해도 최종 판단은 API가 한다.
        context["form_messages"] = validation_messages.FORM_MESSAGES
        context["postal_code_pattern"] = POSTAL_CODE_PATTERN
        context["max_lengths"] = application_max_lengths()
        return context


# 운영자(staff)만 볼 수 있다. 로그인하지 않았거나 운영자가 아니면 Django admin의 로그인 화면으로
# 보낸다. 계정과 로그인 화면을 admin과 함께 쓰므로 로그인을 따로 만들지 않았다.
@method_decorator([staff_member_required, ensure_csrf_cookie], name="dispatch")
class ManageView(TemplateView):
    """신청 관리 화면. 틀만 그리고, 목록과 상태 변경·수정·삭제는 static/js/manage.js가 맡는다.

    신청 데이터는 이 화면에 담지 않는다. 스크립트가 운영자 전용 API에서 받아 온다.
    """

    template_name = "manage/applications.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        # 상태 이름과 순서는 모델의 정의를 따른다. 탭, 선택 상자가 모두 이 목록으로 그려진다.
        context["statuses"] = ApplicationStatus.choices
        # 비공개 교육에 걸린 신청도 고칠 수 있어야 해서 모든 교육을 보여 준다.
        context["courses"] = Course.objects.all()
        # "3 / 5쪽"을 계산하려면 한 쪽에 몇 건인지 알아야 한다. API의 설정값을 그대로 쓴다.
        context["page_size"] = settings.REST_FRAMEWORK["PAGE_SIZE"]
        context["max_lengths"] = application_max_lengths()
        return context


class StyleguideView(TemplateView):
    """디자인 토큰과 컴포넌트를 한 화면에서 보여 준다.

    색과 눈금은 tokens.css에서 읽어 그리므로, 토큰을 고치면 이 화면도 같이 바뀐다.
    """

    template_name = "styleguide.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        tokens = design_tokens.load_tokens()
        context["palette"] = [
            {"name": name, "value": value}
            for name, value in tokens.items()
            if design_tokens.is_primitive_color(name)
        ]
        context["contrast_rows"] = [
            {"pair": pair, "ratio": _contrast_of(tokens, pair)}
            for pair in design_tokens.CONTRAST_PAIRS
        ]
        context["font_sizes"] = _tokens_with_prefix(tokens, "font-size-")
        context["spaces"] = _tokens_with_prefix(tokens, "space-")
        context["radii"] = _tokens_with_prefix(tokens, "radius-")
        return context


def _contrast_of(tokens: dict[str, str], pair: design_tokens.ContrastPair) -> float:
    return design_tokens.contrast_ratio(
        design_tokens.resolve(tokens, pair.foreground),
        design_tokens.resolve(tokens, pair.background),
    )


def _tokens_with_prefix(tokens: dict[str, str], prefix: str) -> list[dict[str, str]]:
    return [
        {"name": name, "value": value} for name, value in tokens.items() if name.startswith(prefix)
    ]
