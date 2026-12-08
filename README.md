# 🏥 CDC Care Tracker

A Django web application for managing Child Development Center (CDC) records — tracking children, daily attendance, WHO-based nutritional status ML predictions, health flags, and monthly reports across Zamboanga City Field Offices.

> Built for **IT3A** | BS Information Technology — 3rd Year

---

## ✨ Features

| Feature | Description |
|---|---|
| 🌐 **Landing Page** | Public landing page at `/` with auth portal at `/login/` |
| 🔐 **Auth & Email OTP** | Registration with Field Office selection, 6-digit email OTP verification (`/verify-email/`), login, logout, and SMTP password reset |
| 🏢 **Field Office & User Isolation** | Routes `Child`, `Attendance`, and `Flag` data across 7 Field Office databases (`fo1_db`–`fo7_db`) via `FieldOfficeRouter` + `FieldOfficeMiddleware`, with per-user `user_id` scoping for workers |
| 🛡️ **System Admin Console** | Superuser accounts oversee all 7 Field Offices + `default` via a top-bar scope switcher, manage users/roles/office assignments at `/manage/users/`, and access Django Admin at `/manage-portal/` |
| 👶 **Child Records & Age Tracking** | Full CRUD with barangay, weight/height, live age calculation, and DOB validation |
| 🤖 **WHO Nutrition ML Prediction** | Random Forest model (`MyNewApp/ml/`) predicts nutritional status (`Normal`, `Underweight`, `Severely Underweight`, `Overweight`) and auto-flags at-risk children |
| 📋 **Attendance & Dashboard** | Daily attendance tracking (Present/Absent) with date navigation and a 7-day attendance analytics chart |
| 🚩 **Health Flags & Search** | Flag/resolve absence streaks, underweight, illness, or behavioral concerns; search by name, barangay, or address |
| 📊 **Reports & Print View** | Monthly attendance reports with Excel (`.xlsx`), PDF export, and print-ready preview |

---

## 🗂️ Project Structure

```
DJangoIT3A/
├── manage.py
├── requirements.txt
├── .gitignore
├── MyNewApp/                     # Main Django app
│   ├── models.py                 # UserProfile, EmailVerification, Child, Attendance, Flag, AboutMe
│   ├── views.py                  # Landing, auth/OTP, dashboard, CRUD, search, reports, admin console
│   ├── urls.py                   # URL routing
│   ├── forms.py                  # RegistrationForm, ChildForm, AdminCreateUserForm
│   ├── context_processors.py     # System admin scope & portal URL context
│   ├── db_router.py              # FieldOfficeRouter & FieldOfficeMiddleware
│   ├── otp.py                    # 6-digit email verification code helpers
│   ├── reports.py                # Excel & PDF report generation
│   ├── admin.py                  # Extended User & UserProfile admin
│   ├── tests.py                  # Core app tests
│   ├── tests_otp.py              # Email OTP tests
│   ├── ml/                       # WHO nutritional status ML pipeline
│   │   ├── predictor.py
│   │   ├── train_nutrition_model.py
│   │   ├── nutrition_model.pkl
│   │   └── who_child_growth_dataset.csv
│   └── migrations/
├── new_project/                  # Django project settings
│   ├── settings.py
│   ├── urls.py                   # Routes admin (ADMIN_URL, default manage-portal/) & MyNewApp
│   ├── .env.example
│   └── wsgi.py / asgi.py
└── templates/                    # HTML templates
    ├── landing.html
    ├── auth_base.html
    ├── base.html
    ├── dashboard.html
    ├── admin-users.html
    ├── attendance.html
    ├── child-record.html
    ├── verify-email.html
    ├── report.html
    ├── partials/
    └── ...
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.10+
- `pip`
- MySQL or MariaDB server running locally (default port `3306`)

### 1. Clone the repository
```bash
git clone https://github.com/Vulpre/cdc-care-tracker.git
cd cdc-care-tracker
```

### 2. Create and activate a virtual environment
```bash
python -m venv venv

# Windows (PowerShell)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1

# macOS / Linux
source venv/bin/activate
```
*(Tip on Windows: if your project folder is inside OneDrive, creating the venv outside OneDrive—such as `C:\venvs\cdc_tracker`—significantly speeds up `runserver` startup.)*

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set up environment variables
Copy `new_project/.env.example` to **`.env` in the project root** (next to `manage.py`) and fill in your values:
```powershell
# Windows (PowerShell)
Copy-Item new_project\.env.example .env

# macOS / Linux
cp new_project/.env.example .env
```
Key variables:
- `DEBUG=True` for local development (when `False`, `runserver` does not serve static assets unless `--insecure` is passed).
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` and `FO1_DB_NAME`–`FO7_DB_NAME`.
- `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` for SMTP OTP verification and password resets.
- `ADMIN_URL` (defaults to `manage-portal/`).

### 5. Create MySQL databases and apply migrations
Create the default database (`my_django_db`) and the 7 field-office databases (`cdc_fo1`–`cdc_fo7`) in MySQL:
```sql
CREATE DATABASE IF NOT EXISTS my_django_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo1 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo2 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo3 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo4 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo5 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo6 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS cdc_fo7 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Then run migrations on `default` and each field-office database:
```bash
python manage.py migrate
python manage.py migrate --database=fo1_db
python manage.py migrate --database=fo2_db
python manage.py migrate --database=fo3_db
python manage.py migrate --database=fo4_db
python manage.py migrate --database=fo5_db
python manage.py migrate --database=fo6_db
python manage.py migrate --database=fo7_db
```

### 6. Create a superuser (system admin)
```bash
python manage.py createsuperuser
```
Signing in at `/login/` with a superuser account unlocks system-wide access across all Field Offices, the Field Office scope switcher, and the in-app **Users & Offices** console (`/manage/users/`).

### 7. Run the development server
```bash
python manage.py runserver
```
Then open:
- Landing page: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- Login page: [http://127.0.0.1:8000/login/](http://127.0.0.1:8000/login/)
- In-app Admin Console (superuser): [http://127.0.0.1:8000/manage/users/](http://127.0.0.1:8000/manage/users/)
- Django Admin panel: [http://127.0.0.1:8000/manage-portal/](http://127.0.0.1:8000/manage-portal/) *(or your configured `ADMIN_URL`)*

### 8. Run tests
```bash
python manage.py test MyNewApp
```

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `Django` | Web framework |
| `PyMySQL` | MySQL / MariaDB database connector |
| `python-dotenv` | Environment variable management (`.env` in project root) |
| `scikit-learn` | Random Forest nutritional status classifier |
| `pandas`, `numpy`, `scipy`, `joblib` | ML data processing & model serialization |
| `openpyxl` | Excel (`.xlsx`) report export |
| `reportlab` | PDF report export |
| `Pillow` | Image handling |
| `asgiref` | ASGI support |
| `tzdata` | Timezone data |

---

## 📄 License

This project is for academic purposes — IT3A, BS Information Technology.
