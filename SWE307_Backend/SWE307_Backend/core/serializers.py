from django.conf import settings
from rest_framework import serializers
from core.models import User, Student
from core.models import Prerequisite


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    student_number = serializers.CharField(max_length=20)
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )
    privacy_accepted = serializers.BooleanField()

    def validate_email(self, value):
        value = value.lower()

        if value.split("@")[-1] not in settings.UNIVERSITY_EMAIL_DOMAINS:
            raise serializers.ValidationError({
                "rule_id": "BR-01",
                "message": "Invalid university email.",
                "corrective_action": "Enter a university email address."
            })

        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError({
                "rule_id": "BR-01",
                "message": "Email already registered.",
                "corrective_action": "Use another email address."
            })

        return value

    def validate_student_number(self, value):
        if Student.objects.filter(student_number=value).exists():
            raise serializers.ValidationError({
                "rule_id": "BR-01",
                "message": "Student number already registered.",
                "corrective_action": "Check your student number."
            })

        return value

    def validate_password(self, value):
        if (
            len(value) < 8
            or not any(c.isalpha() for c in value)
            or not any(c.isdigit() for c in value)
        ):
            raise serializers.ValidationError({
                "rule_id": "BR-02",
                "message": "Password does not meet requirements.",
                "corrective_action": "Use at least 8 characters, one letter and one digit."
            })

        return value

    def validate_privacy_accepted(self, value):
        if not value:
            raise serializers.ValidationError({
                "rule_id": "NFR-05",
                "message": "Privacy notice must be accepted.",
                "corrective_action": "Accept the privacy notice."
            })

        return value


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )


from core.models import Course, CourseSection, SectionSchedule


class SectionScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = SectionSchedule
        fields = ["weekday", "start_time", "end_time"]



class CourseSectionSerializer(serializers.ModelSerializer):
    available_seats = serializers.SerializerMethodField()
    schedules = SectionScheduleSerializer(
        source="sectionschedule_set", many=True, read_only=True
    )

    class Meta:
        model = CourseSection
        fields = [
            "section_id",
            "term",
            "section_no",
            "capacity",
            "enrolled_count",
            "available_seats",
            "schedules"
        ]

    def get_available_seats(self, obj):
        return obj.capacity - obj.enrolled_count
    

class PrerequisiteSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(
        source="prerequisite.code", read_only=True
    )
    course_title = serializers.CharField(
        source="prerequisite.title", read_only=True
    )

    class Meta:
        model = Prerequisite
        fields = [
            "course_code",
            "course_title",
            "minimum_grade"
        ]


class CourseSerializer(serializers.ModelSerializer):
    sections = CourseSectionSerializer(
        source="coursesection_set", many=True, read_only=True
    )

    prerequisites = PrerequisiteSerializer(
        many=True, read_only=True
    )

    class Meta:
        model = Course
        fields = [
            "course_id",
            "code",
            "title",
            "akts",
            "sections",
            "prerequisites"
        ]





