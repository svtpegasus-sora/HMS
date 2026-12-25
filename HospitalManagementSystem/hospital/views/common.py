"""Steps shared by the public, admin, doctor and patient pages."""
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from ..forms import UserForm

ROWS_PER_PAGE = 20


def paginate(request, rows):
    """Newest first, so something just added is on the first page."""
    return Paginator(rows.order_by('-id'), ROWS_PER_PAGE).get_page(request.GET.get('page'))


def account_page(request, form_class, template, title, done, message, profile=None, approved=False):
    """Show and save the login and profile forms together, for a new account or an existing `profile`."""
    user_form = UserForm(request.POST or None, instance=profile and profile.user)
    profile_form = form_class(request.POST or None, request.FILES or None, instance=profile)
    if request.method == 'POST' and user_form.is_valid() and profile_form.is_valid():
        # All or nothing: a login without its doctor or patient row would be stuck.
        with transaction.atomic():
            user = user_form.save()
            if profile is None:
                profile_form.instance.user = user
                profile_form.instance.status = approved
                user.groups.add(Group.objects.get_or_create(name=form_class.group)[0])
            profile_form.save()
        messages.success(request, message)
        return redirect(done)
    return render(request, template, {'userForm': user_form, 'profileForm': profile_form, 'title': title, 'done': done})


def save_appointment(form, patient, approved):
    doctor = form.cleaned_data['doctorId']
    appointment = form.save(commit=False)
    appointment.doctorId = doctor.user_id
    appointment.patientId = patient.user_id
    appointment.doctorName = doctor.user.first_name
    appointment.patientName = patient.user.first_name
    appointment.status = approved
    try:
        with transaction.atomic():
            appointment.save()
    except IntegrityError:  # the unique constraints on Appointment
        form.add_error('appointmentTime', 'The doctor or the patient already has an appointment at that time.')
        return False
    return True
