"""Private files: profile photos and bill PDFs. Each view checks who is asking."""
import io
import os

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xhtml2pdf import pisa
from xhtml2pdf.default import DEFAULT_FONT

from ..access import is_admin, is_patient, treats
from ..models import Doctor, Patient, PatientDischargeDetails

# The built-in PDF fonts have no Vietnamese letters.
pdfmetrics.registerFont(TTFont('DejaVuSans', os.path.join(settings.STATIC_DIR, 'fonts', 'DejaVuSans.ttf')))
DEFAULT_FONT['dejavusans'] = 'DejaVuSans'


def picture_response(profile, allowed):
    picture = profile.profile_pic
    if not allowed or not picture or not picture.storage.exists(picture.name):
        raise Http404
    return FileResponse(picture.open())


@login_required(login_url='doctorlogin')
def doctor_picture_view(request, pk):
    doctor = get_object_or_404(Doctor, id=pk)
    return picture_response(doctor, doctor.user_id == request.user.id or is_admin(request.user))


@login_required(login_url='patientlogin')
def patient_picture_view(request, pk):
    patient = get_object_or_404(Patient, id=pk)
    user = request.user
    return picture_response(patient, patient.user_id == user.id or is_admin(user) or treats(user, patient))


def render_to_pdf(template, context):
    result = io.BytesIO()
    pdf = pisa.pisaDocument(render_to_string(template, context), result)
    if pdf.err:
        raise RuntimeError('Could not create the PDF')
    return HttpResponse(result.getvalue(), content_type='application/pdf')


@login_required(login_url='patientlogin')
def download_pdf_view(request, pk):
    if not is_admin(request.user):
        if not is_patient(request.user):
            raise PermissionDenied
        get_object_or_404(Patient, id=pk, user=request.user, status=True)  # other people's bills do not exist
    bill = PatientDischargeDetails.objects.filter(patientId=pk).last()
    if bill is None:
        raise Http404
    return render_to_pdf('hospital/download_bill.html', {'bill': bill})
