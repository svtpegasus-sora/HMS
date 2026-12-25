from django.contrib import admin
from django.urls import path
from hospital.views import admin as admin_pages, doctor, files, patient, public
from django.contrib.auth.views import LoginView,LogoutView


#-------------FOR ADMIN RELATED URLS-------------------------------------
urlpatterns = [
    path('admin/', admin.site.urls),
    path('',public.home_view,name=''),


    path('aboutus', public.aboutus_view),
    path('contactus', public.contactus_view),


    path('adminclick', public.adminclick_view),
    path('doctorclick', public.doctorclick_view),
    path('patientclick', public.patientclick_view),

    path('doctorsignup', public.doctor_signup_view,name='doctorsignup'),
    path('patientsignup', public.patient_signup_view,name='patientsignup'),
    
    path('adminlogin', LoginView.as_view(template_name='hospital/login.html', extra_context={'role': 'Admin'}),name='adminlogin'),
    path('doctorlogin', LoginView.as_view(template_name='hospital/login.html', extra_context={'role': 'Doctor', 'signup': 'doctorsignup'}),name='doctorlogin'),
    path('patientlogin', LoginView.as_view(template_name='hospital/login.html', extra_context={'role': 'Patient', 'signup': 'patientsignup'}),name='patientlogin'),


    path('afterlogin', public.afterlogin_view,name='afterlogin'),
    path('logout', LogoutView.as_view(),name='logout'),


    path('admin-dashboard', admin_pages.admin_dashboard_view,name='admin-dashboard'),

    path('admin-doctor', admin_pages.admin_doctor_view,name='admin-doctor'),
    path('admin-view-doctor', admin_pages.admin_view_doctor_view,name='admin-view-doctor'),
    path('delete-doctor-from-hospital/<int:pk>', admin_pages.delete_doctor_from_hospital_view,name='delete-doctor-from-hospital'),
    path('update-doctor/<int:pk>', admin_pages.update_doctor_view,name='update-doctor'),
    path('admin-add-doctor', admin_pages.admin_add_doctor_view,name='admin-add-doctor'),
    path('admin-approve-doctor', admin_pages.admin_approve_doctor_view,name='admin-approve-doctor'),
    path('approve-doctor/<int:pk>', admin_pages.approve_doctor_view,name='approve-doctor'),
    path('reject-doctor/<int:pk>', admin_pages.reject_doctor_view,name='reject-doctor'),
    path('admin-view-doctor-specialisation',admin_pages.admin_view_doctor_specialisation_view,name='admin-view-doctor-specialisation'),


    path('admin-patient', admin_pages.admin_patient_view,name='admin-patient'),
    path('admin-view-patient', admin_pages.admin_view_patient_view,name='admin-view-patient'),
    path('delete-patient-from-hospital/<int:pk>', admin_pages.delete_patient_from_hospital_view,name='delete-patient-from-hospital'),
    path('update-patient/<int:pk>', admin_pages.update_patient_view,name='update-patient'),
    path('admin-add-patient', admin_pages.admin_add_patient_view,name='admin-add-patient'),
    path('admin-approve-patient', admin_pages.admin_approve_patient_view,name='admin-approve-patient'),
    path('approve-patient/<int:pk>', admin_pages.approve_patient_view,name='approve-patient'),
    path('reject-patient/<int:pk>', admin_pages.reject_patient_view,name='reject-patient'),
    path('admin-discharge-patient', admin_pages.admin_discharge_patient_view,name='admin-discharge-patient'),
    path('discharge-patient/<int:pk>', admin_pages.discharge_patient_view,name='discharge-patient'),
    path('doctor-picture/<int:pk>', files.doctor_picture_view,name='doctor-picture'),
    path('patient-picture/<int:pk>', files.patient_picture_view,name='patient-picture'),
    path('download-pdf/<int:pk>', files.download_pdf_view,name='download-pdf'),


    path('admin-appointment', admin_pages.admin_appointment_view,name='admin-appointment'),
    path('admin-view-appointment', admin_pages.admin_view_appointment_view,name='admin-view-appointment'),
    path('admin-add-appointment', admin_pages.admin_add_appointment_view,name='admin-add-appointment'),
    path('admin-approve-appointment', admin_pages.admin_approve_appointment_view,name='admin-approve-appointment'),
    path('approve-appointment/<int:pk>', admin_pages.approve_appointment_view,name='approve-appointment'),
    path('reject-appointment/<int:pk>', admin_pages.reject_appointment_view,name='reject-appointment'),
]


#---------FOR DOCTOR RELATED URLS-------------------------------------
urlpatterns +=[
    path('doctor-dashboard', doctor.doctor_dashboard_view,name='doctor-dashboard'),

    path('doctor-patient', doctor.doctor_patient_view,name='doctor-patient'),
    path('doctor-view-patient', doctor.doctor_view_patient_view,name='doctor-view-patient'),
    path('doctor-view-discharge-patient',doctor.doctor_view_discharge_patient_view,name='doctor-view-discharge-patient'),

    path('doctor-appointment', doctor.doctor_appointment_view,name='doctor-appointment'),
    path('doctor-view-appointment', doctor.doctor_view_appointment_view,name='doctor-view-appointment'),
    path('doctor-delete-appointment',doctor.doctor_delete_appointment_view,name='doctor-delete-appointment'),
    path('delete-appointment/<int:pk>', doctor.delete_appointment_view,name='delete-appointment'),
]




#---------FOR PATIENT RELATED URLS-------------------------------------
urlpatterns +=[

    path('patient-dashboard', patient.patient_dashboard_view,name='patient-dashboard'),
    path('patient-appointment', patient.patient_appointment_view,name='patient-appointment'),
    path('patient-book-appointment', patient.patient_book_appointment_view,name='patient-book-appointment'),
    path('patient-view-appointment', patient.patient_view_appointment_view,name='patient-view-appointment'),
    path('patient-discharge', patient.patient_discharge_view,name='patient-discharge'),

]

