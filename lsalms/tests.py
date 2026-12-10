# lsalms/tests.py

from django.test import TestCase, override_settings
from django.urls import reverse
from django.conf import settings
from django.utils import timezone
from datetime import timedelta

# Import your models from both apps
from core.models import Student, Teacher, Guardian, Class, Subject, Term, Session, CustomUser, ClassSubjectAssignment
from .models import Course, CourseEnrollment, Module, Lesson, ContentBlock, GradedActivity, LessonProgress

# === Test Suite for the LSALMS Application ===

@override_settings(AUTO_CREATE_PROFILES=True)
class AcademySubscriptionSafetyTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(username='academy-student', role='student')
        self.student = self.user.student
        self.client.force_login(self.user)
        self.course = Course.objects.create(
            title='Public academy course', course_type='EXTERNAL',
            status='PUBLISHED', is_subscription_based=True,
        )

    def subscribe(self):
        return self.client.post(reverse('lsalms:subscribe_to_course', args=[self.course.pk]))

    def test_paid_post_does_not_grant_access(self):
        response = self.subscribe()
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_paid_retries_preserve_expired_and_active_entitlements(self):
        for offset in (-5, 5):
            with self.subTest(offset=offset):
                expiry = timezone.now().date() + timedelta(days=offset)
                enrollment, _ = CourseEnrollment.objects.update_or_create(
                    student=self.student, course=self.course,
                    defaults={'subscription_end_date': expiry},
                )
                self.subscribe()
                self.subscribe()
                enrollment.refresh_from_db()
                self.assertEqual(enrollment.subscription_end_date, expiry)

    def test_free_enrolment_is_active_and_retries_do_not_extend_access(self):
        self.course.is_subscription_based = False
        self.course.save()
        self.subscribe()
        enrollment = CourseEnrollment.objects.get(student=self.student, course=self.course)
        self.assertTrue(enrollment.is_active())
        expiry = timezone.now().date() + timedelta(days=10)
        enrollment.subscription_end_date = expiry
        enrollment.save()
        self.subscribe()
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.subscription_end_date, expiry)
        self.assertEqual(CourseEnrollment.objects.filter(course=self.course).count(), 1)

    def test_nonpublic_courses_are_rejected_without_enrolment(self):
        for course_type, status in [('EXTERNAL', 'DRAFT'), ('EXTERNAL', 'ARCHIVED'), ('INTERNAL', 'PUBLISHED')]:
            with self.subTest(course_type=course_type, status=status):
                Course.objects.filter(pk=self.course.pk).update(course_type=course_type, status=status)
                response = self.subscribe()
                self.assertEqual(response.status_code, 404)
                self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_public_sales_and_confirmation_pages_reject_nonpublic_courses(self):
        for course_type, status in [('EXTERNAL', 'DRAFT'), ('EXTERNAL', 'ARCHIVED'), ('INTERNAL', 'PUBLISHED')]:
            Course.objects.filter(pk=self.course.pk).update(course_type=course_type, status=status)
            for name in ('academy_course_detail', 'course_subscription_confirm'):
                with self.subTest(course_type=course_type, status=status, name=name):
                    response = self.client.get(reverse('lsalms:' + name, args=[self.course.slug]))
                    self.assertEqual(response.status_code, 404)

    def test_guardian_confirmation_does_not_crash_or_create_enrolment(self):
        guardian = CustomUser.objects.create_user(username='academy-guardian', role='guardian')
        self.client.force_login(guardian)
        response = self.client.get(reverse('lsalms:course_subscription_confirm', args=[self.course.slug]))
        self.assertEqual(response.status_code, 302)
        self.subscribe()
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_get_cannot_enrol(self):
        response = self.client.get(reverse('lsalms:subscribe_to_course', args=[self.course.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_anonymous_post_requires_login(self):
        self.client.logout()
        response = self.subscribe()
        self.assertEqual(response.status_code, 302)
        self.assertIn('next=', response.url)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_free_post_requires_csrf_token(self):
        from django.test import Client
        self.course.is_subscription_based = False
        self.course.save()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse('lsalms:subscribe_to_course', args=[self.course.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(CourseEnrollment.objects.filter(course=self.course).exists())

    def test_paid_confirmation_does_not_advertise_free_checkout(self):
        response = self.client.get(reverse('lsalms:course_subscription_confirm', args=[self.course.slug]))
        self.assertContains(response, 'Online payment is not available yet.')
        self.assertContains(response, reverse('contact_us'))
        self.assertNotContains(response, 'Confirm &amp; Enroll for Free')
        # Base navigation includes a logout form CSRF token, so check that the
        # free enrolment form action is absent instead of asserting no CSRF exists.
        free_subscribe_url = reverse('lsalms:subscribe_to_course', args=[self.course.pk])
        self.assertNotContains(response, f'action="{free_subscribe_url}"')

    def test_catalogue_excludes_internal_and_draft_courses(self):
        hidden = Course.objects.create(title='Hidden course', course_type='EXTERNAL', status='DRAFT')
        internal = Course.objects.create(title='School course', course_type='INTERNAL', status='PUBLISHED')
        response = self.client.get(reverse('lsalms:academy_hub'))
        self.assertEqual(list(response.context['courses']), [self.course])
        self.assertNotIn(hidden, response.context['courses'])
        self.assertNotIn(internal, response.context['courses'])

class LMSCoreWorkflowTests(TestCase):
    """
    This test suite covers the entire core workflow from a teacher creating a course
    to a student accessing it, ensuring all automation works as expected.
    """

    def setUp(self):
        """
        This method runs BEFORE every single test function.
        It sets up a clean, predictable set of data for each test to use.
        """
        # 1. Create Users
        self.teacher_user = CustomUser.objects.create_user(username='testteacher', password='password', role='teacher')
        self.student_user = CustomUser.objects.create_user(username='teststudent', password='password', role='student')
        self.admin_user = CustomUser.objects.create_superuser(username='testadmin', password='password')

        # 2. Create Academic Structure
        self.session = Session.objects.create(start_date=timezone.now().date(), end_date=timezone.now().date() + timedelta(days=90), is_active=True)
        self.term = Term.objects.create(session=self.session, name='First Term', start_date=timezone.now().date(), end_date=timezone.now().date() + timedelta(days=30), is_active=True)
        self.school_class = Class.objects.create(name='Primary 5', school_level='Primary')
        self.subject = Subject.objects.create(name='Mathematics', description='Maths')
        
        # Link subject to the class
        ClassSubjectAssignment.objects.create(class_assigned=self.school_class, subject=self.subject, session=self.session, term=self.term)

        # 3. Create Profiles
        self.teacher = self.teacher_user.teacher
        self.student = self.student_user.student
        self.student.current_class = self.school_class
        self.student.save()

    def test_teacher_can_create_internal_course(self):
        """
        Tests if a logged-in teacher can successfully create a new internal course.
        """
        self.client.login(username='testteacher', password='password')
        
        create_course_url = reverse('lsalms:course_create')
        
        course_data = {
            'course_type': 'INTERNAL',
            'linked_class': self.school_class.pk,
            'term': self.term.pk,
            'subject': self.subject.pk,
            'learning_objectives': 'Test objectives'
        }
        
        # Simulate a POST request to the create view
        response = self.client.post(create_course_url, course_data)
        
        # Check 1: Was the course actually created?
        self.assertEqual(Course.objects.count(), 1)
        new_course = Course.objects.first()
        self.assertEqual(new_course.subject, self.subject)
        self.assertEqual(new_course.teacher, self.teacher_user)
        
        # Check 2: Were we redirected to the Course Builder page?
        self.assertRedirects(response, reverse('lsalms:course_manage', kwargs={'slug': new_course.slug}))

        # Test passed (no unicode in printed output to avoid cp1252 encoding issues on Windows)
        print("PASSED: test_teacher_can_create_internal_course")

    def test_course_publish_signal_triggers_auto_enrollment(self):
        """
        Tests the most critical piece of automation: Does publishing a course
        automatically create CourseEnrollment records via the Django signal?
        """
        # 1. A teacher creates a course (it starts as a DRAFT)
        course = Course.objects.create(
            teacher=self.teacher_user,
            course_type='INTERNAL',
            status='DRAFT',
            linked_class=self.school_class,
            term=self.term,
            subject=self.subject
        )
        
        # Check 1: Before publishing, the student should NOT be enrolled.
        self.assertEqual(CourseEnrollment.objects.filter(student=self.student, course=course).count(), 0)
        
        # 2. The teacher now publishes the course.
        course.status = Course.Status.PUBLISHED
        course.save() # This is what triggers the post_save signal
        
        # Check 2: After publishing, the student SHOULD now be enrolled.
        self.assertTrue(CourseEnrollment.objects.filter(student=self.student, course=course).exists())
        self.assertEqual(CourseEnrollment.objects.count(), 1)
        
        # Avoid emoji to prevent Windows cp1252 encoding errors during test runs
        print("PASSED: test_course_publish_signal_triggers_auto_enrollment")

    def test_student_can_see_enrolled_course_on_dashboard(self):
        """
        Tests if a student can see their course on the dashboard after being auto-enrolled.
        """
        # 1. Setup: Create and publish a course, which auto-enrolls the student.
        course = Course.objects.create(
            teacher=self.teacher_user,
            course_type='INTERNAL',
            status='PUBLISHED', # Create it as published to trigger the signal
            linked_class=self.school_class,
            term=self.term,
            subject=self.subject
        )
        
        # 2. Log in as the student and go to their dashboard
        self.client.login(username='teststudent', password='password')
        dashboard_url = reverse('student_dashboard')
        response = self.client.get(dashboard_url)
        
        # Check 1: The page should load successfully.
        self.assertEqual(response.status_code, 200)
        
        # Check 2: The context variable for internal enrollments should contain our course.
        self.assertIn('lms_internal_enrollments', response.context)
        enrollments_in_context = response.context['lms_internal_enrollments']
        self.assertEqual(len(enrollments_in_context), 1)
        self.assertEqual(enrollments_in_context[0].course, course)
        
        # Check 3: The course title should be rendered in the final HTML.
        self.assertContains(response, course.get_course_title())

        print("PASSED: test_student_can_see_enrolled_course_on_dashboard")

    def test_student_cannot_see_draft_course(self):
        """
        Tests that a student cannot see a course that is still a draft, even if they are
        somehow enrolled in it.
        """
        # 1. Setup: Create a DRAFT course and MANUALLY enroll the student.
        course = Course.objects.create(
            teacher=self.teacher_user,
            course_type='INTERNAL',
            status='DRAFT',
            linked_class=self.school_class,
            term=self.term,
            subject=self.subject
        )
        CourseEnrollment.objects.create(student=self.student, course=course)
        
        # 2. Log in as the student and go to their dashboard
        self.client.login(username='teststudent', password='password')
        dashboard_url = reverse('student_dashboard')
        response = self.client.get(dashboard_url)
        
        # Check: The course title should NOT be in the HTML.
        self.assertNotContains(response, course.get_course_title())
        # The context list should be empty because our view filters out non-published courses.
        self.assertEqual(len(response.context['lms_internal_enrollments']), 0)
        
        print("PASSED: test_student_cannot_see_draft_course")

    def test_progress_calculation_and_completion(self):
        """
        Tests the lesson completion and progress calculation logic.
        """
        # 1. Setup: Create a course with 2 lessons
        course = Course.objects.create(
            teacher=self.teacher_user,
            status='PUBLISHED',
            course_type='INTERNAL',
            linked_class=self.school_class,
            term=self.term,
            subject=self.subject
        )

        # Use get_or_create here because the post_save signal for Course may already have auto-enrolled
        # when the course was created as PUBLISHED. Using get_or_create avoids IntegrityError on duplicate.
        enrollment, _ = CourseEnrollment.objects.get_or_create(student=self.student, course=course)

        module = Module.objects.create(course=course, title="Test Module")
        lesson1 = Lesson.objects.create(module=module, title="Lesson 1", order=1)
        lesson2 = Lesson.objects.create(module=module, title="Lesson 2", order=2)

        enrollment = CourseEnrollment.objects.get(student=self.student, course=course)
        # Sanity check that the enrollment exists.
        self.assertIsNotNone(enrollment)

        # 2. Log in as student, go to the course detail page
        self.client.login(username='teststudent', password='password')
        course_detail_url = reverse('lsalms:course_detail', kwargs={'slug': course.slug})
        response = self.client.get(course_detail_url)

        # Check 1: Initial progress should be 0%
        self.assertEqual(response.context['progress_percent'], 0)
        self.assertEqual(response.context['next_lesson'], lesson1)

        # 3. Simulate completing the first lesson
    # URL pattern uses 'pk' for lesson id (lsalms.urls -> path('lesson/<int:pk>/complete/') )
        complete_lesson1_url = reverse('lsalms:mark_lesson_complete', kwargs={'pk': lesson1.id})
        self.client.post(complete_lesson1_url)

        # Check 2: Progress should now be 50%
        self.assertEqual(LessonProgress.objects.count(), 1)
        response_after_completion = self.client.get(course_detail_url)
        self.assertEqual(response_after_completion.context['progress_percent'], 50)
        self.assertEqual(response_after_completion.context['next_lesson'], lesson2)

        print("PASSED: test_progress_calculation_and_completion")

    def test_guardian_can_review_an_enrolled_ward_course(self):
        course = Course.objects.create(
            teacher=self.teacher_user,
            status='PUBLISHED',
            course_type='INTERNAL',
            linked_class=self.school_class,
            term=self.term,
            subject=self.subject,
        )
        guardian_user = CustomUser.objects.create_user(
            username='course-guardian', password='password', role='guardian'
        )
        self.student.student_guardian = guardian_user.guardian
        self.student.save(update_fields=['student_guardian'])

        self.client.login(username='course-guardian', password='password')
        response = self.client.get(
            reverse('lsalms:course_detail', kwargs={'slug': course.slug}),
            {'student_id': self.student.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['student'], self.student)
        self.assertTrue(response.context['is_guardian_view'])
