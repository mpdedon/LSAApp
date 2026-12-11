import sys
from datetime import date, timedelta
from html.parser import HTMLParser
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from core.models import ActivityLog, CustomUser, Guardian, Session, Student, Teacher, Term


def outside_tests():
    """Production never auto-creates profiles in the user signal; only `manage.py test` does."""
    return patch.object(sys, 'argv', ['manage.py', 'runserver'])


class RegistrationOutsideTestModeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = CustomUser.objects.create_superuser(username='root', password='x', role='admin')
        cls.guardian = Guardian.objects.get(
            user=CustomUser.objects.create_user(username='parent', password='x', role='guardian')
        )

    def student_data(self, **overrides):
        data = {
            'username': 'new_student', 'email': 'new_student@example.com',
            'first_name': 'New', 'last_name': 'Student',
            'password1': 'SafePassword123!', 'password2': 'SafePassword123!',
            'date_of_birth': '2012-01-01', 'gender': 'F',
            'student_guardian': self.guardian.pk, 'relationship': 'Parent',
        }
        data.update(overrides)
        return data

    def teacher_data(self, **overrides):
        data = {
            'username': 'new_teacher', 'email': 'new_teacher@example.com',
            'first_name': 'New', 'last_name': 'Teacher',
            'password1': 'SafePassword123!', 'password2': 'SafePassword123!',
            'date_of_birth': '1990-01-01', 'gender': 'M', 'contact': '08000000000',
            'address': '1 Main St', 'nin': '', 'highest_education': '', 'ndpr_consent': 'on',
        }
        data.update(overrides)
        return data

    def test_admin_can_register_a_student(self):
        self.client.force_login(self.admin)

        with outside_tests():
            response = self.client.post(reverse('student_create'), self.student_data())

        self.assertRedirects(response, reverse('student_list'))
        student = Student.objects.get(user__username='new_student')
        self.assertEqual(student.date_of_birth, date(2012, 1, 1))
        self.assertEqual(student.student_guardian, self.guardian)

    def test_registered_teacher_appears_in_the_teacher_list(self):
        with outside_tests():
            response = self.client.post(reverse('teacher_register'), self.teacher_data())
        self.assertRedirects(response, reverse('login'))

        self.client.force_login(self.admin)
        listed = self.client.get(reverse('teacher_list')).context['page_obj']

        self.assertEqual([t.user.username for t in listed], ['new_teacher'])

    def test_failed_student_save_shows_a_visible_message(self):
        self.client.force_login(self.admin)

        with patch.object(Student, 'save', side_effect=IntegrityError('boom')):
            response = self.client.post(reverse('student_create'), self.student_data())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'We could not complete registration')
        self.assertFalse(CustomUser.objects.filter(username='new_student').exists())

    def test_next_ids_follow_the_highest_number_not_the_newest_row(self):
        older = Student.objects.get(user=CustomUser.objects.create_user(username='s1', password='x', role='student'))
        newer = Student.objects.get(user=CustomUser.objects.create_user(username='s2', password='x', role='student'))
        Student.objects.filter(pk=older.pk).update(LSA_number='LSA/S/003')
        Student.objects.filter(pk=newer.pk).update(LSA_number='LSA/S/002')
        t_old = Teacher.objects.get(user=CustomUser.objects.create_user(username='t1', password='x', role='teacher'))
        t_new = Teacher.objects.get(user=CustomUser.objects.create_user(username='t2', password='x', role='teacher'))
        Teacher.objects.filter(pk=t_old.pk).update(employee_id='LSA/T/003')
        Teacher.objects.filter(pk=t_new.pk).update(employee_id='LSA/T/002')

        third = Student.objects.get(user=CustomUser.objects.create_user(username='s3', password='x', role='student'))
        third_teacher = Teacher.objects.get(user=CustomUser.objects.create_user(username='t3', password='x', role='teacher'))

        self.assertEqual(third.LSA_number, 'LSA/S/004')
        self.assertEqual(third_teacher.employee_id, 'LSA/T/004')


class TagBalance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.divs = 0
        self.script_depth = 0
        self.stray_script_code = []

    def handle_starttag(self, tag, attrs):
        if tag == 'div':
            self.divs += 1
        elif tag == 'script':
            self.script_depth += 1

    def handle_endtag(self, tag):
        if tag == 'div':
            self.divs -= 1
        elif tag == 'script':
            self.script_depth -= 1

    def handle_data(self, data):
        if self.script_depth == 0 and ('JSON.parse(' in data or 'createChart(' in data):
            self.stray_script_code.append(data.strip()[:60])


class AdminDashboardPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = date.today()
        session = Session.objects.create(
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=150), is_active=True
        )
        Term.objects.create(
            session=session, name='First Term', is_active=True,
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=60),
        )
        cls.admin = CustomUser.objects.create_superuser(username='root', password='x', role='admin')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_chart_script_is_not_rendered_as_page_text(self):
        parser = TagBalance()
        parser.feed(self.client.get(reverse('school-setup')).content.decode())

        self.assertEqual(parser.stray_script_code, [])

    def test_dashboard_divs_are_balanced(self):
        parser = TagBalance()
        parser.feed(self.client.get(reverse('school-setup')).content.decode())

        self.assertEqual(parser.divs, 0)

    def test_logins_feed_the_weekly_activity_tracking(self):
        for role in ('teacher', 'student', 'guardian'):
            self.client.force_login(CustomUser.objects.create_user(username=f'{role}_user', password='x', role=role))
        self.client.force_login(self.admin)

        weekly = self.client.get(reverse('school-setup')).context['weekly_analytics']

        self.assertEqual(
            (weekly['active_teachers_count'], weekly['active_students_count'], weekly['active_guardians_count']),
            (1, 1, 1),
        )
        self.assertTrue(ActivityLog.objects.filter(activity_type='student_login').exists())
