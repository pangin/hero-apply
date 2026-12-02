from django.urls import path

from apps.web.views import ApplyView, CourseLandingView, ManageView, StyleguideView

urlpatterns = [
    path("", CourseLandingView.as_view(), name="home"),
    path("courses/<slug:slug>/", CourseLandingView.as_view(), name="course-landing"),
    path("apply/", ApplyView.as_view(), name="apply"),
    path("manage/", ManageView.as_view(), name="manage"),
    path("styleguide/", StyleguideView.as_view(), name="styleguide"),
]
