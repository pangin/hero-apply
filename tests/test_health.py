from unittest import mock

import pytest
from django.db import OperationalError
from django.urls import reverse


@pytest.mark.django_db
def test_healthz_returns_ok_when_database_is_reachable(client):
    response = client.get(reverse("healthz"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_returns_503_when_database_is_down(client):
    # DB에 붙지 못하는 상황을 만든다.
    # 이때 200을 주면 로드밸런서가 고장 난 서버로 요청을 계속 보낸다.
    with mock.patch("config.views.connection.cursor", side_effect=OperationalError("down")):
        response = client.get(reverse("healthz"))

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
