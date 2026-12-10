"""
URL configuration for lsaapp project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.conf.urls import handler404, handler500, handler403, handler400
from django.contrib.sitemaps.views import sitemap

from core.auth.views import RegisterView, GuardianRegisterView, TeacherRegisterView
from core.auth.views import CustomLoginView, CustomLogoutView
from core.auth.views import PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from core.auth.views import teacher_dashboard, student_dashboard, guardian_dashboard
from core.profile.views import profile_view, change_password_view, system_settings_view, grading_system_view
from core.views import custom_404, custom_500, custom_403, custom_400, robots_txt
from core.views import home, send_test_email
from core.views import AdminDashboardView, PromoteStudentView, programs, about, contact
from core.views import CreateNotificationView, NotificationListView
from core.views import SessionListView, SessionDetailView, SessionCreateView, SessionUpdateView, SessionDeleteView
from core.views import TermListView, TermDetailView, TermCreateView, TermUpdateView, TermDeleteView, activate_term_view
from core.views import promote_student, repeat_student, demote_student, mark_dormant_student, mark_left_student, mark_active, unenroll_student
from core.views import create_assessment as admin_create_assessment, update_assessment as admin_update_assessment_view, admin_assessment_list, approve_assessment, pending_assessments, view_assessment as admin_view_assessment_view, admin_delete_assessment, class_subjects
from core.views import create_exam as admin_create_exam, update_exam as admin_update_exam_view, admin_exam_list, approve_exam, pending_exams, view_exam as admin_view_exam_view, admin_delete_exam
from core.views import broadsheets, termly_broadsheet, approve_termly_broadsheet, archive_termly_broadsheet, admin_leaderboard_view
from core.views import sessional_broadsheets, admin_sessional_broadsheet, approve_sessional_broadsheet, archive_sessional_broadsheet
from core.views import FeeAssignmentCreateView, FeeAssignmentListView, FeeAssignmentUpdateView, FeeAssignmentDetailView, FeeAssignmentDeleteView, StudentFeeRecordListView, FeeAssignmentRolloverView
from core.views import BulkPaymentView, PaymentCreateView, PaymentListView, PaymentUpdateView, PaymentDetailView, PaymentDeleteView, PaymentReceiptDetailView, PaymentReceiptDownloadView, PaymentReceiptListView, PaymentReceiptShareView, FinancialRecordListView
from core.views import StudentClassEnrollmentView, StudentEnrollmentsView, message_inbox, grant_retake, message_thread, compose_message
from core.views import AssignSubjectView, AssignTeacherView, AssignClassSubjectView, ClassSubjectRolloverView, DeleteClassSubjectAssigmentView
from core.views import TeacherAssignmentListView, TeacherAssignmentRolloverView, TeacherAssignmentUpdateView, TeacherAssignmentDetailView, TeacherAssignmentDeleteView
from core.views import SubjectCreateView, SubjectListView, SubjectUpdateView, SubjectDetailView, SubjectDeleteView
from core.views import PostCreateView, PostUpdateView, PostDeleteView, ManagePostListView
from core.views import CategoryCreateView, CategoryUpdateView, ManageCategoryListView, TagCreateView, TagUpdateView, ManageTagListView
from core.student.views import StudentListView, StudentCreateView, StudentUpdateView, StudentDetailView, StudentDeleteView, BulkUpdateStudentsView, export_students, student_reports
from core.student.views import submit_assignment as student_submit_assignment, start_assignment, take_assignment, autosubmit_beacon_assignment
from core.student.views import submit_assessment as student_submit_assessment, start_assessment, take_assessment, autosubmit_beacon_assessment
from core.student.views import submit_exam as student_submit_exam, start_exam, take_exam, autosubmit_beacon_exam
from core.student.views import view_assignment_result as student_view_assignment_result, view_assessment_result as student_view_assessment_result, view_exam_result as student_view_exam_result
from core.teacher.views import TeacherListView, TeacherCreateView, TeacherUpdateView, TeacherDetailView, TeacherDeleteView, TeacherBulkActionView, export_teachers, teacher_reports
from core.teacher.views import input_scores, broadsheet, sessional_broadsheet, mark_attendance, attendance_log, update_result, view_na_result, grade_essay_questions
from core.teacher.views import create_assignment, add_question, grade_assignment, assignment_submissions_list, update_assignment, delete_assignment, assignment_detail, assignment_list
from core.teacher.views import create_assessment as teacher_create_assessment, teacher_assessment_list, view_assessment as teacher_view_assessment, update_assessment as teacher_update_assessment, delete_assessment, grade_essay_assessment, assessment_submissions_list
from core.teacher.views import create_exam as teacher_create_exam, teacher_exam_list, view_exam as teacher_view_exam, update_exam as teacher_update_exam, delete_exam, grade_essay_exam, exam_submissions_list
from core.guardian.views import GuardianListView, GuardianCreateView, GuardianUpdateView, GuardianDetailView, GuardianDeleteView, GuardianBulkActionView
from core.guardian.views import financial_record_detail, view_termly_result, view_sessional_result, export_guardians, guardian_reports
from core.guardian.views import submit_assignment, submit_assessment, submit_exam
from core.classes.views import ClassListView, ClassCreateView, ClassUpdateView, ClassDetailView, ClassDeleteView, EnrollStudentView
from core.results.views import ResultCreateView, ResultListView, ResultUpdateView, ResultDetailView, ResultDeleteView
from core.subject_assignment.views import SubjectAssignmentListView, SubjectAssignmentCreateView, SubjectAssignmentUpdateView, SubjectAssignmentDetailView, SubjectAssignmentDeleteView
from core.blog.views import PostDetailView, PostListView, BlogSearchView
from core.blog.sitemaps import PostSitemap, CategorySitemap
from core.views_user_accounts import user_account_list, toggle_user_status, reset_user_password, change_user_role, bulk_user_action, user_account_detail, change_profile_status


sitemaps = {
    'posts': PostSitemap,
    'categories': CategorySitemap,
}

urlpatterns = [

    # Admin URL 
    path('admin/', admin.site.urls),

    # Home and Auth URLs
    path('', home, name='home'),
    path('programs/', programs, name='programs'),
    path('about-us/', about, name='about_us'),
    path('contact-us/', contact, name='contact_us'),
    path('register/', RegisterView.as_view(), name='register'),
    path('register/guardian/', GuardianRegisterView.as_view(), name='guardian_register'),
    path('register/teacher/', TeacherRegisterView.as_view(), name='teacher_register'),
    path('auth/login/', CustomLoginView.as_view(template_name='auth/login.html'), name='login'),
    path('auth/logout/', CustomLogoutView.as_view(template_name='auth/logout.html', next_page='home'), name='logout'),
    path('password_reset/', PasswordResetView.as_view(), name='password_reset'),
    path('password_reset/done/', PasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', PasswordResetCompleteView.as_view(), name='password_reset_complete'),
    path('send_test_email/', send_test_email, name='send_test_email'),
    
    # Profile & Settings URLs
    path('profile/', profile_view, name='profile'),
    path('profile/change-password/', change_password_view, name='change_password'),
    path('settings/', system_settings_view, name='system_settings'),
    path('settings/grading/', grading_system_view, name='grading_system'),
    
    # Blog URLS
    path('blog', PostListView.as_view(), name='post_list'),
    path('post/<slug:slug>/', PostDetailView.as_view(), name='post_detail'), 
    path('category/<slug:category_slug>/', PostListView.as_view(), name='category_post_list'), 
    path('tag/<slug:tag_slug>/', PostListView.as_view(), name='tag_post_list'),          
    path('author/<str:username>/', PostListView.as_view(), name='author_post_list'),    
    path('search/', BlogSearchView.as_view(), name='blog_search'), 
    path('robots.txt', robots_txt, name='robots_txt'),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    path("ckeditor5/", include('django_ckeditor_5.urls')),
    
    path('post/<slug:slug>/', PostDetailView.as_view(), name='post_detail'),
    path('category/<slug:category_slug>/', PostListView.as_view(), name='category_post_list'),
    path('tag/<slug:tag_slug>/', PostListView.as_view(), name='tag_post_list'),
    path('author/<str:username>/', PostListView.as_view(), name='author_post_list'),
    path('posts/', ManagePostListView.as_view(), name='post_manage_list'),
    path('posts/create/', PostCreateView.as_view(), name='manage_post_create'),
    path('posts/<int:pk>/update/', PostUpdateView.as_view(), name='manage_post_update'),
    path('posts/<int:pk>/delete/', PostDeleteView.as_view(), name='manage_post_delete'),
    path('categories/', ManageCategoryListView.as_view(), name='manage_category_list'),
    path('categories/create/', CategoryCreateView.as_view(), name='manage_category_create'),
    path('categories/<int:pk>/update/', CategoryUpdateView.as_view(), name='manage_category_update'),
    path('tags/', ManageTagListView.as_view(), name='manage_tag_list'),
    path('tags/create/', TagCreateView.as_view(), name='manage_tag_create'),
    path('tags/<int:pk>/update/', TagUpdateView.as_view(), name='manage_tag_update'),

    # School Setup URLs
    path('setup/', AdminDashboardView.as_view(), name='school-setup'),

    # User Account Management URLs
    path('accounts/users/', user_account_list, name='user_account_list'),
    path('accounts/users/<int:user_id>/', user_account_detail, name='user_account_detail'),
    path('accounts/users/<int:user_id>/toggle-status/', toggle_user_status, name='toggle_user_status'),
    path('accounts/users/<int:user_id>/reset-password/', reset_user_password, name='reset_user_password'),
    path('accounts/users/<int:user_id>/change-role/', change_user_role, name='change_user_role'),
    path('accounts/users/<int:user_id>/change-status/', change_profile_status, name='change_profile_status'),
    path('accounts/users/bulk-action/', bulk_user_action, name='bulk_user_action'),

    path('create/', CreateNotificationView.as_view(), name='create_notification'),
    path('list/', NotificationListView.as_view(), name='notification_list'),

    path('sessions/', SessionListView.as_view(), name='session_list'),
    path('sessions/create/', SessionCreateView.as_view(), name='session_create'),
    path('sessions/update/<int:pk>/', SessionUpdateView.as_view(), name='session_update'),
    path('sessions/<int:pk>/', SessionDetailView.as_view(), name='session_detail'),
    path('sessions/<int:pk>/delete/', SessionDeleteView.as_view(), name='session_delete'),

    path('terms/', TermListView.as_view(), name='term_list'),
    path('terms/create/', TermCreateView.as_view(), name='term_create'),
    path('terms/update/<int:pk>/', TermUpdateView.as_view(), name='term_update'),
    path('terms/<int:pk>', TermDetailView.as_view(), name='term_detail'),
    path('terms/<int:pk>/delete/', TermDeleteView.as_view(), name='term_delete'),
    path('terms/<int:pk>/activate/', activate_term_view, name='term_activate'), 

    # Internal Messaging URLs

    path('messages/', message_inbox, name='message_inbox'),
    path('messages/compose/', compose_message, name='compose_message'),
    path('messages/thread/<int:thread_id>/', message_thread, name='message_thread'),

    # Enrollment URLs
    # Allow optional numeric argument to prefill either a class or a student.
    re_path(r'^setup/enrol_student(?:/(?P<entity_id>\d+)/)?$', StudentClassEnrollmentView, name='enrol_student'),
    path('student/<int:student_id>/unenroll/<int:class_id>/', unenroll_student, name='unenroll_student'),
    path('student/<int:student_id>/enrollments/', StudentEnrollmentsView, name='view_enrollments'),
    path('setup/promote_students', PromoteStudentView.as_view(), name='promote_students'),

    # Broadsheet URLs
    path('all_broadsheets/', broadsheets, name='termly_broadsheets'),
    path('broadsheets/term/<int:term_id>/', termly_broadsheet, name='termly_broadsheet'),
    path('broadsheets/approve/<int:term_id>/<int:class_id>/', approve_termly_broadsheet, name='approve_termly_broadsheet'),
    path('broadsheets/archive/<int:term_id>/', archive_termly_broadsheet, name='archive_termly_broadsheet'),
    path('admin-leaderboards/', admin_leaderboard_view, name='admin_leaderboard_list'),
    path('session-broadsheets', sessional_broadsheets, name='sessional_broadsheets'),
    path('session-broadsheets/session/<int:session_id>/', admin_sessional_broadsheet, name='admin_sessional_broadsheet'),
    path('session-broadsheets/approve/<int:session_id>/<int:class_id>/', approve_sessional_broadsheet, name='approve_sessional_broadsheet'),
    path('session-broadsheets/archive/<int:session_id>/', archive_sessional_broadsheet, name='archive_sessional_broadsheet'),

    # Subject & Teacher Assignment URLs
    path('assign_teacher/', AssignTeacherView, name='assign_teacher'),
    path('teacher_assignments/', TeacherAssignmentListView.as_view(), name='teacher_assignment_list'),
    path('teacher-assignments/rollover/', TeacherAssignmentRolloverView.as_view(), name='rollover_teacher_assignments'),
    path('teacher-assignments/update/<int:pk>', TeacherAssignmentUpdateView.as_view(), name='teacher_assignment_update'),
    path('teacher-assignments/<int:pk>/', TeacherAssignmentDetailView.as_view(), name='teacher_assignment_detail'),
    path('teacher-assignments/<int:pk>/delete/', TeacherAssignmentDeleteView.as_view(), name='teacher_assignment_delete'),
    
    path('assign_subject/', AssignSubjectView, name='assign_subject'),
    path('subject_assignments/', SubjectAssignmentListView.as_view(), name='subject_assignment_list'),
    path('subject_assignments/update/<int:pk>', SubjectAssignmentUpdateView.as_view(), name='subject_assignment_update'),
    path('subject_assignments/<int:pk>/', SubjectAssignmentDetailView.as_view(), name='subject_assignment_detail'),
    path('subject_assignments/<int:pk>/delete/', SubjectAssignmentDeleteView.as_view(), name='subject_assignment_delete'),
    
    # Student URLs
    path('students/', StudentListView.as_view(), name='student_list'),
    path('students/bulk-update/', BulkUpdateStudentsView.as_view(), name='bulk_update_students'),
    path('students/create/', StudentCreateView.as_view(), name='student_create'),
    path('students/update/<int:pk>/', StudentUpdateView.as_view(), name='student_update'),
    path('students/<int:pk>/', StudentDetailView.as_view(), name='student_detail'),
    path('students/<int:pk>/delete/', StudentDeleteView.as_view(), name='student_delete'),
    path('student/dashboard/', student_dashboard, name='student_dashboard'),
    path('students/export/', export_students, name='export_students'),
    path('students/reports/', student_reports, name='student_reports'),
    path('promote/<int:pk>/', promote_student, name='promote_student'),
    path('repeat/<int:pk>/', repeat_student, name='repeat_student'),
    path('demote/<int:pk>/', demote_student, name='demote_student'),
    path('dormant/<int:pk>/', mark_dormant_student, name='mark_dormant_student'),
    path('left/<int:pk>/', mark_left_student, name='mark_left_student'),
    path('mark_active/<int:pk>/', mark_active, name='mark_active'),

    # Teacher URLs
    path('teachers/', TeacherListView.as_view(), name='teacher_list'),
    path('teachers/bulk-update/', TeacherBulkActionView.as_view(), name='bulk_update_teachers'),
    path('teachers/create/', TeacherCreateView.as_view(), name='teacher_create'),
    path('teachers/<int:pk>/update/', TeacherUpdateView.as_view(), name='teacher_update'),
    path('teachers/<int:pk>/', TeacherDetailView.as_view(), name='teacher_detail'),
    path('teachers/<int:pk>/delete/', TeacherDeleteView.as_view(), name='teacher_delete'),
    path('teacher/dashboard/', teacher_dashboard, name='teacher_dashboard'),
    path('mark_attendance/<int:class_id>/', mark_attendance, name='mark_attendance'),
    path('attendance_log/<int:class_id>', attendance_log, name='attendance_log'),
    path('input_scores/<int:class_id>/<int:subject_id>/<int:term_id>/', input_scores, name='input_scores'),
    path('update_result/student/<int:student_id>/result/<int:term_id>/update/', update_result, name='update_result'),
    path('view_na_result/<int:student_id>/<int:term_id>/', view_na_result, name='view_na_result'),
    path('teacher/broadsheet/<int:class_id>/<int:term_id>/', broadsheet, name='broadsheet'),
    path('teachers/export/', export_teachers, name='export_teachers'),
    path('teachers/reports/', teacher_reports, name='teacher_reports'),

    # Guardian URLs
    path('guardians/', GuardianListView.as_view(), name='guardian_list'),
    path('guardians/bulk-update/', GuardianBulkActionView.as_view(), name='bulk_update_guardians'),
    path('guardians/create/', GuardianCreateView.as_view(), name='guardian_create'),
    path('guardians/<int:pk>/update/', GuardianUpdateView.as_view(), name='guardian_update'),
    path('guardians/<int:pk>/', GuardianDetailView.as_view(), name='guardian_detail'),
    path('guardians/<int:pk>/delete/', GuardianDeleteView.as_view(), name='guardian_delete'),
    path('guardian/dashboard/', guardian_dashboard, name='guardian_dashboard'),
    path('guardians/export/', export_guardians, name='export_guardians'),
    path('guardians/reports/', guardian_reports, name='guardian_reports'),
    path('guardian/financial_record/<int:student_id>/', financial_record_detail, name='financial_record_detail'),
    path('guardian/student/<int:student_id>/result/term/<int:term_id>/', view_termly_result, name='view_termly_result'), 
    path('guardian/student/<int:student_id>/result/session/<int:session_id>/', view_sessional_result, name='view_sessional_result'), 
    
    # Class URLs
    path('classes/', ClassListView.as_view(), name='class_list'),
    path('classes/create/', ClassCreateView.as_view(), name='class_create'),
    path('classes/<int:pk>/update/', ClassUpdateView.as_view(), name='class_update'),
    path('classes/<int:pk>/', ClassDetailView.as_view(), name='class_detail'),
    path('classes/<int:pk>/delete/', ClassDeleteView.as_view(), name='class_delete'),
    # Enrollment moved to setup/enrol_student for consistency
    # path('classes/<int:pk>/enrol/', EnrollStudentView.as_view(), name='enrol_student_class'),
    path('assign_class_subjects/<int:pk>/', AssignClassSubjectView.as_view(), name='assign_class_subject'),
    path('class_subjects', class_subjects, name='class_subjects'),
    path('class-subjects/rollover/', ClassSubjectRolloverView.as_view(), name='rollover_class_subjects'),
    path('class_subjects/<int:pk>/delete/', DeleteClassSubjectAssigmentView.as_view(), name='delete_class_subjects'),

    # Subject URLs
    path('subjects/', SubjectListView.as_view(), name='subject_list'),
    path('subjects/create/', SubjectCreateView.as_view(), name='subject_create'),
    path('subjects/<int:pk>/update/', SubjectUpdateView.as_view(), name='subject_update'),
    path('subjects/<int:pk>/', SubjectDetailView.as_view(), name='subject_detail'),
    path('subjects/<int:pk>/delete/', SubjectDeleteView.as_view(), name='subject_delete'),

    # FeeAssignment URLs
    path('fee_assignments/', FeeAssignmentListView.as_view(), name='fee_assignment_list'),
    path('fee_assignments/create/', FeeAssignmentCreateView.as_view(), name='create_fee_assignment'),
    path('fee_assignments/<int:pk>/update/', FeeAssignmentUpdateView.as_view(), name='update_fee_assignment'),
    path('fee_assignments/<int:pk>/', FeeAssignmentDetailView.as_view(), name='fee_assignment_detail'),
    path('fee_assignments/<int:pk>/delete/', FeeAssignmentDeleteView.as_view(), name='delete_fee_assignment'),
    path('fee_assignments/rollover/', FeeAssignmentRolloverView.as_view(), name='rollover_fee_assignments'),
    path('student_fee_records/', StudentFeeRecordListView.as_view(), name='student_fee_record_list'),

    # Result URLs
    path('results/', ResultListView.as_view(), name='result_list'),
    path('results/create/', ResultCreateView.as_view(), name='result_create'),
    path('results/<int:pk>/update/', ResultUpdateView.as_view(), name='result_update'),
    path('results/<int:pk>/', ResultDetailView.as_view(), name='result_detail'),
    path('results/<int:pk>/delete/', ResultDeleteView.as_view(), name='result_delete'),
    path('teacher/broadsheet/sessional/<int:class_id>/<int:session_id>/', sessional_broadsheet, name='sessional_broadsheet'),
    #path('results/sessional/<int:student_id>/<int:session_id>/', sessional_result_view, name='sessional_result'),

    # Payment URLs
    path('payments/', PaymentListView.as_view(), name='payment_list'),
    path('payments/receipts/', PaymentReceiptListView.as_view(), name='payment_receipt_list'),
    path('payments/bulk/', BulkPaymentView.as_view(), name='bulk_payment'),
    path('payments/create/', PaymentCreateView.as_view(), name='create_payment'),
    path('payments/update/<int:pk>/', PaymentUpdateView.as_view(), name='update_payment'),
    path('payments/<int:pk>/', PaymentDetailView.as_view(), name='payment_detail'),
    path('payments/receipts/<int:pk>/', PaymentReceiptDetailView.as_view(), name='payment_receipt_detail'),
    path('payments/receipts/<int:pk>/download/', PaymentReceiptDownloadView.as_view(), name='payment_receipt_download'),
    path('payments/receipts/share/<uuid:share_token>/', PaymentReceiptShareView.as_view(), name='payment_receipt_share'),
    path('payments/delete/<int:pk>/', PaymentDeleteView.as_view(), name='delete_payment'),
    path('financial-records/', FinancialRecordListView.as_view(), name='financial_record_list'),

    # Assignment URLs
    path('assignments/create/', create_assignment, name='create_assignment'),
    path('admin-assignments/create/', create_assignment, name='admin_create_assignment'),
    path('assignments/<int:assignment_id>/questions/add/', add_question, name='add_question'),
    path('assignments/', assignment_list, name='assignment_list'),
    path('admin-assignments/', assignment_list, name='admin_assignment_list'),
    path('assignments/<int:assignment_id>/', assignment_detail, name='assignment_detail'),
    path('admin-assignments/<int:assignment_id>/', assignment_detail, name='admin_assignment_detail'),
    path('assignments/<int:assignment_id>/delete/', delete_assignment, name='delete_assignment'),
    path('admin-assignments/<int:assignment_id>/delete/', delete_assignment, name='admin_delete_assignment'),
    path('submissions/<int:submission_id>/grade/', grade_assignment, name='grade_assignment'),
    path('submissions/<int:submission_id>/grade/', grade_essay_questions, name='grade_essay_questions'),
    path('assignment/<int:assignment_id>/submissions/', assignment_submissions_list, name='assignment_submissions_list'),
    path('assignments/<int:assignment_id>/edit/', update_assignment, name='update_assignment'),
    path('admin-assignments/<int:assignment_id>/edit/', update_assignment, name='admin_update_assignment'),
    path('assignments/<int:assignment_id>/delete/', delete_assignment, name='delete_assignment'),
    path('assignment/<int:submission_id>/', student_view_assignment_result, name='view_assignment_result'),
    path('assignment/<int:assignment_id>/start/', start_assignment, name='start_assignment'),
    path('assignment/submission/<int:submission_id>/take/', take_assignment, name='take_assignment'),
    path('assignment/submission/<int:submission_id>/submit/', student_submit_assignment, name='submit_assignment'),
    path('assignment/submission/<int:submission_id>/autosubmit-beacon/', autosubmit_beacon_assignment, name='autosubmit_beacon'),

    # Assessment URLs
    path('assessments-create/', teacher_create_assessment, name='create_assessment'),
    path('admin-assessments/create/', admin_create_assessment, name='admin_create_assessment'),
    path('assessment/approve/<int:assessment_id>/', approve_assessment, name='approve_assessment'),
    path('assessment/pending-assessments/', pending_assessments, name='pending_assessments'),
    path('assessment/teacher-list/', teacher_assessment_list, name='teacher_assessment_list'),
    path('admin-assessment-list/', admin_assessment_list, name='admin_assessment_list'),
    path('assessment/<int:assessment_id>/', teacher_view_assessment, name='view_assessment'),
    path('admin-assessment/<int:assessment_id>/', admin_view_assessment_view, name='admin_view_assessment'),
    path('assessment/update/<int:assessment_id>/', teacher_update_assessment, name='update_assessment'),
    path('admin-assessment/update/<int:assessment_id>/', admin_update_assessment_view, name='admin_update_assessment'),
    path('admin-delete/<int:assessment_id>/', admin_delete_assessment, name='admin_delete_assessment'),
    path('assessment/delete/<int:assessment_id>/', delete_assessment, name='delete_assessment'),
    path('assessment/<int:assessment_id>/start/', start_assessment, name='start_assessment'),
    path('submission/<int:submission_id>/take/', take_assessment, name='take_assessment'), 
    path('assessment/submission/<int:submission_id>/submit/', student_submit_assessment, name='submit_assessment'),
    path('assessment/<int:assessment_id>/submissions/', assessment_submissions_list, name='assessment_submissions_list'),
    path('submission/<int:submission_id>/autosubmit-beacon/', autosubmit_beacon_assessment, name='autosubmit_beacon'),
    path('grade-essay-assessment/<int:submission_id>/', grade_essay_assessment, name='grade_essay_assessment'),
    path('assessment/<int:submission_id>/result/', student_view_assessment_result, name='view_assessment_result'),

    # Exam URLs
    path('exams-create/', teacher_create_exam, name='create_exam'),
    path('admin-exams/create/', admin_create_exam, name='admin_create_exam'),
    path('exam/approve/<int:exam_id>/', approve_exam, name='approve_exam'),
    path('exam/pending-exams/', pending_exams, name='pending_exams'),
    path('exam/teacher-list/', teacher_exam_list, name='teacher_exam_list'),
    path('admin-exam-list/', admin_exam_list, name='admin_exam_list'),
    path('exam/<int:exam_id>/', teacher_view_exam, name='view_exam'),
    path('admin-exam/<int:exam_id>/', admin_view_exam_view, name='admin_view_exam'),
    path('exam/update/<int:exam_id>/', teacher_update_exam, name='update_exam'),
    path('admin-exam/update/<int:exam_id>/', admin_update_exam_view, name='admin_update_exam'),
    path('admin-delete/<int:exam_id>/', admin_delete_exam, name='admin_delete_exam'),
    path('exam/delete/<int:exam_id>/', delete_exam, name='delete_exam'),
    path('exam/<int:exam_id>/submissions/', exam_submissions_list, name='exam_submissions_list'),
    path('grade-essay-exam/<int:submission_id>/', grade_essay_exam, name='grade_essay_exam'),
    path('exam/<int:submission_id>/result', student_view_exam_result, name='view_exam_result'),
    path('exam/<int:exam_id>/start/', start_exam, name='start_exam'),
    path('exam/submission/<int:submission_id>/take/', take_exam, name='take_exam'),
    path('exam/submission/<int:submission_id>/submit/', student_submit_exam, name='submit_exam'),
    path('exam/submission/<int:submission_id>/autosubmit-beacon/', autosubmit_beacon_exam, name='exam_autosubmit_beacon'),
    
    # --- Retake Admin/Teacher URL ---
    path('retake/grant/<str:item_type>/<int:item_id>/<int:student_id>/', grant_retake, name='grant_retake'),

    path('lms/', include('lsalms.urls', namespace='lsalms')),
]

# Specify the fully qualified module path
handler400 = 'core.views.custom_400'
handler403 = 'core.views.custom_403'
handler404 = 'core.views.custom_404'
handler500 = 'core.views.custom_500'

# Serve media files in all environments (production uses Nginx/WhiteNoise for static, but media needs Django)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
