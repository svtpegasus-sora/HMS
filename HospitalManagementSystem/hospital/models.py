from django.core.exceptions import ValidationError
from django.db import models
from django.contrib.auth.models import User
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone



departments=[('Cardiologist','Cardiologist'),
('Dermatologists','Dermatologists'),
('Emergency Medicine Specialists','Emergency Medicine Specialists'),
('Allergists/Immunologists','Allergists/Immunologists'),
('Anesthesiologists','Anesthesiologists'),
('Colon and Rectal Surgeons','Colon and Rectal Surgeons')
]
def validate_not_future(value):
    if value > timezone.localdate():
        raise ValidationError('This date is in the future.')


class Doctor(models.Model):
    user=models.OneToOneField(User,on_delete=models.CASCADE)
    profile_pic= models.ImageField(upload_to='profile_pic/DoctorProfilePic/',null=True,blank=True)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20,null=True)
    department= models.CharField(max_length=50,choices=departments,default='Cardiologist')
    status=models.BooleanField(default=False)
    @property
    def get_name(self):
        return self.user.first_name+" "+self.user.last_name
    @property
    def get_id(self):
        return self.user.id
    @property
    def pic_url(self):
        return reverse('doctor-picture',args=[self.pk]) if self.profile_pic else static('images/avatar.svg')
    def __str__(self):
        return "{} ({})".format(self.user.first_name,self.department)



class Patient(models.Model):
    user=models.OneToOneField(User,on_delete=models.CASCADE)
    profile_pic= models.ImageField(upload_to='profile_pic/PatientProfilePic/',null=True,blank=True)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20,null=False)
    symptoms = models.CharField(max_length=100,null=False)
    assignedDoctorId = models.PositiveIntegerField(null=True,db_index=True)
    admitDate=models.DateField(default=timezone.localdate,validators=[validate_not_future])
    status=models.BooleanField(default=False)
    @property
    def get_name(self):
        return self.user.first_name+" "+self.user.last_name
    @property
    def get_id(self):
        return self.user.id
    @property
    def pic_url(self):
        return reverse('patient-picture',args=[self.pk]) if self.profile_pic else static('images/avatar.svg')
    def __str__(self):
        return self.user.first_name+" ("+self.symptoms+")"


class Appointment(models.Model):
    patientId=models.PositiveIntegerField(null=True)
    doctorId=models.PositiveIntegerField(null=True)
    patientName=models.CharField(max_length=301,null=True)
    doctorName=models.CharField(max_length=301,null=True)
    appointmentDate=models.DateField()
    appointmentTime=models.TimeField(null=True) #null only for rows older than this column
    description=models.TextField(max_length=500)
    status=models.BooleanField(default=False)

    class Meta:
        # The database has the last word, so two simultaneous requests cannot both win.
        constraints=[
            models.UniqueConstraint(fields=['doctorId','appointmentDate','appointmentTime'],name='one_visit_per_doctor_slot'),
            models.UniqueConstraint(fields=['patientId','appointmentDate','appointmentTime'],name='one_visit_per_patient_slot'),
        ]



class PatientDischargeDetails(models.Model):
    patientId=models.PositiveIntegerField(null=True,db_index=True)
    patientName=models.CharField(max_length=301)
    assignedDoctorId=models.PositiveIntegerField(null=True,db_index=True)
    assignedDoctorName=models.CharField(max_length=301)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20,null=True)
    symptoms = models.CharField(max_length=100,null=True)

    admitDate=models.DateField(null=False)
    releaseDate=models.DateField(null=False)
    daySpent=models.PositiveIntegerField(null=False)

    roomCharge=models.PositiveIntegerField(null=False)
    medicineCost=models.PositiveIntegerField(null=False)
    doctorFee=models.PositiveIntegerField(null=False)
    OtherCharge=models.PositiveIntegerField(null=False)
    total=models.PositiveIntegerField(null=False)


