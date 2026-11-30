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


def read_setting_in_new_process(expression, **overrides):
    """새 프로세스에서 설정값을 읽어 온다."""
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "SECRET_KEY": "only-for-this-test",
        "DATABASE_URL": "postgres://user:password@localhost:5432/db",
        "PYTHONIOENCODING": "utf-8",
        **overrides,
    }
    code = f"import django; django.setup(); from django.conf import settings; print({expression})"
    # 실행하는 코드는 이 파일의 테스트가 적어 넣은 것뿐이다. 바깥에서 들어온 값이 아니다.
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


CACHE_AND_QUEUE = 'settings.CACHES["default"]["BACKEND"], settings.CELERY_TASK_ALWAYS_EAGER'


def test_with_redis_requests_are_counted_in_one_place_and_tasks_are_queued():
    values = read_setting_in_new_process(CACHE_AND_QUEUE, REDIS_URL="redis://redis.invalid:6379/0")

    assert values == "django.core.cache.backends.redis.RedisCache False"


def test_without_redis_everything_runs_inside_the_process():
    # 테스트와 CI가 이 방식으로 돈다. Redis가 없어도 시작할 수 있어야 한다.
    values = read_setting_in_new_process(CACHE_AND_QUEUE, REDIS_URL="")

    assert values == "django.core.cache.backends.locmem.LocMemCache True"


def test_mail_is_only_printed_unless_a_mail_server_is_configured():
    backend = read_setting_in_new_process("settings.EMAIL_BACKEND", EMAIL_URL="")

    assert backend == "django.core.mail.backends.console.EmailBackend"


def test_mail_server_address_is_read_from_one_variable():
    values = read_setting_in_new_process(
        "settings.EMAIL_BACKEND, settings.EMAIL_HOST, settings.EMAIL_PORT",
        EMAIL_URL="smtp://mail.invalid:2525",
    )

    assert values == "django.core.mail.backends.smtp.EmailBackend mail.invalid 2525"


def test_key_file_given_as_a_relative_path_is_read_from_the_project_folder():
    key_file = read_setting_in_new_process(
        "settings.GOOGLE_SERVICE_ACCOUNT_FILE",
        GOOGLE_SERVICE_ACCOUNT_FILE="credentials/google-service-account.json",
    )

    expected = settings.BASE_DIR / "credentials" / "google-service-account.json"
    assert key_file == str(expected)


def test_sheets_export_is_off_unless_configured():
    values = read_setting_in_new_process(
        "repr(settings.GOOGLE_SHEETS_SPREADSHEET_ID), repr(settings.GOOGLE_SERVICE_ACCOUNT_FILE)",
        GOOGLE_SHEETS_SPREADSHEET_ID="",
        GOOGLE_SERVICE_ACCOUNT_FILE="",
    )

    assert values == "'' ''"
