from django.urls import path

from core.workflow_views import (
    AdvisorDecisionView, AdvisorRequestDetailView, AdvisorRequestListView, AdvisorTranscriptView,
    CartValidationView, ConflictValidationView, EnrollmentListView, GraduationProgressView,
    PrerequisiteValidationView, RegistrationDetailView, RegistrationListView,
)


urlpatterns = [
    path("registrations/", RegistrationListView.as_view(), name="registrations"),
    path("registrations/<int:request_id>/", RegistrationDetailView.as_view(), name="registration-detail"),
    path("enrollments/", EnrollmentListView.as_view(), name="enrollments"),
    path("validation/cart/", CartValidationView.as_view(), name="validate-cart"),
    path("validation/prerequisites/", PrerequisiteValidationView.as_view(), name="validate-prerequisites"),
    path("validation/conflicts/", ConflictValidationView.as_view(), name="validate-conflicts"),
    path("graduation/progress/", GraduationProgressView.as_view(), name="graduation-progress"),
    path("advisor/requests/", AdvisorRequestListView.as_view(), name="advisor-requests"),
    path("advisor/requests/<int:request_id>/", AdvisorRequestDetailView.as_view(), name="advisor-request-detail"),
    path("advisor/requests/<int:request_id>/approve/",
         AdvisorDecisionView.as_view(decision="APPROVED"), name="advisor-approve"),
    path("advisor/requests/<int:request_id>/reject/",
         AdvisorDecisionView.as_view(decision="REJECTED"), name="advisor-reject"),
    path("advisor/students/<int:student_id>/transcript/", AdvisorTranscriptView.as_view(), name="advisor-transcript"),
]
