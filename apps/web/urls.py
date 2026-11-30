from django.urls import path

from apps.web.views import StyleguideView

urlpatterns = [
    path("styleguide/", StyleguideView.as_view(), name="styleguide"),
]
