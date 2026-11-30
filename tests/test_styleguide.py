import re

from django.contrib.staticfiles import finders
from django.urls import reverse

from apps.web import design_tokens

STATIC_REFERENCE = re.compile(r'(?:href|src)="/static/([^"]+)"')


def test_styleguide_renders(client):
    response = client.get(reverse("styleguide"))

    assert response.status_code == 200
    assert "스타일가이드" in response.content.decode()


def test_styleguide_shows_every_palette_token(client):
    html = client.get(reverse("styleguide")).content.decode()

    palette = [
        name for name in design_tokens.load_tokens() if design_tokens.is_primitive_color(name)
    ]
    assert palette
    for name in palette:
        assert f"--{name}" in html


def test_every_static_file_linked_from_the_page_exists(client):
    # 템플릿에 적은 CSS·JS 경로가 틀리면 화면은 뜨지만 스타일이 빠진 채로 보인다.
    html = client.get(reverse("styleguide")).content.decode()

    linked = STATIC_REFERENCE.findall(html)
    assert len(linked) >= 12
    for path in linked:
        assert finders.find(path), f"{path} 파일이 없다"


def test_field_component_links_label_hint_and_error_to_the_input(client):
    html = client.get(reverse("styleguide")).content.decode()

    assert '<label class="field__label" for="sg-email">' in html
    assert 'aria-describedby="sg-email-hint sg-email-error"' in html
    assert 'aria-invalid="true"' in html
    # 오류가 있는 필드는 문구가 보이고, 없는 필드의 오류 자리는 숨겨져 있어야 한다.
    assert 'id="sg-email-error">이메일 주소 형식이 올바르지 않습니다.</p>' in html
    assert '<p class="field__error" id="sg-name-error" hidden></p>' in html
