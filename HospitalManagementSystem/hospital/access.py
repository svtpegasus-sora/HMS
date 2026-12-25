"""Who is asking, and are they allowed? The rules are listed in docs/permissions.md."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .models import Appointment, Doctor, Patient


# The first admin comes from "manage.py createsuperuser", never from a public page.
def is_admin(user):
    return user.is_superuser or user.groups.filter(name='ADMIN').exists()


def is_doctor(user):
    return user.groups.filter(name='DOCTOR').exists()


def is_patient(user):
    return user.groups.filter(name='PATIENT').exists()


def treats(user, patient):
    if not Doctor.objects.filter(user=user, status=True).exists():
        return False
    return patient.assignedDoctorId == user.id or Appointment.objects.filter(
        doctorId=user.id, patientId=patient.user_id, status=True).exists()


def role_required(has_role, login_url, profile_model=None):
    """Not logged in: login page. Wrong role: 403. Not approved yet: waiting page.

    Doctors and patients get their own row as request.profile.
    """
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse(login_url))
            if not has_role(request.user):
                raise PermissionDenied
            if profile_model:
                request.profile = profile_model.objects.filter(user=request.user, status=True).first()
                if request.profile is None:
                    return redirect('afterlogin')
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


admin_required = role_required(is_admin, 'adminlogin')
doctor_required = role_required(is_doctor, 'doctorlogin', Doctor)
patient_required = role_required(is_patient, 'patientlogin', Patient)
