from datetime import time, timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from hospital.models import Appointment, Doctor, Patient, PatientDischargeDetails, departments

PASSWORD = 'Demo-pass-2026'
DOCTORS = 20
FIRST = ['An', 'Bình', 'Chi', 'Dũng', 'Giang', 'Hạnh', 'Khánh', 'Lan', 'Minh', 'Nga', 'Phúc', 'Quỳnh', 'Sơn', 'Trang',
         'Tuấn', 'Uyên', 'Việt', 'Yến']
LAST = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Võ', 'Đặng', 'Bùi', 'Đỗ', 'Hồ']
SYMPTOMS = ['Heart palpitations', 'Itchy skin', 'High fever', 'Seasonal allergy', 'Pre-surgery check', 'Cancer screening']


class Command(BaseCommand):
    help = 'Fill an empty development database with made-up people (admin0, doctor0, patient0, ...).'

    def add_arguments(self, parser):
        parser.add_argument('--patients', type=int, default=200)

    def users(self, role, count):
        password = make_password(PASSWORD)
        users = User.objects.bulk_create([
            User(username=f'{role}{i}', password=password, first_name=FIRST[i * 5 % 18], last_name=LAST[i * 7 % 10])
            for i in range(count)], batch_size=1000)
        users = list(User.objects.filter(username__startswith=role).order_by('id'))
        group = Group.objects.get_or_create(name=role.upper())[0]
        User.groups.through.objects.bulk_create(
            [User.groups.through(user_id=user.id, group_id=group.id) for user in users], batch_size=1000)
        return users

    @transaction.atomic
    def handle(self, *args, patients, **options):
        if not settings.DEBUG:
            raise CommandError('These accounts share a public password. Only for development (DJANGO_DEBUG=True).')
        if Doctor.objects.exists() or Patient.objects.exists():
            raise CommandError('The database already has doctors or patients.')
        today = timezone.localdate()
        self.users('admin', 1)
        doctors = self.users('doctor', DOCTORS)
        Doctor.objects.bulk_create(
            Doctor(user=user, address=f'{i + 1} Lê Lợi, Q.1', mobile=f'0900000{i:03}', department=departments[i % 6][0],
                   status=i < DOCTORS - 3)
            for i, user in enumerate(doctors))
        people = self.users('patient', patients)
        Patient.objects.bulk_create([
            Patient(user=user, address=f'{i + 1} Trần Hưng Đạo, Q.5', mobile=f'0911{i:06}', symptoms=SYMPTOMS[i % 6],
                    assignedDoctorId=doctors[i % 5].id, status=i % 10 != 9, admitDate=today - timedelta(days=i % 9 + 1))
            for i, user in enumerate(people)], batch_size=1000)
        Appointment.objects.bulk_create([
            Appointment(patientId=user.id, doctorId=doctors[i % 5].id, patientName=user.first_name,
                        doctorName=doctors[i % 5].first_name, description=f'{SYMPTOMS[i % 6]} for two days',
                        appointmentDate=today + timedelta(days=1 + i // 90), appointmentTime=time(8 + i // 5 % 18 // 2,
                                                                                                 i // 5 % 2 * 30),
                        status=i % 4 != 0)
            for i, user in enumerate(people)], batch_size=1000)
        # Half of the patients have been here before.
        PatientDischargeDetails.objects.bulk_create([
            PatientDischargeDetails(
                patientId=patient.id, patientName=patient.get_name, assignedDoctorId=patient.assignedDoctorId,
                assignedDoctorName=doctors[i % 5].first_name, address=patient.address, mobile=patient.mobile,
                symptoms=patient.symptoms, admitDate=today - timedelta(days=60), releaseDate=today - timedelta(days=56),
                daySpent=4, roomCharge=400, medicineCost=120, doctorFee=200, OtherCharge=30, total=750)
            for i, patient in enumerate(Patient.objects.select_related('user').order_by('id')) if i % 2 == 0],
            batch_size=1000)
        self.stdout.write(f'Created admin0, doctor0-{DOCTORS - 1} and patient0-{patients - 1}. Password: {PASSWORD}')
