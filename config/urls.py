from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

from apps.applications.views import ApplicationViewSet
from apps.courses.views import CourseViewSet
from config.views import healthz

router = SimpleRouter()
router.register("courses", CourseViewSet, basename="course")
router.register("applications", ApplicationViewSet, basename="application")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/", include(router.urls)),
    path("", include("apps.web.urls")),
]

# 개발 서버(DEBUG)에서만 올린 파일을 Django가 직접 내보낸다. 운영에서는 아무것도 추가되지 않는다.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
