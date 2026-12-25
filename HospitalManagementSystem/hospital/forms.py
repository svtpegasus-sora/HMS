from datetime import datetime, time

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import RegexValidator
from django.utils import timezone

from . import models

MAX_PICTURE_BYTES = 2 * 1024 * 1024
PICTURE_FORMATS = ('JPEG', 'PNG', 'WEBP')
# Every visit lasts 30 minutes, 08:00 to 17:00.
VISIT_TIMES = [(f'{hour:02}:{minute}',) * 2 for hour in range(8, 17) for minute in ('00', '30')]


class UserForm(forms.ModelForm):
    """Login details of a doctor or patient. When editing, a blank password keeps the current one."""
    password = forms.CharField(widget=forms.PasswordInput())

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].required = self.instance.pk is None

    def _post_clean(self):
        super()._post_clean()  # fills self.instance, which the similarity check needs
        password = self.cleaned_data.get('password')
        if password:
            try:
                validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error('password', error)

    def save(self, commit=True):
        if self.cleaned_data['password']:
            self.instance.set_password(self.cleaned_data['password'])
        return super().save(commit)


class ProfileForm(forms.ModelForm):
    # `status` is left out on purpose: a posted status=on would let people approve themselves.
    mobile = forms.CharField(max_length=20, validators=[
        RegexValidator(r'^\+?\d{9,15}$', 'Enter a phone number of 9 to 15 digits.')])

    def clean_profile_pic(self):
        picture = self.cleaned_data['profile_pic']
        if isinstance(picture, UploadedFile):
            if picture.size > MAX_PICTURE_BYTES:
                raise ValidationError('The picture must be smaller than 2 MB.')
            if picture.image.format not in PICTURE_FORMATS:
                raise ValidationError('Use a JPEG, PNG or WebP picture.')
        return picture


class DoctorForm(ProfileForm):
    group = 'DOCTOR'

    class Meta:
        model = models.Doctor
        fields = ['address', 'mobile', 'department', 'profile_pic']


def approved(model, empty_label):
    # The value is the user id, which is what the *Id columns store.
    return forms.ModelChoiceField(queryset=model.objects.filter(status=True).select_related('user'),
                                  empty_label=empty_label, to_field_name='user_id')


class PatientForm(ProfileForm):
    group = 'PATIENT'
    assignedDoctorId = approved(models.Doctor, 'Name and Department')

    class Meta:
        model = models.Patient
        fields = ['address', 'mobile', 'symptoms', 'profile_pic']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['assignedDoctorId'] = self.instance.assignedDoctorId

    def save(self, commit=True):
        self.instance.assignedDoctorId = self.cleaned_data['assignedDoctorId'].user_id
        return super().save(commit)


class PatientUpdateForm(PatientForm):
    """For admins. A new admit date starts a new stay, which can be billed again."""
    class Meta(PatientForm.Meta):
        fields = PatientForm.Meta.fields + ['admitDate']
        widgets = {'admitDate': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class PatientAppointmentForm(forms.ModelForm):
    doctorId = approved(models.Doctor, 'Doctor Name and Department')
    appointmentTime = forms.TypedChoiceField(choices=VISIT_TIMES, coerce=time.fromisoformat)

    class Meta:
        model = models.Appointment
        fields = ['description', 'appointmentDate', 'appointmentTime']
        widgets = {'appointmentDate': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def clean(self):
        data = super().clean()
        if data.get('appointmentDate') and data.get('appointmentTime'):
            if datetime.combine(data['appointmentDate'], data['appointmentTime']) <= timezone.localtime().replace(tzinfo=None):
                self.add_error('appointmentDate', 'Choose a time in the future.')
        return data


class AppointmentForm(PatientAppointmentForm):
    patientId = approved(models.Patient, 'Patient Name and Symptoms')


class BillForm(forms.Form):
    roomCharge = forms.IntegerField(min_value=0, max_value=1_000_000)
    doctorFee = forms.IntegerField(min_value=0, max_value=1_000_000)
    medicineCost = forms.IntegerField(min_value=0, max_value=1_000_000)
    OtherCharge = forms.IntegerField(min_value=0, max_value=1_000_000)


class ContactusForm(forms.Form):
    Name = forms.CharField(max_length=30)
    Email = forms.EmailField()
    Message = forms.CharField(max_length=500, widget=forms.Textarea(attrs={'rows': 3, 'cols': 30}))
