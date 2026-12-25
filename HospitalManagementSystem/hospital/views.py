import io
import logging
import os
from functools import wraps
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render, reverse
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xhtml2pdf import pisa
from xhtml2pdf.default import DEFAULT_FONT

from . import forms, models

logger = logging.getLogger(__name__)

# Create your views here.
def home_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request,'hospital/index.html')


#for showing signup/login button for admin 
def adminclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request,'hospital/adminclick.html')


#for showing signup/login button for doctor 
def doctorclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request,'hospital/doctorclick.html')


#for showing signup/login button for patient 
def patientclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request,'hospital/patientclick.html')


def create_account(userForm,profileForm,group,approved=False):
    #all or nothing: a login without its doctor/patient row would be stuck
    with transaction.atomic():
        user=userForm.save()
        profile=profileForm.save(commit=False)
        profile.user=user
        profile.status=approved
        profile.save()
        user.groups.add(Group.objects.get_or_create(name=group)[0])


def doctor_signup_view(request):
    userForm=forms.UserForm(request.POST or None)
    doctorForm=forms.DoctorForm(request.POST or None,request.FILES or None)
    if request.method=='POST' and userForm.is_valid() and doctorForm.is_valid():
        create_account(userForm,doctorForm,'DOCTOR')
        return redirect('doctorlogin')
    return render(request,'hospital/doctorsignup.html',{'userForm':userForm,'doctorForm':doctorForm})


def patient_signup_view(request):
    userForm=forms.UserForm(request.POST or None)
    patientForm=forms.PatientForm(request.POST or None,request.FILES or None)
    if request.method=='POST' and userForm.is_valid() and patientForm.is_valid():
        create_account(userForm,patientForm,'PATIENT')
        return redirect('patientlogin')
    return render(request,'hospital/patientsignup.html',{'userForm':userForm,'patientForm':patientForm})


#-----------for checking user is doctor , patient or admin
#the first admin comes from "manage.py createsuperuser", never from a public page
def is_admin(user):
    return user.is_superuser or user.groups.filter(name='ADMIN').exists()
def is_doctor(user):
    return user.groups.filter(name='DOCTOR').exists()
def is_patient(user):
    return user.groups.filter(name='PATIENT').exists()


def role_required(has_role,login_url,profile_model=None):
    #anonymous -> login page, wrong role -> 403, not approved yet -> waiting page
    def decorator(view):
        @wraps(view)
        def wrapper(request,*args,**kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(),reverse(login_url))
            if not has_role(request.user):
                raise PermissionDenied
            if profile_model and not profile_model.objects.filter(user=request.user,status=True).exists():
                return redirect('afterlogin')
            return view(request,*args,**kwargs)
        return wrapper
    return decorator


admin_required=role_required(is_admin,'adminlogin')
doctor_required=role_required(is_doctor,'doctorlogin',models.Doctor)
patient_required=role_required(is_patient,'patientlogin',models.Patient)


#---------AFTER ENTERING CREDENTIALS WE CHECK WHETHER USERNAME AND PASSWORD IS OF ADMIN,DOCTOR OR PATIENT
def afterlogin_view(request):
    if not request.user.is_authenticated:
        return redirect('/')
    if is_admin(request.user):
        return redirect('admin-dashboard')
    for has_role,model,role in ((is_doctor,models.Doctor,'doctor'),(is_patient,models.Patient,'patient')):
        if has_role(request.user):
            if model.objects.filter(user=request.user,status=True).exists():
                return redirect(role+'-dashboard')
            return render(request,'hospital/'+role+'_wait_for_approval.html')
    raise PermissionDenied


#photos are personal data: the owner, the admins and the doctors treating the patient
def picture_response(profile,allowed):
    if not allowed or not profile.profile_pic or not profile.profile_pic.storage.exists(profile.profile_pic.name):
        raise Http404
    return FileResponse(profile.profile_pic.open())


@login_required(login_url='doctorlogin')
def doctor_picture_view(request,pk):
    doctor=get_object_or_404(models.Doctor,id=pk)
    return picture_response(doctor,doctor.user_id==request.user.id or is_admin(request.user))


def treats(user,patient):
    if not models.Doctor.objects.filter(user=user,status=True).exists():
        return False
    return patient.assignedDoctorId==user.id or models.Appointment.objects.filter(
        doctorId=user.id,patientId=patient.user_id,status=True).exists()


@login_required(login_url='patientlogin')
def patient_picture_view(request,pk):
    patient=get_object_or_404(models.Patient,id=pk)
    user=request.user
    return picture_response(patient,patient.user_id==user.id or is_admin(user) or treats(user,patient))


#---------------------------------------------------------------------------------
#------------------------ ADMIN RELATED VIEWS START ------------------------------
#---------------------------------------------------------------------------------
@admin_required
def admin_dashboard_view(request):
    #for both table in admin dashboard
    doctors=models.Doctor.objects.all().order_by('-id')
    patients=models.Patient.objects.all().order_by('-id')
    #for three cards
    doctorcount=models.Doctor.objects.all().filter(status=True).count()
    pendingdoctorcount=models.Doctor.objects.all().filter(status=False).count()

    patientcount=models.Patient.objects.all().filter(status=True).count()
    pendingpatientcount=models.Patient.objects.all().filter(status=False).count()

    appointmentcount=models.Appointment.objects.all().filter(status=True).count()
    pendingappointmentcount=models.Appointment.objects.all().filter(status=False).count()
    mydict={
    'doctors':doctors,
    'patients':patients,
    'doctorcount':doctorcount,
    'pendingdoctorcount':pendingdoctorcount,
    'patientcount':patientcount,
    'pendingpatientcount':pendingpatientcount,
    'appointmentcount':appointmentcount,
    'pendingappointmentcount':pendingappointmentcount,
    }
    return render(request,'hospital/admin_dashboard.html',context=mydict)


# this view for sidebar click on admin page
@admin_required
def admin_doctor_view(request):
    return render(request,'hospital/admin_doctor.html')


@admin_required
def admin_view_doctor_view(request):
    doctors=models.Doctor.objects.all().filter(status=True)
    return render(request,'hospital/admin_view_doctor.html',{'doctors':doctors})


#the *Id columns are plain numbers, not foreign keys, so nothing cleans them up for us
@transaction.atomic
def delete_doctor(doctor):
    models.Patient.objects.filter(assignedDoctorId=doctor.user_id).update(assignedDoctorId=None)
    models.Appointment.objects.filter(doctorId=doctor.user_id).update(doctorId=None)
    doctor.user.delete()


@transaction.atomic
def delete_patient(patient):
    models.Appointment.objects.filter(patientId=patient.user_id).delete()
    patient.user.delete()


@admin_required
@require_POST
def delete_doctor_from_hospital_view(request,pk):
    delete_doctor(get_object_or_404(models.Doctor,id=pk))
    return redirect('admin-view-doctor')


@admin_required
def update_doctor_view(request,pk):
    doctor=get_object_or_404(models.Doctor,id=pk)
    userForm=forms.UserForm(request.POST or None,instance=doctor.user)
    doctorForm=forms.DoctorForm(request.POST or None,request.FILES or None,instance=doctor)
    if request.method=='POST' and userForm.is_valid() and doctorForm.is_valid():
        with transaction.atomic():
            userForm.save()
            doctorForm.save()
        return redirect('admin-view-doctor')
    return render(request,'hospital/admin_update_doctor.html',{'userForm':userForm,'doctorForm':doctorForm})


@admin_required
def admin_add_doctor_view(request):
    userForm=forms.UserForm(request.POST or None)
    doctorForm=forms.DoctorForm(request.POST or None,request.FILES or None)
    if request.method=='POST' and userForm.is_valid() and doctorForm.is_valid():
        create_account(userForm,doctorForm,'DOCTOR',approved=True)
        return redirect('admin-view-doctor')
    return render(request,'hospital/admin_add_doctor.html',{'userForm':userForm,'doctorForm':doctorForm})


@admin_required
def admin_approve_doctor_view(request):
    #those whose approval are needed
    doctors=models.Doctor.objects.all().filter(status=False)
    return render(request,'hospital/admin_approve_doctor.html',{'doctors':doctors})


@admin_required
@require_POST
def approve_doctor_view(request,pk):
    doctor=get_object_or_404(models.Doctor,id=pk,status=False)
    doctor.status=True
    doctor.save()
    return redirect(reverse('admin-approve-doctor'))


@admin_required
@require_POST
def reject_doctor_view(request,pk):
    #only pending ones: an out of date page must not delete a doctor approved meanwhile
    delete_doctor(get_object_or_404(models.Doctor,id=pk,status=False))
    return redirect('admin-approve-doctor')


@admin_required
def admin_view_doctor_specialisation_view(request):
    doctors=models.Doctor.objects.all().filter(status=True)
    return render(request,'hospital/admin_view_doctor_Specialisation.html',{'doctors':doctors})


@admin_required
def admin_patient_view(request):
    return render(request,'hospital/admin_patient.html')


@admin_required
def admin_view_patient_view(request):
    patients=models.Patient.objects.all().filter(status=True)
    return render(request,'hospital/admin_view_patient.html',{'patients':patients})


@admin_required
@require_POST
def delete_patient_from_hospital_view(request,pk):
    delete_patient(get_object_or_404(models.Patient,id=pk))
    return redirect('admin-view-patient')


@admin_required
def update_patient_view(request,pk):
    patient=get_object_or_404(models.Patient,id=pk)
    userForm=forms.UserForm(request.POST or None,instance=patient.user)
    patientForm=forms.PatientUpdateForm(request.POST or None,request.FILES or None,instance=patient)
    if request.method=='POST' and userForm.is_valid() and patientForm.is_valid():
        with transaction.atomic():
            userForm.save()
            patientForm.save()
        return redirect('admin-view-patient')
    return render(request,'hospital/admin_update_patient.html',{'userForm':userForm,'patientForm':patientForm})


@admin_required
def admin_add_patient_view(request):
    userForm=forms.UserForm(request.POST or None)
    patientForm=forms.PatientForm(request.POST or None,request.FILES or None)
    if request.method=='POST' and userForm.is_valid() and patientForm.is_valid():
        create_account(userForm,patientForm,'PATIENT',approved=True)
        return redirect('admin-view-patient')
    return render(request,'hospital/admin_add_patient.html',{'userForm':userForm,'patientForm':patientForm})


#------------------FOR APPROVING PATIENT BY ADMIN----------------------
@admin_required
def admin_approve_patient_view(request):
    #those whose approval are needed
    patients=models.Patient.objects.all().filter(status=False)
    return render(request,'hospital/admin_approve_patient.html',{'patients':patients})


@admin_required
@require_POST
def approve_patient_view(request,pk):
    patient=get_object_or_404(models.Patient,id=pk,status=False)
    patient.status=True
    patient.admitDate=timezone.localdate()
    patient.save()
    return redirect(reverse('admin-approve-patient'))


@admin_required
@require_POST
def reject_patient_view(request,pk):
    delete_patient(get_object_or_404(models.Patient,id=pk,status=False))
    return redirect('admin-approve-patient')


#--------------------- FOR DISCHARGING PATIENT BY ADMIN START-------------------------
@admin_required
def admin_discharge_patient_view(request):
    patients=models.Patient.objects.all().filter(status=True)
    return render(request,'hospital/admin_discharge_patient.html',{'patients':patients})


@admin_required
@transaction.atomic
def discharge_patient_view(request,pk):
    #the lock makes a double click wait, then find the bill below instead of creating a second one
    patient=get_object_or_404(models.Patient.objects.select_for_update(),id=pk,status=True)
    bill=models.PatientDischargeDetails.objects.filter(patientId=pk,admitDate=patient.admitDate).last()
    if bill:
        return render(request,'hospital/patient_final_bill.html',{'bill':bill})
    doctor=models.Doctor.objects.filter(user_id=patient.assignedDoctorId).first()
    doctorName=doctor.user.first_name if doctor else 'Not assigned'
    days=(timezone.localdate()-patient.admitDate).days
    form=forms.BillForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        fees=form.cleaned_data
        fees['roomCharge']*=days
        models.PatientDischargeDetails.objects.create(
            patientId=pk,patientName=patient.get_name,assignedDoctorId=patient.assignedDoctorId,
            assignedDoctorName=doctorName,address=patient.address,mobile=patient.mobile,symptoms=patient.symptoms,
            admitDate=patient.admitDate,releaseDate=timezone.localdate(),daySpent=days,total=sum(fees.values()),**fees)
        return redirect('discharge-patient',pk) #now shows the final bill
    return render(request,'hospital/patient_generate_bill.html',{
        'form':form,'patient':patient,'todayDate':timezone.localdate(),'day':days,'assignedDoctorName':doctorName})


#--------------for discharge patient bill (pdf) download and printing
#the built-in PDF fonts have no Vietnamese letters
pdfmetrics.registerFont(TTFont('DejaVuSans',os.path.join(settings.STATIC_DIR,'fonts','DejaVuSans.ttf')))
DEFAULT_FONT['dejavusans']='DejaVuSans'


def render_to_pdf(template_src, context_dict):
    result = io.BytesIO()
    pdf = pisa.pisaDocument(render_to_string(template_src, context_dict), result)
    if pdf.err:
        raise RuntimeError('Could not create the PDF')
    return HttpResponse(result.getvalue(), content_type='application/pdf')


@login_required(login_url='patientlogin')
def download_pdf_view(request,pk):
    if not is_admin(request.user):
        if not is_patient(request.user):
            raise PermissionDenied
        get_object_or_404(models.Patient,id=pk,user=request.user,status=True) #other people's bills do not exist
    bill=models.PatientDischargeDetails.objects.filter(patientId=pk).last()
    if bill is None:
        raise Http404
    return render_to_pdf('hospital/download_bill.html',{'bill':bill})


#-----------------APPOINTMENT START--------------------------------------------------------------------
@admin_required
def admin_appointment_view(request):
    return render(request,'hospital/admin_appointment.html')


@admin_required
def admin_view_appointment_view(request):
    appointments=models.Appointment.objects.all().filter(status=True)
    return render(request,'hospital/admin_view_appointment.html',{'appointments':appointments})


def save_appointment(form,patient,approved):
    doctor=form.cleaned_data['doctorId']
    appointment=form.save(commit=False)
    appointment.doctorId=doctor.user_id
    appointment.patientId=patient.user_id
    appointment.doctorName=doctor.user.first_name
    appointment.patientName=patient.user.first_name
    appointment.status=approved
    try:
        with transaction.atomic():
            appointment.save()
    except IntegrityError: #the unique constraints on Appointment
        form.add_error('appointmentTime','The doctor or the patient already has an appointment at that time.')
        return False
    return True


@admin_required
def admin_add_appointment_view(request):
    appointmentForm=forms.AppointmentForm(request.POST or None)
    if request.method=='POST' and appointmentForm.is_valid():
        if save_appointment(appointmentForm,appointmentForm.cleaned_data['patientId'],approved=True):
            return redirect('admin-view-appointment')
    return render(request,'hospital/admin_add_appointment.html',{'appointmentForm':appointmentForm})


@admin_required
def admin_approve_appointment_view(request):
    #those whose approval are needed
    appointments=models.Appointment.objects.all().filter(status=False)
    return render(request,'hospital/admin_approve_appointment.html',{'appointments':appointments})


@admin_required
@require_POST
def approve_appointment_view(request,pk):
    appointment=get_object_or_404(models.Appointment,id=pk,status=False)
    appointment.status=True
    appointment.save()
    return redirect(reverse('admin-approve-appointment'))


@admin_required
@require_POST
def reject_appointment_view(request,pk):
    get_object_or_404(models.Appointment,id=pk,status=False).delete()
    return redirect('admin-approve-appointment')


#---------------------------------------------------------------------------------
#------------------------ ADMIN RELATED VIEWS END ------------------------------
#---------------------------------------------------------------------------------


#---------------------------------------------------------------------------------
#------------------------ DOCTOR RELATED VIEWS START ------------------------------
#---------------------------------------------------------------------------------
def with_patients(appointments):
    #pair by id: a repeat visit or a deleted patient must not shift the other rows
    patients={p.user_id:p for p in models.Patient.objects.filter(user_id__in=[a.patientId for a in appointments])}
    return [(a,patients.get(a.patientId)) for a in appointments]


@doctor_required
def doctor_dashboard_view(request):
    #for three cards
    patientcount=models.Patient.objects.all().filter(status=True,assignedDoctorId=request.user.id).count()
    appointmentcount=models.Appointment.objects.all().filter(status=True,doctorId=request.user.id).count()
    patientdischarged=models.PatientDischargeDetails.objects.all().filter(assignedDoctorId=request.user.id).count()

    #for  table in doctor dashboard
    appointments=models.Appointment.objects.all().filter(status=True,doctorId=request.user.id).order_by('-id')
    appointments=with_patients(appointments)
    mydict={
    'patientcount':patientcount,
    'appointmentcount':appointmentcount,
    'patientdischarged':patientdischarged,
    'appointments':appointments,
    'doctor':models.Doctor.objects.get(user_id=request.user.id), #for profile picture of doctor in sidebar
    }
    return render(request,'hospital/doctor_dashboard.html',context=mydict)


@doctor_required
def doctor_patient_view(request):
    mydict={
    'doctor':models.Doctor.objects.get(user_id=request.user.id), #for profile picture of doctor in sidebar
    }
    return render(request,'hospital/doctor_patient.html',context=mydict)


@doctor_required
def doctor_view_patient_view(request):
    patients=models.Patient.objects.all().filter(status=True,assignedDoctorId=request.user.id)
    doctor=models.Doctor.objects.get(user_id=request.user.id) #for profile picture of doctor in sidebar
    return render(request,'hospital/doctor_view_patient.html',{'patients':patients,'doctor':doctor})


@doctor_required
def doctor_view_discharge_patient_view(request):
    dischargedpatients=models.PatientDischargeDetails.objects.all().filter(assignedDoctorId=request.user.id)
    doctor=models.Doctor.objects.get(user_id=request.user.id) #for profile picture of doctor in sidebar
    return render(request,'hospital/doctor_view_discharge_patient.html',{'dischargedpatients':dischargedpatients,'doctor':doctor})


@doctor_required
def doctor_appointment_view(request):
    doctor=models.Doctor.objects.get(user_id=request.user.id) #for profile picture of doctor in sidebar
    return render(request,'hospital/doctor_appointment.html',{'doctor':doctor})


@doctor_required
def doctor_view_appointment_view(request):
    doctor=models.Doctor.objects.get(user_id=request.user.id) #for profile picture of doctor in sidebar
    appointments=models.Appointment.objects.all().filter(status=True,doctorId=request.user.id)
    appointments=with_patients(appointments)
    return render(request,'hospital/doctor_view_appointment.html',{'appointments':appointments,'doctor':doctor})


@doctor_required
def doctor_delete_appointment_view(request):
    doctor=models.Doctor.objects.get(user_id=request.user.id) #for profile picture of doctor in sidebar
    appointments=models.Appointment.objects.all().filter(status=True,doctorId=request.user.id)
    appointments=with_patients(appointments)
    return render(request,'hospital/doctor_delete_appointment.html',{'appointments':appointments,'doctor':doctor})


@doctor_required
@require_POST
def delete_appointment_view(request,pk):
    get_object_or_404(models.Appointment,id=pk,doctorId=request.user.id).delete()
    return redirect('doctor-delete-appointment')


#---------------------------------------------------------------------------------
#------------------------ DOCTOR RELATED VIEWS END ------------------------------
#---------------------------------------------------------------------------------


#---------------------------------------------------------------------------------
#------------------------ PATIENT RELATED VIEWS START ------------------------------
#---------------------------------------------------------------------------------
@patient_required
def patient_dashboard_view(request):
    patient=models.Patient.objects.get(user_id=request.user.id)
    doctor=models.Doctor.objects.filter(user_id=patient.assignedDoctorId).first() #None once the doctor is deleted
    return render(request,'hospital/patient_dashboard.html',{'patient':patient,'doctor':doctor})


@patient_required
def patient_appointment_view(request):
    patient=models.Patient.objects.get(user_id=request.user.id) #for profile picture of patient in sidebar
    return render(request,'hospital/patient_appointment.html',{'patient':patient})


DEPARTMENT_KEYWORDS={
    'Cardiologist':'heart',
    'Dermatologists':'skin',
    'Emergency Medicine Specialists':'fever',
    'Allergists/Immunologists':'allergy',
    'Anesthesiologists':'surgery',
    'Colon and Rectal Surgeons':'cancer',
}


@patient_required
def patient_book_appointment_view(request):
    patient=models.Patient.objects.get(user_id=request.user.id) #for profile picture of patient in sidebar
    appointmentForm=forms.PatientAppointmentForm(request.POST or None)
    if request.method=='POST' and appointmentForm.is_valid():
        keyword=DEPARTMENT_KEYWORDS[appointmentForm.cleaned_data['doctorId'].department]
        if keyword not in appointmentForm.cleaned_data['description'].lower():
            appointmentForm.add_error('doctorId',f'Please choose a doctor according to the disease. This department treats "{keyword}" problems.')
        elif save_appointment(appointmentForm,patient,approved=False):
            return redirect('patient-view-appointment')
    return render(request,'hospital/patient_book_appointment.html',{'appointmentForm':appointmentForm,'patient':patient})


@patient_required
def patient_view_appointment_view(request):
    patient=models.Patient.objects.get(user_id=request.user.id) #for profile picture of patient in sidebar
    appointments=models.Appointment.objects.all().filter(patientId=request.user.id)
    return render(request,'hospital/patient_view_appointment.html',{'appointments':appointments,'patient':patient})


@patient_required
def patient_discharge_view(request):
    patient=models.Patient.objects.get(user_id=request.user.id) #for profile picture of patient in sidebar
    bill=models.PatientDischargeDetails.objects.filter(patientId=patient.id).last()
    return render(request,'hospital/patient_discharge.html',{'patient':patient,'bill':bill})


#------------------------ PATIENT RELATED VIEWS END ------------------------------
#---------------------------------------------------------------------------------


#---------------------------------------------------------------------------------
#------------------------ ABOUT US AND CONTACT US VIEWS START ------------------------------
#---------------------------------------------------------------------------------
def aboutus_view(request):
    return render(request,'hospital/aboutus.html')

def contactus_view(request):
    sub = forms.ContactusForm(request.POST or None)
    if request.method == 'POST' and sub.is_valid():
        #a line break in a mail header would let the visitor add headers of their own
        name=' '.join(sub.cleaned_data['Name'].split())
        try:
            send_mail(name+' || '+sub.cleaned_data['Email'],sub.cleaned_data['Message'],settings.EMAIL_HOST_USER, settings.EMAIL_RECEIVING_USER)
        except (SMTPException,OSError):
            logger.exception('Contact message not sent')
            sub.add_error(None,'Your message could not be sent. Please try again later.')
        else:
            return render(request, 'hospital/contactussuccess.html')
    return render(request, 'hospital/contactus.html', {'form':sub})


#---------------------------------------------------------------------------------
#------------------------ ADMIN RELATED VIEWS END ------------------------------
#---------------------------------------------------------------------------------

