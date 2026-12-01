from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.middleware.csrf import get_token
from core.models import Course
from core.serializers import CourseSerializer
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from core.models import User, Student, Advisor
from core.serializers import RegisterSerializer, LoginSerializer
from django.db.models import Prefetch
from core.models import CourseSection


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CSRFView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "csrf_token": get_token(request)
        })


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        data = serializer.validated_data

        try:
            advisor = Advisor.objects.get(
                user__email=settings.DEMO_ADVISOR_EMAIL,
                user__role="ADVISOR"
            )
        except Advisor.DoesNotExist:
            return Response({
                "rule_id": "BR-03",
                "message": "No advisor is available.",
                "corrective_action": "Contact the system administrator."
            }, status=503)

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    email=data["email"],
                    password=data["password"],
                    full_name=data["full_name"],
                    role="STUDENT",
                    privacy_accepted_at=timezone.now()
                )

                student = Student.objects.create(
                    user=user,
                    student_number=data["student_number"],
                    advisor=advisor
                )

        except IntegrityError:
            return Response({
                "rule_id": "BR-01",
                "message": "Email or student number already exists.",
                "corrective_action": "Check your registration information."
            }, status=409)

        return Response({
            "message": "Registration successful.",
            "user_id": user.user_id,
            "full_name": user.full_name,
            "student_number": student.student_number,
            "email": user.email,
            "role": user.role,
            "advisor": advisor.user.full_name
        }, status=201)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        data = serializer.validated_data

        user = authenticate(
            request,
            email=data["email"].lower(),
            password=data["password"]
        )

        if user is None:
            return Response({
                "rule_id": "BR-04",
                "message": "Invalid email or password.",
                "corrective_action": "Check your login information."
            }, status=401)

        login(request, user)

        return Response({
            "message": "Login successful.",
            "user_id": user.user_id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "csrf_token": get_token(request)
        }, status=200)


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)

        return Response({
            "message": "Logout successful."
        }, status=200)


class CourseListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CourseSerializer

    def get_queryset(self):
        term = self.request.query_params.get("term")

        sections = CourseSection.objects.prefetch_related(
            "sectionschedule_set"
        )

        queryset = Course.objects.order_by("code")

        if term:
            sections = sections.filter(term=term)

            queryset = queryset.filter(
                coursesection__term=term
            ).distinct()

        return queryset.prefetch_related(
            Prefetch("coursesection_set", queryset=sections),
            "prerequisites__prerequisite"
        )


class CourseDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CourseSerializer

    queryset = Course.objects.prefetch_related(
        "coursesection_set__sectionschedule_set",
        "prerequisites__prerequisite"
    )

    lookup_field = "course_id"
