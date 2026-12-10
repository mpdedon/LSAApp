from datetime import date, timedelta

from django.test import TestCase
from django.urls import resolve, reverse
from django.utils import timezone

from core.models import (
    Assessment,
    AssessmentSubmission,
    Class,
    CustomUser,
    Exam,
    ExamSubmission,
    Guardian,
    Session,
    Student,
    Subject,
    Term,
)
from core.teacher.views import assessment_submissions_list, exam_submissions_list


class SubmissionWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher_user = CustomUser.objects.create_user(
            username='submission_teacher', password='password', role='teacher'
        )
        cls.student_user = CustomUser.objects.create_user(
            username='submission_student', password='password', role='student',
            first_name='Pending', last_name='Student'
        )
        cls.other_student_user = CustomUser.objects.create_user(
            username='other_submission_student', password='password', role='student'
        )
        guardian_user = CustomUser.objects.create_user(
            username='submission_guardian', password='password', role='guardian'
        )
        guardian = Guardian.objects.create(user=guardian_user, address='1 Main St')
        cls.school_class = Class.objects.create(name='Submission Class')
        cls.session = Session.objects.create(
            start_date=date.today(), end_date=date.today() + timedelta(days=180), is_active=True
        )
        cls.term = Term.objects.create(
            session=cls.session, name='First Term', start_date=date.today(),
            end_date=date.today() + timedelta(days=90), is_active=True
        )
        cls.subject = Subject.objects.create(name='Submission Subject', description='')
        cls.student = Student.objects.create(
            user=cls.student_user, date_of_birth=date(2010, 1, 1), gender='F',
            student_guardian=guardian, relationship='Parent', current_class=cls.school_class
        )
        cls.other_student = Student.objects.create(
            user=cls.other_student_user, date_of_birth=date(2010, 1, 1), gender='M',
            relationship='Parent', current_class=cls.school_class
        )

    def _create_assessment(self):
        return Assessment.objects.create(
            title='Attempt Assessment', term=self.term, subject=self.subject,
            class_assigned=self.school_class, created_by=self.teacher_user,
            due_date=timezone.now() + timedelta(days=1), is_approved=True,
        )

    def _create_exam(self):
        return Exam.objects.create(
            title='Attempt Exam', term=self.term, subject=self.subject,
            class_assigned=self.school_class, created_by=self.teacher_user,
            due_date=timezone.now() + timedelta(days=1), is_approved=True,
        )

    def test_submission_list_urls_resolve_to_teacher_handlers(self):
        self.assertIs(resolve(reverse('assessment_submissions_list', args=[1])).func, assessment_submissions_list)
        self.assertIs(resolve(reverse('exam_submissions_list', args=[1])).func, exam_submissions_list)

    def test_assessment_list_keeps_pending_earlier_attempt_grade_link(self):
        assessment = self._create_assessment()
        pending_attempt = AssessmentSubmission.objects.create(
            assessment=assessment, student=self.student, attempt_number=1,
            is_completed=True, requires_manual_review=True, is_graded=False,
        )
        later_attempt = AssessmentSubmission.objects.create(
            assessment=assessment, student=self.student, attempt_number=2,
            is_completed=True, requires_manual_review=True, is_graded=True,
        )
        self.client.force_login(self.teacher_user)

        response = self.client.get(reverse('assessment_submissions_list', args=[assessment.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['pending_manual_grade_count'], 1)
        self.assertContains(response, reverse('grade_essay_assessment', args=[pending_attempt.pk]))
        self.assertNotContains(response, reverse('grade_essay_assessment', args=[later_attempt.pk]))

    def test_exam_list_keeps_transferred_student_pending_attempt_grade_link(self):
        exam = self._create_exam()
        pending_attempt = ExamSubmission.objects.create(
            exam=exam, student=self.student, is_completed=True,
            requires_manual_review=True, is_graded=False,
        )
        self.student.current_class = None
        self.student.save(update_fields=['current_class'])
        self.client.force_login(self.teacher_user)

        response = self.client.get(reverse('exam_submissions_list', args=[exam.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['pending_manual_grade_count'], 1)
        self.assertContains(response, reverse('grade_essay_exam', args=[pending_attempt.pk]))

    def test_other_student_cannot_submit_an_assessment_attempt(self):
        assessment = self._create_assessment()
        submission = AssessmentSubmission.objects.create(
            assessment=assessment, student=self.student, answers={}, is_completed=False
        )
        self.client.force_login(self.other_student_user)

        response = self.client.post(reverse('submit_assessment', args=[submission.pk]))

        self.assertEqual(response.status_code, 404)
        submission.refresh_from_db()
        self.assertFalse(submission.is_completed)
        self.assertEqual(submission.answers, {})

    def test_other_student_cannot_open_an_assessment_attempt(self):
        assessment = self._create_assessment()
        submission = AssessmentSubmission.objects.create(
            assessment=assessment, student=self.student, answers={}, is_completed=False
        )
        self.client.force_login(self.other_student_user)

        response = self.client.get(reverse('take_assessment', args=[submission.pk]))

        self.assertEqual(response.status_code, 404)

    def test_guardian_cannot_access_or_bulk_update_guardians(self):
        target_user = CustomUser.objects.create_user(
            username='target_guardian', password='password', role='guardian'
        )
        target_guardian = Guardian.objects.create(user=target_user, address='2 Main St')
        self.client.force_login(target_user)

        list_response = self.client.get(reverse('guardian_list'))
        bulk_response = self.client.post(reverse('bulk_update_guardians'), {
            'action': 'mark_left',
            'selected_guardians': [target_guardian.user_id],
        })

        self.assertEqual(list_response.status_code, 403)
        self.assertEqual(bulk_response.status_code, 403)
        target_guardian.refresh_from_db()
        self.assertEqual(target_guardian.status, 'active')