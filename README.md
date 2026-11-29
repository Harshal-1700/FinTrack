# FinTrack

A personal finance management application built with Flask. FinTrack
helps users record income and expenses, organize transactions, monitor
budgets, and review their financial activity through reports.

## Features

- Account registration with a unique FinTrack ID and password-based
  login.
- Separate User and Admin roles.
- Income and expense tracking with categories.
- Monthly budgets and spending alerts.
- Financial reports with CSV and PDF export.
- Account preferences for username, currency, and theme, plus password
  changes and account deletion.
- Light, dark, and system theme options.
- Responsive public pages: Home, About, Blog, and Contact.
- Privacy Policy, Terms of Use, and Data & Cookies information.
- Contact form submissions stored for Admin-only review.
- Security protections including password hashing, CSRF protection,
  protected routes, request throttling, and browser security headers.

## Technology

- **Backend:** Python, Flask, Flask-Login, Flask-WTF
- **Database layer:** Flask-SQLAlchemy and SQLAlchemy
- **Local database:** SQLite
- **PostgreSQL support:** Psycopg driver and PostgreSQL connection URL
  support, with an explicit SQLite-backup importer
- **PDF reports:** ReportLab
- **Application server:** Waitress

## User Roles

### User

Users can manage their own transactions, budgets, reports, and account
preferences. Each user can access only their own private financial
records.

### Admin

The Admin can manage user accounts and review aggregate application
information. The Admin dashboard is not intended to expose users'
private transaction descriptions, budgets, or personal reports.

Public registration creates User accounts only. Admin creation is
restricted to the command-line interface.

## Requirements

- Python 3.11 or newer
- Git (optional, for cloning the repository)

## Getting Started

The following instructions are for local development on Windows using
PowerShell.

### 1. Get the project

If you have Git installed:

```powershell
git clone https://github.com/Harshal-1700/FinTrack.git
cd FinTrack
```

Alternatively, download the repository as a ZIP file and extract it.

### 2. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script activation, use:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Generate a strong secret key:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Put the generated value in `.env` as `SECRET_KEY`.

For local HTTP development, set:

```dotenv
FLASK_DEBUG=0
SESSION_COOKIE_SECURE=0
```

Keep `.env` private. Never commit it, publish it, or paste its contents
into chats or issue reports. Do not use a test or example secret key for
a public deployment.

### 5. Initialize the database

On first launch, the application creates missing database tables and
seeds the shared default categories.

The default local database uses SQLite. The database file and its
backups are stored under the `instance/` directory and should not be
committed to Git.

\***\*Existing installations:** If you are upgrading an older database, do
not delete it or create a replacement database. Review the migration
instructions in [MIGRATIONS.md](./MIGRATIONS.md) and make a verified
backup before running any migration command. The current local database
may already have the Stage 10 user schema; the migration command reports
that condition and makes no backup when no migration is needed.

### 6. Create the Admin account

Create the single Admin account from a trusted terminal:

```powershell
python -m flask --app app initialize-admin
```

Follow the prompts to choose an Admin username and password. The
password is entered through a hidden terminal prompt. Save the generated
FinTrack ID securely; it is required for login.

Public sign-up is for User accounts and does not provide an Admin
registration option.

To reset the Admin password from a trusted terminal:

```powershell
python -m flask --app app recover-admin-password
```

You will be asked for the Admin FinTrack ID and a new password. Keep
access to the project directory and configured database restricted.

### 7. Run the application

```powershell
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

Register a User account, save the FinTrack ID shown after registration,
and use that ID with the password whenever you log in.

## Running Tests

Activate the virtual environment, then run:

```powershell
$env:SECRET_KEY = "test-only-secret-key-value-at-least-32-characters"
$env:DATABASE_URL = "sqlite:///:memory:"
$env:SESSION_COOKIE_SECURE = "0"
python -m unittest discover -s tests -v
```

Set the in-memory database override before running tests: importing the
application creates its configured tables, so this prevents the test
process from touching a local or production database. Individual tests
use their own isolated databases. The secret above is only for testing;
never use it as an application secret.

## Important Data Notes

- FinTrack stores financial records in the configured database.
- Each User's private financial records are scoped to that account.
- Contact form submissions are stored for Admin-only review. The form
  does not send email; submissions remain stored until the Admin
  deletes them.
- Currency preferences change how amounts are displayed. Changing the
  selected currency does not convert existing stored values.
- SQLite is intended for local development. Production deployments should use PostgreSQL with persistent storage and a tested backup and restore process;
  do not store the live database
  on an ephemeral application filesystem.
- Back up the database before performing migrations or other database
  maintenance.
- Login, registration, and contact throttles use process-local memory;
  they reset on restart and are not shared across application workers.
- SQLite-to-PostgreSQL imports require a verified backup with the current
  five-table schema, including `contact_messages`. Older backups that
  predate contact submissions are rejected during preflight.
- The PostgreSQL importer has not yet been integration-tested against a
  PostgreSQL server; validate it against a disposable PostgreSQL database
  before using it with important or production data.

See [MIGRATIONS.md](./MIGRATIONS.md) for Stage 10 migration, verified
backup, PostgreSQL import, and post-migration validation procedures.

## Security and Privacy

FinTrack includes password hashing, CSRF protection, authentication
checks, login throttling, and browser security headers. These safeguards
do not by themselves guarantee that a deployment is secure.

Do not enter real financial information into an unreviewed or temporary
public instance. Before inviting users, review production configuration,
database access, backups and restore procedures, HTTPS, secret
management, logging, rate limits, and the application's privacy and
data-retention behavior.

Read the in-app Privacy Policy, Terms of Use, and Data & Cookies pages
for the application's current user-facing information.

## License

No open-source license has been specified for this repository. Unless a
license is added, all rights remain with the copyright holder and reuse
is not automatically permitted.
