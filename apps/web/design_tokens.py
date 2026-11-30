"""디자인 토큰(static/css/tokens.css)을 읽고 명도 대비를 계산한다.

스타일가이드 화면과 토큰 검사 테스트가 함께 쓴다. 둘 다 CSS 파일을 직접 읽으므로
화면에 보이는 값과 테스트가 검사하는 값이 실제 스타일과 어긋날 수 없다.
"""

import re
from dataclasses import dataclass

from django.conf import settings

TOKENS_PATH = settings.BASE_DIR / "static" / "css" / "tokens.css"

# WCAG 2.2 AA 기준. 본문 글자는 4.5:1, 입력 칸 경계나 포커스 테두리 같은 UI 요소는 3:1.
AA_TEXT = 4.5
AA_UI = 3.0

_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_DECLARATION = re.compile(r"--([\w-]+)\s*:\s*([^;]+);")
_REFERENCE = re.compile(r"^var\(--([\w-]+)\)$")
_PRIMITIVE_COLOR = re.compile(r"^(purple|gray|blue|amber|green|red)-\d+$")
_HEX_COLOR = re.compile(r"^#[0-9a-f]{6}$")


@dataclass(frozen=True)
class ContrastPair:
    """함께 쓰이는 전경색과 배경색, 그리고 넘어야 하는 최소 대비."""

    foreground: str
    background: str
    minimum: float
    usage: str


# 실제 화면에서 겹쳐 쓰는 조합만 적는다. 컴포넌트에 새 색 조합을 쓰면 여기에도 추가한다.
CONTRAST_PAIRS = [
    ContrastPair("color-text", "color-bg", AA_TEXT, "본문"),
    ContrastPair("color-text", "color-bg-subtle", AA_TEXT, "옅은 배경 구역의 본문"),
    ContrastPair("color-text", "color-primary-subtle", AA_TEXT, "교육 소개 첫 화면의 본문"),
    ContrastPair("color-text-muted", "color-bg", AA_TEXT, "보조 설명, 입력 예시"),
    ContrastPair("color-text-muted", "color-bg-subtle", AA_TEXT, "표 머리글, 바닥글"),
    ContrastPair("color-text-muted", "color-bg-muted", AA_TEXT, "탭의 건수"),
    ContrastPair("color-primary", "color-bg", AA_TEXT, "링크, 보조 버튼 글자"),
    ContrastPair("color-primary-hover", "color-primary-subtle", AA_TEXT, "보조 버튼에 올렸을 때"),
    ContrastPair("color-primary-text", "color-primary-subtle", AA_TEXT, "타임라인 번호"),
    ContrastPair("color-text-on-primary", "color-primary", AA_TEXT, "주요 버튼"),
    ContrastPair("color-text-on-primary", "color-primary-hover", AA_TEXT, "주요 버튼에 올렸을 때"),
    ContrastPair("color-text-on-primary", "color-primary-active", AA_TEXT, "주요 버튼을 누를 때"),
    ContrastPair("color-text-on-primary", "color-danger", AA_TEXT, "삭제 버튼"),
    ContrastPair("color-text-on-primary", "color-danger-hover", AA_TEXT, "삭제 버튼에 올렸을 때"),
    ContrastPair("color-danger", "color-bg", AA_TEXT, "입력 오류 문구"),
    ContrastPair("color-danger-text", "color-danger-bg", AA_TEXT, "오류 알림"),
    ContrastPair("color-info-text", "color-info-bg", AA_TEXT, "안내 알림"),
    ContrastPair("color-success-text", "color-success-bg", AA_TEXT, "성공 알림"),
    ContrastPair("color-status-received-text", "color-status-received-bg", AA_TEXT, "접수 뱃지"),
    ContrastPair(
        "color-status-reviewing-text", "color-status-reviewing-bg", AA_TEXT, "확인중 뱃지"
    ),
    ContrastPair("color-status-completed-text", "color-status-completed-bg", AA_TEXT, "완료 뱃지"),
    ContrastPair("color-status-neutral-text", "color-status-neutral-bg", AA_TEXT, "기본 뱃지"),
    ContrastPair("color-border-control", "color-bg", AA_UI, "입력 칸 경계"),
    ContrastPair("color-focus-ring", "color-bg", AA_UI, "포커스 테두리"),
]


def load_tokens() -> dict[str, str]:
    """tokens.css에 선언된 변수를 {이름: 값}으로 돌려준다. 이름에서 앞의 `--`는 뺀다."""
    css = _COMMENT.sub("", TOKENS_PATH.read_text(encoding="utf-8"))
    return {name: " ".join(value.split()) for name, value in _DECLARATION.findall(css)}


def resolve(tokens: dict[str, str], name: str) -> str:
    """`var(--다른-토큰)`으로 이어진 참조를 끝까지 따라가 실제 값을 돌려준다."""
    value = tokens[name]
    while reference := _REFERENCE.match(value):
        value = tokens[reference.group(1)]
    return value


def is_primitive_color(name: str) -> bool:
    """`purple-600`처럼 팔레트에 속한 원시 색 토큰인지 알려 준다."""
    return _PRIMITIVE_COLOR.match(name) is not None


def is_hex_color(value: str) -> bool:
    return _HEX_COLOR.match(value) is not None


def contrast_ratio(foreground: str, background: str) -> float:
    """두 색(#rrggbb)의 명도 대비를 WCAG 공식으로 계산한다. 1(같은 색)부터 21(흑백)까지 나온다."""
    lighter, darker = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)), reverse=True
    )
    # 0.05는 공식에 들어 있는 값으로, 완전한 검정에서도 분모가 0이 되지 않게 한다.
    return (lighter + 0.05) / (darker + 0.05)


def _relative_luminance(hex_color: str) -> float:
    """사람 눈이 느끼는 밝기. 0.2126·0.7152·0.0722는 빨강·초록·파랑에 대한 WCAG의 가중치다."""
    red, green, blue = (_linearize(int(hex_color[i : i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _linearize(channel: float) -> float:
    """sRGB 값(0~1)을 실제 빛의 세기에 비례하는 값으로 바꾼다. 상수는 sRGB 표준에 정해져 있다."""
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4
