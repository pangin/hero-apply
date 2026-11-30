from django.urls import path

from apps.web.views import ApplyView, CourseLandingView, StyleguideView

urlpatterns = [
    path("", CourseLandingView.as_view(), name="home"),
    path("courses/<slug:slug>/", CourseLandingView.as_view(), name="course-landing"),
    path("apply/", ApplyView.as_view(), name="apply"),
    path("styleguide/", StyleguideView.as_view(), name="styleguide"),
]
