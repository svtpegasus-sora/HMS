import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.shortcuts import redirect, render

from ..access import is_admin, is_doctor, is_patient
from ..forms import ContactusForm, DoctorForm, PatientForm
from ..models import Doctor, Patient
from .common import account_page

logger = logging.getLogger(__name__)


SIGNED_UP = 'Account created. You can use it once an administrator approves it.'


def welcome_page(request, template, **context):
    if request.user.is_authenticated:
        return redirect('afterlogin')
    return render(request, template, context)


def home_view(request):
    return welcome_page(request, 'hospital/index.html')


def adminclick_view(request):
    return welcome_page(request, 'hospital/welcome.html', role='Administrators', login='adminlogin',
                        text='Approve accounts, manage bookings and bills.')


def doctorclick_view(request):
    return welcome_page(request, 'hospital/welcome.html', role='Doctors', login='doctorlogin', signup='doctorsignup',
                        text='See your patients and your appointments.')


def patientclick_view(request):
    return welcome_page(request, 'hospital/welcome.html', role='Patients', login='patientlogin', signup='patientsignup',
                        text='Book a visit, follow your appointments and download your bill.')


def doctor_signup_view(request):
    return account_page(request, DoctorForm, 'hospital/signup.html', 'Register as a doctor', 'doctorlogin', SIGNED_UP)


def patient_signup_view(request):
    return account_page(request, PatientForm, 'hospital/signup.html', 'Register as a patient', 'patientlogin', SIGNED_UP)


def afterlogin_view(request):
    """Send people to their own dashboard, or to the waiting page until an admin approves them."""
    if not request.user.is_authenticated:
        return redirect('/')
    if is_admin(request.user):
        return redirect('admin-dashboard')
    for has_role, model, role in ((is_doctor, Doctor, 'doctor'), (is_patient, Patient, 'patient')):
        if has_role(request.user):
            if model.objects.filter(user=request.user, status=True).exists():
                return redirect(f'{role}-dashboard')
            return render(request, 'hospital/wait_for_approval.html')
    raise PermissionDenied


def aboutus_view(request):
    return render(request, 'hospital/aboutus.html')


def contactus_view(request):
    form = ContactusForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        # A line break in a mail header would let the visitor add headers of their own.
        name = ' '.join(form.cleaned_data['Name'].split())
        try:
            send_mail(f"{name} || {form.cleaned_data['Email']}", form.cleaned_data['Message'],
                      settings.EMAIL_HOST_USER, settings.EMAIL_RECEIVING_USER)
        except (SMTPException, OSError):
            logger.exception('Contact message not sent')
            form.add_error(None, 'Your message could not be sent. Please try again later.')
        else:
            return render(request, 'hospital/contactussuccess.html')
    return render(request, 'hospital/contactus.html', {'form': form})
