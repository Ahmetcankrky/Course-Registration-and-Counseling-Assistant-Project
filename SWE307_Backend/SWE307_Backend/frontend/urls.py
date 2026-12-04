from django.urls import path

from frontend.views import (
    AdvisorAdviseeDirectoryView,
    FrontendBootstrapView,
    advisor_portal_view,
    auth_view,
    portal_entry_view,
    student_portal_view,
)

urlpatterns = [
    path("", portal_entry_view, name="frontend-entry"),
    path("login/", auth_view, name="frontend-login"),
    path("student/", student_portal_view, name="frontend-student"),
    path("advisor/", advisor_portal_view, name="frontend-advisor"),
    path("api/frontend/bootstrap/", FrontendBootstrapView.as_view(), name="frontend-bootstrap"),
    path("api/frontend/advisor/advisees/", AdvisorAdviseeDirectoryView.as_view(), name="frontend-advisor-advisees"),
]
