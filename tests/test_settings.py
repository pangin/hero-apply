"""위험한 설정 조합으로는 서버가 시작되지 않는지 확인한다."""

import os
import subprocess
import sys

from django.conf import settings

DEVELOPMENT_KEY = "django-insecure-dev-only-not-for-production"


def load_settings_in_new_process(**overrides):
    """새 프로세스에서 설정을 불러와 본다. 설정은 프로세스가 시작될 때 한 번만 읽히기 때문이다."""
    env = {
        **os.environ,
        "DATABASE_URL": "postgres://user:password@localhost:5432/db",
        "PYTHONIOENCODING": "utf-8",
        **overrides,
    }
    return subprocess.run(
        [sys.executable, "manage.py", "check"],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_development_secret_key_is_rejected_in_production_mode():
    result = load_settings_in_new_process(SECRET_KEY=DEVELOPMENT_KEY, DEBUG="false")

    assert result.returncode != 0
    assert "개발용 SECRET_KEY" in result.stderr


def test_development_secret_key_is_allowed_in_debug_mode():
    result = load_settings_in_new_process(SECRET_KEY=DEVELOPMENT_KEY, DEBUG="true")

    assert result.returncode == 0, result.stderr


def test_other_secret_key_starts_in_production_mode():
    result = load_settings_in_new_process(SECRET_KEY="any-value-set-by-the-operator", DEBUG="false")

    assert result.returncode == 0, result.stderr
