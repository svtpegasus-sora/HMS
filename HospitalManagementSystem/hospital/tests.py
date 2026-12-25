import io
import os
import re
import subprocess
import sys
import tempfile
from datetime import time, timedelta
from smtplib import SMTPException
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver
from django.utils import timezone
from PIL import Image

from . import models

TODAY = timezone.localdate()
TOMORROW = TODAY + timedelta(days=1)
PASSWORD = 'Str0ng-demo-pass'


def make_user(username, group=None, **extra):
    user = User.objects.create(username=username, **{'first_name': username, 'last_name': 'Test', **extra})
    if group:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


def make_doctor(username, approved=True, **user_extra):
    return models.Doctor.objects.create(
        user=make_user(username, 'DOCTOR', **user_extra), address='1 Le Loi', mobile='0900000000',
        department='Cardiologist', status=approved, profile_pic='x.png')


def make_patient(username, doctor=None, approved=True, **user_extra):
    return models.Patient.objects.create(
        user=make_user(username, 'PATIENT', **user_extra), address=f'{username} street', mobile='0911111111',
        symptoms=f'{username} symptoms', assignedDoctorId=doctor and doctor.user_id, status=approved,
        profile_pic='x.png')


def make_appointment(patient, doctor, approved=True, **extra):
    return models.Appointment.objects.create(**{
        'patientId': patient.user_id, 'doctorId': doctor.user_id, 'patientName': patient.user.first_name,
        'doctorName': doctor.user.first_name, 'description': 'heart', 'status': approved,
        'appointmentDate': TOMORROW, **extra})


def make_bill(patient, doctor, **extra):
    return models.PatientDischargeDetails.objects.create(**{
        'patientId': patient.id, 'patientName': patient.get_name, 'assignedDoctorName': doctor.user.first_name,
        'address': patient.address, 'mobile': patient.mobile, 'symptoms': patient.symptoms,
        'admitDate': TODAY - timedelta(days=5), 'releaseDate': TODAY, 'daySpent': 5, 'roomCharge': 500,
        'medicineCost': 20, 'doctorFee': 30, 'OtherCharge': 4, 'total': 554, **extra})


def image_upload(fmt='PNG', name='me.png', padding=0):
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4)).save(buffer, fmt)
    return SimpleUploadedFile(name, buffer.getvalue() + b'\0' * padding, content_type='image/png')


class HospitalTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user('admin', 'ADMIN')
        cls.doctor = make_doctor('house')
        cls.other_doctor = make_doctor('grey')
        cls.patient = make_patient('alice', cls.doctor)
        cls.other_patient = make_patient('bob', cls.other_doctor)

    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        # Turn an unhandled exception into the 500 a real visitor would get.
        self.client = self.client_class(raise_request_exception=False)

    def login(self, who):
        self.client.force_login(getattr(who, 'user', who))


class PermissionMatrixTests(HospitalTestCase):
    """docs/permissions.md as code: every URL, every role."""

    # name or path -> roles that may use it
    ADMIN_GET = [
        'admin-dashboard', 'admin-doctor', 'admin-view-doctor', 'admin-add-doctor', 'admin-approve-doctor',
        'admin-view-doctor-specialisation', 'admin-patient', 'admin-view-patient', 'admin-add-patient',
        'admin-approve-patient', 'admin-discharge-patient', 'admin-appointment', 'admin-view-appointment',
        'admin-add-appointment', 'admin-approve-appointment', 'update-doctor/{doctor}', 'update-patient/{patient}',
        'discharge-patient/{patient}']
    DOCTOR_GET = [
        'doctor-dashboard', 'doctor-patient', 'doctor-view-patient', 'doctor-view-discharge-patient',
        'doctor-appointment', 'doctor-view-appointment', 'doctor-delete-appointment']
    PATIENT_GET = [
        'patient-dashboard', 'patient-appointment', 'patient-book-appointment', 'patient-view-appointment',
        'patient-discharge']
    ADMIN_POST = [
        'delete-doctor-from-hospital', 'approve-doctor', 'reject-doctor', 'delete-patient-from-hospital',
        'approve-patient', 'reject-patient', 'approve-appointment', 'reject-appointment']
    DOCTOR_POST = ['delete-appointment']
    PUBLIC = [
        '', 'aboutus', 'contactus', 'adminclick', 'doctorclick', 'patientclick', 'doctorsignup', 'patientsignup',
        'adminlogin', 'doctorlogin', 'patientlogin', 'afterlogin', 'logout']
    # Object-level rules, covered by BillAccessTests and ProfilePictureTests.
    OBJECT_LEVEL = ['download-pdf', 'doctor-picture', 'patient-picture']

    def check(self, paths, allowed_role, method):
        ids = {'doctor': self.doctor.id, 'patient': self.patient.id}
        users = {'admin': self.admin, 'doctor': self.doctor, 'patient': self.patient}
        for path in paths:
            url = '/' + path.format(**ids)
            self.client.logout()
            response = getattr(self.client, method)(url)
            with self.subTest(url=url, role='anonymous'):
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith(f'/{allowed_role}login?next=/'), response['Location'])
            for role, user in users.items():
                self.login(user)
                with self.subTest(url=url, role=role):
                    status = getattr(self.client, method)(url).status_code
                    if role != allowed_role:
                        self.assertEqual(status, 403)
                    else:
                        self.assertEqual(status, 200 if method == 'get' else 404)

    def test_admin_pages(self):
        self.check(self.ADMIN_GET, 'admin', 'get')

    def test_doctor_pages(self):
        self.check(self.DOCTOR_GET, 'doctor', 'get')

    def test_patient_pages(self):
        self.check(self.PATIENT_GET, 'patient', 'get')

    def test_actions(self):
        # A missing id: the allowed role gets 404, never 500.
        self.check([f'{path}/999999' for path in self.ADMIN_POST], 'admin', 'post')
        self.check([f'{path}/999999' for path in self.DOCTOR_POST], 'doctor', 'post')

    def test_actions_refuse_get(self):
        for user, paths in ((self.admin, self.ADMIN_POST), (self.doctor, self.DOCTOR_POST)):
            self.login(user)
            for path in paths:
                with self.subTest(path=path):
                    self.assertEqual(self.client.get(f'/{path}/{self.doctor.id}').status_code, 405)

    def test_every_url_is_in_the_matrix(self):
        listed = {p.split('/')[0] for p in self.ADMIN_GET + self.DOCTOR_GET + self.PATIENT_GET + self.ADMIN_POST
                  + self.DOCTOR_POST + self.PUBLIC + self.OBJECT_LEVEL}
        routes = {str(p.pattern).split('/')[0] for p in get_resolver().url_patterns}
        self.assertEqual(routes - {'admin'}, listed)

    def test_missing_objects_are_404(self):
        self.login(self.admin)
        for path in ('update-doctor', 'update-patient', 'discharge-patient', 'download-pdf'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f'/{path}/999999').status_code, 404)


class AccountTests(HospitalTestCase):
    def signup_data(self, **extra):
        return {'first_name': 'New', 'last_name': 'User', 'username': 'newuser', 'password': PASSWORD,
                'address': '2 Le Loi', 'mobile': '0901234567', 'department': 'Cardiologist',
                'symptoms': 'cough', 'assignedDoctorId': self.doctor.user_id, **extra}

    def test_public_admin_signup_is_gone(self):
        self.client.post('/adminsignup', self.signup_data())
        self.assertFalse(User.objects.filter(username='newuser').exists())
        self.assertEqual(self.client.get('/adminsignup').status_code, 404)

    def test_superuser_is_an_admin(self):
        self.login(User.objects.create_superuser('root', password=PASSWORD))
        self.assertRedirects(self.client.get('/afterlogin'), '/admin-dashboard')

    def test_signup_cannot_approve_itself(self):
        for path, model in (('doctorsignup', models.Doctor), ('patientsignup', models.Patient)):
            with self.subTest(path=path):
                self.client.post(f'/{path}', self.signup_data(status='on', username=path))
                self.assertFalse(model.objects.get(user__username=path).status)

    def test_signup_then_login_waits_for_approval(self):
        self.client.post('/patientsignup', self.signup_data())
        response = self.client.post('/patientlogin', {'username': 'newuser', 'password': PASSWORD}, follow=True)
        self.assertTemplateUsed(response, 'hospital/patient_wait_for_approval.html')

    def test_signup_rejects_weak_password(self):
        response = self.client.post('/patientsignup', self.signup_data(password='123'))
        self.assertContains(response, 'too short')
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_invalid_signup_shows_the_errors(self):
        for path in ('doctorsignup', 'patientsignup'):
            with self.subTest(path=path):
                response = self.client.post(f'/{path}', self.signup_data(username='alice'))
                self.assertContains(response, 'already exists')

    def test_failed_signup_leaves_no_half_account(self):
        with mock.patch.object(models.Doctor, 'save', side_effect=RuntimeError):
            self.client.post('/doctorsignup', self.signup_data())
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_unapproved_accounts_only_see_the_waiting_page(self):
        for profile, page in ((make_doctor('pending_d', approved=False), 'doctor-view-patient'),
                              (make_patient('pending_p', self.doctor, approved=False), 'patient-dashboard')):
            with self.subTest(page=page):
                self.login(profile)
                self.assertRedirects(self.client.get(f'/{page}'), '/afterlogin')

    def test_afterlogin_without_a_role(self):
        self.assertRedirects(self.client.get('/afterlogin'), '/')
        self.login(make_user('nobody'))
        self.assertEqual(self.client.get('/afterlogin').status_code, 403)

    def test_logout(self):
        self.login(self.patient)
        page = self.client.get('/patient-dashboard')
        self.assertContains(page, '<form method="post" action="/logout"')
        self.client.post('/logout')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_update_shows_current_values_and_keeps_password(self):
        self.doctor.user.set_password(PASSWORD)
        self.doctor.user.save()
        self.login(self.admin)
        url = f'/update-doctor/{self.doctor.id}'
        self.assertContains(self.client.get(url), 'value="1 Le Loi"')
        data = self.signup_data(username='house', password='', address='9 New Street')
        self.assertRedirects(self.client.post(url, data), '/admin-view-doctor')
        self.doctor.refresh_from_db()
        self.assertEqual(self.doctor.address, '9 New Street')
        self.assertTrue(User.objects.get(username='house').check_password(PASSWORD))

    def test_deleting_accounts_leaves_no_dangling_references(self):
        make_appointment(self.patient, self.doctor)
        self.login(self.admin)
        self.client.post(f'/delete-doctor-from-hospital/{self.doctor.id}')
        self.patient.refresh_from_db()
        self.assertIsNone(self.patient.assignedDoctorId)
        self.assertIsNone(models.Appointment.objects.get().doctorId)
        self.client.post(f'/delete-patient-from-hospital/{self.patient.id}')
        self.assertFalse(models.Appointment.objects.exists())
        self.assertFalse(User.objects.filter(username__in=['house', 'alice']).exists())

    def test_patient_dashboard_without_a_doctor(self):
        self.login(make_patient('orphan'))
        self.assertEqual(self.client.get('/patient-dashboard').status_code, 200)

    def test_stale_reject_does_not_delete_an_approved_account(self):
        self.login(self.admin)
        self.client.post(f'/reject-doctor/{self.doctor.id}')
        self.client.post(f'/reject-patient/{self.patient.id}')
        self.assertTrue(models.Doctor.objects.filter(id=self.doctor.id).exists())
        self.assertTrue(models.Patient.objects.filter(id=self.patient.id).exists())

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(f'/delete-doctor-from-hospital/{self.doctor.id}').status_code, 403)

    def test_output_is_escaped(self):
        self.patient.symptoms = '<script>alert(1)</script>'
        self.patient.save()
        make_appointment(self.patient, self.doctor, description='<script>alert(1)</script>')
        for user, path in ((self.admin, 'admin-view-patient'), (self.doctor, 'doctor-view-appointment')):
            self.login(user)
            response = self.client.get(f'/{path}')
            self.assertContains(response, '&lt;script&gt;alert(1)')
            self.assertNotContains(response, '<script>alert(1)')


class ProfilePictureTests(HospitalTestCase):
    def signup(self, upload, path='doctorsignup'):
        return self.client.post(f'/{path}', AccountTests.signup_data(self, profile_pic=upload))

    def test_accepts_a_photo(self):
        self.signup(image_upload())
        self.assertTrue(models.Doctor.objects.filter(user__username='newuser').exists())

    def test_rejects_large_disguised_and_non_image_files(self):
        for upload in (image_upload(padding=2 * 1024 * 1024), image_upload('TIFF'),
                       SimpleUploadedFile('me.png', b'<script>', content_type='image/png')):
            self.signup(upload)
            self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_pages_work_without_a_photo(self):
        models.Doctor.objects.update(profile_pic='')
        models.Patient.objects.update(profile_pic='')
        make_appointment(self.patient, self.doctor)
        for user, path in ((self.admin, 'admin-view-doctor'), (self.admin, 'admin-view-patient'),
                           (self.doctor, 'doctor-view-appointment'), (self.patient, 'patient-dashboard')):
            self.login(user)
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f'/{path}').status_code, 200)

    def test_photo_access(self):
        self.patient.profile_pic = image_upload()
        self.patient.save()
        url = f'/patient-picture/{self.patient.id}'
        for user, status in ((self.admin, 200), (self.patient, 200), (self.doctor, 200),
                             (self.other_patient, 404), (self.other_doctor, 404)):
            self.login(user)
            with self.subTest(user=str(user)):
                self.assertEqual(self.client.get(url).status_code, status)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        # Not reachable through the public static files either.
        self.assertFalse(str(settings.MEDIA_ROOT).startswith(str(settings.STATICFILES_DIRS[0])))


class DoctorPrivacyTests(HospitalTestCase):
    def test_only_own_patients(self):
        self.login(self.doctor)
        response = self.client.get('/doctor-view-patient')
        self.assertContains(response, 'alice symptoms')
        self.assertNotContains(response, 'bob symptoms')

    def test_cannot_delete_another_doctors_appointment(self):
        appointment = make_appointment(self.other_patient, self.other_doctor)
        self.login(self.doctor)
        self.client.post(f'/delete-appointment/{appointment.id}')
        self.assertTrue(models.Appointment.objects.filter(id=appointment.id).exists())

    def test_can_delete_own_appointment(self):
        appointment = make_appointment(self.patient, self.doctor)
        self.login(self.doctor)
        self.client.post(f'/delete-appointment/{appointment.id}')
        self.assertFalse(models.Appointment.objects.filter(id=appointment.id).exists())

    def test_discharged_patients_do_not_leak_to_a_doctor_with_the_same_first_name(self):
        namesake = make_doctor('house2', first_name='house')
        self.login(self.admin)
        self.client.post(f'/discharge-patient/{self.patient.id}',
                         {'roomCharge': 1, 'doctorFee': 1, 'medicineCost': 1, 'OtherCharge': 1})
        self.login(self.doctor)
        self.assertContains(self.client.get('/doctor-view-discharge-patient'), 'alice symptoms')
        self.login(namesake)
        self.assertNotContains(self.client.get('/doctor-view-discharge-patient'), 'alice symptoms')

    def test_appointments_show_the_right_patients_contact(self):
        # The repeat visit used to shift every later row onto someone else's phone and address.
        make_appointment(self.other_patient, self.doctor, patientName='FIRST')
        make_appointment(self.other_patient, self.doctor, patientName='SECOND')
        make_appointment(self.patient, self.doctor, patientName='THIRD')
        self.login(self.doctor)
        for page in ('doctor-view-appointment', 'doctor-dashboard'):
            html = self.client.get(f'/{page}').content.decode()
            rows = [r for r in re.findall(r'<tr>.*?</tr>', html, re.S) if 'street' in r]
            with self.subTest(page=page):
                self.assertEqual(len(rows), 3)
                for row in rows:
                    self.assertIn('alice street' if 'THIRD' in row else 'bob street', row)


class AppointmentTests(HospitalTestCase):
    def book(self, **extra):
        return self.client.post('/patient-book-appointment', {
            'description': 'heart pain', 'doctorId': self.doctor.user_id,
            'appointmentDate': TOMORROW, 'appointmentTime': '09:00', **extra})

    def test_book_and_approve(self):
        self.login(self.patient)
        self.assertRedirects(self.book(status='on'), '/patient-view-appointment')
        appointment = models.Appointment.objects.get()
        self.assertEqual((appointment.patientId, appointment.status, appointment.appointmentDate,
                          appointment.appointmentTime), (self.patient.user_id, False, TOMORROW, time(9)))
        self.login(self.admin)
        self.client.post(f'/approve-appointment/{appointment.id}')
        appointment.refresh_from_db()
        self.assertEqual((appointment.status, appointment.appointmentDate), (True, TOMORROW))

    def test_doctor_cannot_be_double_booked(self):
        self.login(self.patient)
        self.book()
        self.login(self.other_patient)
        self.assertContains(self.book(), 'already has an appointment')
        self.assertEqual(models.Appointment.objects.count(), 1)

    def test_patient_cannot_be_in_two_places(self):
        self.login(self.patient)
        self.book()
        self.assertContains(self.book(doctorId=self.other_doctor.user_id), 'already has an appointment')

    def test_admin_booking_is_checked_too(self):
        self.login(self.patient)
        self.book()
        self.login(self.admin)
        response = self.client.post('/admin-add-appointment', {
            'description': 'x', 'doctorId': self.doctor.user_id, 'patientId': self.other_patient.user_id,
            'appointmentDate': TOMORROW, 'appointmentTime': '09:00'})
        self.assertContains(response, 'already has an appointment')

    def test_database_refuses_a_double_booking(self):
        # Two requests at the same moment both pass any check done in Python.
        make_appointment(self.patient, self.doctor, appointmentTime=time(9))
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_appointment(self.other_patient, self.doctor, appointmentTime=time(9))

    def test_rejects_the_past_and_odd_times(self):
        self.login(self.patient)
        self.book(appointmentDate=TODAY - timedelta(days=1))
        self.book(appointmentTime='03:07')
        self.assertFalse(models.Appointment.objects.exists())

    def test_department_keyword_ignores_case(self):
        self.login(self.patient)
        self.assertEqual(self.book(description='toothache').status_code, 200)
        self.assertRedirects(self.book(description='Heart pain'), '/patient-view-appointment')

    def test_long_names_fit(self):
        patient = make_patient('long', self.doctor, first_name='x' * 100)
        self.login(patient)
        self.assertRedirects(self.book(), '/patient-view-appointment')


class BillAccessTests(HospitalTestCase):
    def test_download_pdf(self):
        make_bill(self.patient, self.doctor)
        url = f'/download-pdf/{self.patient.id}'
        self.assertEqual(self.client.get(url).status_code, 302)
        for user, status in ((self.other_patient, 404), (self.doctor, 403), (self.patient, 200), (self.admin, 200)):
            self.login(user)
            with self.subTest(user=str(user)):
                self.assertEqual(self.client.get(url).status_code, status)

    def test_no_bill_yet(self):
        self.login(self.patient)
        self.assertEqual(self.client.get(f'/download-pdf/{self.patient.id}').status_code, 404)
        self.assertContains(self.client.get('/patient-discharge'), 'Not Discharged')

    def test_pdf_with_vietnamese_text(self):
        make_bill(self.patient, self.doctor, patientName='Nguyễn Thị Ánh Tuyết')
        self.login(self.patient)
        response = self.client.get(f'/download-pdf/{self.patient.id}')
        self.assertTrue(response.content.startswith(b'%PDF'))
        from pypdf import PdfReader
        self.assertIn('Nguyễn Thị Ánh Tuyết', PdfReader(io.BytesIO(response.content)).pages[0].extract_text())


class DischargeTests(HospitalTestCase):
    FEES = {'roomCharge': 100, 'doctorFee': 30, 'medicineCost': 20, 'OtherCharge': 4}

    def setUp(self):
        super().setUp()
        self.login(self.admin)
        models.Patient.objects.filter(id=self.patient.id).update(admitDate=TODAY - timedelta(days=5))
        self.url = f'/discharge-patient/{self.patient.id}'

    def test_bill_total(self):
        self.client.post(self.url, self.FEES)
        bill = models.PatientDischargeDetails.objects.get()
        self.assertEqual((bill.daySpent, bill.roomCharge, bill.total), (5, 500, 554))

    def test_submitting_twice_creates_one_bill(self):
        self.client.post(self.url, self.FEES)
        self.client.post(self.url, {**self.FEES, 'doctorFee': 9999})
        self.assertEqual(models.PatientDischargeDetails.objects.get().total, 554)

    def test_bad_fees_are_form_errors(self):
        for value in ('', 'abc', '-5', '99999999999'):
            with self.subTest(value=value):
                self.assertEqual(self.client.post(self.url, {**self.FEES, 'roomCharge': value}).status_code, 200)
        self.assertFalse(models.PatientDischargeDetails.objects.exists())

    def test_assigned_doctor_is_gone(self):
        models.Patient.objects.update(assignedDoctorId=None)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_editing_a_patient_keeps_the_admit_date(self):
        # admitDate was auto_now: any save restarted the stay and shrank the bill.
        self.patient.refresh_from_db()
        self.patient.address = 'moved'
        self.patient.save()
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.admitDate, TODAY - timedelta(days=5))

    def test_approval_starts_the_stay(self):
        pending = make_patient('pending', self.doctor, approved=False)
        models.Patient.objects.filter(id=pending.id).update(admitDate=TODAY - timedelta(days=3))
        self.client.post(f'/approve-patient/{pending.id}')
        pending.refresh_from_db()
        self.assertEqual((pending.status, pending.admitDate), (True, TODAY))


class ContactTests(HospitalTestCase):
    DATA = {'Name': 'Ann', 'Email': 'ann@example.com', 'Message': 'Hello'}

    def test_newline_in_name_is_not_a_header_or_a_crash(self):
        self.assertEqual(self.client.post('/contactus', {**self.DATA, 'Name': 'a\nBcc: x@y.z'}).status_code, 200)

    def test_mail_server_down(self):
        with mock.patch('hospital.views.public.send_mail', side_effect=SMTPException):
            response = self.client.post('/contactus', self.DATA)
        self.assertContains(response, 'could not be sent')


class QueryCountTests(HospitalTestCase):
    """The number of queries must not depend on the number of rows."""

    def add_rows(self, count, prefix):
        for i in range(count):
            make_doctor(f'{prefix}d{i}', approved=i % 2 == 0)
            patient = make_patient(f'{prefix}p{i}', self.doctor, approved=i % 2 == 0)
            make_appointment(patient, self.doctor, approved=i % 2 == 0)
            make_appointment(self.patient, self.doctor)
            make_bill(patient, self.doctor)

    def count_queries(self):
        counts = {}
        for user, paths in ((self.admin, PermissionMatrixTests.ADMIN_GET), (self.doctor, PermissionMatrixTests.DOCTOR_GET),
                            (self.patient, PermissionMatrixTests.PATIENT_GET)):
            self.login(user)
            for path in paths:
                url = '/' + path.format(doctor=self.doctor.id, patient=self.patient.id)
                with CaptureQueriesContext(connection) as queries:
                    self.assertEqual(self.client.get(url).status_code, 200)
                counts[url] = len(queries)
        return counts

    def test_no_page_grows_with_the_data(self):
        self.add_rows(2, 'a')
        few = self.count_queries()
        self.add_rows(10, 'b')
        self.assertEqual(self.count_queries(), few)

    def test_lists_are_paginated_newest_first(self):
        for i in range(21):
            make_patient(f'many{i}', self.doctor)
        self.login(self.admin)
        first = self.client.get('/admin-view-patient')
        self.assertContains(first, 'Page 1 of 2')
        self.assertContains(first, 'many20 symptoms')
        self.assertNotContains(first, 'alice symptoms')
        self.assertContains(self.client.get('/admin-view-patient?page=2'), 'alice symptoms')
        self.assertEqual(self.client.get('/admin-view-patient?page=oops').status_code, 200)


class SeedDemoTests(TestCase):
    def test_refuses_outside_development(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')

    @override_settings(DEBUG=True)
    def test_creates_usable_accounts(self):
        call_command('seed_demo', patients=60, stdout=io.StringIO())
        self.client.login(username='doctor0', password='Demo-pass-2026')
        self.assertContains(self.client.get('/doctor-view-patient'), 'Trần Hưng Đạo')


class SettingsTests(TestCase):
    def load(self, **env):
        code = 'from hospitalmanagement import settings as s; print(s.DEBUG, s.ALLOWED_HOSTS, s.SESSION_COOKIE_SECURE)'
        base = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'DB_'))}
        return subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, capture_output=True, text=True,
                              env={**base, **env})

    def test_secret_key_is_required(self):
        result = self.load(DJANGO_SECRET_KEY='', DB_PASSWORD='x')
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_defaults_are_safe(self):
        result = self.load(DJANGO_SECRET_KEY='x', DB_PASSWORD='x', DJANGO_DEBUG='', DJANGO_ALLOWED_HOSTS='')
        self.assertEqual(result.stdout.strip(), "False ['localhost', '127.0.0.1'] True")
