from typing import Any

from django.views.generic import TemplateView

from apps.web import design_tokens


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
