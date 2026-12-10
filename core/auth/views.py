# core/auth/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import TemplateView
from django.contrib.auth.views import PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.sessions.models import Session
from django.contrib.messages.views import SuccessMessageMixin
from django.utils.translation import gettext_lazy as _
from django.utils import timezone
from django.urls import reverse, reverse_lazy, NoReverseMatch
from django.db.models import Count, Sum, Q, F, Window, OuterRef, Subquery, IntegerField, Value, Prefetch, Max
from django.db.models.functions import Rank, Coalesce
from datetime import timedelta
from collections import defaultdict
from decimal import Decimal
from core.models import CustomUser, Student, Teacher, Guardian, Assignment, Result, Attendance, Subject, Class, Payment, ClassSubjectAssignment
from core.models import Session, Term, Message, Assessment, Exam, Notification, AssignmentSubmission, AcademicAlert, TeacherAssignment
from core.models import FinancialRecord, PaymentReceipt, StudentFeeRecord, AssessmentSubmission, ExamSubmission, SessionalResult, Enrollment
from lsalms.models import Course, CourseEnrollment
from django.db.models import Sum, Avg, Count
from django.views.generic.edit import FormView
from django.contrib import messages
from core.guardian.forms import GuardianRegistrationForm
from core.teacher.forms import TeacherRegistrationForm
from core.student.forms import MessageForm
from core.auth.forms import LoginForm
from core.registration import save_registration_form
import logging

logger = logging.getLogger(__name__)

User = get_user_model()


def _registration_error_step(form, steps):
    for step, fields in enumerate(steps, start=1):
        if any(field in form.errors for field in fields):
            return step
    return 1

class RegisterView(TemplateView):
    template_name = 'auth/register.html'

    # You can override get_context_data if you need to pass additional context
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return context

# Custom Guardian Registration
class GuardianRegisterView(FormView):
    template_name = 'auth/guardian_register_wizard.html'

    def get(self, request, *args, **kwargs):
        form = GuardianRegistrationForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request, *args, **kwargs):
        form = GuardianRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            if save_registration_form(form):
                messages.success(request, "Registration successful! Please login with your credentials.")
                return redirect('login')

        return render(request, self.template_name, {
            'form': form,
            'registration_error_step': _registration_error_step(form, [
                ('username', 'email', 'password1', 'password2'),
                ('first_name', 'last_name', 'gender', 'contact', 'address', 'nin'),
                ('ndpr_consent',),
            ]),
        })

    def form_invalid(self, form):
        messages.error(self.request, "There was an error with the registration. Please try again.")
        return super().form_invalid(form)

# Custom Teacher Registration
class TeacherRegisterView(FormView):
    template_name = 'auth/teacher_register_wizard.html'

    def get(self, request, *args, **kwargs):
        form = TeacherRegistrationForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request, *args, **kwargs):
        form = TeacherRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            if save_registration_form(form):
                messages.success(request, "Registration successful! Please login with your credentials.")
                return redirect('login')
        return render(request, self.template_name, {
            'form': form,
            'registration_error_step': _registration_error_step(form, [
                ('username', 'email', 'password1', 'password2'),
                ('first_name', 'last_name', 'gender', 'contact', 'date_of_birth', 'address'),
                ('nin', 'highest_education'),
                ('ndpr_consent',),
            ]),
        })
    
    def form_invalid(self, form):
        messages.error(self.request, "There was an error with the registration. Please try again.")
        return super().form_invalid(form)

# Login view
class CustomLoginView(LoginView):
    template_name = 'auth/login.html'
    form_class = LoginForm

    def get_success_url(self):
        user = self.request.user
        logger.info(f"Login successful: User: {user.username}, Role: {user.role}")

        # Redirection based on user roles
        if user.is_superuser:
            return reverse_lazy('school-setup')
        elif user.role == 'teacher':
            return reverse_lazy('teacher_dashboard')
        elif user.role == 'student':
            return reverse_lazy('student_dashboard')
        elif user.role == 'guardian':
            return reverse_lazy('guardian_dashboard')
        else:
            logger.warning(f"Unknown role for user {user.username}. Redirecting to login.")
            return reverse_lazy('login')

    def form_invalid(self, form):
        username = form.cleaned_data.get('username', 'Unknown')
        logger.warning(f"Invalid login attempt: {username}")

        # Add a generic error message  
        return super().form_invalid(form)

    def form_valid(self, form):
        # Log successful login and handle login process
        try:
            user = form.get_user()
            logger.info(f"Login successful for user: {user.username}")
            login(self.request, user)
            return super().form_valid(form)
        except Exception as e:
            logger.error(f"Error during login for user: {form.cleaned_data.get('username')}. Error: {str(e)}")
            form.add_error(None, _("An unexpected error occurred. Please try again."))
            return super().form_invalid(form)

# Admin dashboard view
def admin_required(login_url=None):
    return user_passes_test(lambda u: u.is_superuser, login_url=login_url or '/login/')

@login_required
@admin_required() # Apply decorator
def admin_dashboard(request):
    now = timezone.now()
    active_term = Term.objects.filter(is_active=True).select_related('session').first()
    active_session = active_term.session if active_term else None
    
    # Debug: Print to console
    print(f"DEBUG - Active Term: {active_term}")
    print(f"DEBUG - Active Session: {active_session}")
    if active_term:
        print(f"DEBUG - Term Name: {active_term.name}, Session Name: {active_session.name}")
    
    # === CORE STATISTICS ===
    student_count = Student.objects.filter(status='active').count()
    dormant_students = Student.objects.filter(status='dormant').count()
    left_students = Student.objects.filter(status='left').count()
    total_students = Student.objects.count()
    
    teacher_count = Teacher.objects.filter(status='active').count()
    dormant_teachers = Teacher.objects.filter(status='dormant').count()
    
    guardian_count = Guardian.objects.filter(status='active').count()
    class_count = Class.objects.count()
    subject_count = Subject.objects.count()
    
    # === GROWTH TRENDS (last 30 days) ===
    thirty_days_ago = now - timedelta(days=30)
    new_students = Student.objects.filter(user__date_joined__gte=thirty_days_ago).count()
    new_teachers = Teacher.objects.filter(user__date_joined__gte=thirty_days_ago).count()
    new_guardians = Guardian.objects.filter(user__date_joined__gte=thirty_days_ago).count()
    
    # === ACADEMIC PERFORMANCE ===
    if active_term:
        # Results statistics
        approved_results = Result.objects.filter(term=active_term, is_approved=True).count()
        pending_results = Result.objects.filter(term=active_term, is_approved=False).count()
        
        # Submission statistics
        total_assignments = Assignment.objects.filter(term=active_term, active=True).count()
        total_assessments = Assessment.objects.filter(term=active_term, is_approved=True).count()
        total_exams = Exam.objects.filter(term=active_term, is_approved=True).count()
        
        assignment_submissions = AssignmentSubmission.objects.filter(assignment__term=active_term).count()
        assessment_submissions = AssessmentSubmission.objects.filter(assessment__term=active_term).count()
        exam_submissions = ExamSubmission.objects.filter(exam__term=active_term).count()
        
        # Average GPA calculation
        avg_gpa = Result.objects.filter(term=active_term, is_approved=True).aggregate(
            avg=Avg('calculated_gpa')
        )['avg'] or 0
    else:
        approved_results = pending_results = 0
        total_assignments = total_assessments = total_exams = 0
        assignment_submissions = assessment_submissions = exam_submissions = 0
        avg_gpa = 0
    
    # === FINANCIAL OVERVIEW ===
    if active_term:
        total_fees_expected = FinancialRecord.objects.filter(term=active_term).aggregate(
            total=Sum('net_fee')
        )['total'] or Decimal('0')
        
        total_collected = Payment.objects.filter(
            financial_record__term=active_term
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
        
        outstanding_fees = total_fees_expected - total_collected
        collection_rate = (total_collected / total_fees_expected * 100) if total_fees_expected > 0 else 0
        
        # Payment statistics (last 30 days)
        recent_payments = Payment.objects.filter(
            created_at__gte=thirty_days_ago
        ).aggregate(
            total=Sum('amount'),
            count=Count('id')
        )
        recent_payment_amount = recent_payments['total'] or Decimal('0')
        recent_payment_count = recent_payments['count'] or 0
    else:
        total_fees_expected = total_collected = outstanding_fees = Decimal('0')
        collection_rate = 0
        recent_payment_amount = Decimal('0')
        recent_payment_count = 0
    
    # === ATTENDANCE OVERVIEW ===
    if active_term:
        attendance_stats = Attendance.objects.filter(term=active_term).aggregate(
            total=Count('id'),
            present=Count('id', filter=Q(is_present=True))
        )
        total_attendance_records = attendance_stats['total'] or 0
        present_records = attendance_stats['present'] or 0
        attendance_rate = (present_records / total_attendance_records * 100) if total_attendance_records > 0 else 0
    else:
        attendance_rate = total_attendance_records = present_records = 0
    
    # === ENGAGEMENT METRICS ===
    # Messages in last 30 days
    recent_messages = Message.objects.filter(sent_at__gte=thirty_days_ago).count()
    
    # Active notifications
    active_notifications = Notification.objects.filter(
        is_active=True,
        expiry_date__gte=now.date()
    ).count()
    
    # === STUDENTS PER CLASS (for charts) ===
    class_counts_query = Class.objects.annotate(
        num_students=Count('enrolled_students', filter=Q(enrolled_students__status='active'))
    ).order_by('order')
    
    student_counts_by_class_labels = [c.name for c in class_counts_query]
    student_counts_by_class_data = [c.num_students for c in class_counts_query]
    
    # === GENDER DISTRIBUTION ===
    gender_stats = Student.objects.filter(status='active').values('gender').annotate(
        count=Count('id')
    )
    male_students = next((item['count'] for item in gender_stats if item['gender'] == 'M'), 0)
    female_students = next((item['count'] for item in gender_stats if item['gender'] == 'F'), 0)
    
    # === RECENT ACTIVITIES ===
    recent_enrollments = Enrollment.objects.filter(
        student__status='active'
    ).select_related(
        'student__user', 
        'class_enrolled', 
        'session', 
        'term'
    ).order_by('-id')[:5]
    
    recent_results = Result.objects.filter(
        is_approved=True
    ).select_related('student__user', 'term').order_by('-updated_at')[:5]
    
    # === TOP PERFORMING CLASSES (by average GPA) ===
    if active_term:
        top_classes = Result.objects.filter(
            term=active_term,
            is_approved=True
        ).values(
            'student__current_class__name'
        ).annotate(
            avg_gpa=Avg('calculated_gpa'),
            student_count=Count('student')
        ).order_by('-avg_gpa')[:5]
    else:
        top_classes = []
    
    # === LMS STATISTICS ===
    from lsalms.models import Course, CourseEnrollment
    total_courses = Course.objects.count()
    active_courses = Course.objects.filter(is_active=True).count()
    total_enrollments = CourseEnrollment.objects.count()
    
    # === SYSTEM HEALTH ===
    # Users logged in recently (last 7 days)
    seven_days_ago = now - timedelta(days=7)
    active_users = CustomUser.objects.filter(
        last_login__gte=seven_days_ago
    ).count()
    
    # === ADDITIONAL STATISTICS ===
    # Pending approvals count
    pending_assessments = Assessment.objects.filter(is_approved=False).count() if active_term else 0
    pending_exams = Exam.objects.filter(is_approved=False).count() if active_term else 0
    
    # Students without fee records
    students_without_fees = Student.objects.filter(
        status='active'
    ).exclude(
        id__in=FinancialRecord.objects.filter(term=active_term).values_list('student_id', flat=True)
    ).count() if active_term else 0
    
    # Teachers without class assignments
    teachers_without_class = Teacher.objects.filter(
        status='active'
    ).exclude(
        id__in=TeacherAssignment.objects.filter(term=active_term).values_list('teacher_id', flat=True)
    ).count() if active_term else 0
    
    # Debug output for statistics
    print(f"DEBUG - Student Count: {student_count}")
    print(f"DEBUG - Teacher Count: {teacher_count}")
    print(f"DEBUG - Active Users: {active_users}")
    print(f"DEBUG - Total Assignments: {total_assignments if active_term else 'N/A'}")
    print(f"DEBUG - Collection Rate: {collection_rate}%")
    
    context = {
        # Core Statistics
        'student_count': student_count,
        'dormant_students': dormant_students,
        'left_students': left_students,
        'total_students': total_students,
        'teacher_count': teacher_count,
        'dormant_teachers': dormant_teachers,
        'guardian_count': guardian_count,
        'class_count': class_count,
        'subject_count': subject_count,
        
        # Growth Trends
        'new_students': new_students,
        'new_teachers': new_teachers,
        'new_guardians': new_guardians,
        
        # Academic Performance
        'active_term': active_term,
        'active_session': active_session,
        'approved_results': approved_results,
        'pending_results': pending_results,
        'total_assignments': total_assignments,
        'total_assessments': total_assessments,
        'total_exams': total_exams,
        'assignment_submissions': assignment_submissions,
        'assessment_submissions': assessment_submissions,
        'exam_submissions': exam_submissions,
        'avg_gpa': round(float(avg_gpa), 2) if avg_gpa else 0,
        
        # Financial Overview
        'total_fees_expected': total_fees_expected,
        'total_collected': total_collected,
        'outstanding_fees': outstanding_fees,
        'collection_rate': round(float(collection_rate), 1),
        'recent_payment_amount': recent_payment_amount,
        'recent_payment_count': recent_payment_count,
        
        # Attendance
        'attendance_rate': round(float(attendance_rate), 1),
        'total_attendance_records': total_attendance_records,
        'present_records': present_records,
        
        # Engagement
        'recent_messages': recent_messages,
        'active_notifications': active_notifications,
        
        # Charts Data
        'student_counts_by_class_labels': student_counts_by_class_labels,
        'student_counts_by_class_data': student_counts_by_class_data,
        'male_students': male_students,
        'female_students': female_students,
        
        # Recent Activities
        'recent_enrollments': recent_enrollments,
        'recent_results': recent_results,
        'top_classes': top_classes,
        
        # LMS Statistics
        'total_courses': total_courses,
        'active_courses': active_courses,
        'total_enrollments': total_enrollments,
        
        # System Health
        'active_users': active_users,
        'pending_assessments': pending_assessments,
        'pending_exams': pending_exams,
        'students_without_fees': students_without_fees,
        'teachers_without_class': teachers_without_class,
    }

    return render(request, 'setup/dashboard.html', context) 


@login_required
@user_passes_test(lambda u: u.role == 'student', login_url='/login/')
def student_dashboard(request):
    try:
        student = Student.objects.select_related(
            'user', 'current_class'
        ).get(user=request.user)
    except Student.DoesNotExist or student.status != 'active':
        messages.error(request, "Your student profile could not be found.")
        return redirect('login')

    active_term = Term.objects.filter(is_active=True).select_related('session').first()
    if not student.current_class or not active_term:
        messages.warning(request, "Your class or the current academic term is not set. Please contact administration.")
        return render(request, 'student/student_dashboard.html', {'student': student})

    now = timezone.now()
    context = {'student': student, 'term': active_term, 'session': active_term.session, 'now': now,
               'school_level': student.current_class.school_level.lower()}
    

    # --- 1. GAMIFICATION & LEADERBOARD DATA ---
    assignment_subs_count = AssignmentSubmission.objects.filter(student=student).count()
    assessment_subs_count = AssessmentSubmission.objects.filter(student=student).count()
    exam_subs_count = ExamSubmission.objects.filter(student=student).count()

    # The total count is the sum of these individual counts.
    all_submissions_count = assignment_subs_count + assessment_subs_count + exam_subs_count
    
    # This was the debug print that showed "0 0 0 3" - let's make it more informative

    badge_tiers = [
        {'name': 'First Quest!', 'icon': 'bi-rocket-takeoff-fill', 'threshold': 1},
        {'name': 'Consistent Learner', 'icon': 'bi-star-fill', 'threshold': 5},
        {'name': 'Assignment Ace', 'icon': 'bi-award-fill', 'threshold': 10},
        {'name': 'Task Master', 'icon': 'bi-trophy-fill', 'threshold': 20},
    ]
    earned_badges = [badge for badge in badge_tiers if all_submissions_count >= badge['threshold']]
    next_badge = next((badge for badge in badge_tiers if all_submissions_count < badge['threshold']), None)

    context['gamification'] = {
        'submission_count': all_submissions_count,
        'earned_badges': earned_badges,
        'next_badge': next_badge,
        'progress_to_next_badge': (all_submissions_count / next_badge['threshold'] * 100) if next_badge and next_badge['threshold'] > 0 else 100,
    }

    # Leaderboard Data (for the active term)
    assignment_count_sub = AssignmentSubmission.objects.filter(student=OuterRef('pk'), assignment__term=active_term).values('student').annotate(c=Count('pk')).values('c')
    assessment_count_sub = AssessmentSubmission.objects.filter(student=OuterRef('pk'), assessment__term=active_term).values('student').annotate(c=Count('pk')).values('c')
    exam_count_sub = ExamSubmission.objects.filter(student=OuterRef('pk'), exam__term=active_term).values('student').annotate(c=Count('pk')).values('c')

    class_leaderboard_qs = Student.objects.filter(
        current_class=student.current_class, status='active'
    ).select_related('user').annotate(
        num_assignments=Coalesce(Subquery(assignment_count_sub, output_field=IntegerField()), Value(0)),
        num_assessments=Coalesce(Subquery(assessment_count_sub, output_field=IntegerField()), Value(0)),
        num_exams=Coalesce(Subquery(exam_count_sub, output_field=IntegerField()), Value(0)),
    ).annotate(
        term_submission_count=F('num_assignments') + F('num_assessments') + F('num_exams')
    ).annotate(
        rank=Window(expression=Rank(), order_by=F('term_submission_count').desc())
    ).order_by('rank', 'user__first_name')

    context['class_leaderboard'] = class_leaderboard_qs[:5]
    current_student_rank_info = next((s for s in class_leaderboard_qs if s.user.id == student.user.id), None)
    context['current_student_rank'] = current_student_rank_info.rank if current_student_rank_info else 'N/A'


    # --- 2. PREPARE "QUESTS"  ---
    active_quests = []
    past_quests = []

    # --- Fetch ALL submissions for the student, including incomplete ones ---
    all_assignments_subs = {s.assignment_id: s for s in AssignmentSubmission.objects.filter(student=student)}
    all_assessments_subs = {s.assessment_id: s for s in AssessmentSubmission.objects.filter(student=student)}
    all_exams_subs = {s.exam_id: s for s in ExamSubmission.objects.filter(student=student)}

    # Fetch all tasks for the student's class
    assignments = Assignment.objects.filter(class_assigned=student.current_class, active=True)
    assessments = Assessment.objects.filter(class_assigned=student.current_class, is_approved=True)
    exams = Exam.objects.filter(class_assigned=student.current_class, is_approved=True)

    def categorize_task(task, task_type, all_submissions_map):
        submission = all_submissions_map.get(task.id)
        
        # --- NEW, PRIORITIZED LOGIC ---
        status = ""
        is_active = False

        # Priority 1: Check for completion. This overrides everything else.
        if submission and submission.is_completed:
            status = "COMPLETED"
            is_active = False
        
        # Priority 2: If not completed, check if it's overdue. This is the next most important check.
        elif task.due_date and task.due_date < now:
            status = "OVERDUE"
            is_active = False

        # Priority 3: If not completed and not overdue, check for an in-progress attempt (a retake or abandoned task).
        elif submission and not submission.is_completed:
            status = "IN_PROGRESS" # This is a granted retake or an attempt they started and left.
            is_active = True

        # Priority 4: If none of the above, it's a fresh, untouched, and active task.
        else:
            status = "ACTIVE"
            is_active = True

        quest = {
            'type': task_type,
            'obj': task,
            'start_url': reverse(f'start_{task_type}', args=[task.id]),
            'submission': submission,
            'status': status,
        }

        if is_active:
            active_quests.append(quest)
        else:
            past_quests.append(quest)

    # Process all tasks using the new robust logic
    for task in assignments: categorize_task(task, 'assignment', all_assignments_subs)
    for task in assessments: categorize_task(task, 'assessment', all_assessments_subs)
    for task in exams: categorize_task(task, 'exam', all_exams_subs)

    # Sort the lists
    active_quests.sort(key=lambda x: x['obj'].due_date)
    past_quests.sort(key=lambda x: x['obj'].due_date, reverse=True) 

    context['active_quests'] = active_quests
    context['past_quests'] = past_quests

    # --- 3. FETCH OTHER DASHBOARD DATA ---
    context['subjects'] = Subject.objects.filter(class_assignments__class_assigned=student.current_class, class_assignments__term=active_term).distinct()

    attendance_summary = Attendance.objects.filter(student=student, term=active_term).aggregate(
        total_days=Count('id'), present_days=Count('id', filter=Q(is_present=True))
    )
    total_days = attendance_summary.get('total_days', 0)
    present_days = attendance_summary.get('present_days', 0)
    context['attendance_data'] = {
        'total_days': total_days,
        'present_days': present_days,
        'absent_days': total_days - present_days,
        'attendance_percentage': round((present_days / total_days * 100)) if total_days > 0 else 0
    }

    context['financial_data'] = FinancialRecord.objects.filter(student=student, term=active_term).first()
    context['result_data'] = Result.objects.filter(student=student, term=active_term, is_approved=True).first()
    context['archived_results_data'] = Result.objects.filter(student=student, term__is_active=False, is_approved=True, is_archived=True).select_related('term').order_by('-term__start_date')
    context['notifications'] = Notification.objects.filter(Q(audience='student') | Q(audience='all'), is_active=True).exclude(expiry_date__lt=now.date()).order_by('-created_at')

    context['class_teachers'] = Teacher.objects.filter(
        teacherassignment__class_assigned=student.current_class,
        teacherassignment__term=active_term,
        status='active'
    ).select_related('user').distinct()

    received_messages = Message.objects.filter(
        recipient=request.user,
        parent_message__isnull=True 
    ).select_related('sender').order_by('-updated_at')
    
    unread_message_count = received_messages.filter(is_read=False).count()

    context['received_messages'] = received_messages
    
    # Received Messages
    context['unread_message_count'] = unread_message_count

    # Fetch all active enrollments for the student
    all_enrollments = CourseEnrollment.objects.filter(student=student).select_related('course', 'grade_report').order_by('-course__term__start_date', 'course__subject__name')
    
    current_internal_enrollments = []
    previous_internal_enrollments = []
    
    # Separate INTERNAL courses into "Current Term" and "Previous"
    for enrollment in all_enrollments:
        if enrollment.course.course_type == 'INTERNAL':
            # Only include INTERNAL enrollments for the current term/class and only if the course is published
            try:
                course_status = enrollment.course.status
            except Exception:
                course_status = None

            if (
                enrollment.course.term == active_term
                and enrollment.course.linked_class == student.current_class
                and course_status == 'PUBLISHED'
            ):
                current_internal_enrollments.append(enrollment)
            else:
                # Only include INTERNAL courses in the "previous" list if they are published
                # Draft or unpublished internal courses should not be shown to students.
                if course_status == 'PUBLISHED':
                    previous_internal_enrollments.append(enrollment)

    # External courses are always considered "current" if their subscription is active
    context['lms_external_enrollments'] = [e for e in all_enrollments if e.course.course_type == 'EXTERNAL' and e.is_active()]
    # Keep the newer, explicit name for templates while also providing the legacy key
    context['lms_current_internal_enrollments'] = current_internal_enrollments
    # Legacy alias expected by older tests/templates
    context['lms_internal_enrollments'] = list(current_internal_enrollments)
    context['lms_previous_internal_enrollments'] = previous_internal_enrollments
    
    context['primary_multidisciplinary'] = [
        {'name': 'Khan Academy Kids', 'url': 'https://learn.khanacademy.org/khan-academy-kids/', 'description': 'Animated lessons in early literacy, math, and social-emotional learning for ages 2-8.'},
        {'name': 'PBS Kids', 'url': 'https://pbskids.org/', 'description': 'The safest destination for educational games and videos featuring beloved characters.'},
        {'name': 'BrainPOP Jr. (K-3)', 'url': 'https://jr.brainpop.com/', 'description': 'Explains topics in science, math, and social studies through short, funny, animated movies.'},
        {'name': 'Starfall', 'url': 'https://www.starfall.com/', 'description': 'A legendary platform with a powerful, phonics-based approach to reading.'},
        {'name': 'E-Learning for Kids', 'url': 'https://www.e-learningforkids.org/', 'description': 'Free global platform offering animated lessons and games for children across multiple subjects.'},
        {'name': 'Funbrain', 'url': 'https://www.funbrain.com/', 'description': 'Mix of interactive math games, reading puzzles, and literacy games in a kid-safe environment.'},
    ]
    context['primary_maths'] = [
        {'name': 'Prodigy Math Game', 'url': 'https://www.prodigygame.com/', 'description': 'Fantasy role-playing game where success depends on correctly answering curriculum-aligned math questions.'},
        {'name': 'Zearn', 'url': 'https://www.zearn.org/', 'description': 'Blends video "Math Chats" with interactive digital lessons that feel like a private tutor.'},
        {'name': 'SplashLearn', 'url': 'https://www.splashlearn.com/', 'description': 'A visually rich, game-based platform with a comprehensive K-5 curriculum.'},
        {'name': 'Math Playground', 'url': 'https://www.mathplayground.com/', 'description': 'Logic puzzles, visual math activities, and a large collection of math games.'},
        {'name': 'Bedtime Math', 'url': 'http://bedtimemath.org/', 'description': 'Uses quirky story problems to build number sense outside of formal lessons.'},
        {'name': 'PhET Simulations', 'url': 'https://phet.colorado.edu/', 'description': 'Game-like simulations to visually explore complex math and science concepts.'},
        {'name': 'Topmarks – Maths', 'url': 'https://www.topmarks.co.uk/maths-games', 'description': 'Many interactive games categorized by grade and math skill.'},
        {'name': 'Coolmath4Kids', 'url': 'https://www.coolmath4kids.com/', 'description': 'Fun math games and puzzles oriented for primary students.'},
    ]
    context['primary_english'] = [
        {'name': 'Teach Your Monster to Read', 'url': 'https://www.teachyourmonstertoread.com/', 'description': 'An award-winning, phonics-based adventure game that is transformative for early readers.'},
        {'name': 'Epic!', 'url': 'https://www.getepic.com/', 'description': 'The "Netflix for kids\' books." An enormous digital library that fosters a love of reading.'},
        {'name': 'Vooks', 'url': 'https://www.vooks.com/', 'description': 'A streaming service entirely dedicated to animated storybooks for visual learners.'},
        {'name': 'Storyline Online', 'url': 'https://www.storylineonline.net/', 'description': 'A free literacy program where celebrated actors read children\'s books aloud with animations.'},
        {'name': 'ReadTheory', 'url': 'https://readtheory.org/', 'description': 'Adaptive reading comprehension practice with immediate feedback.'},
        {'name': 'Storyberries', 'url': 'https://www.storyberries.com/', 'description': 'Free illustrated stories, many with read-aloud features, for kids.'},
        {'name': 'TypingClub', 'url': 'https://www.typingclub.com/', 'description': 'The best platform for learning touch-typing through a series of fun games and interactive lessons.'},
    ]
    context['primary_science'] = [
        {'name': 'Mystery Science', 'url': 'https://mysteryscience.com/', 'description': 'Short animated video lessons and hands-on "mysteries" that guide discovery.'},
        {'name': 'National Geographic Kids', 'url': 'https://kids.nationalgeographic.com/', 'description': 'Rich visuals, photos, and interactive facts about animals, earth, and science.'},
        {'name': 'NASA Kids’ Club', 'url': 'https://www.nasa.gov/kidsclub/index.html', 'description': 'Space-themed games, animations, and interactive content directly from NASA.'},
        {'name': 'Wonderopolis', 'url': 'https://www.wonderopolis.org/', 'description': 'Presents engaging "Wonders of the Day" that spark curiosity in a visual format.'},
        {'name': 'Science Kids', 'url': 'https://www.sciencekids.co.nz/', 'description': 'Experiments, games, and quizzes in biology, physics, and earth science.'},
    ]
    context['primary_arts'] = [
        {'name': 'Art for Kids Hub', 'url': 'https://www.artforkidshub.com/', 'description': 'Step-by-step drawing video tutorials with a fun, child-friendly presentation.'},
        {'name': 'Tate Kids', 'url': 'https://www.tate.org.uk/kids', 'description': 'Interactive art games, quizzes, and videos about art and famous artists.'},
        {'name': 'Google Arts & Culture', 'url': 'https://artsandculture.google.com/', 'description': 'Virtual tours of museums and interactive artwork exploration for all ages.'},
        {'name': 'Crayola Education', 'url': 'https://www.crayola.com/education/', 'description': 'Crafts, coloring pages, and creative lesson ideas with downloadable templates.'},
        {'name': 'Storyboard That', 'url': 'https://www.storyboardthat.com/', 'description': 'A powerful tool for creating comic-style storyboards and visual stories.'},
    ]
    context['primary_geography'] = [
        {'name': 'Seterra Geography', 'url': 'https://www.geoguessr.com/seterra', 'description': 'An incredibly addictive and effective series of map quiz games.'},
        {'name': 'Sheppard Software – Geography', 'url': 'https://www.sheppardsoftware.com/', 'description': 'Map puzzles, geography quizzes, country games, and interactive maps.'},
        {'name': 'DK Find Out!', 'url': 'https://www.dkfindout.com/uk/', 'description': 'Visual encyclopedic content, animations, and quizzes in geography and history.'},
        {'name': 'BBC Bitesize (Primary)', 'url': 'https://www.bbc.co.uk/bitesize/primary', 'description': 'Animated explainer lessons and quizzes for younger learners in the UK curriculum.'},
        {'name': 'Ducksters', 'url': 'https://www.ducksters.com/', 'description': 'Clean, simple facts, timelines, and map games for history and geography.'},
    ]
    context['primary_values'] = [
        {'name': 'Sesame Street in Communities', 'url': 'https://sesamestreetincommunities.org/', 'description': 'Videos, games, and activities built around empathy, emotional health, and family topics.'},
        {'name': 'Stop, Breathe & Think Kids', 'url': 'https://www.stopbreathethink.com/kids/', 'description': 'Short mindfulness exercises and emotional check-ins suitable for children.'},
        {'name': 'Mind Yeti', 'url': 'https://www.mindyeti.com/', 'description': 'Guided mindfulness sessions (audio) for kids that help with calm and focus.'},
        {'name': 'Second Step', 'url': 'https://www.secondstep.org/', 'description': 'Curriculum and resources for social-emotional learning (some free materials).'},
    ]

    # --- SECONDARY RESOURCES ---
    context['secondary_multidisciplinary'] = [
        {'name': 'Khan Academy', 'url': 'https://www.khanacademy.org/', 'description': 'The undisputed champion of free education, covering all major subjects with a mastery system.'},
        {'name': 'Crash Course (YouTube)', 'url': 'https://www.youtube.com/user/crashcourse', 'description': 'Fast-paced, brilliantly animated video series on history, science, literature, and more.'},
        {'name': 'Ted-Ed', 'url': 'https://ed.ted.com/', 'description': 'A massive library of incredible animated videos explaining complex questions, with full lessons.'},
        {'name': 'CK-12', 'url': 'https://www.ck12.org/', 'description': 'Free interactive textbook-style modules, simulations, and concept videos.'},
        {'name': 'BrainPOP', 'url': 'https://www.brainpop.com/', 'description': 'Uses witty animated movies to break down complex topics for a teenage audience.'},
        {'name': 'OpenStax', 'url': 'https://openstax.org/', 'description': 'Free, high-quality, peer-reviewed textbooks for college and AP-level courses.'},
    ]
    context['secondary_stem'] = [
        {'name': 'Brilliant.org', 'url': 'https://brilliant.org/', 'description': 'Teaches math and science through interactive, gamified problem-solving.'},
        {'name': '3Blue1Brown (YouTube)', 'url': 'https://www.youtube.com/c/3blue1brown', 'description': 'Stunning animations that provide deep, visual intuition for complex math topics.'},
        {'name': 'Desmos', 'url': 'https://www.desmos.com/', 'description': 'A beautiful, interactive graphing calculator that allows students to play with functions.'},
        {'name': 'GeoGebra', 'url': 'https://www.geogebra.org/', 'description': 'Interactive geometry, algebra, and calculus tools with visual simulations.'},
        {'name': 'Art of Problem Solving', 'url': 'https://artofproblemsolving.com/', 'description': 'The premier community and resource for high-performing math students.'},
        {'name': 'Mark Rober (YouTube)', 'url': 'https://www.youtube.com/c/MarkRober', 'description': 'A former NASA engineer making science and engineering fun through real-world projects.'},
        {'name': 'Wolfram Alpha', 'url': 'https://www.wolframalpha.com/', 'description': 'A computational knowledge engine that can solve equations and answer questions.'},
        {'name': 'ChemCollective', 'url': 'http://chemcollective.org/', 'description': 'Virtual labs and scenario-based chemistry exercises.'},
        {'name': 'BioInteractive', 'url': 'https://www.biointeractive.org/', 'description': 'Multimedia biology lessons and interactive modules from HHMI.'},
    ]
    context['secondary_english'] = [
        {'name': 'Purdue OWL', 'url': 'https://owl.purdue.edu/', 'description': 'The definitive free resource for writing, grammar, citation, and style guides.'},
        {'name': 'SparkNotes', 'url': 'https://www.sparknotes.com/', 'description': 'Literature summaries, chapter-by-chapter analyses, and study guides.'},
        {'name': 'Goodreads', 'url': 'https://www.goodreads.com/', 'description': 'Transforms reading into a social, trackable hobby with challenges and community reviews.'},
        {'name': 'Heimler\'s History (YouTube)', 'url': 'https://www.youtube.com/c/HeimlersHistory', 'description': 'A phenomenon among AP History students for his fast-paced and effective teaching style.'},
    ]
    context['secondary_languages'] = [
        {'name': 'Duolingo', 'url': 'https://www.duolingo.com/', 'description': 'The undisputed leader in gamified language learning with a habit-forming system.'},
        {'name': 'Memrise', 'url': 'https://www.memrise.com/', 'description': 'Vocabulary learning with spaced repetition, mnemonics, and video clips.'},
        {'name': 'LanguageTransfer', 'url': 'https://www.languagetransfer.org/', 'description': 'An audio-based, free method for learning the thinking process behind several languages.'},
        {'name': 'Clozemaster', 'url': 'https://www.clozemaster.com/', 'description': 'Gamified contextual vocabulary practice for intermediate and advanced learners.'},
        {'name': 'Busuu', 'url': 'https://www.busuu.com/', 'description': 'Language courses with community feedback on speaking and writing exercises.'},
    ]
    context['secondary_ict'] = [
        {'name': 'CS50 (by Harvard)', 'url': 'https://www.edx.org/course/introduction-computer-science-harvardx-cs50x', 'description': 'Widely considered the best introductory computer science course in the world.'},
        {'name': 'freeCodeCamp', 'url': 'https://www.freecodecamp.org/', 'description': 'A proven, project-based curriculum that takes students from zero to job-ready for free.'},
        {'name': 'Code.org', 'url': 'https://code.org/', 'description': 'The most accessible entry point into computer science, with "Hour of Code" and block-based lessons.'},
        {'name': 'Scratch', 'url': 'https://scratch.mit.edu/', 'description': 'A visual programming language from MIT that lets you create your own games and animations.'},
        {'name': 'GitHub Learning Lab', 'url': 'https://lab.github.com/', 'description': 'Interactive modules to learn Git, repositories, and modern coding workflows.'},
        {'name': 'Replit', 'url': 'https://replit.com/', 'description': 'An online coding environment for many languages with multiplayer collaboration.'},
        {'name': 'Canva', 'url': 'https://www.canva.com/', 'description': 'An intuitive graphic design tool to create presentations, videos, and graphics.'},
    ]
    context['secondary_vocational'] = [
        {'name': 'Instructables', 'url': 'https://www.instructables.com/', 'description': 'Step-by-step project guides for DIY, crafts, electronics, and practical skills.'},
        {'name': 'Alison', 'url': 'https://alison.com/', 'description': 'A huge library of free vocational and certificate courses in practical subjects.'},
    ]
    context['secondary_leadership'] = [
        {'name': 'TED', 'url': 'https://www.ted.com/', 'description': 'Inspiring talks and ideas on leadership, innovation, and personal growth.'},
        {'name': 'Facing History & Ourselves', 'url': 'https://www.facinghistory.org/', 'description': 'Media and resources around history, civic education, and ethics.'},
        {'name': 'Common Sense Education', 'url': 'https://www.commonsense.org/education/', 'description': 'Lessons in digital ethics, citizenship, media literacy, and communication.'},
        {'name': 'News Literacy Project', 'url': 'https://newslit.org/', 'description': 'Develops critical thinking skills to separate fact from fiction in media.'},
        {'name': 'Character.org', 'url': 'https://www.character.org/', 'description': 'Frameworks and resources for character development in schools and communities.'},
    ]

    # --- SHARED RESOURCES (All Levels) ---
    context['islamic_studies'] = [
        {'name': 'Quran.com', 'url': 'https://quran.com/', 'description': 'The best-in-class online Quran. Clean, ad-free, with translations and recitation.'},
        {'name': 'Yaqeen Institute', 'url': 'https://www.yaqeeninstitute.org/', 'description': 'High-quality, engaging, and well-researched videos on complex Islamic concepts.'},
        {'name': 'Tarteel AI', 'url': 'https://www.tarteel.ai/', 'description': 'Uses AI to listen to your Quran recitation, correct mistakes, and track progress.'},
        {'name': 'Sunnah.com', 'url': 'https://sunnah.com/', 'description': 'An indispensable, clean, and searchable database of Hadith collections.'},
        {'name': 'Quranic', 'url': 'https://quranic.io/', 'description': 'The "Duolingo for Quranic Arabic." A fun, gamified way to learn Quranic vocabulary.'},
        {'name': 'Kalamullah', 'url': 'https://kalamullah.com/', 'description': 'A vast free library of classical Islamic texts (Tafsir, Fiqh, Seerah) in English.'},
        {'name': 'Alim.org', 'url': 'https://www.alim.org/', 'description': 'A knowledge-base of Qur’an, tafsir, hadith, and translations.'},
    ]
    context['educational_games'] = [
        {'name': 'Minecraft (Creative)', 'url': 'https://www.minecraft.net/', 'description': 'The ultimate "digital LEGOs" for fostering creativity, planning, and problem-solving.'},
        {'name': 'Kerbal Space Program', 'url': 'https://www.kerbalspaceprogram.com/', 'description': 'The most entertaining game about rocket science and orbital mechanics.'},
        {'name': 'Coolmath Games', 'url': 'https://www.coolmathgames.com/', 'description': 'A carefully curated portal of logic, reasoning, and puzzle games with a reputation for safety.'},
        {'name': 'Chess.com / ChessKid', 'url': 'https://www.chess.com/', 'description': 'The definitive platform for learning and playing chess to develop strategic thinking.'},
        {'name': 'Quizizz', 'url': 'https://quizizz.com/', 'description': 'Students play quiz games individually or in groups, competing in fun quizzes.'},
        {'name': 'Kahoot!', 'url': 'https://kahoot.com/', 'description': 'A popular game-quiz platform for classrooms and interactive lessons.'},
    ]

    return render(request, 'student/student_dashboard.html', context)


# Teacher Dashboard
@login_required
@user_passes_test(lambda u: u.role == 'teacher')
def teacher_dashboard(request):
 
    try:
        teacher = get_object_or_404(Teacher, user=request.user)
    except Teacher.DoesNotExist:
        messages.error(request, "Your teacher profile could not be found.")
        return redirect('home')
    
    teacher = Teacher.objects.get(user=request.user)

    now = timezone.now()
    active_term = Term.objects.filter(is_active=True).select_related('session').first()
    
    teacher_assigned_classes_qs = teacher.assigned_classes().order_by('name')
    form_teacher_classes_qs = teacher.current_classes().order_by('name')
    subjects_taught_qs = teacher.subjects_taught()
    
    # --- CONTEXT FOR: Overview Tab ---
    student_count = Student.objects.filter(current_class__in=teacher_assigned_classes_qs, status='active').count()
    subject_count = subjects_taught_qs.count()
    
    form_teacher_classes = teacher.current_classes().all()

    # --- Upcoming Tasks ---
    upcoming_assignments_qs = Assignment.objects.filter(
        Q(teacher=teacher) | Q(class_assigned__in=form_teacher_classes),
        due_date__gte=now, active=True, term=active_term
    ).distinct().select_related('subject', 'class_assigned')

    upcoming_tasks_qs = Assessment.objects.filter(
        Q(created_by=request.user) | Q(class_assigned__in=form_teacher_classes),
        due_date__gte=now, is_approved=True, term=active_term
    ).distinct().select_related('subject', 'class_assigned')

    upcoming_exams_qs = Exam.objects.filter(
        Q(created_by=request.user) | Q(class_assigned__in=form_teacher_classes),
        due_date__gte=now, is_approved=True, term=active_term
    ).distinct().select_related('subject', 'class_assigned')

    # Combine and sort them
    upcoming_tasks = []
    for item in upcoming_assignments_qs: upcoming_tasks.append({'type': 'Assignment', 'obj': item})
    for item in upcoming_tasks_qs: upcoming_tasks.append({'type': 'Assessment', 'obj': item})
    for item in upcoming_exams_qs: upcoming_tasks.append({'type': 'Exam', 'obj': item})
    upcoming_tasks.sort(key=lambda x: x['obj'].due_date)
    upcoming_tasks = upcoming_tasks[:5]

    # --- Pending Submissions to Grade ---
    pending_assessment_subs = AssessmentSubmission.objects.filter(
        Q(assessment__created_by=request.user) | Q(assessment__class_assigned__in=form_teacher_classes),
        requires_manual_review=True, 
        is_graded=False
    ).distinct().select_related('student__user', 'assessment')

    pending_exam_subs = ExamSubmission.objects.filter(
        Q(exam__created_by=request.user) | Q(exam__class_assigned__in=form_teacher_classes),
        requires_manual_review=True, 
        is_graded=False
    ).distinct().select_related('student__user', 'exam')

    # 4. Combine and prepare the unified list for the template
    all_pending_submissions = []

    for sub in pending_assessment_subs:
        all_pending_submissions.append({
            'type': 'Assessment',
            'submission': sub,
            'task': sub.assessment,
            'student_name': sub.student.user.get_full_name(),
            'submitted_at': sub.submitted_at,
            'grade_url': 'grade_essay_assessment'
        })
        
    for sub in pending_exam_subs:
        all_pending_submissions.append({
            'type': 'Exam',
            'submission': sub,
            'task': sub.exam,
            'student_name': sub.student.user.get_full_name(),
            'submitted_at': sub.submitted_at,
            'grade_url': 'grade_essay_exam' 
        })

    # 5. Sort the final list by the submission date
    all_pending_submissions.sort(key=lambda x: x['submitted_at'], reverse=True)
    
    notifications = Notification.objects.filter(
        Q(audience='teacher') | Q(audience='all'),
        is_active=True, expiry_date__gte=now.date()
    ).order_by('-created_at')[:5]

    # --- CONTEXT FOR: My Classes Tab & Non-Academic Grade Entry ---
    students_by_class_dict = {}
    if form_teacher_classes_qs.exists():
        all_students_in_form_classes_qs = Student.objects.filter(
            current_class__in=form_teacher_classes_qs, status='active'
        ).select_related('user', 'student_guardian__user').order_by('user__last_name', 'user__first_name')
        
        if active_term:
            student_results_for_term = Result.objects.filter(student__in=all_students_in_form_classes_qs, term=active_term)
            results_map = {result.student_id: result for result in student_results_for_term}
            for student in all_students_in_form_classes_qs:
                student.result_for_term = results_map.get(student.pk, Result(student=student, term=active_term))
        
        for student in all_students_in_form_classes_qs:
            if student.current_class not in students_by_class_dict:
                students_by_class_dict[student.current_class] = []
            students_by_class_dict[student.current_class].append(student)

    # --- CONTEXT FOR: Manage Tasks Tab ---
    assignment_task_base_qs = Assignment.objects.filter(
        Q(teacher=teacher) | Q(class_assigned__in=form_teacher_classes_qs)
    ).distinct().select_related('class_assigned', 'subject', 'teacher__user')

    assessment_task_base_qs = Assessment.objects.filter(
        Q(created_by=request.user) | Q(class_assigned__in=form_teacher_classes_qs)
    ).distinct().select_related('class_assigned', 'subject', 'created_by')

    exam_task_base_qs = Exam.objects.filter(
        Q(created_by=request.user) | Q(class_assigned__in=form_teacher_classes_qs)
    ).distinct().select_related('class_assigned', 'subject', 'created_by')

    if active_term:
        all_current_assignments = assignment_task_base_qs.filter(term=active_term).annotate(
            submission_count=Count('submissions', distinct=True)
        ).order_by('-due_date')
        all_previous_assignments = assignment_task_base_qs.exclude(term=active_term).annotate(
            submission_count=Count('submissions', distinct=True)
        ).order_by('-due_date')

        all_current_assessments = assessment_task_base_qs.filter(term=active_term).annotate(
            submission_count=Count('submissions_for_assessment', distinct=True)
        ).order_by('-due_date')
        all_previous_assessments = assessment_task_base_qs.exclude(term=active_term).annotate(
            submission_count=Count('submissions_for_assessment', distinct=True)
        ).order_by('-due_date')

        all_current_exams = exam_task_base_qs.filter(term=active_term).annotate(
            submission_count=Count('submissions_for_exam', distinct=True)
        ).order_by('-due_date')
        all_previous_exams = exam_task_base_qs.exclude(term=active_term).annotate(
            submission_count=Count('submissions_for_exam', distinct=True)
        ).order_by('-due_date')
    else:
        all_current_assignments = Assignment.objects.none()
        all_previous_assignments = assignment_task_base_qs.annotate(
            submission_count=Count('submissions', distinct=True)
        ).order_by('-due_date')
        all_current_assessments = Assessment.objects.none()
        all_previous_assessments = assessment_task_base_qs.annotate(
            submission_count=Count('submissions_for_assessment', distinct=True)
        ).order_by('-due_date')
        all_current_exams = Exam.objects.none()
        all_previous_exams = exam_task_base_qs.annotate(
            submission_count=Count('submissions_for_exam', distinct=True)
        ).order_by('-due_date')

    pending_approval_count = all_current_assessments.filter(is_approved=False).count() + all_current_exams.filter(is_approved=False).count()
    current_task_totals = {
        'assignments': all_current_assignments.count(),
        'assessments': all_current_assessments.count(),
        'exams': all_current_exams.count(),
    }
    previous_task_totals = {
        'assignments': all_previous_assignments.count(),
        'assessments': all_previous_assessments.count(),
        'exams': all_previous_exams.count(),
    }
    
    # --- CONTEXT FOR: Leaderboard & Broadsheet Tabs ---
    form_teacher_term_ids = TeacherAssignment.objects.filter(teacher=teacher).values_list('term_id', flat=True)
    subjects_taught_by_teacher = subjects_taught_qs
    subject_teacher_term_ids = ClassSubjectAssignment.objects.filter(subject__in=subjects_taught_by_teacher).values_list('term_id', flat=True)
    all_involved_term_ids = set(form_teacher_term_ids) | set(subject_teacher_term_ids)
    selectable_terms = Term.objects.filter(id__in=all_involved_term_ids).select_related('session').distinct().order_by('-start_date')
    all_sessions = Session.objects.filter(terms__in=selectable_terms).distinct().order_by('-start_date')
    
    selected_term_id = request.GET.get('term_id')
    display_term = None
    if selected_term_id and selected_term_id.isdigit():
        display_term = selectable_terms.filter(pk=selected_term_id).first()
    if not display_term:
        display_term = active_term if active_term in selectable_terms else selectable_terms.first()

    leaderboard_data = {}
    if display_term:
        for class_instance in teacher_assigned_classes_qs:
            # Subqueries for counting submissions
            assignment_count_sub = AssignmentSubmission.objects.filter(student=OuterRef('pk'), assignment__term=display_term).values('student').annotate(c=Count('pk')).values('c')
            assessment_count_sub = AssessmentSubmission.objects.filter(student=OuterRef('pk'), assessment__term=display_term).values('student').annotate(c=Count('pk')).values('c')
            exam_count_sub = ExamSubmission.objects.filter(student=OuterRef('pk'), exam__term=display_term).values('student').annotate(c=Count('pk')).values('c')
            class_leaderboard_qs = Student.objects.filter(current_class=class_instance, status='active').select_related('user').annotate(
                num_assignments=Coalesce(Subquery(assignment_count_sub, output_field=IntegerField()), Value(0)),
                num_assessments=Coalesce(Subquery(assessment_count_sub, output_field=IntegerField()), Value(0)),
                num_exams=Coalesce(Subquery(exam_count_sub, output_field=IntegerField()), Value(0)),
            ).annotate(term_submission_count=F('num_assignments') + F('num_assessments') + F('num_exams')) \
             .annotate(rank=Window(expression=Rank(), order_by=F('term_submission_count').desc())) \
             .order_by('rank', 'user__last_name', 'user__first_name')
            leaderboard_data[class_instance.id] = {'class_name': class_instance.name, 'top_students': class_leaderboard_qs[:5]}
    
    received_messages = Message.objects.filter(recipient=request.user).select_related('sender', 'student_context__user').order_by('-sent_at')

    notifications = Notification.objects.filter(Q(audience='teacher') | Q(audience='all'), is_active=True, expiry_date__gte=timezone.now().date()).order_by('-created_at')
    
    lms_courses = Course.objects.filter(teacher=teacher.user).order_by('-updated_at')

    context = {        
        # Overview Tab
        'teacher': teacher,
        'student_count': student_count,
        'subject_count': subject_count,
        'upcoming_tasks': upcoming_tasks,
        'pending_submissions': all_pending_submissions[:5],
        'pending_submissions_count': len(all_pending_submissions),
        'notifications': notifications,
        'form_teacher_classes_count': form_teacher_classes_qs.count(),

        # My Classes Tab
        'students_by_class': students_by_class_dict,
        'active_term': active_term,
        
        # Grade Entry Tab
        'teacher_assigned_classes': teacher_assigned_classes_qs,
        'teacher_subjects': teacher.assigned_subjects(),
        
        # Manage Tasks Tab
        'all_current_assignments': all_current_assignments,
        'all_previous_assignments': all_previous_assignments,
        'all_current_assessments': all_current_assessments,
        'all_previous_assessments': all_previous_assessments,
        'all_current_exams': all_current_exams,
        'all_previous_exams': all_previous_exams,
        'current_task_totals': current_task_totals,
        'previous_task_totals': previous_task_totals,
        'pending_approval_count': pending_approval_count,
        
        # Broadsheets Tab
        'all_sessions': all_sessions, 
        
        # Leaderboard Tab
        'leaderboard_data': leaderboard_data,
        'display_term': display_term,
        'selectable_terms': selectable_terms,
        'received_messages': received_messages,

        # LMS Tab
        'lms_courses': lms_courses,
    }

    return render(request, 'teacher/teacher_dashboard.html', context)
    
# Guardian Dashboard View

@login_required
@user_passes_test(lambda u: hasattr(u, 'guardian')) # More robust role check
def guardian_dashboard(request):
    try:
        guardian = Guardian.objects.select_related('user').get(user=request.user)
    except Guardian.DoesNotExist:
        messages.error(request, "Guardian profile not found.")
        return redirect('logout') 

    # --- Base QuerySets ---
    wards_qs = guardian.students.filter(status='active').select_related('user', 'current_class')
    ward_pks = wards_qs.values_list('pk', flat=True)
    
    active_term = Term.objects.filter(is_active=True).select_related('session').first()
    active_session = active_term.session if active_term else None

    now = timezone.now()
    students_data = defaultdict(dict)

    # --- Pre-fetch all data needed for all wards in bulk ---

    assignments_data = defaultdict(lambda: {'details': [], 'total': 0, 'completed': 0, 'pending': 0, 'completion_percentage': 0})
    assessments_data = defaultdict(lambda: {'details': [], 'total': 0, 'completed': 0, 'pending': 0, 'completion_percentage': 0})
    exams_data = defaultdict(lambda: {'details': [], 'total': 0, 'completed': 0, 'pending': 0, 'completion_percentage': 0})
    
    if wards_qs.exists():
        ward_pks = wards_qs.values_list('pk', flat=True)
        ward_class_ids = wards_qs.values_list('current_class_id', flat=True)
        
        # 1. Fetch ALL submissions for ALL wards in bulk, getting the FULL objects
        submitted_assign_map = defaultdict(dict)
        for sub in AssignmentSubmission.objects.filter(student_id__in=ward_pks):
            submitted_assign_map[sub.student_id][sub.assignment_id] = sub

        submitted_assess_map = defaultdict(dict)
        for sub in AssessmentSubmission.objects.filter(student_id__in=ward_pks):
            submitted_assess_map[sub.student_id][sub.assessment_id] = sub
            
        submitted_exam_map = defaultdict(dict)
        for sub in ExamSubmission.objects.filter(student_id__in=ward_pks):
            submitted_exam_map[sub.student_id][sub.exam_id] = sub
        
        # 2. Fetch all potentially relevant tasks
        all_assignments = Assignment.objects.filter(class_assigned_id__in=ward_class_ids)
        all_assessments = Assessment.objects.filter(class_assigned_id__in=ward_class_ids)
        all_exams = Exam.objects.filter(class_assigned_id__in=ward_class_ids)

        # 3. Process data for each student
        for student in wards_qs:
            # This helper function contains the foolproof categorization logic
            def categorize_tasks(tasks, submission_map, task_type):
                active_list, past_list = [], []
                for task in tasks:
                    submission = submission_map.get(student.pk, {}).get(task.pk)
                    
                    # Determine the precise status
                    status = ""
                    is_active_task = False

                    if submission and submission.is_completed:
                        status = "COMPLETED"
                    elif task.due_date and task.due_date < now:
                        status = "OVERDUE"
                    elif submission and not submission.is_completed:
                        status = "IN_PROGRESS" # This is a granted retake
                        is_active_task = True
                    else:
                        is_active_flag = getattr(task, 'active', getattr(task, 'is_approved', False))
                        if is_active_flag:
                             status = "ACTIVE"
                             is_active_task = True

                    item = {
                        'type': task_type,
                        'obj': task,
                        'start_url': reverse(f'start_{task_type}', args=[task.id]),
                        'submission': submission,
                        'status': status,
                    }
                    
                    if is_active_task:
                        active_list.append(item)
                    else:
                        # Only show relevant past tasks
                        if status in ["COMPLETED", "OVERDUE"]:
                            past_list.append(item)
                
                active_list.sort(key=lambda x: x['obj'].due_date)
                past_list.sort(key=lambda x: x['obj'].due_date, reverse=True)
                return {'active': active_list, 'past': past_list}

            # Process and store data for the current student
            students_data[student.pk]['assignments'] = categorize_tasks(
                [a for a in all_assignments if a.class_assigned_id == student.current_class_id], submitted_assign_map, 'assignment'
            )
            students_data[student.pk]['assessments'] = categorize_tasks(
                [a for a in all_assessments if a.class_assigned_id == student.current_class_id], submitted_assess_map, 'assessment'
            )
            students_data[student.pk]['exams'] = categorize_tasks(
                [e for e in all_exams if e.class_assigned_id == student.current_class_id], submitted_exam_map, 'exam'
            )

        # Mirror per-student structures into the top-level maps expected by templates/tests
        for sid, pdata in students_data.items():
            # Helper to convert internal student_data entries into the top-level shape expected by templates/tests
            def make_summary(entry):
                active = entry.get('active', []) if isinstance(entry, dict) else []
                past = entry.get('past', []) if isinstance(entry, dict) else []
                combined = active + past
                details = []
                completed = 0
                for it in combined:
                    submission = it.get('submission')
                    is_submitted = bool(submission and getattr(submission, 'is_completed', False))
                    if is_submitted: completed += 1
                    details.append({'obj': it.get('obj'), 'submitted': is_submitted, 'status': it.get('status')})

                total = len(details)
                pending = total - completed
                completion_percentage = int((completed / total) * 100) if total > 0 else 0
                return {'details': details, 'total': total, 'completed': completed, 'pending': pending, 'completion_percentage': completion_percentage}

            assignments_data[sid] = make_summary(pdata.get('assignments', {}))
            assessments_data[sid] = make_summary(pdata.get('assessments', {}))
            exams_data[sid] = make_summary(pdata.get('exams', {}))

    # 2. Financials
    financial_records = FinancialRecord.objects.filter(student_id__in=ward_pks, term=active_term)
    financial_data = {fr.student_id: fr for fr in financial_records}
    total_outstanding = sum(
        (record.outstanding_balance or Decimal('0.00') for record in financial_records),
        Decimal('0.00'),
    )
    receipt_data = defaultdict(list)
    guardian_receipts = PaymentReceipt.objects.filter(
        guardian=guardian,
        term=active_term,
    ).prefetch_related('payments__financial_record__student__user').order_by('-payment_date', '-issued_at')
    for receipt in guardian_receipts:
        linked_student_ids = {
            payment.financial_record.student_id
            for payment in receipt.payments.all()
        }
        for student_id in linked_student_ids:
            receipt_data[student_id].append(receipt)
    
    # 2b. Attendance per-student for active term
    attendance_data = {}
    if active_term and ward_pks:
        attendance_agg = Attendance.objects.filter(student_id__in=ward_pks, term=active_term).values('student_id').annotate(
            total_days=Count('id'), present_days=Count('id', filter=Q(is_present=True))
        )
        for item in attendance_agg:
            student_id = item['student_id']
            total = item.get('total_days', 0) or 0
            present = item.get('present_days', 0) or 0
            absent = total - present
            attendance_data[student_id] = {
                'total_days': total,
                'present_days': present,
                'absent_days': absent,
                'attendance_percentage': round((present / total * 100), 1) if total > 0 else 0
            }
    # 3. Results (Termly, Sessional, Archived)
    result_data = {res.student_id: res for res in Result.objects.filter(student_id__in=ward_pks, term=active_term, is_published=True)}
    sessional_results_data = {sres.student_id: sres for sres in SessionalResult.objects.filter(student_id__in=ward_pks, session=active_session, is_published=True)}
    
    archived_results = Result.objects.filter(student_id__in=ward_pks, term__is_active=False, is_published=True).select_related('term__session')
    archived_results_data = defaultdict(list)
    for res in archived_results: archived_results_data[res.student_id].append(res)
    
    archived_sessional_results = SessionalResult.objects.filter(student_id__in=ward_pks, session__is_active=False, is_published=True).select_related('session')
    archived_sessional_results_data = defaultdict(list)
    for sres in archived_sessional_results: archived_sessional_results_data[sres.student_id].append(sres)

    # 4. Alerts & Notifications
    completed_task_ids = {
        'assignment_available': set(AssignmentSubmission.objects.filter(
            student_id__in=ward_pks, is_completed=True
        ).values_list('student_id', 'assignment_id')),
        'assessment_available': set(AssessmentSubmission.objects.filter(
            student_id__in=ward_pks, is_completed=True
        ).values_list('student_id', 'assessment_id')),
        'exam_available': set(ExamSubmission.objects.filter(
            student_id__in=ward_pks, is_completed=True
        ).values_list('student_id', 'exam_id')),
    }
    alert_action_routes = {
        'assignment_available': ('start_assignment', 'Start assignment'),
        'assessment_available': ('start_assessment', 'Start assessment'),
        'exam_available': ('start_exam', 'Start exam'),
    }
    result_action_routes = {
        'assignment_submission': ('view_assignment_result', 'View result'),
        'assessment_submission': ('view_assessment_result', 'View result'),
        'exam_submission': ('view_exam_result', 'View result'),
    }
    action_required_alerts = []
    for alert in AcademicAlert.objects.filter(
        student_id__in=ward_pks,
        alert_type__in=alert_action_routes,
        is_done=False,
    ).filter(Q(due_date__isnull=True) | Q(due_date__gte=now)).select_related(
        'student__user'
    ).order_by('due_date', '-date_created'):
        if (alert.student_id, alert.related_object_id) in completed_task_ids[alert.alert_type]:
            continue
        route_name, action_label = alert_action_routes[alert.alert_type]
        action_required_alerts.append({
            'instance': alert,
            'action_url': f"{reverse(route_name, args=[alert.related_object_id])}?student_id={alert.student_id}",
            'action_label': action_label,
        })

    recent_update_alerts = []
    for alert in AcademicAlert.objects.filter(
        student_id__in=ward_pks,
        alert_type__in=result_action_routes,
    ).select_related('student__user').order_by('-date_created')[:10]:
        route_name, action_label = result_action_routes[alert.alert_type]
        recent_update_alerts.append({
            'instance': alert,
            'action_url': reverse(route_name, args=[alert.related_object_id]),
            'action_label': action_label,
        })

    notifications = Notification.objects.filter(Q(audience='guardian') | Q(audience='all'), is_active=True).exclude(expiry_date__lt=timezone.now().date()).order_by('-created_at')

    # 5. Messages
    message_threads = Message.objects.filter(
        Q(parent_message__isnull=True) & (Q(recipient=request.user) | Q(recipient_id__in=ward_pks) | Q(sender=request.user))
    ).select_related('sender', 'recipient', 'student_context__user').prefetch_related(
        Prefetch('replies', queryset=Message.objects.order_by('sent_at').select_related('sender'))
    ).distinct().order_by('-updated_at')
    unread_message_count = Message.objects.filter(Q(recipient=request.user) | Q(recipient_id__in=ward_pks), is_read=False).count()

    # 6. Teachers
    ward_class_ids = wards_qs.exclude(current_class__isnull=True).values_list('current_class_id', flat=True).distinct()
    guardian_teachers = Teacher.objects.filter(
        Q(teacherassignment__class_assigned_id__in=ward_class_ids) | Q(subjectassignment__class_assigned_id__in=ward_class_ids)
    ).select_related('user').distinct().order_by('user__last_name', 'user__first_name')

    lms_student_data = {}
    if ward_pks:        
        # Get total lesson count for each relevant course
        lesson_counts_per_course = Course.objects.filter(
            enrollments__student_id__in=ward_pks
        ).annotate(
            total_lessons=Count('modules__lessons', distinct=True)
        ).values('id', 'total_lessons')
        total_lessons_map = {item['id']: item['total_lessons'] for item in lesson_counts_per_course}

        # Get completed lesson count for each relevant enrollment
        completed_lessons_per_enrollment = CourseEnrollment.objects.filter(
            student_id__in=ward_pks
        ).annotate(
            completed_lessons=Count('lesson_progress', distinct=True)
        ).values('id', 'completed_lessons')
        completed_lessons_map = {item['id']: item['completed_lessons'] for item in completed_lessons_per_enrollment}

        # Get the last activity date for each relevant enrollment
        last_activity_per_enrollment = CourseEnrollment.objects.filter(
            student_id__in=ward_pks
        ).annotate(
            last_activity=Max('lesson_progress__completed_at')
        ).values('id', 'last_activity')
        last_activity_map = {item['id']: item['last_activity'] for item in last_activity_per_enrollment}

        final_enrollments = CourseEnrollment.objects.filter(
            student_id__in=ward_pks
        ).select_related('course', 'grade_report', 'student')

        # Loop through the final list and attach all the data we calculated in Phase 1
        for enrollment in final_enrollments:
            total_lessons = total_lessons_map.get(enrollment.course_id, 0)
            completed_lessons = completed_lessons_map.get(enrollment.id, 0)
            
            enrollment.total_lessons = total_lessons
            enrollment.completed_lessons = completed_lessons
            enrollment.last_activity_date = last_activity_map.get(enrollment.id)
            
            if total_lessons > 0:
                enrollment.progress_percentage = int((completed_lessons / total_lessons) * 100)
            else:
                enrollment.progress_percentage = 0
                       
        # Initialize the dictionary for all wards
        for ward_id in ward_pks:
            lms_student_data[ward_id] = {'internal': [], 'external': [], 'history': []}
            
        # Keep prior enrolments visible without presenting expired access as active.
        for enrollment in final_enrollments:
            course = enrollment.course
            is_current_internal = (
                course.course_type == Course.CourseType.INTERNAL
                and course.status == Course.Status.PUBLISHED
                and course.term_id == getattr(active_term, 'id', None)
            )
            is_active_external = (
                course.course_type == Course.CourseType.EXTERNAL
                and course.status == Course.Status.PUBLISHED
                and enrollment.is_active()
            )
            if is_current_internal:
                lms_student_data[enrollment.student_id]['internal'].append(enrollment)
            elif is_active_external:
                lms_student_data[enrollment.student_id]['external'].append(enrollment)
            else:
                enrollment.can_review = (
                    course.course_type == Course.CourseType.INTERNAL
                    and course.status in (Course.Status.PUBLISHED, Course.Status.ARCHIVED)
                )
                enrollment.history_status = (
                    'Previous school course'
                    if course.course_type == Course.CourseType.INTERNAL
                    else 'Online access ended'
                )
                lms_student_data[enrollment.student_id]['history'].append(enrollment)

    academic_week = None
    if active_term and active_term.start_date <= now.date() <= active_term.end_date:
        academic_week = ((now.date() - active_term.start_date).days // 7) + 1


    context = {
        'guardian': guardian,
        'students': wards_qs,
        'students_data': students_data,
        'active_session': active_session,
        'active_term': active_term,

        'assignments_data': assignments_data, 
        'assessments_data': assessments_data,
        'exams_data': exams_data,
        
        'financial_data': financial_data,
        'receipt_data': receipt_data,
        'result_data': result_data,
        'sessional_results_data': sessional_results_data,
        'archived_results_data': archived_results_data,
        'archived_sessional_results_data': archived_sessional_results_data,

        'notifications': notifications,
        'action_required_alerts': action_required_alerts,
        'recent_update_alerts': recent_update_alerts,

        'message_threads': message_threads,
        'unread_message_count': unread_message_count,
        'guardian_teachers': guardian_teachers,

        'lms_student_data': lms_student_data,
        'attendance_data': attendance_data,
        'family_summary': {
            'academic_week': academic_week,
            'total_outstanding': total_outstanding,
        },

    }
    return render(request, 'guardian/guardian_dashboard.html', context)

# Logout view
class CustomLogoutView(LogoutView):
    template_name = 'auth/logout.html'

# Password Reset Views
class PasswordResetView(SuccessMessageMixin, PasswordResetView):
    template_name = 'auth/password_reset.html'
    form_class = PasswordResetForm
    email_template_name = 'auth/password_reset_email.html'
    subject_template_name = 'auth/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')
    success_message = _("We've emailed you instructions for setting your password, "
                        "if an account exists with the email you entered. You should receive them shortly. "
                        "If you don't receive an email, please make sure you've entered the address "
                        "you registered with, and check your spam folder.")

class PasswordResetDoneView(PasswordResetDoneView):
    template_name = 'auth/password_reset_done.html'

class PasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    form_class = SetPasswordForm
    success_url = reverse_lazy('password_reset_complete')

class PasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'auth/password_reset_complete.html'


