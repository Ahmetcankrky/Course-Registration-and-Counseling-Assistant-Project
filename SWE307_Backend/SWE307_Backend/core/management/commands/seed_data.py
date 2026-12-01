from datetime import time
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import (
    User,
    Advisor,
    Student,
    Course,
    CourseSection,
    SectionSchedule,
    Prerequisite,
    CurriculumRequirement,
    CurriculumCourse,
    TranscriptRecord
)


class Command(BaseCommand):
    help = "Creates sample data"

    @transaction.atomic
    def handle(self, *args, **options):

        advisor_user, created = User.objects.get_or_create(
            email="selim.arslan@istinye.edu.tr",
            defaults={
                "full_name": "Dr. Selim Arslan",
                "role": "ADVISOR"
            }
        )

        if created:
            advisor_user.set_password("DemoAdvisor2026!")
            advisor_user.save()

        advisor, _ = Advisor.objects.get_or_create(
            user=advisor_user
        )

        students = []

        student_data = [
            ("2409011001", "Example Student 1", "student1@istinye.edu.tr"),
            ("2409011002", "Example Student 2", "student2@istinye.edu.tr")
        ]

        for number, name, email in student_data:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": "STUDENT",
                    "privacy_accepted_at": timezone.now()
                }
            )

            if created:
                user.set_password("DemoStudent2026!")
                user.save()

            student, _ = Student.objects.get_or_create(
                user=user,
                defaults={
                    "student_number": number,
                    "advisor": advisor
                }
            )

            students.append(student)

        core, _ = CurriculumRequirement.objects.update_or_create(
            category="CORE",
            defaults={"required_akts": 180}
        )

        elective, _ = CurriculumRequirement.objects.update_or_create(
            category="ELECTIVE",
            defaults={"required_akts": 60}
        )

        transcript_data = [
            ("MATH101", "Calculus I", 6, core, 1, "2024-FALL", "BB"),
            ("MATH102", "Calculus II", 6, core, 2, "2025-SPRING", "CB"),
            ("PHYS101", "Physics I", 5, core, 1, "2024-FALL", "BB"),
            ("PHYS102", "Physics II", 5, core, 2, "2025-SPRING", "CB"),
            ("SWE101", "Introduction to Programming", 7, core, 1, "2024-FALL", "AA"),
            ("SWE102", "Object-Oriented Programming", 7, core, 2, "2025-SPRING", "BA"),
            ("MATH201", "Linear Algebra", 5, core, 3, "2025-FALL", "BB"),
            ("MATH202", "Differential Equations", 5, core, 4, "2026-SPRING", "CB"),
            ("SWE202", "Discrete Mathematics", 6, core, 2, "2025-SPRING", "BA"),
            ("SWE203", "Database Management Systems", 7, core, 3, "2025-FALL", "AA"),
            ("SWE204", "Digital Logic Design", 6, core, 3, "2025-FALL", "BB"),
            ("SWE205", "Computer Organization", 6, core, 4, "2026-SPRING", "CB"),
            ("SWE206", "Algorithms", 7, core, 4, "2026-SPRING", "BA"),
            ("SWE207", "Operating Systems", 6, core, 4, "2026-SPRING", "BB"),
            ("SWE208", "Computer Networks", 6, core, 4, "2026-SPRING", "BA"),
            ("ENG101", "Academic English I", 4, core, 1, "2024-FALL", "AA"),
            ("ENG102", "Academic English II", 4, core, 2, "2025-SPRING", "BA"),
            ("SWE209", "Web Programming", 8, core, 3, "2025-FALL", "BB"),
            ("STAT201", "Probability and Statistics", 8, core, 3, "2025-FALL", "BB"),
            ("SWE310", "Python Programming", 6, elective, 3, "2025-FALL", "AA"),
            ("SWE312", "Data Analysis", 6, elective, 4, "2026-SPRING", "BA"),
            ("SWE314", "Human-Computer Interaction", 5, elective, 4, "2026-SPRING", "BC"),
            ("SWE316", "Mobile Application Development", 7, elective, 4, "2026-SPRING", "BB"),
            ("SWE318", "Introduction to Cybersecurity", 6, elective, 4, "2026-SPRING", "CB")
        ]

        for code, title, akts, category, semester, term, grade in transcript_data:

            if grade == "BC":
                grade = "CB"

            course, _ = Course.objects.update_or_create(
                code=code,
                defaults={
                    "title": title,
                    "akts": akts
                }
            )

            CurriculumCourse.objects.update_or_create(
                course=course,
                defaults={
                    "category": category,
                    "semester": semester
                }
            )

            TranscriptRecord.objects.update_or_create(
                student=students[0],
                course=course,
                attempt_no=1,
                defaults={
                    "term": term,
                    "grade": grade
                }
            )

        courses = {}

        course_data = [
            ("SWE201", "Data Structures", 6, core, 3),
            ("SWE305", "Software Engineering", 6, core, 5),
            ("SWE307", "Software Systems Analysis and Design", 6, core, 5),
            ("SWE401", "Advanced Software Topics", 6, elective, 7)
        ]

        for code, title, akts, category, semester in course_data:
            course, _ = Course.objects.update_or_create(
                code=code,
                defaults={
                    "title": title,
                    "akts": akts
                }
            )

            CurriculumCourse.objects.update_or_create(
                course=course,
                defaults={
                    "category": category,
                    "semester": semester
                }
            )

            courses[code] = course

        Prerequisite.objects.update_or_create(
            course=courses["SWE305"],
            prerequisite=courses["SWE201"],
            defaults={"minimum_grade": "DD"}
        )

        section_data = [
            ("SWE307", 30, time(9, 0), time(10, 50)),
            ("SWE305", 25, time(10, 0), time(11, 50)),
            ("SWE401", 20, time(13, 0), time(14, 50))
        ]

        for code, capacity, start, end in section_data:
            section, _ = CourseSection.objects.get_or_create(
                course=courses[code],
                term="2026-FALL",
                section_no="01",
                defaults={
                    "capacity": capacity,
                    "enrolled_count": 0
                }
            )

            SectionSchedule.objects.get_or_create(
                section=section,
                weekday=1,
                start_time=start,
                end_time=end
            )

        self.stdout.write(
            self.style.SUCCESS(
                "sample data created successfully."
            )
        )

