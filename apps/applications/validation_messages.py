"""신청자에게 보여 주는 안내 문장.

API의 오류 응답과 신청 화면의 입력 검사가 같은 문장을 쓰도록 한 곳에 모았다.
화면은 FORM_MESSAGES를 받아서 쓰므로, 문장을 고칠 때는 이 파일만 고치면 된다.
"""

COURSE_REQUIRED = "교육을 선택해 주세요."
COURSE_UNAVAILABLE = "신청할 수 없는 교육입니다. 교육을 다시 선택해 주세요."
NAME_REQUIRED = "이름을 입력해 주세요."
EMAIL_REQUIRED = "이메일을 입력해 주세요."
EMAIL_INVALID = "이메일 주소 형식이 올바르지 않습니다."
POSTAL_CODE_REQUIRED = "우편번호를 입력해 주세요."
POSTAL_CODE_INVALID = "우편번호는 숫자 5자리입니다."
ADDRESS_REQUIRED = "주소를 입력해 주세요."
CONTACT_DATE_REQUIRED = "연락 가능 날짜를 선택해 주세요."
CONTACT_DATE_IN_PAST = "연락 가능 날짜는 오늘이거나 그 이후여야 합니다."
AGREEMENT_REQUIRED = "개인정보 수집·이용에 동의해야 신청할 수 있습니다."
DUPLICATE_APPLICATION = "이 교육에는 이미 접수되어 처리 중인 신청이 있습니다."

# 신청 화면이 서버로 보내기 전에 입력을 검사할 때 쓰는 문장.
# 칸 이름별로, 비어 있을 때(required)와 형식이나 범위가 맞지 않을 때(invalid)로 나눈다.
FORM_MESSAGES = {
    "course": {"required": COURSE_REQUIRED},
    "name": {"required": NAME_REQUIRED},
    "email": {"required": EMAIL_REQUIRED, "invalid": EMAIL_INVALID},
    "postal_code": {"required": POSTAL_CODE_REQUIRED, "invalid": POSTAL_CODE_INVALID},
    "address": {"required": ADDRESS_REQUIRED},
    "contact_date": {"required": CONTACT_DATE_REQUIRED, "invalid": CONTACT_DATE_IN_PAST},
    "privacy_agreed": {"required": AGREEMENT_REQUIRED},
}
