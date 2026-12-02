FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# root가 아닌 계정으로 앱을 실행한다. 앱이 뚫려도 컨테이너 안에서 할 수 있는 일이 줄어든다.
RUN useradd --create-home --uid 1000 app \
    && mkdir /app \
    && chown app:app /app
WORKDIR /app

# 의존성 목록을 소스보다 먼저 복사한다. 소스만 바뀌면 패키지 설치 단계는 캐시를 그대로 쓴다.
# 기본은 운영용 목록이고, 로컬 compose는 테스트 도구가 들어 있는 requirements-dev.txt를 넘긴다.
ARG REQUIREMENTS=requirements.txt
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r ${REQUIREMENTS}

USER app
COPY --chown=app:app . .

# 정적 파일을 이미지 안에 모아 둔다. 설정을 불러오는 데 필요한 값만 빌드용으로 채우고, 실제 DB에는 접속하지 않는다.
RUN SECRET_KEY=build-only DATABASE_URL=postgres://build:build@localhost:5432/build \
    python manage.py collectstatic --noinput

# gunicorn 워커 수. 권장값은 (2 × CPU 코어) + 1이고, 1 vCPU 컨테이너를 기준으로 3으로 둔다.
# 더 큰 서버에 올릴 때는 이미지를 다시 만들지 않고 이 환경 변수만 바꾸면 된다.
ENV WEB_CONCURRENCY=3

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--access-logfile", "-"]
