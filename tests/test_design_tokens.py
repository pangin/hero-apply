"""디자인 시스템의 규칙이 문서에만 있지 않고 실제 CSS에서 지켜지는지 검사한다."""

import re

import pytest
from django.conf import settings

from apps.applications.models import ApplicationStatus
from apps.web import design_tokens

CSS_DIR = settings.BASE_DIR / "static" / "css"
# 토큰을 정의하는 tokens.css를 뺀 모든 스타일 파일
STYLE_FILES = sorted(path for path in CSS_DIR.rglob("*.css") if path != design_tokens.TOKENS_PATH)

VAR_USAGE = re.compile(r"var\(--([\w-]+)")
LOCAL_DECLARATION = re.compile(r"--([\w-]+)\s*:")
HEX_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b")
COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


@pytest.fixture(scope="module")
def tokens():
    return design_tokens.load_tokens()


def read_css(path):
    return COMMENT.sub("", path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "pair", design_tokens.CONTRAST_PAIRS, ids=lambda pair: f"{pair.foreground} on {pair.background}"
)
def test_color_pair_meets_wcag_aa_contrast(tokens, pair):
    foreground = design_tokens.resolve(tokens, pair.foreground)
    background = design_tokens.resolve(tokens, pair.background)

    ratio = design_tokens.contrast_ratio(foreground, background)

    assert ratio >= pair.minimum, (
        f"{pair.usage}: {pair.foreground}({foreground}) / {pair.background}({background})의 "
        f"대비가 {ratio:.2f}:1이라 기준 {pair.minimum}:1에 못 미친다"
    )


def test_contrast_ratio_matches_known_values():
    # 계산식 자체가 틀리면 위 검사가 전부 무의미해지므로 정답을 아는 값으로 확인한다.
    assert design_tokens.contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert design_tokens.contrast_ratio("#ffffff", "#ffffff") == pytest.approx(1.0)
    # WebAIM 대비 검사기에서 4.54:1로 나오는 조합
    assert design_tokens.contrast_ratio("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)


def test_every_token_reference_points_to_a_defined_token(tokens):
    for name, value in tokens.items():
        for referenced in VAR_USAGE.findall(value):
            assert referenced in tokens, f"--{name}이 정의되지 않은 --{referenced}를 가리킨다"


def test_semantic_color_tokens_resolve_to_a_color(tokens):
    # 색 조합 목록에 오른 토큰은 대비를 계산할 수 있도록 #rrggbb 값으로 끝나야 한다.
    names = {pair.foreground for pair in design_tokens.CONTRAST_PAIRS} | {
        pair.background for pair in design_tokens.CONTRAST_PAIRS
    }
    for name in sorted(names):
        assert design_tokens.is_hex_color(design_tokens.resolve(tokens, name)), name


@pytest.mark.parametrize("path", STYLE_FILES, ids=lambda path: path.relative_to(CSS_DIR).as_posix())
def test_stylesheet_uses_only_semantic_tokens(tokens, path):
    css = read_css(path)
    local_names = set(LOCAL_DECLARATION.findall(css))

    for name in VAR_USAGE.findall(css):
        if name in local_names:
            continue
        assert name in tokens, f"{path.name}이 정의되지 않은 토큰 --{name}을 쓴다"
        assert not design_tokens.is_primitive_color(name), (
            f"{path.name}이 원시 색 토큰 --{name}을 직접 쓴다. 의미 토큰을 거쳐야 한다"
        )


@pytest.mark.parametrize("path", STYLE_FILES, ids=lambda path: path.relative_to(CSS_DIR).as_posix())
def test_stylesheet_has_no_hardcoded_colors(path):
    found = HEX_LITERAL.findall(read_css(path))

    assert not found, f"{path.name}에 토큰을 거치지 않은 색 값이 있다: {found}"


def test_style_files_are_discovered():
    # 폴더 구조가 바뀌어 검사 대상이 0개가 되면 위 검사들이 조용히 통과해 버린다.
    assert len(STYLE_FILES) >= 10


@pytest.mark.parametrize("status", ApplicationStatus.values)
def test_every_application_status_has_a_badge_style(tokens, status):
    # 상태를 새로 추가하고 뱃지 색을 빠뜨리면 그 상태만 회색으로 보인다.
    name = status.lower()
    badge_css = read_css(CSS_DIR / "components" / "badge.css")

    assert f"color-status-{name}-bg" in tokens
    assert f"color-status-{name}-text" in tokens
    assert f".badge--{name}" in badge_css
