from django.db.models import Prefetch
from rest_framework.exceptions import NotAuthenticated, ParseError, PermissionDenied, UnsupportedMediaType, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import Advisor, CourseSection, RegistrationRequest, RequestItem, Student, TranscriptRecord
from core.services.academic import (
    AcademicDataError, graduation_progress, issue, validate_conflicts,
    validate_prerequisites,
)
from core.services.calendar import CalendarConfigurationError, load_calendar
from core.services.registration import (
    WorkflowError, decide_request, load_selection, request_scope_error, request_validation_summary,
    request_not_found, submit_request, validate_cart,
)
from core.workflow_serializers import (
    CartValidationSerializer, DecisionSerializer, RegistrationSerializer, RequestSubmissionSerializer,
    SelectionSerializer, TranscriptSerializer, WorkflowSectionSerializer,
)


def requests_with_details():
    items = RequestItem.objects.select_related("section__course").prefetch_related(
        "section__sectionschedule_set",
    ).order_by("section_id")
    return RegistrationRequest.objects.select_related("student", "approvallog").prefetch_related(
        Prefetch("requestitem_set", queryset=items),
    )


def request_detail(request_id):
    request = requests_with_details().filter(pk=request_id).first()
    if request is None:
        raise request_not_found()
    return request


def request_summary(request):
    data = dict(RegistrationSerializer(request).data)
    errors = request_validation_summary(request) if request.status == "PENDING" else []
    data["validation"] = {"valid": not errors, "errors": errors} if request.status == "PENDING" else None
    return data


def inputs(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def validate_term(term):
    try:
        calendar = load_calendar()
    except CalendarConfigurationError as exc:
        raise WorkflowError(issue(
            "CALENDAR_UNAVAILABLE", str(exc), "Contact the academic office.",
        ), 503) from exc
    if term not in calendar:
        raise WorkflowError(issue(
            "UNKNOWN_TERM", "The academic term is not configured.", "Select a configured academic term.",
        ), 400)


class WorkflowView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, WorkflowError):
            return Response(exc.error, status=exc.status_code)
        if isinstance(exc, AcademicDataError):
            return Response(exc.error, status=503)
        if isinstance(exc, ParseError):
            return Response(issue(
                "INVALID_INPUT", "The request body could not be parsed.", "Send a valid JSON object.",
            ), status=400)
        if isinstance(exc, ValidationError):
            validation = issue("INVALID_INPUT", "The input is invalid.", "Review the indicated fields.")
            for errors in exc.detail.values() if isinstance(exc.detail, dict) else ():
                if isinstance(errors, dict) and "rule_id" in errors:
                    validation = dict(errors)
                    break
            return Response({**validation, "fields": exc.detail}, status=400)
        response = super().handle_exception(exc)
        if isinstance(exc, NotAuthenticated):
            response.data = issue("AUTH_REQUIRED", "Sign-in is required.", "Sign in and retry.")
        elif isinstance(exc, PermissionDenied):
            response.data = issue(
                "ACCESS_DENIED", str(exc.detail), "Check your access and send the current CSRF token.",
            )
        elif isinstance(exc, UnsupportedMediaType):
            response.data = issue(
                "INVALID_INPUT", "The request content type is unsupported.", "Send application/json.",
            )
        return response

    def profile(self, request, model, role):
        if request.user.role != role:
            raise request_scope_error()
        profile = model.objects.filter(pk=request.user.pk).first()
        if profile is None:
            raise request_scope_error()
        return profile


class StudentView(WorkflowView):
    def student(self, request):
        return self.profile(request, Student, "STUDENT")


class RegistrationListView(StudentView):
    def get(self, request):
        student = self.student(request)
        records = requests_with_details().filter(student=student).order_by("-submitted_at", "-pk")
        return Response(RegistrationSerializer(records, many=True).data)

    def post(self, request):
        student = self.student(request)
        record = submit_request(student, **inputs(RequestSubmissionSerializer, request.data))
        return Response(RegistrationSerializer(request_detail(record.pk)).data, status=201)


class RegistrationDetailView(StudentView):
    def get(self, request, request_id):
        student = self.student(request)
        record = request_detail(request_id)
        if record.student_id != student.pk:
            raise request_scope_error()
        return Response(RegistrationSerializer(record).data)


class EnrollmentListView(StudentView):
    def get(self, request):
        student = self.student(request)
        term = request.query_params.get("term")
        sections = CourseSection.objects.filter(enrollment__student=student).select_related(
            "course",
        ).prefetch_related("sectionschedule_set").order_by("term", "pk")
        if term is not None:
            sections = [section for section in sections.filter(term=term) if section.term == term]
        return Response(WorkflowSectionSerializer(sections, many=True).data)


class SelectionValidationView(StudentView):
    validator = None

    def post(self, request):
        student = self.student(request)
        data = inputs(SelectionSerializer, request.data)
        term = data["term"]
        validate_term(term)
        sections = load_selection(term, data["section_ids"])
        errors = self.validator(student, sections, term)
        return Response({"valid": not errors, "errors": errors})


def prerequisite_errors(student, sections, term):
    return validate_prerequisites(student, sections)


class PrerequisiteValidationView(SelectionValidationView):
    validator = staticmethod(prerequisite_errors)


class ConflictValidationView(SelectionValidationView):
    validator = staticmethod(validate_conflicts)


class CartValidationView(StudentView):
    def post(self, request):
        student = self.student(request)
        errors = validate_cart(student, **inputs(CartValidationSerializer, request.data))
        return Response({"valid": not errors, "errors": errors})


class GraduationProgressView(StudentView):
    def get(self, request):
        return Response(graduation_progress(self.student(request)))


class AdvisorView(WorkflowView):
    def advisor(self, request):
        return self.profile(request, Advisor, "ADVISOR")


class AdvisorRequestListView(AdvisorView):
    def get(self, request):
        advisor = self.advisor(request)
        records = list(requests_with_details().filter(
            student__advisor=advisor, status="PENDING",
        ).order_by("submitted_at", "pk"))
        return Response({"pending_count": len(records), "requests": [request_summary(row) for row in records]})


class AdvisorRequestDetailView(AdvisorView):
    def get(self, request, request_id):
        advisor = self.advisor(request)
        record = request_detail(request_id)
        if record.student.advisor_id != advisor.pk:
            raise request_scope_error("BR-15")
        return Response(request_summary(record))


class AdvisorDecisionView(AdvisorView):
    decision = None

    def post(self, request, request_id):
        advisor = self.advisor(request)
        assigned_advisor = RegistrationRequest.objects.filter(pk=request_id).values_list(
            "student__advisor_id", flat=True,
        ).first()
        if assigned_advisor is None:
            raise request_not_found()
        if assigned_advisor != advisor.pk:
            raise request_scope_error("BR-15")
        note = inputs(DecisionSerializer, request.data)["note"]
        record = decide_request(advisor, request_id, self.decision, note)
        return Response(RegistrationSerializer(request_detail(record.pk)).data)


class AdvisorTranscriptView(AdvisorView):
    def get(self, request, student_id):
        advisor = self.advisor(request)
        if not Student.objects.filter(pk=student_id, advisor=advisor).exists():
            raise request_scope_error("BR-15")
        rows = TranscriptRecord.objects.filter(
            student_id=student_id, student__advisor=advisor,
        ).select_related("course").order_by("course__code", "-attempt_no")
        return Response(TranscriptSerializer(rows, many=True).data)
