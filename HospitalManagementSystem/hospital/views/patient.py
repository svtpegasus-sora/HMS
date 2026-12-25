from django.contrib import messages
from django.shortcuts import redirect, render

from ..access import patient_required
from ..forms import PatientAppointmentForm
from ..models import Appointment, Doctor, PatientDischargeDetails
from .common import paginate, save_appointment

DEPARTMENT_KEYWORDS = {
    'Cardiologist': 'heart',
    'Dermatologists': 'skin',
    'Emergency Medicine Specialists': 'fever',
    'Allergists/Immunologists': 'allergy',
    'Anesthesiologists': 'surgery',
    'Colon and Rectal Surgeons': 'cancer',
}


@patient_required
def patient_dashboard_view(request):
    # None once the doctor is deleted.
    doctor = Doctor.objects.filter(user_id=request.profile.assignedDoctorId).select_related('user').first()
    return render(request, 'hospital/patient_dashboard.html', {'patient': request.profile, 'doctor': doctor})


@patient_required
def patient_appointment_view(request):
    return render(request, 'hospital/menu.html', {'base': 'hospital/patient_base.html', 'title': 'Appointments', 'links': [
        ('patient-view-appointment', 'Your appointments', 'See dates and whether they are confirmed.'),
        ('patient-book-appointment', 'Book an appointment', 'Choose a doctor and a time.'),
    ]})


@patient_required
def patient_book_appointment_view(request):
    form = PatientAppointmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        keyword = DEPARTMENT_KEYWORDS[form.cleaned_data['doctorId'].department]
        if keyword not in form.cleaned_data['description'].lower():
            form.add_error('doctorId', 'Please choose a doctor according to the disease. '
                                       f'This department treats "{keyword}" problems.')
        elif save_appointment(form, request.profile, approved=False):
            messages.success(request, 'Request sent. An administrator will confirm your appointment.')
            return redirect('patient-view-appointment')
    return render(request, 'hospital/patient_book_appointment.html', {'appointmentForm': form})


@patient_required
def patient_view_appointment_view(request):
    appointments = paginate(request, Appointment.objects.filter(patientId=request.user.id))
    return render(request, 'hospital/patient_view_appointment.html', {'appointments': appointments})


@patient_required
def patient_discharge_view(request):
    bill = PatientDischargeDetails.objects.filter(patientId=request.profile.id).last()
    return render(request, 'hospital/patient_discharge.html', {'bill': bill})
