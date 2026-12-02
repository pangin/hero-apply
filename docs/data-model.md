# 데이터 모델 설계

## 1. ERD

```mermaid
erDiagram
    Course ||--o{ CurriculumItem : "커리큘럼 (교육 삭제 시 함께 삭제)"
    Course ||--o{ Application : "신청 (신청이 있으면 교육 삭제 불가)"

    Course {
        bigint id PK
        varchar title "교육명"
        varchar slug UK "슬러그"
        varchar tagline "한 줄 소개"
        text description "상세 소개"
        varchar target "대상"
        varchar format "VISIT | COURSEWARE"
        varchar duration_text "수업 시간"
        varchar image "대표 이미지 경로"
        boolean is_published "공개 여부"
        smallint display_order "노출 순서"
    }
    CurriculumItem {
        bigint id PK
        bigint course_id FK
        smallint order "순서"
        varchar title "주제"
        text description "활동 설명"
    }
    Application {
        bigint id PK
        bigint course_id FK
        varchar name "이름"
        varchar email "이메일"
        varchar postal_code "우편번호"
        varchar address "주소"
        varchar address_detail "상세 주소"
        date contact_date "연락 가능 날짜"
        varchar status "RECEIVED | REVIEWING | COMPLETED"
        text admin_memo "관리자 메모"
        timestamptz privacy_agreed_at "개인정보 동의 일시"
        timestamptz reminder_sent_at "안내 메일 발송 일시"
    }
```

## 2. 테이블 정의

테이블은 교육, 커리큘럼 항목, 신청의 3개이며, 모델은 `apps/courses/models.py`와 `apps/applications/models.py`에 정의되어 있습니다. 표기 기준은 다음과 같습니다.

- 타입과 NULL 허용 여부는 실제 DB 스키마 기준입니다.
- 기본값은 DB의 `DEFAULT`가 아니라 Django 모델이 저장 시 적용하는 값입니다.
- 외래 키의 삭제 동작(CASCADE, PROTECT)도 Django가 적용합니다.
- 생략 가능한 문자열 컬럼은 NULL 대신 빈 문자열을 저장합니다.

### 2.1 교육 (`courses_course`)

| 컬럼명 | 논리명 | 타입 | NULL | 키·제약 | 기본값 | 설명 |
|---|---|---|---|---|---|---|
| id | ID | bigint | N | PK | 자동 증가 | |
| title | 교육명 | varchar(100) | N | | - | |
| slug | 슬러그 | varchar(50) | N | UK | - | URL 식별자(`/courses/ai-hero/`). 숫자 ID보다 읽기 쉽고, 교육명을 수정해도 URL이 유지됨 |
| tagline | 한 줄 소개 | varchar(200) | N | | - | 200자로 제한해 한 줄 분량 유지 |
| description | 상세 소개 | text | N | | - | |
| target | 대상 | varchar(100) | N | | - | 예: 중·고등학생 |
| format | 교육 형태 | varchar(20) | N | 선택지 | - | `VISIT`(찾아가는 교육), `COURSEWARE`(온라인 코스웨어). 값을 고정해 오타 없이 분류·필터 가능 |
| duration_text | 수업 시간 | varchar(100) | N | | - | "6교시 (2·3·4교시로 조정 가능)" 형태의 문구. 계산에 사용하지 않아 숫자로 분리하지 않음 |
| image | 대표 이미지 | varchar(100) | N | | - | 파일 경로만 저장. 실제 이미지 파일만 허용(Pillow 검증) |
| is_published | 공개 여부 | boolean | N | | false | 작성 중인 교육의 숨김 처리, 신청이 있어 삭제할 수 없는 교육의 비공개 처리에 사용 |
| display_order | 노출 순서 | smallint | N | CHECK (≥ 0) | 0 | 값이 작을수록 먼저 노출. 운영자가 지정 |
| created_at | 생성 일시 | timestamptz | N | | 자동 기록 | |
| updated_at | 수정 일시 | timestamptz | N | | 자동 기록 | |

### 2.2 커리큘럼 항목 (`courses_curriculumitem`)

| 컬럼명 | 논리명 | 타입 | NULL | 키·제약 | 기본값 | 설명 |
|---|---|---|---|---|---|---|
| id | ID | bigint | N | PK | 자동 증가 | |
| course_id | 교육 | bigint | N | FK(교육), CASCADE | - | 커리큘럼은 교육의 일부이므로 교육 삭제 시 함께 삭제 |
| order | 순서 | smallint | N | CHECK (≥ 0), UK(course_id, order) | - | 생성 순서(id)에 의존하지 않고 번호를 직접 관리해 중간 삽입과 순서 변경 가능 |
| title | 주제 | varchar(100) | N | | - | |
| description | 활동 설명 | text | N | | 빈 문자열 | 생략 가능 |

### 2.3 신청 (`applications_application`)

| 컬럼명 | 논리명 | 타입 | NULL | 키·제약 | 기본값 | 설명 |
|---|---|---|---|---|---|---|
| id | 접수 번호 | bigint | N | PK | 자동 증가 | 신청자에게 접수 번호로 안내 |
| course_id | 교육 | bigint | N | FK(교육), PROTECT | - | 신청이 있는 교육은 삭제 불가. 교육을 실수로 삭제해도 신청 데이터가 함께 삭제되지 않음 |
| name | 이름 | varchar(50) | N | | - | |
| email | 이메일 | varchar(254) | N | 조건부 UK(course_id, email) | - | 안내 메일 수신 주소 겸 중복 신청 판별 기준. 소문자로 통일해 저장(`A@x.com`과 `a@x.com`을 동일인으로 처리) |
| postal_code | 우편번호 | varchar(5) | N | 숫자 5자리(애플리케이션 검증) | - | 숫자형이면 `01234`의 앞자리 0이 사라지므로 문자열로 저장 |
| address | 주소 | varchar(200) | N | | - | 주소 검색으로 입력. 상세 주소와 분리해 지역별 집계와 우편 발송에 활용 가능 |
| address_detail | 상세 주소 | varchar(100) | N | | 빈 문자열 | 직접 입력. 생략 가능 |
| contact_date | 연락 가능 날짜 | date | N | 부분 인덱스 | - | 요구사항과 메일 발송 기준이 모두 "날짜"이므로 시각·시간대가 없는 타입 사용 |
| status | 상태 | varchar(20) | N | 선택지, 복합 인덱스 | RECEIVED | `RECEIVED`(접수), `REVIEWING`(확인중), `COMPLETED`(완료). 값만으로 의미를 알 수 있도록 문자열로 저장 |
| admin_memo | 관리자 메모 | text | N | | 빈 문자열 | 통화 결과나 특이 사항 기록용. 신청자에게는 노출하지 않음 |
| privacy_agreed_at | 개인정보 동의 일시 | timestamptz | N | | - | 동의 여부(boolean)보다 동의 시점이 증빙 자료가 됨 |
| reminder_sent_at | 안내 메일 발송 일시 | timestamptz | Y | | NULL | NULL이면 미발송. 발송 여부와 시점을 한 컬럼으로 관리해 중복 발송 방지 |
| created_at | 접수 일시 | timestamptz | N | | 자동 기록 | 목록의 정렬 기준 |
| updated_at | 수정 일시 | timestamptz | N | | 자동 기록 | |

상태 값은 3개로 고정되어 있고 코드의 동작(완료 건은 안내 메일 대상에서 제외)과 연결되어 있어, 별도 코드 테이블로 분리하지 않았습니다.

## 3. 제약 조건 및 인덱스

신청 테이블에 생성되는 제약 조건과 인덱스입니다.

```sql
-- 같은 교육에 처리 중인 신청은 이메일당 1건
CREATE UNIQUE INDEX uniq_active_application_per_course_email
    ON applications_application (course_id, email) WHERE NOT (status = 'COMPLETED');

-- 관리자 화면의 기본 조회: 상태별 최신순
CREATE INDEX app_status_recent_idx ON applications_application (status, created_at DESC);

-- 일일 메일 배치: 미발송 건을 날짜로 조회
CREATE INDEX app_unsent_reminder_date_idx
    ON applications_application (contact_date) WHERE reminder_sent_at IS NULL;
```

| 대상 | 설계 근거 |
|---|---|
| 조건부 unique 제약 | 저장 전에 기존 신청을 조회하는 방식은 거의 동시에 들어온 두 요청이 모두 "없음"을 확인하고 저장할 수 있습니다. DB 제약은 이 경우에도 1건만 허용합니다. |
| "완료가 아닌 건" 조건 | 조건이 없으면 한 번 신청한 사람은 같은 교육에 다시 신청할 수 없습니다. 처리가 끝난 뒤의 재신청은 정상적인 사용입니다. |
| 상태·접수 일시 복합 인덱스 | 관리자 화면의 기본 조회가 "상태별 최신순"이므로 해당 쿼리에 맞췄습니다. |
| 미발송 건 부분 인덱스 | 발송을 마친 행은 인덱스에서 제외되므로, 신청이 누적되어도 인덱스 크기가 작게 유지됩니다. |

커리큘럼 항목 테이블에는 한 교육 안에서 순서가 중복되지 않도록 `(course_id, order)` unique 제약을 두었습니다.

## 4. 저장 규칙

DB 제약이 아닌 애플리케이션에서 적용하는 규칙입니다.

| 규칙 | 적용 위치 | 사유 |
|---|---|---|
| 연락 가능 날짜를 변경하면 안내 메일 발송 일시를 초기화 | 모델의 저장 시점 | 변경된 날짜 기준으로 안내 메일이 다시 발송되어야 합니다. admin, API, 관리자 화면 중 어디에서 수정해도 동일하게 적용되도록 모델에 두었습니다. |
| 연락 가능 날짜는 접수 시점에 과거일 수 없음 | 신청 접수 API | "오늘"은 매일 바뀌고 지난 신청의 날짜는 자연히 과거가 되므로 DB 제약으로 둘 수 없습니다. 접수할 때 한 번만 검증합니다. |

## 5. 설계 근거

### 5.1 테이블을 3개로 분리한 이유

"무엇을 제공하는가(교육)", "그 교육이 무엇으로 구성되는가(커리큘럼)", "누가 신청했는가(신청)"는 생성·수정·삭제 시점이 서로 다릅니다. 한 테이블에 두면 교육 문구 하나를 수정할 때 신청 데이터까지 영향을 받습니다.

### 5.2 커리큘럼을 별도 테이블로 둔 이유

커리큘럼은 "순서, 주제, 설명"이 반복되는 목록입니다. 교육 테이블의 텍스트 컬럼 하나에 저장하면 순서 중복을 DB가 방지할 수 없고, 운영자가 admin에서 항목 단위로 수정할 수도 없습니다.

### 5.3 신청자 테이블을 두지 않은 이유

신청자는 로그인 없이 폼을 한 번 제출합니다. 운영자에게 필요한 것은 신청 당시 입력한 정보 그대로입니다. 신청자 단위로 정규화하면 같은 이메일에 다른 이름이나 주소가 입력되었을 때 어느 쪽을 기준으로 할지 정해야 하는 문제가 생깁니다. 회원 기능이 추가되면 그때 사용자 테이블과 연결합니다.

## 6. 제외 항목

검토했으나 포함하지 않은 항목입니다.

| 항목 | 사유 |
|---|---|
| 전화번호 | 과제가 요구한 항목만 수집합니다(개인정보 최소 수집). |
| 상태 변경 이력, 메일 발송 로그 테이블 | 현재는 수정 일시와 발송 일시로 충분합니다. 변경 주체를 추적해야 하거나 발송 실패를 별도로 관리해야 할 때 추가합니다. |
| 모집 기간 | 과제 범위에 포함되지 않습니다. 교육의 비공개 처리로 대체합니다. |
| UUID 기본 키 | 순번 ID를 그대로 사용하고 신청자에게 접수 번호로 안내합니다. 번호로 신청을 조회하는 공개 API가 없어 타인의 신청을 열람할 수 없습니다. 번호로 전체 신청 건수를 추정할 수 있다는 점은 감수했으며, 이것이 문제가 되는 서비스라면 접수 번호를 별도로 발급해야 합니다. |
