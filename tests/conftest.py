import pytest


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """테스트에서는 해시가 붙지 않은 정적 파일 경로를 쓴다.

    운영용 저장소는 collectstatic이 만든 파일 목록(manifest)에 있는 파일만 찾을 수 있다.
    테스트는 collectstatic 없이 돌기 때문에, 화면을 그리는 테스트가 그 목록에 의존하지 않도록
    Django 기본 저장소로 바꾼다.
    """
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
