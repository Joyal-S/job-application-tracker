# Job Application Tracker (V1)

## 1. Project Introduction

**Job Application Tracker** is a full-stack, server-rendered web application built with **Python**, **Flask**, **SQLite**, **Jinja2**, and **Bootstrap 5**. It provides job seekers with an organized, multi-user workspace to record job applications, track status transitions over time, manage interview rounds and preparation notes, and monitor search analytics.

---

## 2. Project Objectives

- Build a clean, maintainable multi-user Flask application using Blueprints and an application factory (`create_app()`).
- Enforce strong web security defaults: salted password hashing, CSRF protection, HttpOnly/SameSite/Secure session cookies, parameterized SQL queries, and strict per-user data isolation.
- Maintain normalized relational data in SQLite with foreign key enforcement, `CHECK` constraints, and `ON DELETE CASCADE`.
- Provide automated `pytest` coverage across authentication, CRUD, authorization, analytics, migrations, and error handling.

---

## 3. Main Features

- **User Authentication:** Registration, login (redirecting to `/dashboard`), logout (`POST`), `werkzeug.security` password hashing, signed cookie sessions, `@login_required`, and CSRF protection via `Flask-WTF`.
- **Job Application CRUD:** Add, view, edit, and delete job applications with server-side validation for required fields, ISO dates (`YYYY-MM-DD`), valid statuses, and `http://`/`https://` links.
- **Search & Filtering:** Case-insensitive literal search across company name, job title, and location (`LIKE ... ESCAPE '\'`), plus status filtering.
- **Status History Timeline:** Automatically logs the initial status and every subsequent status change in `status_history`.
- **Interview Round Management:** Add, edit, and delete multiple interview rounds per application with date/time scheduling (`YYYY-MM-DD HH:MM`), mode, preparation notes, interview questions, feedback, and upcoming/past views.
- **Dashboard & Analytics:** Summary cards (total applications, pending applications, upcoming interviews, total interviews, offers, rejections, interview conversion rate, and offer success rate) plus breakdowns by status, month (`YYYY-MM`), source, and company.
- **Custom Error Pages:** Branded `400`, `404`, and `500` templates extending `base.html`.

---

## 4. Technology Stack

- **Language:** Python 3.10+ (tested on Python 3.14.3)
- **Web Framework:** Flask 3.1.3, Flask-WTF 1.3.0 (CSRFProtect), Werkzeug 3.1.9
- **Templating & Styling:** Jinja2, HTML5, CSS3, Bootstrap 5.3.3 (CDN)
- **Database:** SQLite 3 (`sqlite3` standard library)
- **Production WSGI Server:** Waitress 3.0.2 (cross-platform) or Gunicorn (Linux/macOS)
- **Testing:** Pytest 9.2.0

---

## 5. Project Folder Structure

```text
job-tracker/
├── app.py                     # Application factory create_app(), security config, error handlers
├── db.py                      # SQLite connection helper, PRAGMA foreign_keys, init_db, migrate_db
├── migrate_db.py              # Standalone idempotent database migration script
├── schema.sql                 # SQLite DDL with CHECK and FOREIGN KEY constraints
├── requirements.txt           # Pinned Python dependencies
├── .env.example               # Example environment variables (safe to commit)
├── .gitignore                 # Excludes venv/, __pycache__/, .pytest_cache/, instance/, *.db, .env
├── README.md
├── routes/
│   ├── __init__.py
│   ├── auth.py                # /register, /login, /logout, g.user loader, login_required
│   ├── applications.py        # /applications CRUD, ownership helper, search & filtering
│   ├── interviews.py          # /interviews & per-application round management
│   └── dashboard.py           # /dashboard analytics and conversion metrics
├── templates/
│   ├── base.html              # Shared Bootstrap 5 layout, navbar, flash messages
│   ├── index.html             # Public landing page
│   ├── about.html             # Architecture & goals overview
│   ├── login.html / register.html
│   ├── applications.html / add_application.html / edit_application.html / application_details.html
│   ├── interviews.html / add_interview.html / edit_interview.html
│   ├── dashboard.html
│   ├── _application_form.html / _interview_form.html
│   └── errors/                # Custom 400.html, 404.html, 500.html templates
├── static/
│   └── css/style.css          # Minimal custom CSS refinements
└── tests/
    ├── conftest.py            # Isolated temporary SQLite fixtures using create_app()
    ├── test_auth.py
    ├── test_applications.py
    ├── test_interviews.py
    └── test_dashboard_and_errors.py
```

---

## 6. Application Architecture

- **Application Factory (`app.py`):** `create_app(test_config=None)` builds the Flask instance, resolves `APP_ENV` and `SECRET_KEY`, configures session cookie security (`HttpOnly`, `SameSite=Lax`, and `Secure` in production over HTTPS), initializes `CSRFProtect` and `db.init_app()`, registers four Blueprints (`auth`, `applications`, `interviews`, `dashboard`), injects shared status badge styling via a context processor, and registers `400`/`404`/`500`/`CSRFError` handlers. Module-level `app = create_app()` allows running via `flask --app app run` or WSGI servers (`app:app`).
- **Blueprint Routing (`routes/`):** Each domain lives in its own Blueprint, with `@login_required` protecting all private endpoints and `g.user` loaded on each request via `@auth_bp.before_app_request`.
- **Database Layer (`db.py`):** Uses Flask's request-scoped `g.db` closed automatically on `teardown_appcontext`. Every connection enables `PRAGMA foreign_keys = ON;` and `sqlite3.Row`.
- **Authorization (IDOR Prevention):** Single-record queries filter by `user_id = g.user["user_id"]` (joining `interviews` to `applications`) and call `abort(404)` when missing or owned by another user.

---

## 7. Database Design

Defined in `schema.sql` with `PRAGMA foreign_keys = ON`:

1. **`users`** (`user_id` PK, `username`, `email` UNIQUE, `password_hash`)
2. **`applications`** (`application_id` PK, `user_id` FK -> `users`, `company_name`, `job_title`, `location`, `job_type`, `applied_date` ISO `YYYY-MM-DD`, `job_link`, `application_source`, `status` with `CHECK` constraint, `notes`)
3. **`interviews`** (`interview_id` PK, `application_id` FK -> `applications` `ON DELETE CASCADE`, `round_name`, `scheduled_at` ISO `YYYY-MM-DD HH:MM`, `mode`, `preparation_notes`, `interview_questions`, `feedback`)
4. **`status_history`** (`history_id` PK, `application_id` FK -> `applications` `ON DELETE CASCADE`, `status` with `CHECK` constraint, `changed_at` ISO `YYYY-MM-DD`)

Valid statuses enforced in both Python and SQLite `CHECK` constraints:
`Applied`, `Under Review`, `Interview`, `Offer`, `Rejected`, `Withdrawn`.

---

## 8. Installation Instructions

Clone the repository and navigate into the project directory:

```powershell
git clone https://github.com/Joyal-S/job-application-tracker.git
cd job-application-tracker
```

*(If working from the parent workspace folder locally, `cd job-tracker`.)*

---

## 9. Virtual Environment Setup

Create and activate an isolated Python virtual environment:

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

---

## 10. Dependency Installation

```powershell
pip install -r requirements.txt
```

---

## 11. Environment Variable Configuration

See `.env.example` for reference.

- **`APP_ENV`**: `development` (default locally) or `production`.
- **`SECRET_KEY`**: Cryptographic key used for session signing and CSRF tokens.
  - **Local development:** Optional—when `APP_ENV=development`, Flask uses a development-only key if unset.
  - **Production:** **Required.** `create_app()` raises a `RuntimeError` on startup if `APP_ENV=production` and `SECRET_KEY` is missing or left as a default placeholder.
- **`HTTPS_ENABLED`**: Defaults to `true` in production (`SESSION_COOKIE_SECURE=True`) and `false` in development (`SESSION_COOKIE_SECURE=False` so `http://127.0.0.1:5000` works locally).

Generate a strong secret key with Python:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Set it in PowerShell for your session:
```powershell
$env:APP_ENV = "development"
$env:SECRET_KEY = "your-generated-secret-key"
```

---

## 12. Database Initialization

Initialize a fresh SQLite database (`instance/job_tracker.db`):
```powershell
flask --app app init-db
```

If upgrading an existing database created before `CHECK` constraints were added (preserves all existing users, applications, interviews, and status history):
```powershell
python migrate_db.py
# or:
flask --app app migrate-db
```

---

## 13. How to Run the Application

Start the Flask development server locally (`http://127.0.0.1:5000`):
```powershell
flask --app app run
```

*(Debug mode is disabled by default so the interactive debugger is never exposed accidentally.)*

---

## 14. How to Execute Automated Tests

The test suite uses isolated temporary SQLite databases via pytest’s `tmp_path` fixture—it never modifies `instance/job_tracker.db`:

```powershell
pytest -v
```

---

## 15. Screenshots

> *Note: Static screenshots are not bundled in the repository yet. To capture screenshots for your portfolio, run `flask --app app run`, open `http://127.0.0.1:5000`, and save PNGs of the views below into a `docs/screenshots/` folder:*
> - **Login / Register** (`/login`, `/register`)
> - **Dashboard & Analytics** (`/dashboard`)
> - **Applications List & Search** (`/applications`)
> - **Application Details & Status Timeline** (`/applications/<id>`)
> - **Interviews Schedule** (`/interviews`)

---

## 16. Deployment Instructions

1. **Set required production environment variables** (example on Linux/bash):
   ```bash
   export APP_ENV=production
   export SECRET_KEY="<64-char-random-hex-secret>"
   export HTTPS_ENABLED=true
   ```
   *(On Windows PowerShell: `$env:APP_ENV="production"`, `$env:SECRET_KEY="..."`, `$env:HTTPS_ENABLED="true"`.)*
2. **Initialize / migrate the database** before starting workers:
   ```bash
   flask --app app init-db
   flask --app app migrate-db
   ```
3. **Run with a production WSGI server** (never use `flask run` in production):
   - **Windows or cross-platform (Waitress):**
     ```powershell
     waitress-serve --host=0.0.0.0 --port=8000 app:app
     ```
   - **Linux/macOS (Gunicorn, install `gunicorn` on Linux):**
     ```bash
     gunicorn -w 2 -b 0.0.0.0:8000 app:app
     ```
4. **Terminate HTTPS at a reverse proxy** (Nginx, Caddy, or platform load balancer) so `SESSION_COOKIE_SECURE=True` works properly over HTTPS.
5. **Persist SQLite storage:** Mount a persistent volume/disk to the `instance/` directory so `job_tracker.db` survives container restarts and redeployments. For multi-server horizontal scaling, migrate `db.py` to PostgreSQL.

---

## 17. Future Improvements

- Automated email or calendar reminders for upcoming interviews
- Resume and cover letter attachment/version tracking
- CSV export for applications and interview logs
- Pagination for large application tables
- PostgreSQL backend support for multi-instance cloud scaling
