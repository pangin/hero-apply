# AWS 배포 계획

## 1. 시스템 구성도

이 프로젝트를 AWS에 배포할 경우의 구성안입니다. 신청이 하루 수십 건 수준일 때를 기준으로, 로컬의 Docker Compose 구성을 EC2 한 대에 그대로 올리고 데이터베이스만 RDS로 분리합니다. 사용량이 늘어날 때의 구성은 [8. 한계 및 확장](#8-한계-및-확장)에 정리했습니다.

```mermaid
flowchart LR
    user["방문자, 운영자"]

    subgraph ec2["EC2 1대 (Docker Compose)"]
        caddy["Caddy<br>HTTPS"]
        web["web<br>gunicorn"]
        worker["worker<br>Celery worker"]
        beat["beat<br>Celery beat"]
        redis[("Redis<br>작업 큐, 캐시")]
        media[("업로드 이미지<br>EBS 볼륨")]
    end

    rds[("RDS<br>PostgreSQL")]
    ses["Amazon SES"]
    sheets["Google Sheets API"]

    user -->|HTTPS| caddy
    caddy --> web
    web --> redis
    worker --> redis
    beat --> redis
    web --> media
    web --> rds
    worker --> rds
    worker -->|SMTP| ses
    web -->|HTTPS| sheets
```

로컬 구성에서 `db` 컨테이너는 RDS로, Mailpit은 SES로 바뀌고, HTTPS를 처리하는 Caddy가 추가됩니다. web, worker, beat, Redis는 로컬과 같은 이미지로 실행합니다.

## 2. 구성 요소별 AWS 서비스

### 2.1 서비스 선정

| 구성 요소 | AWS 서비스 | 선정 이유 |
|---|---|---|
| web, worker, beat | EC2 1대 + Docker Compose | 로컬과 같은 이미지와 Compose 구성을 그대로 사용합니다. 인스턴스 크기는 [2.2 서버 크기](#22-서버-크기)의 측정 결과로 정했습니다. |
| HTTPS | Caddy 컨테이너 (같은 EC2) | 인증서(Let's Encrypt)를 자동으로 발급·갱신하고 HTTP 요청을 HTTPS로 리디렉션합니다. 로드 밸런서 비용이 들지 않습니다. |
| Redis | Redis 컨테이너 (같은 EC2) | 작업 큐와 요청 횟수 제한용 캐시로, 유실되어도 무방한 데이터입니다. |
| PostgreSQL | RDS for PostgreSQL | 신청 데이터는 유실되면 안 되므로 백업과 패치를 관리형 서비스에 맡깁니다. |
| 업로드 이미지 | EC2의 EBS 볼륨 | 서버가 한 대이므로 디스크에 저장해도 됩니다. 코드 변경이 필요 없으며, EBS 스냅샷으로 백업합니다. |
| 메일 발송 | Amazon SES (SMTP) | `EMAIL_URL`만 변경하면 됩니다. |
| 도메인 | Route 53, 탄력적 IP | 도메인을 EC2의 고정 IP에 연결합니다. |
| 비밀 값 | 서버의 `.env` 파일 | 서버가 한 대이므로 접근 권한을 제한한 파일로 관리합니다. |
| 로그 | CloudWatch Logs | Docker 로그 드라이버로 컨테이너 로그를 전송해, 서버에 접속하지 않고 확인하고 알람을 설정합니다. |

### 2.2 서버 크기

로컬에서 운영 설정(DEBUG 꺼짐, gunicorn 프로세스 3개)으로 컨테이너를 띄우고, web 컨테이너의 CPU를 2개로 제한한 상태에서 부하를 주어 측정했습니다.

| 항목 | 내용 |
|---|---|
| 이미지 | 운영용 의존성만 설치한 이미지 |
| 부하 | 동시 클라이언트 10개가 60초 동안 GET 요청 반복(교육 소개, 신청, 교육 상세, 교육 목록 API, 상태 확인) |
| 결과 | 요청 19,318건, 오류 0건, 초당 322건, 응답 시간 중앙값 31ms, 95%가 39ms 이내 |

| 컨테이너 | 최대 메모리 | 부하 중 최대 CPU |
|---|---|---|
| web (gunicorn 3개) | 238MiB | 189% (CPU 2개 기준 200%) |
| worker | 159MiB | 0.1% |
| beat | 86MiB | 0% |
| Redis | 16MiB | 2% |
| 합계 | 약 500MiB | |

컨테이너 메모리 합계는 최대 약 500MiB였습니다. 여기에 측정하지 않은 OS, Docker, Caddy와 서버에서 이미지를 빌드할 때 필요한 여유를 더해 메모리 2GiB, vCPU 2개 인스턴스(예: t3.small)로 정했습니다. 메모리 1GiB 인스턴스는 여유가 크지 않습니다. 처리량은 CPU 2개로도 초당 300건을 넘어, 하루 수십 건의 신청에는 충분합니다.

로컬 PC(Docker Desktop)에서 잰 값이므로 EC2에서의 처리량은 이보다 낮을 수 있습니다. 신청 접수(POST)는 데이터와 메일이 생기므로 부하에 넣지 않았고, worker와 beat는 이 부하와 관계가 없어 대기 상태의 값입니다.

## 3. 로컬 구성과 달라지는 점

| 항목 | 로컬 (`docker-compose.yml`) | 운영 |
|---|---|---|
| 웹 서버 | Django 개발 서버(`runserver`) | gunicorn (이미지의 기본 실행 명령) |
| 의존성 | 테스트 도구 포함(`requirements-dev.txt`) | 운영용 의존성만(`requirements.txt`, 이미지 빌드 기본값) |
| DB | `db` 컨테이너 | RDS |
| 메일 | Mailpit (외부로 발송하지 않음) | SES |
| HTTPS | 없음 | Caddy 컨테이너 |
| 시작 시 작업 | 마이그레이션, 예시 데이터, 개발용 관리자 계정 생성 | 없음. 마이그레이션은 배포 절차에서 실행하며, 예시 데이터와 개발용 계정은 만들지 않음 |
| 소스 코드 | 소스 폴더를 컨테이너에 연결 | 이미지에 포함된 코드만 사용 |
| 설정값 | compose 파일에 적힌 개발용 값 | 서버의 `.env` 파일 |
| 업로드 이미지 | 소스 폴더 아래 `media/` | EBS의 Docker 볼륨 |

이 차이를 반영한 운영용 compose 파일이 필요합니다([7. 배포 전 보완 사항](#7-배포-전-보완-사항)).

## 4. 환경 변수

서버의 `.env` 파일에 다음 값을 설정합니다. 파일은 운영자만 읽을 수 있도록 권한을 제한합니다.

| 변수 | 운영 값 | 비고 |
|---|---|---|
| `SECRET_KEY` | 임의의 긴 문자열 | `django-insecure-`로 시작하는 개발용 값은 운영 모드에서 실행이 거부됩니다. |
| `DEBUG` | `false` | 기본값이 `false`이므로 생략할 수 있습니다. |
| `ALLOWED_HOSTS` | 서비스 도메인 | |
| `CSRF_TRUSTED_ORIGINS` | `https://서비스 도메인` | |
| `DATABASE_URL` | RDS 주소 | |
| `REDIS_URL` | `redis://redis:6379/0` | 같은 서버의 Redis 컨테이너 |
| `EMAIL_URL` | `smtp+tls://사용자:비밀번호@email-smtp.리전.amazonaws.com:587` | SES의 SMTP 자격 증명 |
| `DEFAULT_FROM_EMAIL` | SES에서 인증한 도메인의 주소 | |
| `NUM_PROXIES` | `1` | Caddy 뒤에서 요청자의 IP를 올바르게 식별하기 위한 값입니다. 0이면 모든 요청이 Caddy의 IP로 인식되어 요청 횟수 제한이 일괄 적용됩니다. |
| `WEB_CONCURRENCY` | vCPU 수에 맞춰 설정 | 기본값 3 |
| `GOOGLE_SHEETS_SPREADSHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE` | 내보내기 기능을 사용할 때만 설정 | 키 파일은 서버의 `credentials/`에 두고 컨테이너에 연결 |

## 5. 배포 절차

아래 명령의 `docker-compose.prod.yml`은 [7. 배포 전 보완 사항](#7-배포-전-보완-사항)에서 작성할 운영용 compose 파일입니다.

### 5.1 최초 배포

1. RDS PostgreSQL 인스턴스를 생성하고, EC2의 보안 그룹에서 오는 5432 포트 접속만 허용합니다.
2. EC2 인스턴스를 생성해 Docker를 설치하고 탄력적 IP를 연결합니다. 보안 그룹은 80·443 포트만 외부에 열고, SSH는 운영자 IP에서만 허용합니다.
3. Route 53에서 도메인을 탄력적 IP에 연결합니다.
4. SES에서 발신 도메인을 인증하고(SPF, DKIM) 샌드박스 해제를 요청합니다.
5. 서버에 저장소를 내려받고 `.env`를 작성합니다.
6. 이미지를 빌드하고 마이그레이션을 실행합니다.

   ```bash
   docker compose -f docker-compose.prod.yml build
   docker compose -f docker-compose.prod.yml run --rm web python manage.py migrate
   ```

7. 서비스를 시작합니다.

   ```bash
   docker compose -f docker-compose.prod.yml up -d
   ```

8. 관리자 계정을 만들고, Django admin에서 교육 정보를 등록합니다.

   ```bash
   docker compose -f docker-compose.prod.yml run --rm web python manage.py createsuperuser
   ```

9. `https://서비스 도메인/healthz/`가 200을 반환하는지 확인합니다.

### 5.2 업데이트

1. 마이그레이션이 포함된 업데이트라면 RDS의 수동 스냅샷을 먼저 생성합니다.
2. 서버에서 새 버전을 내려받고(`git pull`) 이미지를 다시 빌드합니다.
3. 마이그레이션을 실행합니다.
4. `docker compose -f docker-compose.prod.yml up -d`로 컨테이너를 교체합니다. 교체하는 동안 수 초간 접속이 끊길 수 있습니다.
5. `/healthz/`를 확인합니다.

문제가 생기면 이전 버전 태그로 되돌려 다시 빌드·실행합니다. 마이그레이션까지 되돌려야 하면 1에서 생성한 스냅샷으로 복구합니다.

## 6. 운영

### 6.1 백업

| 대상 | 방법 |
|---|---|
| DB | RDS 자동 백업(보존 기간 7일), 업데이트 전 수동 스냅샷 |
| 업로드 이미지 | Data Lifecycle Manager로 EBS 스냅샷을 매일 생성 |
| Redis | 백업하지 않음(작업 큐와 캐시) |
| `.env` | 서버 밖(비밀번호 관리자 등)에 사본 보관 |

### 6.2 모니터링

| 대상 | 확인 항목 |
|---|---|
| 서비스 | Route 53 상태 확인으로 `/healthz/`를 30초마다 확인하고, 실패하면 알람(SNS 메일) 발송. DB에 연결하지 못할 때도 503을 반환하므로 함께 감지됨 |
| EC2 | CPU 사용률, 상태 확인(status check), 디스크 사용량(CloudWatch 에이전트 설치 필요) |
| RDS | CPU 사용률, 연결 수, 남은 저장 공간 |
| 메일 | 메일 발송·작업 큐 등록 실패 로그에 CloudWatch 지표 필터를 걸어 알람 설정. 매일 아침 "안내 메일: N건 보냄" 로그가 남지 않으면 beat 중단으로 판단 |

### 6.3 장애 대응

| 상황 | 영향 | 조치 |
|---|---|---|
| 컨테이너 중단 | 해당 기능 중단 | 재시작 정책(`restart: unless-stopped`)으로 자동 재시작 |
| Redis 중단 | 신청 접수는 계속됨. 요청 횟수 제한이 동작하지 않고, 그동안의 접수 확인 메일은 발송되지 않음 | Redis 컨테이너 재시작. worker는 자동으로 다시 연결됨 |
| SES 장애 | 메일 발송 지연 | 접수 확인 메일은 worker가 30분에 걸쳐 5회 재시도하고, 안내 메일은 다음 실행에서 다시 발송 |
| beat 중단 | 안내 메일 미발송 | `send_contact_reminders` 명령으로 수동 발송. 하루가 지나도 당일 대상은 다음 실행이 이어서 처리 |
| RDS 장애 | 서비스 불가(`/healthz/` 503) | RDS 상태 확인. 필요하면 스냅샷에서 복구 |
| EC2 장애 | 서비스 전체 중단 | 인스턴스 재시작. 복구되지 않으면 새 인스턴스에 같은 절차로 배포하고 EBS 스냅샷에서 업로드 이미지 복원 |

### 6.4 정기 작업

| 작업 | 주기 | 방법 |
|---|---|---|
| 연락 안내 메일 발송 | 매일 09:00 | beat가 자동 실행 |
| DB 백업 | 매일 | RDS 자동 백업 |
| 업로드 이미지 백업 | 매일 | EBS 스냅샷 |
| 의존성 취약점 확인 | 매주 월요일 | CI의 정기 실행(pip-audit) |
| 서버 보안 업데이트 | 매주 | OS 패키지와 Docker 이미지(Redis, Caddy) 업데이트 |

## 7. 배포 전 보완 사항

| 항목 | 보완 내용 |
|---|---|
| 운영용 compose 파일 | `docker-compose.prod.yml` 작성. db·mailpit과 소스 연결 제외, Caddy 추가, 재시작 정책, 업로드 이미지 볼륨, 로그 드라이버 설정 |
| Caddy 설정 | 도메인과 `reverse_proxy web:8000`을 지정한 Caddyfile 작성 |
| HSTS | HTTPS로만 서비스되는 것을 확인한 뒤 `SECURE_HSTS_SECONDS` 설정 |
| SES | 발신 도메인 인증, 샌드박스 해제 |
| 개인정보 보유 기간 | 보유 기간이 지난 신청을 삭제하는 정기 작업 추가 |

## 8. 한계 및 확장

- 서버가 한 대이므로 업데이트 중 수 초간 접속이 끊길 수 있고, 서버 장애 시 서비스 전체가 중단됩니다.
- 사용량이 늘어 서버 한 대로 부족해지면 아래와 같이 관리형 서비스로 옮깁니다. 이미지와 환경 변수가 같으므로, 애플리케이션 변경은 업로드 이미지 저장소와 서비스 계정 키 전달 방식 정도입니다.

| 구성 요소 | 현재 | 확장 시 |
|---|---|---|
| web, worker, beat | EC2 1대의 Docker Compose | ECS Fargate 서비스. web 앞에 ALB를 두고 web과 worker는 따로 늘리며, beat는 1개만 실행 |
| HTTPS | Caddy | ALB와 ACM 인증서 |
| Redis | EC2의 컨테이너 | ElastiCache |
| 업로드 이미지 | EBS 볼륨 | S3 (`django-storages` 설정 추가 필요) |
| 비밀 값 | 서버의 `.env` 파일 | Secrets Manager |

확장 구성에서는 컨테이너를 프라이빗 서브넷에 두므로, SES와 Google Sheets API로 나가기 위한 NAT 게이트웨이가 필요합니다. NAT 게이트웨이와 ALB는 사용량과 관계없이 고정 비용이 발생하므로, 서버 한 대로 감당할 수 있는 동안은 현재 구성을 유지합니다.
