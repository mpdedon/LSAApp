# core/admin.py

from django.contrib import admin
from django import forms
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from core.guardian.forms import GuardianRegistrationForm
from core.registration import save_registration_form
from core.student.forms import StudentRegistrationForm
from core.teacher.forms import TeacherRegistrationForm
from .models import (
    # User and Profile Models
    CustomUser, Student, Guardian, Teacher,
    # Academic Structure Models
    Class, Subject, Session, Term, Enrollment, Holiday, SchoolDay,
    # Assignment/Teacher Linking Models
    TeacherAssignment, SubjectAssignment, ClassSubjectAssignment,
    # Assessment and Grading Models
    Assessment, Assignment, Exam, Question, SubjectResult,
    AssessmentSubmission, AssignmentSubmission, ExamSubmission, Result,
    # Financial Models
    Attendance, Expense, Payment, FeeAssignment, FinancialRecord,
    # Communication and Blog Models
    Message, Notification, EmailCampaign, Post, Category, Tag,
)
from core.system_settings import SystemSettings
from django.utils.html import format_html # For custom display fields

# --- Admin Actions (Define these once at the top) ---

@admin.action(description='Promote selected students')
def promote_students(modeladmin, request, queryset):
    move_students(modeladmin, request, queryset, 'promote', 'promoted')

@admin.action(description='Repeat selected students')
def repeat_students(modeladmin, request, queryset):
    for student in queryset:
        student.repeat()
    modeladmin.message_user(request, f"{queryset.count()} student(s) marked for repeating.")

@admin.action(description='Demote selected students')
def demote_students(modeladmin, request, queryset):
    move_students(modeladmin, request, queryset, 'demote', 'demoted')


def move_students(modeladmin, request, queryset, method, label):
    changed = skipped = 0
    for student in queryset.select_related('current_class'):
        current = student.current_class
        target = (current.next_class() if method == 'promote' else current.previous_class()) if current else None
        if target is None:
            skipped += 1
            continue
        getattr(student, method)()
        changed += 1
    modeladmin.message_user(request, f"{changed} student(s) {label}; {skipped} skipped (unassigned or at the class boundary).")


def set_status(modeladmin, request, queryset, status, label):
    eligible = queryset.exclude(status=status)
    if modeladmin.model is Student:
        changed = 0
        for student in eligible:
            getattr(student, f'mark_{status}')()
            changed += 1
    else:
        changed = eligible.update(status=status)
    modeladmin.message_user(request, f"{changed} record(s) marked as {label}.")

@admin.action(description='Mark selected as Dormant')
def mark_dormant(modeladmin, request, queryset):
    set_status(modeladmin, request, queryset, 'dormant', 'Dormant')

@admin.action(description='Mark selected as Left School')
def mark_left(modeladmin, request, queryset):
    set_status(modeladmin, request, queryset, 'left', 'Left School')

@admin.action(description='Mark selected as Active')
def mark_active(modeladmin, request, queryset):
    set_status(modeladmin, request, queryset, 'active', 'Active')


# --- User and Profile Management ---

class AdminUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'role')

    def clean_role(self):
        role = self.cleaned_data['role']
        if role in ('student', 'guardian', 'teacher'):
            raise forms.ValidationError('Use the corresponding profile registration page to create this role and its profile together.')
        return role


class LegacyProfileForm(forms.ModelForm):
    class Meta:
        fields = '__all__'

    def clean_user(self):
        user = self.cleaned_data['user']
        role = self._meta.model._meta.model_name
        if user.role != role:
            raise forms.ValidationError(f'The selected user must have the {role} role.')
        if any(model.objects.filter(user=user).exists() for model in (Student, Guardian, Teacher)):
            raise forms.ValidationError('The selected user already has a profile.')
        return user


class ProfileRegistrationAdmin(admin.ModelAdmin):
    form = LegacyProfileForm
    registration_form = None
    list_select_related = ('user',)
    change_list_template = 'admin/core/registration_form.html'

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, 'user') if obj else fields

    def get_urls(self):
        opts = self.model._meta
        return [path('attach-existing/', self.admin_site.admin_view(self.attach_existing_view),
                     name=f'{opts.app_label}_{opts.model_name}_attach_existing')] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        context = {
            **(extra_context or {}),
            'base_template': 'admin/change_list.html',
            'is_profile_changelist': True,
            'legacy_url': reverse(f'{self.admin_site.name}:{self.opts.app_label}_{self.opts.model_name}_attach_existing'),
            'can_attach_existing': self.has_add_permission(request),
        }
        return super().changelist_view(request, extra_context=context)

    def attach_existing_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        return super().add_view(request, form_url=reverse(
            f'{self.admin_site.name}:{self.opts.app_label}_{self.opts.model_name}_attach_existing'
        ))

    @method_decorator(sensitive_post_parameters())
    @method_decorator(csrf_protect)
    def add_view(self, request, form_url='', extra_context=None):
        user_admin = self.admin_site._registry[CustomUser]
        if not self.has_add_permission(request) or not user_admin.has_add_permission(request):
            raise PermissionDenied
        request.current_app = self.admin_site.name
        kwargs = {'is_admin_create': True} if self.model in (Guardian, Teacher) else {}
        form = self.registration_form(
            request.POST if request.method == 'POST' else None,
            request.FILES if request.method == 'POST' else None,
            **kwargs,
        )
        if 'ndpr_consent' in form.fields:
            form.fields['ndpr_consent'].label = 'Consent already provided by the person (optional)'
            form.fields['ndpr_consent'].help_text = 'Select only if the person has already consented to data processing; staff registration is not consent.'
        if request.method == 'POST' and form.is_valid():
            with transaction.atomic():
                profile = save_registration_form(form)
                if profile is not None:
                    self.log_addition(request, profile, 'Registered account and profile.')
                    self.message_user(request, f'{self.opts.verbose_name.capitalize()} was registered successfully.')
                    destination = 'change' if self.has_change_permission(request, profile) else 'changelist'
                    url = reverse(f'{self.admin_site.name}:{self.opts.app_label}_{self.opts.model_name}_{destination}',
                                  args=[profile.pk] if destination == 'change' else None)
                    return HttpResponseRedirect(url)
        context = {
            **self.admin_site.each_context(request),
            **(extra_context or {}),
            'title': f'Register {self.opts.verbose_name}',
            'opts': self.opts,
            'form': form,
            'legacy_url': reverse(f'{self.admin_site.name}:{self.opts.app_label}_{self.opts.model_name}_attach_existing'),
        }
        return TemplateResponse(request, 'admin/core/registration_form.html', context)


@admin.register(CustomUser)
class CustomUserAdmin(BaseUserAdmin):
    """
    Custom Admin for the CustomUser model.
    Inherits from Django's BaseUserAdmin and adds the 'role' field.
    """
    add_form = AdminUserCreationForm
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_active', 'is_staff')
    list_filter = BaseUserAdmin.list_filter + ('role',)
    
    # Add 'role' to the fieldsets for user editing in the admin
    fieldsets = BaseUserAdmin.fieldsets + (
        ('User Role & Profile', {'fields': ('role',)}),
    )
    # Add 'role' to the user creation form in the admin
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (None, {'fields': ('role',)}),
    )

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, 'role') if obj else fields

@admin.register(Student)
class StudentAdmin(ProfileRegistrationAdmin):
    registration_form = StudentRegistrationForm
    list_display = ('__str__', 'username', 'LSA_number', 'current_class', 'student_guardian', 'status')
    list_select_related = ('user', 'current_class', 'student_guardian__user')
    list_filter = ('current_class__name', 'status', 'gender')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'LSA_number')
    raw_id_fields = ('user', 'student_guardian') # Use search popup for User and Guardian fields
    list_per_page = 25
    actions = [promote_students, repeat_students, demote_students, mark_dormant, mark_active, mark_left]

    @admin.display(description='Username', ordering='user__username')
    def username(self, obj):
        return obj.user.username

@admin.register(Guardian)
class GuardianAdmin(ProfileRegistrationAdmin):
    registration_form = GuardianRegistrationForm
    list_display = ('__str__', 'full_name', 'contact', 'status', 'student_count_display')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__email', 'contact')
    raw_id_fields = ('user',)
    list_filter = ('status',)
    actions = [mark_dormant, mark_active, mark_left]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_student_count=Count('students', distinct=True))

    @admin.display(description='Name', ordering='user__last_name')
    def full_name(self, obj):
        return obj.user.get_full_name()

    @admin.display(description='Students', ordering='_student_count')
    def student_count_display(self, obj):
        return obj._student_count

@admin.register(Teacher)
class TeacherAdmin(ProfileRegistrationAdmin):
    registration_form = TeacherRegistrationForm
    list_display = ('__str__', 'username', 'employee_id', 'contact', 'status')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__email', 'employee_id', 'contact')
    raw_id_fields = ('user',)
    list_filter = ('status',)
    actions = [mark_dormant, mark_active, mark_left]

    @admin.display(description='Username', ordering='user__username')
    def username(self, obj):
        return obj.user.username


# --- Academic Structure Management ---

@admin.register(Class)
class ClassAdmin(admin.ModelAdmin):
    list_display = ('name', 'class_teacher_name', 'student_count')
    
    def student_count(self, obj):
        return obj.enrolled_students.count()
    student_count.short_description = 'No. of Students'
    
    def class_teacher_name(self, obj):
        # Assuming a method or related manager exists to get the form teacher
        # This is a placeholder, adjust based on your model logic
        assignment = obj.teacherassignment_set.filter(is_form_teacher=True).first()
        return assignment.teacher if assignment else "N/A"
    class_teacher_name.short_description = 'Form Teacher'

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'subject_weight')
    search_fields = ('name', 'subject_weight')

@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ('name', 'session', 'start_date', 'end_date', 'is_active')
    list_filter = ('session', 'is_active')

@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ('name', 'start_date', 'end_date', 'is_active')
    list_filter = ('is_active',)


# --- Assessment, Exam, and Assignment Management ---

@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'class_assigned', 'created_by', 'due_date', 'is_approved')
    list_filter = ('class_assigned', 'subject', 'is_approved', 'term')
    search_fields = ('title', 'created_by__username')
    raw_id_fields = ('created_by', 'approved_by')
    list_per_page = 20

@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'class_assigned', 'teacher', 'due_date', 'active')
    list_filter = ('class_assigned', 'subject', 'active', 'term')
    search_fields = ('title', 'teacher__user__username')
    raw_id_fields = ('teacher',)
    list_per_page = 20

@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'class_assigned', 'created_by', 'due_date', 'is_approved')
    list_filter = ('class_assigned', 'subject', 'is_approved', 'term')
    search_fields = ('title', 'created_by__username')
    raw_id_fields = ('created_by', 'approved_by')
    list_per_page = 20

@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = ('assignment', 'student', 'submitted_at', 'grade', 'is_completed')
    list_filter = ('is_completed', 'assignment__class_assigned')
    search_fields = ('student__user__username', 'assignment__title')
    raw_id_fields = ('student', 'assignment')


# --- Blog Management ---

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    search_fields = ('name',)

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    search_fields = ('name',)

@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'status', 'published_date', 'views_count')
    list_filter = ('status', 'created_at', 'published_date', 'author')
    search_fields = ('title', 'content')
    raw_id_fields = ('author',)
    date_hierarchy = 'published_date'
    ordering = ('status', '-published_date')
    filter_horizontal = ('categories', 'tags')
    fieldsets = (
        (None, {'fields': ('title', 'author', 'content', 'featured_image')}),
        ('Publication', {'fields': ('status', 'published_date')}),
        ('Categorization', {'fields': ('categories', 'tags')}),
        ('SEO', {'classes': ('collapse',), 'fields': ('meta_description', 'meta_keywords')}),
    )
    readonly_fields = ('slug', 'views_count', 'created_at', 'updated_at')


# --- System Settings Admin ---

@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    """
    Admin for system-wide settings. Only one instance should exist.
    """
    list_display = ('school_name', 'school_email', 'last_modified')
    fieldsets = (
        ('School Information', {
            'fields': ('school_name', 'school_motto', 'school_logo', 'school_address', 
                      'school_phone', 'school_email', 'school_website')
        }),
        ('Email Configuration', {
            'fields': ('email_host', 'email_port', 'email_use_tls', 'email_use_ssl', 
                      'email_host_user', 'default_from_email')
        }),
        ('Academic Settings', {
            'fields': ('passing_grade', 'grading_system', 'academic_year_start_month',
                      'default_term_duration_weeks', 'number_of_terms_per_session')
        }),
        ('Assessment Configuration', {
            'fields': ('assignment_max_score', 'assessment_max_score', 'exam_max_score',
                      'enable_assignments', 'enable_assessments', 'enable_exams')
        }),
        ('Result Configuration', {
            'fields': ('show_position', 'auto_promote_students', 'result_approval_required')
        }),
        ('Attendance & Fees', {
            'fields': ('attendance_threshold', 'late_arrival_grace_period',
                      'enable_fee_module', 'default_currency', 'currency_symbol',
                      'late_payment_penalty_enabled', 'late_payment_penalty_percentage')
        }),
        ('Platform Features', {
            'fields': ('enable_lms', 'enable_blog', 'enable_messaging', 'enable_notifications')
        }),
        ('Security', {
            'fields': ('require_email_verification', 'session_timeout_minutes', 'max_login_attempts')
        }),
    )
    readonly_fields = ('last_modified',)
    
    def has_add_permission(self, request):
        # Only allow one instance
        return super().has_add_permission(request) and not SystemSettings.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        # Don't allow deletion
        return False


# --- Other Models (Simple Registration) ---

admin.site.register(Enrollment)
admin.site.register(TeacherAssignment)
admin.site.register(SubjectAssignment)
admin.site.register(ClassSubjectAssignment)
admin.site.register(Attendance)
admin.site.register(Expense)
admin.site.register(FeeAssignment)
admin.site.register(Payment)
admin.site.register(Result)
admin.site.register(FinancialRecord)
admin.site.register(Holiday)
admin.site.register(SchoolDay)
admin.site.register(SubjectResult)
admin.site.register(Notification)
admin.site.register(Message)
admin.site.register(EmailCampaign)