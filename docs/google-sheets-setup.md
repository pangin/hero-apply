# Google 스프레드시트 연동 가이드

## 1. 사전 준비

신청 목록을 Google 스프레드시트로 내보내는 기능은 선택 기능입니다. 설정하지 않아도 나머지 기능은 정상 동작하며, 이 경우 관리자 화면의 "시트로 내보내기" 버튼을 누르면 미설정 안내가 표시됩니다. 설정에는 약 10분이 소요되고 비용은 발생하지 않습니다.

- Google 계정 (조직 계정에서 키 생성이 제한된 경우 개인 계정)
- `docker compose up`으로 실행 중인 이 프로젝트

## 2. 설정 절차

### 2.1 Google Cloud 프로젝트 생성

1. https://console.cloud.google.com/projectcreate 에 접속합니다.
2. 프로젝트 이름을 입력하고(예: `hero-apply`) 생성합니다.
3. 화면 상단의 프로젝트 선택 상자에서 방금 생성한 프로젝트가 선택되어 있는지 확인합니다. 이후 단계는 모두 이 프로젝트에서 진행합니다.

### 2.2 Google Sheets API 사용 설정

1. https://console.cloud.google.com/apis/library/sheets.googleapis.com 에 접속합니다.
2. "사용"을 클릭합니다.

Google Drive API는 사용 설정하지 않아도 됩니다. 스프레드시트를 이름이 아닌 ID로 열기 때문입니다.

### 2.3 서비스 계정 생성

1. https://console.cloud.google.com/iam-admin/serviceaccounts 에 접속합니다.
2. "서비스 계정 만들기"를 클릭하고 이름을 입력합니다(예: `hero-apply-sheets`).
3. 역할 선택 단계는 건너뜁니다. 이 계정은 프로젝트의 리소스를 사용하지 않고, 공유받은 스프레드시트에만 접근합니다.
4. 생성된 서비스 계정의 이메일 주소를 기록해 둡니다. `hero-apply-sheets@프로젝트ID.iam.gserviceaccount.com` 형식입니다.

### 2.4 키 파일 발급

1. 서비스 계정 목록에서 방금 생성한 계정을 클릭합니다.
2. "키" 탭 → "키 추가" → "새 키 만들기" → 유형 "JSON" → "만들기" 순으로 진행합니다.
3. 내려받은 JSON 파일을 프로젝트 폴더의 `credentials/google-service-account.json`으로 옮깁니다. `credentials` 폴더가 없으면 생성합니다.

키 파일은 비밀번호와 같은 수준으로 관리해야 합니다. `credentials/` 폴더는 Git(`.gitignore`)과 Docker 이미지(`.dockerignore`)에 포함되지 않도록 설정되어 있습니다.

회사나 학교의 Google 조직 계정은 조직 정책으로 키 생성이 제한될 수 있습니다. 이 경우 개인 Google 계정으로 프로젝트를 생성하면 됩니다.

### 2.5 스프레드시트 생성 및 공유

1. https://sheets.new 에서 새 스프레드시트를 생성합니다.
2. 오른쪽 상단의 "공유"를 클릭하고, 2.3에서 기록한 서비스 계정 이메일을 입력한 뒤 권한을 "편집자"로 선택합니다. 알림 보내기는 해제해도 됩니다.
3. 주소에서 스프레드시트 ID를 복사합니다. `https://docs.google.com/spreadsheets/d/여기가_ID/edit`에서 `/d/`와 `/edit` 사이의 문자열입니다.

### 2.6 환경 변수 설정

프로젝트 폴더에 `.env` 파일을 생성하고(이미 있으면 추가하고) 아래 두 줄을 입력합니다.

```
GOOGLE_SHEETS_SPREADSHEET_ID=2.5에서 복사한 ID
GOOGLE_SERVICE_ACCOUNT_FILE=credentials/google-service-account.json
```

컨테이너를 다시 실행해 값을 반영합니다.

```bash
docker compose up -d
```

### 2.7 명령줄로 설정하는 방법 (2.1~2.4 대체)

Google Cloud CLI(`gcloud`)가 설치되어 있으면 2.1~2.4를 아래 명령으로 대체할 수 있습니다. 이 저장소의 내보내기 기능은 이 방법으로 생성한 서비스 계정으로 확인했습니다. `프로젝트ID`는 전 세계에서 유일한 값이어야 합니다.

```bash
gcloud auth login
gcloud projects create 프로젝트ID
gcloud services enable sheets.googleapis.com --project 프로젝트ID
gcloud iam service-accounts create hero-apply-sheets --project 프로젝트ID
gcloud iam service-accounts keys create credentials/google-service-account.json --iam-account hero-apply-sheets@프로젝트ID.iam.gserviceaccount.com
```

## 3. 동작 확인

```bash
docker compose exec web python manage.py export_applications
```

`신청 6건을 내보냈습니다: https://docs.google.com/spreadsheets/d/...`가 출력되면 정상입니다. 관리자 화면(http://localhost:8000/manage/)의 "시트로 내보내기" 버튼도 같은 동작을 수행합니다.

## 4. 동작 방식

### 4.1 처리 방식

| 항목 | 내용 |
|---|---|
| 인증 | 서버는 서비스 계정으로 Google Sheets API를 호출합니다. 서비스 계정은 사람이 아닌 프로그램이 사용하는 Google 계정입니다. |
| 접근 범위 | 서비스 계정은 자신에게 공유된 스프레드시트에만 기록할 수 있습니다. 따라서 내보낼 스프레드시트를 서비스 계정 이메일에 "편집자"로 공유합니다. |
| 스프레드시트 생성 | 서비스 계정은 스프레드시트를 직접 생성할 수 없습니다. Drive 저장 공간이 없어 파일을 소유할 수 없으며, 생성을 시도하면 Google이 거절합니다(Drive API를 사용 설정해도 동일). 스프레드시트는 사람 계정으로 생성해 공유합니다. |
| 기록 방식 | 내보내기를 실행하면 스프레드시트의 `신청목록` 시트를 현재 DB 내용으로 전체 교체합니다. 시트가 없으면 생성하며, 같은 스프레드시트의 다른 시트는 변경하지 않습니다. |
| 원본 데이터 | 원본은 DB입니다. 시트에서 수정한 내용은 다음 내보내기 때 덮어쓰이며 DB에 반영되지 않습니다. |

### 4.2 내보내기 항목

`신청목록` 시트에 머리글 1행과 신청별 1행이 최신순으로 기록됩니다.

접수 번호, 접수 시각, 교육, 이름, 이메일, 우편번호, 주소, 상세 주소, 연락 가능 날짜, 상태, 관리자 메모, 안내 메일 발송 시각

값은 입력된 문자열 그대로 저장됩니다. 신청자가 이름 항목에 `=`로 시작하는 값을 입력해도 시트가 수식으로 계산하지 않습니다.

## 5. 문제 해결

| 화면 또는 명령에 표시되는 문구 | 확인 사항 |
|---|---|
| 내보내기가 설정되어 있지 않습니다 | `.env`에 두 값이 모두 있는지, 입력 후 `docker compose up -d`를 실행했는지 |
| 서비스 계정 키 파일을 찾을 수 없습니다 | 파일이 `credentials/google-service-account.json`에 있는지, `.env`의 경로와 일치하는지 |
| 스프레드시트를 찾을 수 없습니다 | ID를 주소의 `/d/`와 `/edit` 사이에서 정확히 복사했는지 |
| Google이 접근을 거절했습니다 | 스프레드시트를 서비스 계정 이메일에 "편집자"로 공유했는지(2.5), Google Sheets API를 사용 설정했는지(2.2) |
| 서비스 계정 키로 인증하지 못했습니다 | 키 파일이 온전한 JSON인지. 콘솔에서 키를 삭제했다면 새로 발급해야 함 |
| Google 스프레드시트에 쓰지 못했습니다 | 잠시 후 다시 시도. 계속되면 `docker compose logs web`에서 상세 원인 확인 |

## 6. 보안 유의 사항

- 시트에는 이름, 이메일, 주소가 기록됩니다. 스프레드시트의 공유 범위는 운영자로 제한하고, "링크가 있는 모든 사용자"로 공개하지 않습니다.
- 키 파일이 외부에 유출된 경우 Google Cloud 콘솔의 서비스 계정 "키" 탭에서 해당 키를 삭제합니다. 삭제한 키로는 더 이상 접근할 수 없습니다.
- 서비스 계정에는 이 스프레드시트 하나만 공유합니다. 공유받지 않은 문서에는 접근할 수 없습니다.
