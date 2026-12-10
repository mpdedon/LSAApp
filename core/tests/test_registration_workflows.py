from datetime import date
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from core.guardian.forms import GuardianRegistrationForm
from core.models import Class, CustomUser, Guardian, Student, Teacher
from core.registration import save_registration_form
from core.student.forms import StudentRegistrationForm
from core.teacher.forms import TeacherRegistrationForm


class RegistrationWorkflowTests(TestCase):
    def guardian_data(self, **overrides):
        data = {
            'username': 'guardian_registration',
            'email': 'guardian@example.com',
            'first_name': 'Guardian',
            'last_name': 'Registration',
            'password1': 'SafePassword123!',
            'password2': 'SafePassword123!',
            'gender': 'M',
            'contact': '08000000000',
            'address': '1 Main St',
            'nin': '12345678901',
            'occupation': '',
            'highest_education': '',
            'ndpr_consent': 'on',
        }
        data.update(overrides)
        return data

    def teacher_data(self, **overrides):
        data = {
            'username': 'teacher_registration',
            'email': 'teacher@example.com',
            'first_name': 'Teacher',
            'last_name': 'Registration',
            'password1': 'SafePassword123!',
            'password2': 'SafePassword123!',
            'date_of_birth': '1990-01-01',
            'gender': 'M',
            'contact': '08000000000',
            'address': '1 Main St',
            'nin': '10987654321',
            'highest_education': '',
            'ndpr_consent': 'on',
        }
        data.update(overrides)
        return data

    def test_guardian_and_teacher_forms_reject_non_ascii_nins(self):
        non_ascii_nin = '\u0661' * 11

        guardian_form = GuardianRegistrationForm(self.guardian_data(nin=non_ascii_nin))
        teacher_form = TeacherRegistrationForm(self.teacher_data(nin=non_ascii_nin))

        self.assertFalse(guardian_form.is_valid())
        self.assertIn('nin', guardian_form.errors)
        self.assertFalse(teacher_form.is_valid())
        self.assertIn('nin', teacher_form.errors)

    def test_guardian_profile_failure_rolls_back_new_user(self):
        form = GuardianRegistrationForm(self.guardian_data())
        self.assertTrue(form.is_valid(), form.errors)

        with patch.object(Guardian, 'save', side_effect=IntegrityError('nin unique constraint')):
            self.assertIsNone(save_registration_form(form))

        self.assertFalse(CustomUser.objects.filter(username='guardian_registration').exists())
        self.assertIn('nin', form.errors)

    def test_teacher_profile_failure_rolls_back_new_user(self):
        form = TeacherRegistrationForm(self.teacher_data())
        self.assertTrue(form.is_valid(), form.errors)

        with patch.object(Teacher, 'save', side_effect=IntegrityError('nin unique constraint')):
            self.assertIsNone(save_registration_form(form))

        self.assertFalse(CustomUser.objects.filter(username='teacher_registration').exists())
        self.assertIn('nin', form.errors)

    def test_student_profile_failure_rolls_back_new_user(self):
        guardian_user = CustomUser.objects.create_user(
            username='student_guardian', password='password', role='guardian'
        )
        guardian = Guardian.objects.get(user=guardian_user)
        school_class = Class.objects.create(name='Registration Class')
        form = StudentRegistrationForm({
            'username': 'student_registration',
            'email': 'student@example.com',
            'first_name': 'Student',
            'last_name': 'Registration',
            'password1': 'SafePassword123!',
            'password2': 'SafePassword123!',
            'date_of_birth': date(2010, 1, 1).isoformat(),
            'gender': 'F',
            'student_guardian': guardian.pk,
            'relationship': 'Parent',
            'current_class': school_class.pk,
        })
        self.assertTrue(form.is_valid(), form.errors)

        with patch.object(Student, 'save', side_effect=IntegrityError('student profile failed')):
            self.assertIsNone(save_registration_form(form))

        self.assertFalse(CustomUser.objects.filter(username='student_registration').exists())
        self.assertIn('__all__', form.errors)

    def test_guardian_cannot_manage_role_registration_endpoints(self):
        guardian_user = CustomUser.objects.create_user(
            username='registration_guardian', password='password', role='guardian'
        )
        guardian = Guardian.objects.get(user=guardian_user)
        teacher_user = CustomUser.objects.create_user(
            username='registration_teacher', password='password', role='teacher'
        )
        teacher = Teacher.objects.get(user=teacher_user)
        student_user = CustomUser.objects.create_user(
            username='registration_student', password='password', role='student'
        )
        student = Student.objects.get(user=student_user)
        self.client.force_login(guardian_user)

        for route_name in ('student_create', 'teacher_create', 'guardian_create'):
            self.assertEqual(self.client.get(reverse(route_name)).status_code, 403)
        for route_name, profile in (
            ('student_delete', student),
            ('teacher_delete', teacher),
            ('guardian_delete', guardian),
        ):
            self.assertEqual(
                self.client.post(reverse(route_name, args=[profile.pk])).status_code, 403
            )

        self.assertTrue(Student.objects.filter(pk=student.pk).exists())
        self.assertTrue(Teacher.objects.filter(pk=teacher.pk).exists())
        self.assertTrue(Guardian.objects.filter(pk=guardian.pk).exists())