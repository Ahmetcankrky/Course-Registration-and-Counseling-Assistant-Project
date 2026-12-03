from django.urls import include, path
from core.views import (
    CSRFView,
    RegisterView,
    LoginView,
    LogoutView,
    CourseListView,
    CourseDetailView
)

urlpatterns = [
    path("", include("core.workflow_urls")),
    path("auth/csrf/", CSRFView.as_view()),
    path("auth/register/", RegisterView.as_view()),
    path("auth/login/", LoginView.as_view()),
    path("auth/logout/", LogoutView.as_view()),
    path("courses/", CourseListView.as_view(), name="course-list"),
    path("courses/<int:course_id>/", CourseDetailView.as_view(), name="course-detail"),
]