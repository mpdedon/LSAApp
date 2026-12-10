import json
import shutil
import tempfile
from unittest.mock import patch

from django.contrib import admin
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from core.admin import demote_students, mark_active, mark_dormant, mark_left, promote_students
from core.models import Class, CustomUser, Guardian, Student, Teacher
from core.system_settings import SystemSettings


class AdminRegistrationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_dir = tempfile.mkdtemp()
        cls.media_override = override_settings(MEDIA_ROOT=cls.media_dir)
        cls.media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        shutil.rmtree(cls.media_dir, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.admin_user = CustomUser.objects.create_superuser(
            username='root', password='rootpassword', email='root@example.com', role='admin'
        )
        self.client.force_login(self.admin_user)
        self.guardian_user = CustomUser.objects.create_user(username='parent', role='guardian', password='parentpassword')
        self.guardian = Guardian.objects.get(user=self.guardian_user)
        self.school_class = Class.objects.create(name='Class One', order=1)

    def url(self, role, action='add', *args):
        return reverse(f'admin:core_{role}_{action}', args=args)

    def data(self, role, **overrides):
        data = {
            'username': f'new_{role}', 'email': f'{role}@example.com',
            'first_name': 'First', 'last_name': 'Last',
            'password1': 'SecurePass987!', 'password2': 'SecurePass987!',
            'gender': 'F',
        }
        if role in ('student', 'teacher'):
            data['date_of_birth'] = '2000-01-02'
        if role == 'student':
            data.update(student_guardian=str(self.guardian.pk), relationship='Parent', current_class=str(self.school_class.pk))
        else:
            data.update(contact='08012345678', address='1 Main Street', nin='', highest_education='')
        data.update(overrides)
        return data

    def staff(self, *permissions):
        staff = CustomUser.objects.create_user(username='staff', role='admin', password='staffpass', is_staff=True)
        staff.user_permissions.add(*Permission.objects.filter(content_type__app_label='core', codename__in=permissions))
        self.client.force_login(staff)
        return staff

    def test_registration_for_each_role_and_log(self):
        for role, model in (('student', Student), ('guardian', Guardian), ('teacher', Teacher)):
            with self.subTest(role=role):
                response = self.client.get(self.url(role))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Attach an existing user')
                response = self.client.post(self.url(role), self.data(role))
                user = CustomUser.objects.get(username=f'new_{role}')
                profile = model.objects.get(user=user)
                self.assertRedirects(response, self.url(role, 'change', profile.pk), fetch_redirect_response=False)
                self.assertIn('registered successfully', str(list(response.wsgi_request._messages)[0]))
                self.assertEqual(user.role, role)
                self.assertTrue(user.check_password('SecurePass987!'))
                self.assertNotEqual(user.password, 'SecurePass987!')
                log = LogEntry.objects.get(content_type__model=role, object_id=str(profile.pk), action_flag=ADDITION)
                self.assertNotIn('SecurePass987!', log.change_message)
                if role != 'student':
                    self.assertFalse(profile.ndpr_consent)
                    self.assertIsNone(profile.ndpr_consent_date)
                else:
                    self.assertEqual(profile.student_guardian, self.guardian)
                    self.assertEqual(profile.current_class, self.school_class)

    def test_validation_duplicate_user_email_password_and_nin(self):
        for role in ('student', 'guardian', 'teacher'):
            with self.subTest(role=role):
                response = self.client.post(self.url(role), self.data(role, username='parent', password2='different'))
                self.assertEqual(response.status_code, 200)
                self.assertIn('username', response.context['form'].errors)
                self.assertIn('password2', response.context['form'].errors)
                self.assertNotContains(response, 'value="SecurePass987!"')
                self.assertFalse(CustomUser.objects.filter(username=f'new_{role}').exists())
            if role in ('guardian', 'teacher'):
                response = self.client.post(self.url(role), self.data(role, email='root@example.com', nin='bad'))
                self.assertIn('email', response.context['form'].errors)
                self.assertIn('nin', response.context['form'].errors)

    def test_atomic_save_failure_and_optional_consent(self):
        for role, model in (('student', Student), ('guardian', Guardian), ('teacher', Teacher)):
            with self.subTest(role=role), patch.object(model, 'save', side_effect=IntegrityError('profile failure')):
                response = self.client.post(self.url(role), self.data(role))
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['form'].non_field_errors())
                self.assertFalse(CustomUser.objects.filter(username=f'new_{role}').exists())
        response = self.client.get(self.url('guardian'))
        self.assertContains(response, 'staff registration is not consent')
        self.client.post(self.url('guardian'), self.data('guardian', ndpr_consent='on'))
        guardian = Guardian.objects.get(user__username='new_guardian')
        self.assertTrue(guardian.ndpr_consent)
        self.assertIsNotNone(guardian.ndpr_consent_date)

    def test_image_upload_and_csrf(self):
        from PIL import Image
        from io import BytesIO
        image = BytesIO()
        Image.new('RGB', (1, 1)).save(image, format='PNG')
        upload = SimpleUploadedFile('profile.png', image.getvalue(), content_type='image/png')
        response = self.client.post(self.url('teacher'), self.data('teacher', profile_image=upload))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Teacher.objects.get(user__username='new_teacher').profile_image.name.endswith('profile.png'))
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin_user)
        self.assertEqual(csrf_client.post(self.url('guardian'), self.data('guardian')).status_code, 403)

    def test_both_permissions_required_on_get_and_post(self):
        staff = self.staff('add_guardian', 'view_guardian')
        for method in ('get', 'post'):
            self.assertEqual(getattr(self.client, method)(self.url('guardian'), self.data('guardian')).status_code, 403)
        staff.user_permissions.clear()
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='core', codename='add_customuser'))
        self.client.force_login(CustomUser.objects.get(pk=staff.pk))
        for method in ('get', 'post'):
            self.assertEqual(getattr(self.client, method)(self.url('guardian'), self.data('guardian')).status_code, 403)
        self.assertFalse(CustomUser.objects.filter(username='new_guardian').exists())

    def test_add_only_staff_redirected_to_changelist(self):
        self.staff('add_guardian', 'view_guardian', 'add_customuser')
        response = self.client.post(self.url('guardian'), self.data('guardian'))
        self.assertRedirects(response, self.url('guardian', 'changelist'), fetch_redirect_response=False)

    def test_legacy_attachment_without_user_add_and_validation(self):
        # Avoid the test-only auto-profile signal when preparing an orphaned legacy account.
        orphan = CustomUser.objects.create_user(username='orphan', role='accountant')
        CustomUser.objects.filter(pk=orphan.pk).update(role='guardian')
        self.staff('add_guardian', 'view_guardian')
        url = self.url('guardian', 'attach_existing')
        self.assertContains(self.client.get(self.url('guardian', 'changelist')), 'Attach an existing user')
        self.assertEqual(self.client.get(url).status_code, 200)
        invalid = {'user': self.admin_user.pk, 'gender': 'M', 'contact': '123', 'address': 'Address', 'status': 'active'}
        response = self.client.post(url, invalid)
        self.assertContains(response, 'must have the guardian role')
        invalid['user'] = self.guardian_user.pk
        response = self.client.post(url, invalid)
        self.assertContains(response, 'already has a profile')
        invalid['user'] = orphan.pk
        response = self.client.post(url, invalid)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Guardian.objects.filter(user=orphan).exists())

    def test_legacy_attachment_all_roles_and_denial(self):
        for role, model in (('student', Student), ('guardian', Guardian), ('teacher', Teacher)):
            orphan = CustomUser.objects.create_user(username=f'legacy_{role}', role='accountant')
            CustomUser.objects.filter(pk=orphan.pk).update(role=role)
            fields = {'user': orphan.pk, 'gender': 'F', 'status': 'active'}
            if role in ('student', 'teacher'):
                fields['date_of_birth'] = '2000-01-02'
            if role == 'student':
                fields.update(LSA_number='LSA/S/999', student_guardian=self.guardian.pk, relationship='Parent', current_class=self.school_class.pk)
            else:
                fields.update(contact='123', address='Address')
                if role == 'teacher':
                    fields['employee_id'] = 'LSA/T/999'
            response = self.client.post(self.url(role, 'attach_existing'), fields)
            self.assertEqual(response.status_code, 302, response.context and response.context['adminform'].form.errors)
            self.assertTrue(model.objects.filter(user=orphan).exists())
            response = self.client.get(self.url(role, 'change', orphan.pk))
            self.assertNotIn('user', response.context['adminform'].form.fields)
        self.staff('view_guardian')
        self.assertEqual(self.client.get(self.url('guardian', 'attach_existing')).status_code, 403)
        self.assertEqual(self.client.post(self.url('guardian', 'attach_existing'), {}).status_code, 403)

    def test_profile_user_and_user_role_are_readonly(self):
        url = self.url('guardian', 'change', self.guardian.pk)
        response = self.client.get(url)
        self.assertNotIn('user', response.context['adminform'].form.fields)
        response = self.client.post(url, {
            'user': self.admin_user.pk, 'gender': 'F', 'contact': '123', 'address': 'New', 'status': 'active',
        })
        self.assertEqual(response.status_code, 302)
        self.guardian.refresh_from_db()
        self.assertEqual(self.guardian.user_id, self.guardian_user.pk)
        user_url = self.url('customuser', 'change', self.guardian_user.pk)
        response = self.client.get(user_url)
        self.assertNotIn('role', response.context['adminform'].form.fields)
        response = self.client.post(user_url, {
            'username': 'parent', 'role': 'admin', 'is_active': 'on',
            'date_joined_0': '2020-01-01', 'date_joined_1': '00:00:00',
        })
        self.assertEqual(response.status_code, 302, response.context and response.context['adminform'].form.errors)
        self.guardian_user.refresh_from_db()
        self.assertEqual(self.guardian_user.role, 'guardian')

    def test_generic_user_creation_roles(self):
        for role in ('student', 'guardian', 'teacher'):
            response = self.client.post(self.url('customuser'), {'username': role, 'role': role, 'password1': 'SecurePass987!', 'password2': 'SecurePass987!'})
            self.assertContains(response, 'corresponding profile registration page')
            self.assertFalse(CustomUser.objects.filter(username=role).exists())
        for role in ('accountant', 'admin'):
            response = self.client.post(self.url('customuser'), {'username': role, 'role': role, 'password1': 'SecurePass987!', 'password2': 'SecurePass987!'})
            self.assertEqual(response.status_code, 302)
            user = CustomUser.objects.get(username=role)
            self.assertTrue(user.check_password('SecurePass987!'))
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)

    def test_lists_render_without_nin(self):
        self.guardian.nin = '12345678901'
        self.guardian.save()
        for role in ('customuser', 'student', 'guardian', 'teacher'):
            response = self.client.get(self.url(role, 'changelist'))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, '12345678901')
        self.assertContains(self.client.get(self.url('guardian', 'changelist')), 'Students')

    def test_status_and_class_actions(self):
        student_user = CustomUser.objects.create_user(username='student1', role='student')
        student = Student.objects.get(user=student_user)
        student.current_class = self.school_class
        student.save()
        student2 = Student.objects.get(user=CustomUser.objects.create_user(username='student2', role='student'))
        next_class = Class.objects.create(name='Class Two', order=2)
        obj_admin = admin.site._registry[Student]
        request = type('Request', (), {})()
        queryset = Student.objects.filter(pk__in=[student.pk, student2.pk])
        with patch.object(obj_admin, 'message_user') as message:
            promote_students(obj_admin, request, queryset)
            self.assertIn('1 student(s) promoted; 1 skipped', message.call_args.args[1])
            student.refresh_from_db()
            self.assertEqual(student.current_class, next_class)
            promote_students(obj_admin, request, queryset)
            self.assertIn('0 student(s) promoted; 2 skipped', message.call_args.args[1])
            demote_students(obj_admin, request, queryset)
            self.assertIn('1 student(s) demoted; 1 skipped', message.call_args.args[1])
            demote_students(obj_admin, request, queryset)
            self.assertIn('0 student(s) demoted; 2 skipped', message.call_args.args[1])
            mark_dormant(obj_admin, request, Student.objects.filter(pk=student.pk))
            mark_dormant(obj_admin, request, Student.objects.filter(pk=student.pk))
            self.assertIn('0 record(s)', message.call_args.args[1])
            mark_active(obj_admin, request, Student.objects.filter(pk=student.pk))
            mark_left(obj_admin, request, Student.objects.filter(pk=student.pk))
        student.refresh_from_db()
        self.assertIsNone(student.current_class)
        self.assertEqual(student.status, 'left')
        self.assertEqual([x['action'] for x in json.loads(student.promotion_history)], ['Promoted', 'Demoted', 'Dormant', 'Active', 'Left School'])

    def test_guardian_and_teacher_status_actions_preserve_other_fields(self):
        teacher = Teacher.objects.get(user=CustomUser.objects.create_user(username='teacher1', role='teacher'))
        for model, profile in ((Guardian, self.guardian), (Teacher, teacher)):
            model_admin = admin.site._registry[model]
            with patch.object(model_admin, 'message_user') as message:
                queryset = model.objects.filter(pk=profile.pk)
                mark_left(model_admin, None, queryset)
                mark_left(model_admin, None, queryset)
                self.assertIn('0 record(s)', message.call_args.args[1])
                profile.refresh_from_db()
                self.assertEqual(profile.status, 'left')
                mark_active(model_admin, None, queryset)
                profile.refresh_from_db()
                self.assertEqual(profile.status, 'active')

    def test_settings_add_requires_permission(self):
        staff = self.staff()
        request = type('Request', (), {'user': staff})()
        with patch.object(SystemSettings.objects, 'exists', return_value=False):
            self.assertFalse(admin.site._registry[SystemSettings].has_add_permission(request))