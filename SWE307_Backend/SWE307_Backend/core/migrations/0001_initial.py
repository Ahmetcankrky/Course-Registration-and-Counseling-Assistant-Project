import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='User',
            fields=[
                ('last_login', models.DateTimeField(blank=True, null=True, verbose_name='last login')),
                ('user_id', models.AutoField(primary_key=True, serialize=False)),
                ('full_name', models.CharField(max_length=120)),
                ('email', models.EmailField(max_length=255, unique=True)),
                ('password', models.CharField(db_column='password_hash', max_length=255)),
                ('role', models.CharField(choices=[('STUDENT', 'Student'), ('ADVISOR', 'Advisor')], max_length=10)),
                ('privacy_accepted_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'db_table': 'Users',
            },
        ),
        migrations.CreateModel(
            name='Course',
            fields=[
                ('course_id', models.AutoField(primary_key=True, serialize=False)),
                ('code', models.CharField(max_length=20, unique=True)),
                ('title', models.CharField(max_length=150)),
                ('akts', models.PositiveIntegerField()),
            ],
            options={
                'db_table': 'Courses',
            },
        ),
        migrations.CreateModel(
            name='CurriculumRequirement',
            fields=[
                ('category', models.CharField(choices=[('CORE', 'Core'), ('ELECTIVE', 'Elective')], max_length=10, primary_key=True, serialize=False)),
                ('required_akts', models.PositiveIntegerField()),
            ],
            options={
                'db_table': 'Curriculum_Requirements',
            },
        ),
        migrations.CreateModel(
            name='RegistrationRequest',
            fields=[
                ('request_id', models.AutoField(primary_key=True, serialize=False)),
                ('term', models.CharField(max_length=20)),
                ('request_type', models.CharField(choices=[('REGISTER', 'Register'), ('DROP', 'Drop')], max_length=12)),
                ('status', models.CharField(choices=[('PENDING', 'Pending'), ('APPROVED', 'Approved'), ('REJECTED', 'Rejected')], default='PENDING', max_length=10)),
                ('submitted_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'db_table': 'Registration_Requests',
            },
        ),
        migrations.CreateModel(
            name='Advisor',
            fields=[
                ('user', models.OneToOneField(db_column='user_id', on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'Advisors',
            },
        ),
        migrations.CreateModel(
            name='Student',
            fields=[
                ('user', models.OneToOneField(db_column='user_id', on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to=settings.AUTH_USER_MODEL)),
                ('student_number', models.CharField(max_length=20, unique=True)),
                ('advisor', models.ForeignKey(db_column='advisor_id', on_delete=django.db.models.deletion.PROTECT, to='core.advisor')),
            ],
            options={
                'db_table': 'Students',
            },
        ),
        migrations.CreateModel(
            name='CourseSection',
            fields=[
                ('section_id', models.AutoField(primary_key=True, serialize=False)),
                ('term', models.CharField(max_length=20)),
                ('section_no', models.CharField(max_length=10)),
                ('capacity', models.PositiveIntegerField()),
                ('enrolled_count', models.PositiveIntegerField(default=0)),
                ('course', models.ForeignKey(db_column='course_id', on_delete=django.db.models.deletion.PROTECT, to='core.course')),
            ],
            options={
                'db_table': 'Course_Sections',
            },
        ),
        migrations.CreateModel(
            name='Prerequisite',
            fields=[
                ('pk', models.CompositePrimaryKey('course_id', 'prerequisite_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('minimum_grade', models.CharField(default='DD', max_length=2)),
                ('course', models.ForeignKey(db_column='course_id', on_delete=django.db.models.deletion.PROTECT, related_name='prerequisites', to='core.course')),
                ('prerequisite', models.ForeignKey(db_column='prerequisite_id', on_delete=django.db.models.deletion.PROTECT, related_name='required_for', to='core.course')),
            ],
            options={
                'db_table': 'Prerequisites',
            },
        ),
        migrations.CreateModel(
            name='RequestItem',
            fields=[
                ('pk', models.CompositePrimaryKey('request_id', 'section_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('request', models.ForeignKey(db_column='request_id', on_delete=django.db.models.deletion.CASCADE, to='core.registrationrequest')),
                ('section', models.ForeignKey(db_column='section_id', on_delete=django.db.models.deletion.PROTECT, to='core.coursesection')),
            ],
            options={
                'db_table': 'Request_Items',
            },
        ),
        migrations.CreateModel(
            name='SectionSchedule',
            fields=[
                ('schedule_id', models.AutoField(primary_key=True, serialize=False)),
                ('weekday', models.IntegerField()),
                ('start_time', models.TimeField()),
                ('end_time', models.TimeField()),
                ('section', models.ForeignKey(db_column='section_id', on_delete=django.db.models.deletion.CASCADE, to='core.coursesection')),
            ],
            options={
                'db_table': 'Section_Schedules',
            },
        ),
        migrations.CreateModel(
            name='ApprovalLog',
            fields=[
                ('log_id', models.AutoField(primary_key=True, serialize=False)),
                ('decision', models.CharField(choices=[('APPROVED', 'Approved'), ('REJECTED', 'Rejected')], max_length=10)),
                ('note', models.TextField(blank=True, null=True)),
                ('decided_at', models.DateTimeField(auto_now_add=True)),
                ('request', models.OneToOneField(db_column='request_id', on_delete=django.db.models.deletion.PROTECT, to='core.registrationrequest')),
                ('advisor', models.ForeignKey(db_column='advisor_id', on_delete=django.db.models.deletion.PROTECT, to='core.advisor')),
            ],
            options={
                'db_table': 'Approval_Logs',
            },
        ),
        migrations.CreateModel(
            name='TranscriptRecord',
            fields=[
                ('record_id', models.AutoField(primary_key=True, serialize=False)),
                ('term', models.CharField(max_length=20)),
                ('attempt_no', models.PositiveIntegerField()),
                ('grade', models.CharField(max_length=2)),
                ('course', models.ForeignKey(db_column='course_id', on_delete=django.db.models.deletion.PROTECT, to='core.course')),
                ('student', models.ForeignKey(db_column='student_id', on_delete=django.db.models.deletion.PROTECT, to='core.student')),
            ],
            options={
                'db_table': 'Transcript_Records',
            },
        ),
        migrations.AddField(
            model_name='registrationrequest',
            name='student',
            field=models.ForeignKey(db_column='student_id', on_delete=django.db.models.deletion.PROTECT, to='core.student'),
        ),
        migrations.CreateModel(
            name='Enrollment',
            fields=[
                ('pk', models.CompositePrimaryKey('student_id', 'section_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('enrolled_at', models.DateTimeField(auto_now_add=True)),
                ('section', models.ForeignKey(db_column='section_id', on_delete=django.db.models.deletion.PROTECT, to='core.coursesection')),
                ('student', models.ForeignKey(db_column='student_id', on_delete=django.db.models.deletion.PROTECT, to='core.student')),
            ],
            options={
                'db_table': 'Enrollments',
            },
        ),
        migrations.CreateModel(
            name='CurriculumCourse',
            fields=[
                ('course', models.OneToOneField(db_column='course_id', on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to='core.course')),
                ('semester', models.PositiveIntegerField()),
                ('category', models.ForeignKey(db_column='category', on_delete=django.db.models.deletion.PROTECT, to='core.curriculumrequirement')),
            ],
            options={
                'db_table': 'Curriculum_Courses',
            },
        ),
        migrations.AddIndex(
            model_name='coursesection',
            index=models.Index(fields=['course', 'term'], name='Course_Sect_course__2bb2f1_idx'),
        ),
        migrations.AddConstraint(
            model_name='coursesection',
            constraint=models.UniqueConstraint(fields=('course', 'term', 'section_no'), name='unique_course_section'),
        ),
        migrations.AddConstraint(
            model_name='coursesection',
            constraint=models.CheckConstraint(condition=models.Q(('enrolled_count__lte', models.F('capacity'))), name='valid_section_capacity'),
        ),
        migrations.AddConstraint(
            model_name='prerequisite',
            constraint=models.CheckConstraint(condition=models.Q(('course', models.F('prerequisite')), _negated=True), name='no_self_prerequisite'),
        ),
        migrations.AddIndex(
            model_name='sectionschedule',
            index=models.Index(fields=['section', 'weekday'], name='Section_Sch_section_dd93c5_idx'),
        ),
        migrations.AddConstraint(
            model_name='sectionschedule',
            constraint=models.CheckConstraint(condition=models.Q(('end_time__gt', models.F('start_time'))), name='valid_schedule_time'),
        ),
        migrations.AddConstraint(
            model_name='sectionschedule',
            constraint=models.CheckConstraint(condition=models.Q(('weekday__gte', 1), ('weekday__lte', 7)), name='valid_weekday'),
        ),
        migrations.AddConstraint(
            model_name='approvallog',
            constraint=models.CheckConstraint(condition=models.Q(('decision', 'APPROVED'), models.Q(('decision', 'REJECTED'), ('note__isnull', False), models.Q(('note', ''), _negated=True)), _connector='OR'), name='valid_approval_decision'),
        ),
        migrations.AddIndex(
            model_name='transcriptrecord',
            index=models.Index(fields=['student', 'course', 'attempt_no'], name='Transcript__student_d51092_idx'),
        ),
        migrations.AddConstraint(
            model_name='transcriptrecord',
            constraint=models.UniqueConstraint(fields=('student', 'course', 'attempt_no'), name='unique_transcript_attempt'),
        ),
        migrations.AddIndex(
            model_name='registrationrequest',
            index=models.Index(fields=['student', 'status'], name='Registratio_student_c48fdf_idx'),
        ),
    ]
