from datetime import date, timedelta
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import (
    CustomUser, Message, Notification, Session, Student, Subject, Teacher, Term,
)
from core.registration import NIN_CONFLICT_MESSAGE
from lsalms.models import Course, CourseEnrollment, Lesson, LessonProgress, Module


class HostAndRobotsTests(TestCase):
    def test_unknown_host_gets_a_plain_400_page_instead_of_a_crash(self):
        response = self.client.get('/', HTTP_HOST='unknown.example.com')

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Bad Request', status_code=400)

    def test_robots_txt_is_served_and_points_to_the_sitemap(self):
        response = self.client.get('/robots.txt')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'].split(';')[0], 'text/plain')
        body = response.content.decode()
        self.assertIn('Disallow: /admin/', body)
        self.assertIn('Sitemap: http://testserver/sitemap.xml', body)


class FormErrorDisplayTests(TestCase):
    def teacher_post(self, **overrides):
        data = {
            'username': 'new_teacher', 'email': 'new_teacher@example.com',
            'first_name': 'New', 'last_name': 'Teacher',
            'password1': 'SafePassword123!', 'password2': 'SafePassword123!',
            'date_of_birth': '1990-01-01', 'gender': 'M', 'contact': '08000000000',
            'address': '1 Main St', 'nin': '47353488745', 'highest_education': '',
            'ndpr_consent': 'on',
        }
        data.update(overrides)
        return self.client.post(reverse('teacher_register'), data)

    def test_duplicate_teacher_nin_shows_a_labelled_error_on_the_form(self):
        existing = Teacher.objects.get(
            user=CustomUser.objects.create_user(username='old_teacher', password='x', role='teacher')
        )
        existing.nin = '47353488745'
        existing.save()

        response = self.teacher_post()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<strong>National Identification Number:</strong> {NIN_CONFLICT_MESSAGE}', html=False)
        self.assertEqual(response.context['registration_error_step'], 3)
        self.assertFalse(CustomUser.objects.filter(username='new_teacher').exists())

    def test_unexpected_integrity_error_gets_a_clear_page_without_leaking_details(self):
        admin = CustomUser.objects.create_superuser(username='root', password='x', role='admin')
        self.client.force_login(admin)
        secret = 'DETAIL: Key (nin)=(47353488745) already exists.'

        with patch.object(Subject, 'save', side_effect=IntegrityError(secret)):
            response = self.client.post(reverse('subject_create'), {
                'name': 'Chemistry', 'description': 'x', 'subject_weight': 1,
            })

        self.assertEqual(response.status_code, 409)
        self.assertContains(response, 'could not be saved', status_code=409)
        self.assertNotContains(response, '47353488745', status_code=409)


class AdminDashboardMetricTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = date.today()
        cls.session = Session.objects.create(
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=150), is_active=True
        )
        cls.term = Term.objects.create(
            session=cls.session, name='First Term', is_active=True,
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=60),
        )
        cls.admin = CustomUser.objects.create_superuser(username='root', password='x', role='admin')

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse('school-setup')

    def test_non_numeric_week_does_not_crash_the_dashboard(self):
        self.assertEqual(self.client.get(self.url, {'week': 'abc'}).status_code, 200)

    def test_gender_counts_use_the_stored_codes(self):
        for name, gender in (('boy', 'M'), ('girl', 'F')):
            user = CustomUser.objects.create_user(username=name, password='x', role='student')
            Student.objects.filter(user=user).update(gender=gender)

        context = self.client.get(self.url).context

        self.assertEqual((context['male_students'], context['female_students']), (1, 1))

    def test_message_and_notification_counts(self):
        other = CustomUser.objects.create_user(username='parent', password='x', role='guardian')
        Message.objects.create(sender=other, recipient=self.admin, title='Hi', content='x')
        Notification.objects.create(title='No expiry', message='x', expiry_date=None)
        Notification.objects.create(title='Expired', message='x', expiry_date=date.today() - timedelta(days=1))

        context = self.client.get(self.url).context

        self.assertEqual(context['recent_messages'], 1)
        self.assertEqual(context['active_notifications'], 1)

    def test_lms_completion_rate_counts_fully_completed_enrolments(self):
        user = CustomUser.objects.create_user(username='learner', password='x', role='student')
        course = Course.objects.create(title='Online', course_type='EXTERNAL', status='PUBLISHED')
        lesson = Lesson.objects.create(module=Module.objects.create(course=course, title='M'), title='L', order=1)
        enrollment = CourseEnrollment.objects.create(
            student=Student.objects.get(user=user), course=course,
            subscription_end_date=timezone.now().date() + timedelta(days=30),
        )
        LessonProgress.objects.create(enrollment=enrollment, lesson=lesson)

        context = self.client.get(self.url).context

        self.assertEqual(context['active_courses'], 1)
        self.assertEqual(context['lms_completion_rate'], 100)
