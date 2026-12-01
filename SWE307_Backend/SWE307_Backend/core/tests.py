from datetime import time
from django.conf import settings
from rest_framework.test import APITestCase,APIClient
from core.models import (
    User,
    Student,
    Advisor,
    Course,
    CourseSection,
    SectionSchedule,
    Prerequisite
)


class AuthenticationTests(APITestCase):

    def setUp(self):
        self.advisor_user = User.objects.create_user(
            email=settings.DEMO_ADVISOR_EMAIL,
            password="Ayse.Demir_2026!",
            full_name="Dr.Ayşe Demir",
            role="ADVISOR"
        )

        self.advisor = Advisor.objects.create(
            user=self.advisor_user
        )

        self.register_data = {
            "full_name": "Ahmet Demir",
            "student_number": "2409011186",
            "email": "2409011186@istinye.edu.tr",
            "password": "Ahmeet123!",
            "privacy_accepted": True
        }

    def test_register_success(self):
        response = self.client.post(
            "/api/auth/register/",
            self.register_data,
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        student = Student.objects.get(
            student_number="2409011186"
        )

        self.assertEqual(student.advisor, self.advisor)

    def test_duplicate_registration(self):
        first_response = self.client.post(
           "/api/auth/register/",
           self.register_data,
           format="json"
        )

        self.assertEqual(first_response.status_code, 201)

        second_response = self.client.post(
           "/api/auth/register/",
           self.register_data,
           format="json"
        )

        self.assertIn(second_response.status_code, [400, 409])

    def test_invalid_email(self):
        self.register_data["email"] = "student@gmail.com"

        response = self.client.post(
            "/api/auth/register/",
            self.register_data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_password(self):
        self.register_data["password"] = "123"

        response = self.client.post(
            "/api/auth/register/",
            self.register_data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_privacy_not_accepted(self):
        self.register_data["privacy_accepted"] = False

        response = self.client.post(
            "/api/auth/register/",
            self.register_data,
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_login_success(self):
        self.client.post(
            "/api/auth/register/",
            self.register_data,
            format="json"
        )

        response = self.client.post(
            "/api/auth/login/",
            {
                "email": self.register_data["email"],
                "password": self.register_data["password"]
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

    def test_invalid_login(self):
        response = self.client.post(
            "/api/auth/login/",
            {
                "email": self.advisor_user.email,
                "password": "WrongPassword"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 401)

    def test_logout_success(self):
        self.client.force_login(self.advisor_user)

        response = self.client.post(
            "/api/auth/logout/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_access(self):
        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 403)


class CourseTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="test@example.com",
            password="Test2026!",
            full_name="Test Student",
            role="STUDENT"
        )

        self.client.force_login(self.user)

        self.course = Course.objects.create(
            code="SWE305",
            title="Software Engineering",
            akts=6
        )

        self.previous_course = Course.objects.create(
            code="SWE201",
            title="Data Structures",
            akts=6
        )

        self.section = CourseSection.objects.create(
            course=self.course,
            term="2026-FALL",
            section_no="01",
            capacity=25,
            enrolled_count=0
        )

        CourseSection.objects.create(
            course=self.course,
            term="2027-SPRING",
            section_no="01",
            capacity=30,
            enrolled_count=0
        )

        SectionSchedule.objects.create(
            section=self.section,
            weekday=1,
            start_time=time(10, 0),
            end_time=time(11, 50)
        )

        Prerequisite.objects.create(
            course=self.course,
            prerequisite=self.previous_course,
            minimum_grade="DD"
        )

    def test_course_list(self):
        response = self.client.get("/api/courses/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_course_detail(self):
        response = self.client.get(
            f"/api/courses/{self.course.course_id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], "SWE305")
        self.assertEqual(response.data["akts"], 6)

    def test_prerequisites(self):
        response = self.client.get(
            f"/api/courses/{self.course.course_id}/"
        )

        prerequisites = response.data["prerequisites"]

        self.assertEqual(len(prerequisites), 1)
        self.assertEqual(prerequisites[0]["course_code"], "SWE201")
        self.assertEqual(prerequisites[0]["minimum_grade"], "DD")

    def test_term_filter(self):
        response = self.client.get(
            "/api/courses/?term=2026-FALL"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["code"], "SWE305")

        sections = response.data[0]["sections"]

        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["term"], "2026-FALL")

    def test_empty_term(self):
        response = self.client.get(
            "/api/courses/?term=2030-FALL"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_course_not_found(self):
        response = self.client.get("/api/courses/999999/")

        self.assertEqual(response.status_code, 404)

    def test_available_seats(self):
        response = self.client.get(
            "/api/courses/?term=2026-FALL"
        )

        section = response.data[0]["sections"][0]

        self.assertEqual(section["available_seats"], 25)

    def test_course_schedule(self):
        response = self.client.get(
            "/api/courses/?term=2026-FALL"
        )

        schedule = response.data[0]["sections"][0]["schedules"][0]

        self.assertEqual(schedule["weekday"], 1)
        self.assertEqual(schedule["start_time"], "10:00:00")
        self.assertEqual(schedule["end_time"], "11:50:00")


class CSRFSecurityTests(APITestCase):

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def test_csrf_token(self):
        response = self.client.get("/api/auth/csrf/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("csrf_token", response.data)
        self.assertIn("csrftoken", self.client.cookies)

    def test_register_without_csrf(self):
        response = self.client.post(
            "/api/auth/register/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_login_without_csrf(self):
        response = self.client.post(
            "/api/auth/login/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 403)