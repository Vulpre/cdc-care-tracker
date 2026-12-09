# 🏥 CDC Care Tracker

A Django web application for managing **Child Development Center (CDC)** records — tracking enrolled children, daily attendance, WHO-based nutritional status ML predictions, health/behavioral flags, and Barangay-ready monthly reports across Zamboanga City Field Offices.

> Built for **IT3A** | BS Information Technology — 3rd Year

---

## ✨ Features

| Feature | Description |
|---|---|
| 🌐 **Landing Page** | Public landing page at `/` with authentication portal at `/login/` |
| 🔐 **Auth & Email OTP** | Self-registration with Field Office selection, 6-digit email OTP verification (`/verify-email/`), login (username or email), logout, and SMTP password reset |
| 👤 **Profile & Username** | Accessible from the top navigation bar (`/profile/`); displays Field Office info, account actions, and lets users customize their login username |
| 🏢 **Field Office & User Isolation** | Routes `Child`, `Attendance`, and `Flag` data across 7 Field Office databases (`fo1_db`–`fo7_db`) via `FieldOfficeRouter` + `FieldOfficeMiddleware`, with per-user `user_id` scoping for day care workers |
| 🛡️ **System Admin Console** | Superusers oversee all 7 Field Offices + `default` via a top-bar scope switcher, manage users/roles/office assignments at `/manage/users/`, and access Django Admin at `/manage-portal/` |
| 👶 **Child Records & Age Tracking** | Full CRUD with barangay, weight/height, automatic age display, and DOB validation |
| 🤖 **WHO Nutrition ML Prediction** | Random Forest model (`MyNewApp/ml/`) calibrated with WHO Child Growth Standards LMS tables predicts nutritional status (`Normal`, `Underweight`, `Severely Underweight`, `Overweight`) and auto-flags at-risk children |
| 📋 **Attendance & Dashboard** | Daily attendance tracking (Present/Absent) with date navigation, overwrite warnings, and a 7-day attendance analytics chart |
| 🚩 **Health Flags & Search** | Create/resolve flags (absence streaks, underweight, illness, behavioral); search by name, barangay, or address |
| 📊 **Reports & Print View** | Monthly attendance reports with Excel (`.xlsx`), landscape PDF export, and print-ready preview |

---

## 🧠 How the System Is Structured (Architecture)

Understanding these three pieces makes setting up and running the project straightforward:

1. **Active Project Root (`cdc-care-tracker/` or `DJangoIT3A/`):**
   The active Django project runs from the **repository root** (`manage.py` imports `new_project.settings`, which uses `MyNewApp/` and `templates/`).
   > **Important:** Always run `python manage.py ...` from the **repository root**. The folders `new_project/MyNewApp/`, `new_project/new_project/`, and `mit_project/` are legacy/unused copies and are not loaded by root `manage.py`.

2. **Multi-Database Routing (`default` + 7 Field Office DBs):**
   `FieldOfficeRouter` and `FieldOfficeMiddleware` (`MyNewApp/db_router.py`) automatically separate shared account data from district child records:

   | Database Alias | Default MySQL DB Name | Stored Data |
   |---|---|---|
   | `default` | `my_django_db` | Users, `UserProfile` (Field Office assignment), `EmailVerification` OTP codes, sessions, admin logs |
   | `fo1_db` | `cdc_fo1` | Field Office 1 — Ayala District (`Child`, `Attendance`, `Flag`) |
   | `fo2_db` | `cdc_fo2` | Field Office 2 — Sta. Barbara District |
   | `fo3_db` | `cdc_fo3` | Field Office 3 — Sta. Maria District |
   | `fo4_db` | `cdc_fo4` | Field Office 4 — Tetuan District |
   | `fo5_db` | `cdc_fo5` | Field Office 5 — Culianan District |
   | `fo6_db` | `cdc_fo6` | Field Office 6 — Curuan District |
   | `fo7_db` | `cdc_fo7` | Field Office 7 — Vitali District |

3. **Pre-Trained WHO Nutrition ML Model:**
   The trained model (`MyNewApp/ml/nutrition_model.pkl`) is included in the repository and loads lazily on first prediction. If the `.pkl` file is ever removed, `MyNewApp/ml/predictor.py` automatically regenerates and trains it from the WHO reference tables in `MyNewApp/ml/who_standards/`.

---

## 🗂️ Active Project Structure

```text
cdc-care-tracker/                 # Repository root — run all commands here
├── manage.py                     # Active Django entry point (uses new_project.settings)
├── requirements.txt              # Python dependencies
├── .env                          # Local environment config (create from new_project/.env.example)
├── MyNewApp/                     # Active Django application
│   ├── models.py                 # UserProfile, EmailVerification, Child, Attendance, Flag, AboutMe
│   ├── views.py                  # Landing, auth/OTP, dashboard, CRUD, profile, search, reports, admin console
│   ├── urls.py                   # App URL routes
│   ├── forms.py                  # RegistrationForm, ChildForm, AdminCreateUserForm, UsernameUpdateForm
│   ├── db_router.py              # FieldOfficeRouter & FieldOfficeMiddleware
│   ├── context_processors.py     # System admin scope & portal URL context
│   ├── otp.py                    # 6-digit email verification code helpers
│   ├── reports.py                # Excel (.xlsx) & PDF report generation
│   ├── admin.py                  # Extended User & UserProfile admin
│   ├── tests.py                  # Core app tests
│   ├── tests_otp.py              # Email OTP tests
│   ├── ml/                       # WHO nutritional status ML pipeline
│   │   ├── predictor.py
│   │   ├── train_nutrition_model.py
│   │   ├── who_zscore.py
│   │   ├── nutrition_model.pkl
│   │   ├── who_child_growth_dataset.csv
│   │   └── who_standards/        # Official WHO-CGS LMS tables
│   └── migrations/
├── new_project/                  # Active Django project configuration
│   ├── __init__.py               # Initializes PyMySQL as MySQLdb
│   ├── settings.py               # Multi-DB, middleware, templates, SMTP config
│   ├── urls.py                   # Routes ADMIN_URL (default manage-portal/) & MyNewApp
│   ├── .env.example              # Environment variable template
│   └── wsgi.py / asgi.py
└── templates/                    # Active HTML templates
```

---

## 🚀 Step-by-Step Setup

### Prerequisites
- **Python 3.10+** and `pip`
- **MySQL or MariaDB server** running locally on port `3306` (e.g., MySQL Server, MariaDB, or XAMPP MySQL)

---

### 1. Clone the repository
```bash
git clone https://github.com/Vulpre/cdc-care-tracker.git
cd cdc-care-tracker
```
*(If you already have the folder downloaded locally, open your terminal inside the root folder where `manage.py` and `requirements.txt` are located.)*

---

### 2. Create and activate a virtual environment
```powershell
# Create venv
python -m venv venv

# Windows (PowerShell)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1

# Windows (Command Prompt / CMD)
venv\Scripts\activate.bat
```

```bash
# macOS / Linux
python3 -m venv venv
source venv/bin/activate
```

> **Windows + OneDrive Tip:** If this folder lives inside OneDrive, creating your virtual environment outside OneDrive (e.g., `python -m venv C:\venvs\cdc_tracker` and activating `C:\venvs\cdc_tracker\Scripts\Activate.ps1`) makes `manage.py runserver` start much faster.

---

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

---

### 4. Configure environment variables (`.env`)
Copy `new_project/.env.example` into **`.env` in the project root** (right next to `manage.py`):

```powershell
# Windows (PowerShell)
Copy-Item new_project\.env.example .env
```

```bash
# macOS / Linux
cp new_project/.env.example .env
```

Open `.env` and update the values for your machine:

| Variable(s) | Purpose | Local Dev Example / Notes |
|---|---|---|
| `SECRET_KEY` | Django cryptographic key | Any random string for local dev; use a strong secret in production |
| `DEBUG` | Debug mode & local static serving | Keep `True` locally (`False` stops `runserver` from serving static files unless `--insecure` is passed) |
| `ADMIN_URL` | Django Admin URL path | Defaults to `manage-portal/` |
| `DB_NAME` | Primary (`default`) MySQL DB | `my_django_db` |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | MySQL connection credentials | Typical local values: `root`, empty or your MySQL password, `127.0.0.1`, `3306` |
| `FO1_DB_NAME`–`FO7_DB_NAME` | 7 Field Office DB names | Defaults: `cdc_fo1` through `cdc_fo7` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS` | SMTP server for OTP & password reset | Defaults: `smtp.gmail.com`, `587`, `True` |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Sender account & password | Required for `/register/` email OTP & password reset (use a Gmail **App Password** if using Gmail) |

> **Testing locally without SMTP?** You can leave `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` blank during initial setup. Create a superuser in Step 7, log in, and create/activate worker accounts directly inside the in-app **Users & Offices** console (`/manage/users/`) without needing email OTP.

---

### 5. Create the 8 MySQL / MariaDB databases
Ensure your MySQL/MariaDB service is running, then run the SQL below using `mysql -u root -p`, phpMyAdmin, or MySQL Workbench:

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

*(If you changed `DB_NAME` or `FO1_DB_NAME`–`FO7_DB_NAME` in `.env`, use those matching names here.)*

---

### 6. Run migrations on `default` and all 7 Field Office databases
`default` stores users/auth/profiles/sessions, while each `fo*_db` stores `Child`, `Attendance`, and `Flag` tables for that district. Run migrations on all 8 aliases:

**Windows (PowerShell):**
```powershell
python manage.py migrate
1..7 | ForEach-Object { python manage.py migrate --database="fo${_}_db" }
```

**macOS / Linux (Bash):**
```bash
python manage.py migrate
for i in 1 2 3 4 5 6 7; do python manage.py migrate --database="fo${i}_db"; done
```

<details>
<summary>Or run each migration command individually</summary>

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

</details>

---

### 7. Create a System Admin (Superuser)
```bash
python manage.py createsuperuser
```
Follow the prompts to set a username, email, and password.

Signing in at `/login/` with this superuser account gives you:
- System-wide access across all 7 Field Offices + `default` via the top-bar office switcher
- Access to the in-app **Users & Offices** console (`/manage/users/`) to create worker accounts, assign Field Offices, change roles, or verify/activate accounts
- Access to Django Admin (`/manage-portal/`)

---

### 8. Start the development server
```bash
python manage.py runserver
```

Open your browser to:
- **Landing Page:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Login:** [http://127.0.0.1:8000/login/](http://127.0.0.1:8000/login/)
- **Register (requires SMTP):** [http://127.0.0.1:8000/register/](http://127.0.0.1:8000/register/)
- **Dashboard:** [http://127.0.0.1:8000/dashboard/](http://127.0.0.1:8000/dashboard/)
- **Profile:** [http://127.0.0.1:8000/profile/](http://127.0.0.1:8000/profile/)
- **Users & Offices Console (Superuser):** [http://127.0.0.1:8000/manage/users/](http://127.0.0.1:8000/manage/users/)
- **Django Admin (Superuser):** [http://127.0.0.1:8000/manage-portal/](http://127.0.0.1:8000/manage-portal/) *(or your custom `ADMIN_URL`)*

---

## 🧪 Testing & ML Model Commands

### Run automated tests
```bash
python manage.py test MyNewApp
```
*(Uses Django's test runner; note that your MySQL user must have permission to create and drop test databases, or run with `--keepdb` if preferred.)*

### Retrain the WHO Nutrition ML model (optional)
`MyNewApp/ml/nutrition_model.pkl` is already included, so you do **not** need to train it during setup. To regenerate the WHO-CGS dataset and retrain the Random Forest model manually:
```bash
python -m MyNewApp.ml.train_nutrition_model
```

---

## 🛠️ Troubleshooting

| Symptom | Cause & Fix |
|---|---|
| `OperationalError: (1049, "Unknown database 'cdc_fo1'")` (or `my_django_db`) | One or more of the 8 databases were not created yet. Run the `CREATE DATABASE` SQL from **Step 5**. |
| `Table 'cdc_fo1.MyNewApp_child' doesn't exist` | Migrations were only run on `default`. Run `migrate --database=fo1_db` through `fo7_db` from **Step 6**. |
| `OperationalError: (1045, "Access denied for user...")` or `(2003, "Can't connect to MySQL server")` | Make sure MySQL/MariaDB is running on `127.0.0.1:3306` and `DB_USER` / `DB_PASSWORD` in root `.env` match your MySQL credentials. |
| `.env` values seem ignored | Verify `.env` is in the **project root** (next to `manage.py`), not inside `new_project/`. `new_project/settings.py` loads `.env` with `override=True` so local `.env` values take precedence over stale terminal env vars. |
| PowerShell blocks `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first, then `.\venv\Scripts\Activate.ps1`. |
| Sign-up fails sending OTP email (`SMTPAuthenticationError`) | Set valid `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` (Gmail requires a 16-character App Password, not your normal account password), or create users via `/manage/users/` as a superuser. |
| CSS / static files missing on localhost | Ensure `DEBUG=True` in `.env` during local development. |

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `Django` | Web framework |
| `PyMySQL` | Pure-Python MySQL / MariaDB database connector |
| `python-dotenv` | Loads environment variables from root `.env` |
| `scikit-learn` | Random Forest nutritional status classifier |
| `pandas`, `numpy`, `scipy`, `joblib` | ML data processing & model serialization |
| `openpyxl` | Excel (`.xlsx`) report export |
| `reportlab` | PDF report export |
| `Pillow` | Image handling |
| `asgiref`, `sqlparse`, `tzdata` | Django runtime & timezone support |

---

## 📄 License

This project is for academic purposes — IT3A, BS Information Technology.
