from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from config.views import healthz

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    path("", include("apps.web.urls")),
]

# 개발 서버(DEBUG)에서만 올린 파일을 Django가 직접 내보낸다. 운영에서는 아무것도 추가되지 않는다.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
