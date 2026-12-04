from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import Advisor, Course, Student
from core.services.academic import issue
from core.services.calendar import CalendarConfigurationError, load_calendar


def _serialize_calendar():
    now = timezone.now()
    try:
        raw = load_calendar()
    except CalendarConfigurationError as exc:
        return {"configured": False, "error": str(exc), "terms": {}, "default_term": None}

    terms = {}
    for term, windows in raw.items():
        reg_open, reg_close = windows["registration"]
        drop_open, drop_close = windows["add_drop"]
        terms[term] = {
            "registration": {
                "opens_at": reg_open.isoformat(),
                "closes_at": reg_close.isoformat(),
                "is_open": reg_open <= now < reg_close,
            },
            "add_drop": {
                "opens_at": drop_open.isoformat(),
                "closes_at": drop_close.isoformat(),
                "is_open": drop_open <= now < drop_close,
            },
        }
    term_names = sorted(terms.keys())
    default_term = "2026-FALL" if "2026-FALL" in terms else (term_names[0] if term_names else None)
    return {
        "configured": True,
        "error": None,
        "terms": terms,
        "default_term": default_term,
    }


def _serialize_user(user):
    if not user or not user.is_authenticated:
        return None

    payload = {
        "user_id": user.user_id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
    }
    if user.role == "STUDENT":
        student = Student.objects.select_related("advisor__user").filter(pk=user.pk).first()
        if student:
            payload["student_number"] = student.student_number
            payload["advisor_name"] = student.advisor.user.full_name
            payload["advisor_email"] = student.advisor.user.email
    elif user.role == "ADVISOR":
        advisor = Advisor.objects.filter(pk=user.pk).first()
        if advisor:
            payload["assigned_advisee_count"] = Student.objects.filter(advisor=advisor).count()
    return payload


@ensure_csrf_cookie
def portal_entry_view(request):
    if request.user.is_authenticated:
        if request.user.role == "STUDENT":
            return redirect("frontend-student")
        if request.user.role == "ADVISOR":
            return redirect("frontend-advisor")
    return render(request, "frontend/auth.html", {"calendar": _serialize_calendar()})


@ensure_csrf_cookie
def auth_view(request):
    if request.user.is_authenticated:
        if request.user.role == "STUDENT":
            return redirect("frontend-student")
        if request.user.role == "ADVISOR":
            return redirect("frontend-advisor")
    return render(request, "frontend/auth.html", {"calendar": _serialize_calendar()})


@ensure_csrf_cookie
def student_portal_view(request):
    if not request.user.is_authenticated:
        return redirect("frontend-login")
    if request.user.role != "STUDENT":
        return render(
            request,
            "frontend/403.html",
            {
                "rule_id": "NFR-03",
                "title": "Access Restricted — Student Portal Only",
                "message": "Your account role (ADVISOR) cannot access student registration or graduation progress pages.",
                "corrective_action": "Return to the Advisor Approval Portal or sign in with a Student account.",
                "home_url": "/advisor/",
                "home_label": "Go to Advisor Portal",
            },
            status=403,
        )
    return render(request, "frontend/student.html", {"user_info": _serialize_user(request.user)})


@ensure_csrf_cookie
def advisor_portal_view(request):
    if not request.user.is_authenticated:
        return redirect("frontend-login")
    if request.user.role != "ADVISOR":
        return render(
            request,
            "frontend/403.html",
            {
                "rule_id": "NFR-03",
                "title": "Access Restricted — Advisor Portal Only",
                "message": "Your account role (STUDENT) cannot access the Advisor Approval Queue or advisee transcripts.",
                "corrective_action": "Return to the Student Workspace or sign in with an Advisor account.",
                "home_url": "/student/",
                "home_label": "Go to Student Workspace",
            },
            status=403,
        )
    return render(request, "frontend/advisor.html", {"user_info": _serialize_user(request.user)})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class FrontendBootstrapView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "csrf_token": get_token(request),
            "authenticated": bool(request.user and request.user.is_authenticated),
            "user": _serialize_user(request.user),
            "calendar": _serialize_calendar(),
        })


class AdvisorAdviseeDirectoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != "ADVISOR":
            return Response(
                issue(
                    "NFR-03",
                    "Only advisors can access the assigned advisee directory.",
                    "Sign in with an advisor account.",
                ),
                status=403,
            )
        advisor = Advisor.objects.filter(pk=request.user.pk).first()
        if advisor is None:
            return Response(
                issue(
                    "BR-15",
                    "Advisor profile not found.",
                    "Contact the system administrator.",
                ),
                status=403,
            )
        advisees = {
            str(student.pk): {
                "student_id": student.pk,
                "student_number": student.student_number,
                "full_name": student.user.full_name,
                "email": student.user.email,
            }
            for student in Student.objects.filter(advisor=advisor).select_related("user")
        }
        course_akts = {
            str(course_id): akts
            for course_id, akts in Course.objects.values_list("course_id", "akts")
        }
        return Response({
            "assigned_advisee_count": len(advisees),
            "advisees": advisees,
            "course_akts": course_akts,
        })
