"""Celery 앱.

메일 발송처럼 요청 처리와 분리해야 하는 일은 worker가 맡고, 매일 정해진 시각에 해야 하는 일은
beat가 대기열에 넣는다. 둘 다 이 앱을 불러 시작한다.

    celery -A config worker
    celery -A config beat
"""

import os

from celery import Celery

# worker와 beat는 manage.py를 거치지 않고 시작하므로, 설정 모듈의 위치를 여기서 알려 준다.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
# Django 설정에서 CELERY_로 시작하는 값을 읽는다. 설정을 한 파일에서 관리하기 위해서다.
app.config_from_object("django.conf:settings", namespace="CELERY")
# 설치된 앱마다 tasks.py를 찾아 작업을 등록한다.
app.autodiscover_tasks()
