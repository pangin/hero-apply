"""특정 앱에 속하지 않는 프로젝트 공통 뷰."""

from django.db import DatabaseError, connection
from django.http import HttpRequest, JsonResponse


def healthz(request: HttpRequest) -> JsonResponse:
    """서비스가 요청을 받을 수 있는 상태인지 알려 준다.

    컨테이너 헬스체크와 로드밸런서가 호출한다. 이 서비스는 DB 없이는 어떤 요청도 처리할 수 없으므로
    프로세스가 떠 있는지만 보지 않고 DB에 실제로 쿼리를 보내 본다.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
