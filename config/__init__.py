# Django가 시작될 때 Celery 앱도 함께 불러온다.
# 그래야 @shared_task로 정의한 작업이 이 앱의 설정(대기열 주소 등)을 쓴다.
from config.celery import app as celery_app

__all__ = ["celery_app"]
