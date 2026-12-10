from datetime import date, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.models import Class, CustomUser, Session, Subject, Term
from lsalms.models import Course, CourseEnrollment


@override_settings(AUTO_CREATE_PROFILES=True)
class CourseAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = CustomUser.objects.create_superuser(username='admin', password='password')
        cls.teacher = CustomUser.objects.create_user(username='course-teacher', role='teacher')
        cls.student = CustomUser.objects.create_user(username='course-student', role='student').student
        cls.other_student = CustomUser.objects.create_user(username='other-student', role='student').student
        cls.school_class = Class.objects.create(name='Admin Test Class', school_level='Primary')
        cls.other_class = Class.objects.create(name='Other Test Class', school_level='Primary')
        cls.student.current_class = cls.school_class
        cls.student.save()
        cls.other_student.current_class = cls.other_class
        cls.other_student.save()
        today = date(2026, 1, 5)
        cls.session = Session.objects.create(start_date=today, end_date=today + timedelta(days=30))
        cls.term = Term.objects.create(session=cls.session, name='First Term', start_date=today, end_date=today)
        cls.subject = Subject.objects.create(name='Mathematics', description='Arithmetic')
        cls.course = Course.objects.create(
            teacher=cls.teacher, title='Internal draft', course_type=Course.CourseType.INTERNAL,
            subject=cls.subject, linked_class=cls.school_class, term=cls.term,
        )
        cls.list_url = reverse('admin:lsalms_course_changelist')
        cls.add_url = reverse('admin:lsalms_course_add')

    def setUp(self):
        self.client.force_login(self.admin)

    def change_url(self, course):
        return reverse('admin:lsalms_course_change', args=[course.pk])

    def action(self, name, courses, follow=True):
        return self.client.post(self.list_url, {
            'action': name,
            '_selected_action': [str(course.pk) for course in courses],
        }, follow=follow)

    def form_data(self, **overrides):
        data = {
            'title': '', 'teacher': self.teacher.pk, 'status': Course.Status.DRAFT,
            'subject': self.subject.pk, 'course_type': Course.CourseType.INTERNAL,
            'linked_class': self.school_class.pk, 'term': self.term.pk,
            'learning_objectives': 'Learn maths', 'prerequisites': 'Counting',
            'modules-TOTAL_FORMS': '0', 'modules-INITIAL_FORMS': '0',
            'modules-MIN_NUM_FORMS': '0', 'modules-MAX_NUM_FORMS': '1000',
        }
        data.update(overrides)
        return data

    def test_add_and_change_pages_show_model_fields_and_readonly_slug(self):
        for url in (self.add_url, self.change_url(self.course)):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                form = response.context['adminform'].form
                self.assertIn('subject', form.fields)
                self.assertIn('image', form.fields)
                self.assertNotIn('slug', form.fields)
                self.assertContains(response, 'Slug')
        self.assertContains(self.client.get(self.change_url(self.course)), self.course.slug)

    def test_search_by_real_course_and_teacher_fields(self):
        for query in ('Internal draft', 'course-teacher', 'Mathematics', 'Learnable'):
            with self.subTest(query=query):
                if query == 'Learnable':
                    Course.objects.filter(pk=self.course.pk).update(learning_objectives='Learnable skills')
                response = self.client.get(self.list_url, {'q': query})
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Mathematics for Admin Test Class')

    def test_add_internal_course_generates_title_and_ignores_posted_slug(self):
        subject = Subject.objects.create(name='Science', description='Science')
        response = self.client.post(self.add_url, self.form_data(subject=subject.pk, slug='forged'))
        self.assertEqual(response.status_code, 302)
        course = Course.objects.get(subject=subject)
        self.assertEqual(course.title, 'Science for Admin Test Class')
        self.assertEqual(course.slug, 'science-for-admin-test-class')
        self.assertEqual(course.learning_objectives, 'Learn maths')

    def test_add_external_course_with_image(self):
        image = BytesIO()
        Image.new('RGB', (1, 1)).save(image, format='PNG')
        upload = SimpleUploadedFile('thumbnail.png', image.getvalue(), content_type='image/png')
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(self.add_url, self.form_data(
                title='Online course', course_type=Course.CourseType.EXTERNAL,
                subject='', linked_class='', term='', image=upload,
            ))
            self.assertEqual(response.status_code, 302)
            course = Course.objects.get(title='Online course')
            self.assertEqual(course.slug, 'online-course')
            self.assertTrue(course.image.storage.exists(course.image.name))

    def test_change_course_preserves_readonly_slug(self):
        original_slug = self.course.slug
        response = self.client.post(self.change_url(self.course), self.form_data(
            title='Changed title', slug='forged', learning_objectives='Updated',
        ))
        self.assertEqual(response.status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, 'Changed title')
        self.assertEqual(self.course.slug, original_slug)
        self.assertEqual(self.course.learning_objectives, 'Updated')

    def test_add_rejects_missing_internal_subject_class_and_term(self):
        response = self.client.post(self.add_url, self.form_data(subject='', linked_class='', term=''))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Internal courses require a Subject, a Linked Class, and a Term.')
        self.assertEqual(Course.objects.count(), 1)

    def test_publish_valid_and_invalid_courses_individually(self):
        invalid = Course.objects.create(
            title='', teacher=self.teacher, course_type=Course.CourseType.INTERNAL,
            linked_class=self.school_class, term=self.term,
        )
        invalid_teacher = Course.objects.create(
            title='No teacher', course_type=Course.CourseType.EXTERNAL,
        )
        response = self.action('publish_courses', [self.course, invalid, invalid_teacher])
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        invalid.refresh_from_db()
        invalid_teacher.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.PUBLISHED)
        self.assertEqual(invalid.status, Course.Status.DRAFT)
        self.assertEqual(invalid.title, '')
        self.assertEqual(invalid_teacher.status, Course.Status.DRAFT)
        self.assertTrue(CourseEnrollment.objects.filter(course=self.course, student=self.student).exists())
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course, student=self.other_student).exists())
        self.assertFalse(CourseEnrollment.objects.filter(course__in=[invalid, invalid_teacher]).exists())
        self.assertContains(response, 'Internal courses require a Subject, a Linked Class, and a Term.')
        self.assertContains(response, 'Teacher')
        self.assertContains(response, f'#{invalid.pk}')
        self.assertContains(response, f'#{invalid_teacher.pk}')

    def test_publish_rejects_missing_class_and_term_and_preserves_title(self):
        invalid = Course.objects.create(
            teacher=self.teacher, course_type=Course.CourseType.INTERNAL, subject=self.subject,
        )
        response = self.action('publish_courses', [invalid])
        invalid.refresh_from_db()
        self.assertEqual(invalid.status, Course.Status.DRAFT)
        self.assertEqual(invalid.title, '')
        self.assertFalse(CourseEnrollment.objects.filter(course=invalid).exists())
        self.assertContains(response, 'Internal courses require a Subject, a Linked Class, and a Term.')

    def test_publish_rejects_external_course_without_title(self):
        invalid = Course.objects.create(title='', teacher=self.teacher, course_type=Course.CourseType.EXTERNAL)
        response = self.action('publish_courses', [invalid])
        invalid.refresh_from_db()
        self.assertEqual(invalid.status, Course.Status.DRAFT)
        self.assertContains(response, 'External (Online Academy) courses require a Title.')

    def test_staff_with_change_permission_can_publish_repeatedly(self):
        staff = CustomUser.objects.create_user(username='course-editor', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='lsalms', codename='change_course'))
        self.client.force_login(staff)
        for _ in range(2):
            response = self.action('publish_courses', [self.course])
            self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.PUBLISHED)
        self.assertEqual(CourseEnrollment.objects.filter(course=self.course, student=self.student).count(), 1)

    def test_publish_handles_missing_related_object_during_validation(self):
        other = Course.objects.create(title='External', teacher=self.teacher, course_type=Course.CourseType.EXTERNAL)
        original_clean = Course.clean

        def clean_with_missing_relation(course):
            if course.pk == other.pk:
                raise Course.subject.RelatedObjectDoesNotExist('subject is missing')
            return original_clean(course)

        with patch.object(Course, 'clean', clean_with_missing_relation):
            response = self.action('publish_courses', [self.course, other])
        self.course.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.PUBLISHED)
        self.assertEqual(other.status, Course.Status.DRAFT)
        self.assertContains(response, f'#{other.pk}')
        self.assertContains(response, 'subject is missing')

    def test_archive_saves_each_course_without_deleting_enrollments(self):
        self.action('publish_courses', [self.course])
        enrollment = CourseEnrollment.objects.get(course=self.course, student=self.student)
        before = self.course.updated_at
        response = self.action('archive_courses', [self.course])
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.ARCHIVED)
        self.assertGreater(self.course.updated_at, before)
        self.assertTrue(CourseEnrollment.objects.filter(pk=enrollment.pk).exists())

    def test_anonymous_and_unprivileged_staff_cannot_access_or_publish(self):
        self.client.logout()
        for url in (self.list_url, self.add_url, self.change_url(self.course)):
            self.assertEqual(self.client.get(url).status_code, 302)
        staff = CustomUser.objects.create_user(username='unprivileged', is_staff=True)
        self.client.force_login(staff)
        for url in (self.list_url, self.add_url, self.change_url(self.course)):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.action('publish_courses', [self.course], follow=False).status_code, 403)
        self.course.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.DRAFT)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_view_only_staff_cannot_publish(self):
        staff = CustomUser.objects.create_user(username='viewer', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='lsalms', codename='view_course'))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(self.client.get(self.change_url(self.course)).status_code, 200)
        self.assertEqual(self.client.get(self.add_url).status_code, 403)
        for action in ('publish_courses', 'archive_courses'):
            with self.subTest(action=action):
                self.action(action, [self.course], follow=False)
                self.course.refresh_from_db()
                self.assertEqual(self.course.status, Course.Status.DRAFT)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())