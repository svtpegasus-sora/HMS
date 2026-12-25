from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..access import admin_required
from ..forms import AppointmentForm, BillForm, DoctorForm, PatientForm, PatientUpdateForm
from ..models import Appointment, Doctor, Patient, PatientDischargeDetails
from .common import account_page, paginate, save_appointment


ACCOUNT_FORM = 'hospital/admin_account_form.html'


def count_by_status(model):
    return model.objects.aggregate(approved=Count('id', filter=Q(status=True)), pending=Count('id', filter=Q(status=False)))


@admin_required
def admin_dashboard_view(request):
    return render(request, 'hospital/admin_dashboard.html', {
        'doctors': Doctor.objects.select_related('user').order_by('-id')[:10],
        'patients': Patient.objects.select_related('user').order_by('-id')[:10],
        'doctorcount': count_by_status(Doctor),
        'patientcount': count_by_status(Patient),
        'appointmentcount': count_by_status(Appointment),
    })


@admin_required
def admin_doctor_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/admin_base.html', 'title': 'Doctors', 'links': [
        ('admin-view-doctor', 'All doctors', 'Edit or delete a doctor.'),
        ('admin-add-doctor', 'Add a doctor', 'Create an account that is ready to use.'),
        ('admin-approve-doctor', 'Waiting for approval', 'Check doctors who signed up.'),
        ('admin-view-doctor-specialisation', 'By department', 'See who works in each department.'),
    ]})


@admin_required
def admin_patient_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/admin_base.html', 'title': 'Patients', 'links': [
        ('admin-view-patient', 'All patients', 'Edit or delete a patient.'),
        ('admin-add-patient', 'Add a patient', 'Create an account that is ready to use.'),
        ('admin-approve-patient', 'Waiting for approval', 'Check patients who signed up.'),
        ('admin-discharge-patient', 'Discharge', 'Create the final bill.'),
    ]})


@admin_required
def admin_appointment_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/admin_base.html', 'title': 'Appointments', 'links': [
        ('admin-view-appointment', 'All appointments', 'See confirmed visits.'),
        ('admin-add-appointment', 'Book an appointment', 'Choose a doctor, a patient and a time.'),
        ('admin-approve-appointment', 'Waiting for approval', 'Check visits requested by patients.'),
    ]})


def people_page(request, model, approved, template, name):
    people = model.objects.filter(status=approved).select_related('user')
    return render(request, template, {name: paginate(request, people)})


# ---------------------------------------------------------------- doctors

@admin_required
def admin_view_doctor_view(request):
    return people_page(request, Doctor, True, 'hospital/admin_view_doctor.html', 'doctors')


@admin_required
def admin_view_doctor_specialisation_view(request):
    return people_page(request, Doctor, True, 'hospital/admin_view_doctor_specialisation.html', 'doctors')


@admin_required
def admin_approve_doctor_view(request):
    return people_page(request, Doctor, False, 'hospital/admin_approve_doctor.html', 'doctors')


@admin_required
def admin_add_doctor_view(request):
    return account_page(request, DoctorForm, ACCOUNT_FORM, 'Add a doctor', 'admin-view-doctor', 'Doctor added.',
                        approved=True)


@admin_required
def update_doctor_view(request, pk):
    doctor = get_object_or_404(Doctor.objects.select_related('user'), id=pk)
    return account_page(request, DoctorForm, ACCOUNT_FORM, f'Edit {doctor.get_name}', 'admin-view-doctor',
                        'Changes saved.', profile=doctor)


@admin_required
@require_POST
def approve_doctor_view(request, pk):
    doctor = get_object_or_404(Doctor, id=pk, status=False)
    doctor.status = True
    doctor.save()
    messages.success(request, 'Doctor approved.')
    return redirect('admin-approve-doctor')


# The *Id columns are plain numbers, not foreign keys, so nothing cleans them up for us.
@transaction.atomic
def delete_doctor(doctor):
    Patient.objects.filter(assignedDoctorId=doctor.user_id).update(assignedDoctorId=None)
    Appointment.objects.filter(doctorId=doctor.user_id).update(doctorId=None)
    doctor.user.delete()


@admin_required
@require_POST
def reject_doctor_view(request, pk):
    # Only pending ones: an out-of-date page must not delete a doctor approved meanwhile.
    delete_doctor(get_object_or_404(Doctor, id=pk, status=False))
    messages.success(request, 'Request rejected.')
    return redirect('admin-approve-doctor')


@admin_required
@require_POST
def delete_doctor_from_hospital_view(request, pk):
    delete_doctor(get_object_or_404(Doctor, id=pk))
    messages.success(request, 'Doctor deleted.')
    return redirect('admin-view-doctor')


# ---------------------------------------------------------------- patients

@admin_required
def admin_view_patient_view(request):
    return people_page(request, Patient, True, 'hospital/admin_view_patient.html', 'patients')


@admin_required
def admin_approve_patient_view(request):
    return people_page(request, Patient, False, 'hospital/admin_approve_patient.html', 'patients')


@admin_required
def admin_discharge_patient_view(request):
    return people_page(request, Patient, True, 'hospital/admin_discharge_patient.html', 'patients')


@admin_required
def admin_add_patient_view(request):
    return account_page(request, PatientForm, ACCOUNT_FORM, 'Add a patient', 'admin-view-patient', 'Patient added.',
                        approved=True)


@admin_required
def update_patient_view(request, pk):
    patient = get_object_or_404(Patient.objects.select_related('user'), id=pk)
    return account_page(request, PatientUpdateForm, ACCOUNT_FORM, f'Edit {patient.get_name}', 'admin-view-patient',
                        'Changes saved.', profile=patient)


@admin_required
@require_POST
def approve_patient_view(request, pk):
    patient = get_object_or_404(Patient, id=pk, status=False)
    patient.status = True
    patient.admitDate = timezone.localdate()
    patient.save()
    messages.success(request, 'Patient approved.')
    return redirect('admin-approve-patient')


@transaction.atomic
def delete_patient(patient):
    Appointment.objects.filter(patientId=patient.user_id).delete()
    patient.user.delete()


@admin_required
@require_POST
def reject_patient_view(request, pk):
    delete_patient(get_object_or_404(Patient, id=pk, status=False))
    messages.success(request, 'Request rejected.')
    return redirect('admin-approve-patient')


@admin_required
@require_POST
def delete_patient_from_hospital_view(request, pk):
    delete_patient(get_object_or_404(Patient, id=pk))
    messages.success(request, 'Patient deleted.')
    return redirect('admin-view-patient')


@admin_required
@transaction.atomic
def discharge_patient_view(request, pk):
    # The lock makes a double click wait, then find the bill below instead of creating a second one.
    patient = get_object_or_404(Patient.objects.select_for_update(), id=pk, status=True)
    bill = PatientDischargeDetails.objects.filter(patientId=pk, admitDate=patient.admitDate).last()
    if bill:
        return render(request, 'hospital/patient_final_bill.html', {'bill': bill})
    today = timezone.localdate()
    days = (today - patient.admitDate).days
    doctor = Doctor.objects.filter(user_id=patient.assignedDoctorId).select_related('user').first()
    doctor_name = doctor.user.first_name if doctor else 'Not assigned'
    form = BillForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        fees = form.cleaned_data
        fees['roomCharge'] *= days
        PatientDischargeDetails.objects.create(
            patientId=pk, patientName=patient.get_name, assignedDoctorId=patient.assignedDoctorId,
            assignedDoctorName=doctor_name, address=patient.address, mobile=patient.mobile, symptoms=patient.symptoms,
            admitDate=patient.admitDate, releaseDate=today, daySpent=days, total=sum(fees.values()), **fees)
        messages.success(request, 'Patient discharged.')
        return redirect('discharge-patient', pk)  # now shows the final bill
    return render(request, 'hospital/patient_generate_bill.html', {
        'form': form, 'patient': patient, 'todayDate': today, 'day': days, 'assignedDoctorName': doctor_name})


# ---------------------------------------------------------------- appointments

@admin_required
def admin_view_appointment_view(request):
    appointments = paginate(request, Appointment.objects.filter(status=True))
    return render(request, 'hospital/admin_view_appointment.html', {'appointments': appointments})


@admin_required
def admin_approve_appointment_view(request):
    appointments = paginate(request, Appointment.objects.filter(status=False))
    return render(request, 'hospital/admin_approve_appointment.html', {'appointments': appointments})


@admin_required
def admin_add_appointment_view(request):
    form = AppointmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if save_appointment(form, form.cleaned_data['patientId'], approved=True):
            messages.success(request, 'Appointment booked.')
            return redirect('admin-view-appointment')
    return render(request, 'hospital/admin_add_appointment.html', {'appointmentForm': form})


@admin_required
@require_POST
def approve_appointment_view(request, pk):
    appointment = get_object_or_404(Appointment, id=pk, status=False)
    appointment.status = True
    appointment.save()
    messages.success(request, 'Appointment approved.')
    return redirect('admin-approve-appointment')


@admin_required
@require_POST
def reject_appointment_view(request, pk):
    get_object_or_404(Appointment, id=pk, status=False).delete()
    messages.success(request, 'Appointment rejected.')
    return redirect('admin-approve-appointment')
