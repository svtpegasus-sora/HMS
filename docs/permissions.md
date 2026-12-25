# Who can do what

`PermissionMatrixTests` in `hospital/tests.py` calls every URL below as every role, and fails when a URL is added
without being listed.

"Admin" is a superuser or a member of the `ADMIN` group. A doctor or patient who is not approved yet only sees the
waiting page. Not logged in: redirected to the login page. Wrong role: 403. Someone else's record: 404.

| URL | Method | Not logged in | Patient | Doctor | Admin |
|---|---|---|---|---|---|
| `/`, `/aboutus`, `/contactus`, `/*click`, `/*login`, `/doctorsignup`, `/patientsignup` | GET, POST | yes | yes | yes | yes |
| `/afterlogin` | GET | goes to `/` | own dashboard | own dashboard | dashboard |
| `/logout` | POST | yes | yes | yes | yes |
| `/patient-dashboard`, `/patient-appointment`, `/patient-view-appointment`, `/patient-discharge` | GET | – | own data | – | – |
| `/patient-book-appointment` | GET, POST | – | for themselves | – | – |
| `/download-pdf/<patient>` | GET | – | own bill | – | any bill |
| `/patient-picture/<patient>` | GET | – | own | patients they treat | any |
| `/doctor-picture/<doctor>` | GET | – | – | own | any |
| `/doctor-dashboard`, `/doctor-patient`, `/doctor-appointment` | GET | – | – | own data | – |
| `/doctor-view-patient` | GET | – | – | patients assigned to them | – |
| `/doctor-view-discharge-patient` | GET | – | – | patients they discharged | – |
| `/doctor-view-appointment`, `/doctor-delete-appointment` | GET | – | – | own appointments | – |
| `/delete-appointment/<id>` | POST | – | – | own appointments | – |
| `/admin-*` pages, `/update-doctor/<id>`, `/update-patient/<id>`, `/discharge-patient/<id>` | GET, POST | – | – | – | yes |
| `/approve-*`, `/reject-*` (`doctor`, `patient`, `appointment`) | POST | – | – | – | pending ones only |
| `/delete-doctor-from-hospital/<id>`, `/delete-patient-from-hospital/<id>` | POST | – | – | – | yes |
| `/admin/` (Django admin) | GET, POST | – | – | – | `is_staff` accounts |
