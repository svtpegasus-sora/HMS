# Hospital Management System (HMS)

[![Tests](https://github.com/svtpegasus-sora/HMS/actions/workflows/tests.yml/badge.svg)](https://github.com/svtpegasus-sora/HMS/actions/workflows/tests.yml)

A Django and MySQL web app for a hospital or clinic: accounts, appointments, discharge and billing.

> It began as a course project for **CO2014 — Database Systems**, Faculty of Computer Science and Engineering,
> Ho Chi Minh City University of Technology (HCMUT). Access control, tests, performance and the interface were reworked
> afterwards.

![Admin dashboard](docs/screenshots/after-admin-dashboard.png)

## What it does

- **Admin**: approves accounts and appointments, manages doctors and patients, creates the final bill at discharge.
- **Doctor**: sees their own patients, appointments and discharged patients.
- **Patient**: signs up, books a 30-minute visit, follows its status and downloads the bill as a PDF.

New doctors and patients wait until an admin approves them.

## Tech stack

Python, Django 5.2 LTS, MySQL 8, Django templates with one hand-written stylesheet, GitHub Actions.

## Security & testing

- Every URL is listed with the roles that may use it in [docs/permissions.md](docs/permissions.md). A test calls each one as
  a visitor, patient, doctor and admin, and fails if a new URL is not listed.
- Doctors and patients only reach their own records. Someone else's record answers 404.
- Anything that changes data needs POST and a CSRF token.
- Unique constraints in MySQL stop a doctor or patient being booked twice in a slot, even by simultaneous requests.
- Sign-up, editing, deletion and discharge each run in one transaction. Discharge locks the patient row, so a double click
  creates one bill.
- Profile photos are private files, limited to JPEG, PNG and WebP up to 2 MB.
- Secrets come from environment variables, and the app does not start without them.
- 57 tests run on MySQL for every pull request. Run them with `python manage.py test`.

Known limits: there is no login rate limiting, and `patientId`/`doctorId` are plain numbers rather than foreign keys, so the
code cleans up references itself when an account is deleted.

## Performance

Measured with `seed_demo`, before and after removing N+1 queries, paginating lists and adding three indexes:

| Page | Queries, 200 patients | Response time, 50,000 patients |
|---|---|---|
| Admin dashboard | 231 → 8 | 32.1 s → 29 ms |
| Patient list | 184 → 5 | 35.8 s → 14 ms |
| Doctor dashboard | 10 → 9 | 742 ms → 27 ms |

Times are from one development machine. A test fails if any page's query count grows with the number of rows.

## Database

The tables come from [hospital/models.py](HospitalManagementSystem/hospital/models.py) through Django migrations, and all
access goes through the Django ORM.

| Model | Holds |
|---|---|
| `Doctor` | One per user: department, contact details, photo, approved or not |
| `Patient` | One per user: symptoms, contact details, assigned doctor, admit date, approved or not |
| `Appointment` | Doctor, patient, date, time, description, confirmed or not |
| `PatientDischargeDetails` | A bill, with a copy of the patient's details on the day of discharge |

Logins and roles use Django's own `User` and `Group` tables. `assignedDoctorId`, `Appointment.patientId` and `doctorId` store
the *user* id; `PatientDischargeDetails.patientId` stores the *patient* id.

[docs/coursework/hms_database.sql](docs/coursework/hms_database.sql) is the larger database design from the course report
(rooms, nurses, medicine, triggers, roles). The web app does not use it.

## Getting started

### Prerequisites

- Python 3.10+
- MySQL 8.0.11+

### Installation

```bash
git clone https://github.com/svtpegasus-sora/HMS.git
cd HMS/HospitalManagementSystem
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # then fill in DJANGO_SECRET_KEY and DB_PASSWORD
```

Create the database and its user in MySQL. The second grant is only for running the tests.

```sql
CREATE DATABASE hms CHARACTER SET utf8mb4;
CREATE USER 'hms'@'localhost' IDENTIFIED BY '<the DB_PASSWORD from .env>';
GRANT ALL ON hms.* TO 'hms'@'localhost';
GRANT ALL ON test_hms.* TO 'hms'@'localhost';
```

```bash
python manage.py migrate
python manage.py createsuperuser   # the first admin: there is no public admin sign-up
python manage.py test
python manage.py runserver
```

For an empty development database, `python manage.py seed_demo` creates made-up people: `admin0`, `doctor0`–`doctor19` and
`patient0`–`patient199`, all with the password `Demo-pass-2026`. It only runs with `DJANGO_DEBUG=True`.

Then open your browser to `http://127.0.0.1:8000/` to access the system.

## Before and after

| Before | After |
|---|---|
| ![Home page before](docs/screenshots/before-home.png) | ![Home page after](docs/screenshots/after-home.png) |
| ![Admin dashboard before](docs/screenshots/before-admin-dashboard.png) | ![Admin dashboard after](docs/screenshots/after-admin-dashboard.png) |
| ![Doctor dashboard before](docs/screenshots/before-doctor-dashboard.png) | ![Doctor dashboard after](docs/screenshots/after-doctor-dashboard.png) |
| ![Booking form before](docs/screenshots/before-patient-book-appointment.png) | ![Booking form after](docs/screenshots/after-patient-book-appointment.png) |
| ![Bill before](docs/screenshots/before-patient-discharge.png) | ![Bill after](docs/screenshots/after-patient-discharge.png) |
| ![Patient list on a phone before](docs/screenshots/before-m-admin-view-patient.png) | ![Patient list on a phone after](docs/screenshots/after-m-admin-view-patient.png) |

All people in the screenshots are made up.

## Team

**Group 7 (CC01 - Team 7)**: Nguyễn Phúc Nguyên (leader), Cao Lê Minh Khoa, Lê Dũng, Đinh Ngọc Việt.

**Instructor:** Đỗ Trường Thịnh

## License

This project was developed for academic purposes as part of the CO2014 Database Systems course.
