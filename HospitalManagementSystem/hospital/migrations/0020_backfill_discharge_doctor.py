from django.db import migrations


def fill_doctor(apps, schema_editor):
    """Old bills only stored the doctor's first name. Set the id where it is certain, leave NULL otherwise."""
    Doctor = apps.get_model('hospital', 'Doctor')
    Patient = apps.get_model('hospital', 'Patient')
    Bill = apps.get_model('hospital', 'PatientDischargeDetails')
    by_name = {}
    for user_id, name in Doctor.objects.values_list('user_id', 'user__first_name'):
        by_name.setdefault(name, []).append(user_id)
    assigned = dict(Patient.objects.values_list('id', 'assignedDoctorId'))
    for bill in Bill.objects.filter(assignedDoctorId=None):
        candidates = by_name.get(bill.assignedDoctorName, [])
        if assigned.get(bill.patientId) in candidates:
            bill.assignedDoctorId = assigned[bill.patientId]
        elif len(candidates) == 1:
            bill.assignedDoctorId = candidates[0]
        else:
            continue
        bill.save(update_fields=['assignedDoctorId'])


def create_admin_group(apps, schema_editor):
    """So that more admins can be added to it from /admin/."""
    apps.get_model('auth', 'Group').objects.get_or_create(name='ADMIN')


class Migration(migrations.Migration):

    dependencies = [
        ('hospital', '0019_accounts_appointments_and_ids'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(fill_doctor, migrations.RunPython.noop),
        migrations.RunPython(create_admin_group, migrations.RunPython.noop),
    ]
