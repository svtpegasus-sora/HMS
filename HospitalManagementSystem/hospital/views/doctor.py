from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..access import doctor_required
from ..models import Appointment, Patient, PatientDischargeDetails
from .common import paginate


def with_patients(appointments):
    """Pair by id: a repeat visit or a deleted patient must not shift the other rows."""
    patients = {p.user_id: p for p in Patient.objects.filter(user_id__in=[a.patientId for a in appointments])}
    return [(a, patients.get(a.patientId)) for a in appointments]


def own_appointments(request):
    return Appointment.objects.filter(status=True, doctorId=request.user.id)


def appointments_page(request, template):
    page = paginate(request, own_appointments(request))
    return render(request, template, {'page': page, 'appointments': with_patients(page)})


@doctor_required
def doctor_dashboard_view(request):
    return render(request, 'hospital/doctor_dashboard.html', {
        'patientcount': Patient.objects.filter(status=True, assignedDoctorId=request.user.id).count(),
        'appointmentcount': own_appointments(request).count(),
        'patientdischarged': PatientDischargeDetails.objects.filter(assignedDoctorId=request.user.id).count(),
        'appointments': with_patients(own_appointments(request).order_by('-id')[:10]),
    })


@doctor_required
def doctor_patient_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/doctor_base.html', 'title': 'Patients', 'links': [
        ('doctor-view-patient', 'Your patients', 'People assigned to you.'),
        ('doctor-view-discharge-patient', 'Discharged', 'Patients you have already discharged.'),
    ]})


@doctor_required
def doctor_view_patient_view(request):
    patients = Patient.objects.filter(status=True, assignedDoctorId=request.user.id).select_related('user')
    return render(request, 'hospital/doctor_view_patient.html', {'patients': paginate(request, patients)})


@doctor_required
def doctor_view_discharge_patient_view(request):
    bills = PatientDischargeDetails.objects.filter(assignedDoctorId=request.user.id)
    return render(request, 'hospital/doctor_view_discharge_patient.html', {
        'dischargedpatients': paginate(request, bills)})


@doctor_required
def doctor_appointment_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/doctor_base.html', 'title': 'Appointments', 'links': [
        ('doctor-view-appointment', 'Your appointments', 'Confirmed visits and contact details.'),
        ('doctor-delete-appointment', 'Delete an appointment', 'Remove a visit that will not take place.'),
    ]})


@doctor_required
def doctor_view_appointment_view(request):
    return appointments_page(request, 'hospital/doctor_view_appointment.html')


@doctor_required
def doctor_delete_appointment_view(request):
    return appointments_page(request, 'hospital/doctor_delete_appointment.html')


@doctor_required
@require_POST
def delete_appointment_view(request, pk):
    get_object_or_404(Appointment, id=pk, doctorId=request.user.id).delete()
    messages.success(request, 'Appointment deleted.')
    return redirect('doctor-delete-appointment')
