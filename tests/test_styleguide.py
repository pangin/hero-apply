from django.urls import reverse

from apps.web import design_tokens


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


def test_field_component_links_label_hint_and_error_to_the_input(client):
    html = client.get(reverse("styleguide")).content.decode()

    assert '<label class="field__label" for="sg-email">' in html
    assert 'aria-describedby="sg-email-hint sg-email-error"' in html
    assert 'aria-invalid="true"' in html
    # 오류가 있는 필드는 문구가 보이고, 없는 필드의 오류 자리는 숨겨져 있어야 한다.
    assert 'id="sg-email-error">이메일 주소 형식이 올바르지 않습니다.</p>' in html
    assert '<p class="field__error" id="sg-name-error" hidden></p>' in html
