# FinTrack

FinTrack is a Flask personal-finance application for tracking income, expenses, budgets, reports, and account preferences. The application uses SQLite locally and keeps each account's financial records isolated.

## Features

- User registration with a username and password; login uses a permanent FinTrack User ID.
- Admin and User roles, with a separate Admin dashboard and account controls.
- Income and expense tracking, category budgets, spending alerts, reports, and rule-based insights.
- Owner-scoped CSV and PDF exports.
- INR, USD, EUR, and GBP display preferences. Changing currency does not convert stored values.
- Light, dark, and system-default themes.
- CSRF protection, password hashing, protected routes, login throttling, and responsive layouts.
- Public Home, About, Blog, and Contact pages, with five built-in personal-finance articles and search/category filters.
- Contact submissions are stored for Admin-only review and deletion; FinTrack does not send email.
- Custom not-found and server-error pages.

## Public website

Visitors can read the public pages and published static articles without an account. Contact submissions are persisted in the `contact_messages` table and are visible only to the Admin through the protected Contact submissions page. The form does not send email; submissions remain stored until the Admin deletes them. Do not request or submit passwords, account IDs, or private financial details through the form.

## Roles

- **User:** manages their own transactions, budgets, reports, currency/theme settings, password, and account.
- **Admin:** manages User accounts and sees aggregate application statistics. The Admin dashboard does not display transaction descriptions, budgets, or personal reports.
- Public registration always creates a User. There is no public Admin registration.

The Admin account is created only through the one-time command documented below. Its password is entered through a hidden terminal prompt and is never hardcoded.

## Technology

- Python 3.11 or newer recommended (the current verification environment uses Python 3.14)
- Flask, Flask-Login, Flask-WTF, Flask-SQLAlchemy, SQLAlchemy
- SQLite for local development; PostgreSQL connection support is included for a future deployment
- ReportLab for in-memory PDF reports
- Locally hosted Chart.js for reports
- Waitress as the production WSGI server

## Installation on Windows

From the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a private signing key:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the generated value into `.env` as `SECRET_KEY`. Do not commit `.env` or share its contents. `SECRET_KEY` is required and must be at least 32 characters.

The example `.env` uses SQLite and `SESSION_COOKIE_SECURE=0` for local HTTP development; browsers do not send Secure cookies over plain HTTP. Keep `FLASK_DEBUG=0` unless you are actively debugging locally. For hosted HTTPS, set `SESSION_COOKIE_SECURE=1` and use a strong `SECRET_KEY`.

## Database setup

On first launch, FinTrack creates any missing tables and seeds shared default categories. This is suitable for a new database; it does not upgrade an older schema.

If you already have a SQLite database from before Stage 10, configure `SECRET_KEY` and use the migration command below before starting the app. It creates and verifies a timestamped backup next to the database, then updates the user table. Existing user IDs, legacy email values, transactions, categories, and budgets are preserved; FinTrack User IDs, roles, active status, and theme preferences are added. This command supports file-based SQLite only and does not migrate data to PostgreSQL.

The local database and its migration backups are stored under `instance/` and excluded from Git.

## Admin and database CLI commands

Run these commands from the project directory after installing dependencies and configuring `.env`. They use the database selected by `DATABASE_URL` (SQLite by default).

### Upgrade a pre-Stage-10 SQLite database

Only run this when upgrading an existing pre-Stage-10 SQLite database:

```powershell
python -m flask --app app migrate-stage10
```

The command reports the verified backup path when it performs a migration. If the schema is already current, it reports that no migration was needed.

### Create the Admin account

After the database is ready, create the one permitted Admin account from a trusted terminal:

```powershell
python -m flask --app app initialize-admin
```

Choose a username when prompted. Enter and confirm the password at the hidden prompt; it is not shown in the terminal. The command prints the Admin's FinTrack User ID, which is required to log in. Both the CLI and a database constraint prevent creation of a second Admin. Public sign-up creates User accounts only.

### Reset the Admin password

If the Admin password is lost, reset it from a trusted local console:

```powershell
python -m flask --app app recover-admin-password
```

Enter the Admin's FinTrack User ID when prompted, then enter and confirm the new password. Anyone with access to the project and configured database can use this command, so keep that access restricted.

## Run locally

For development over HTTP, confirm `SESSION_COOKIE_SECURE=0` is set in `.env`, then run:

```powershell
python app.py
```

Open `http://127.0.0.1:5000`. Register a User, save the displayed FinTrack User ID, and use that ID for subsequent logins.

## Tests

The tests use isolated SQLite databases. Set an ephemeral test secret and disable Secure cookies only for the local HTTP test client:

```powershell
$env:SECRET_KEY = "test-only-secret-key-value-at-least-32-characters"
$env:SESSION_COOKIE_SECURE = "0"
python -m unittest discover -s tests -v
```

Do not use the test key in a real environment.

## Deployment preparation

No deployment has been performed. `render.yaml` defines a Render Python web service, installs `requirements.txt`, and starts the app through Waitress with `python wsgi.py`. The server binds to `0.0.0.0` and uses the hosting provider's `PORT` (defaulting to `10000` for local checks). Blueprint auto-deploy is disabled; review and explicitly deploy changes from Render when ready.

The Blueprint generates `SECRET_KEY` and prompts for `DATABASE_URL`. In Render's environment settings, provide the Neon PostgreSQL connection string, including `sslmode=require`; set `FLASK_DEBUG=0` and `SESSION_COOKIE_SECURE=1`. Do not put database credentials or production secrets in source files or commit `.env`. Locally, copy `.env.example` to `.env`, generate a private `SECRET_KEY`, and retain the SQLite URL and `SESSION_COOKIE_SECURE=0` for HTTP development.

The included `psycopg` driver and URL normalization support PostgreSQL connection strings. This does not migrate SQLite data: the app's startup `create_all()` only creates missing tables and is not a schema or data migration. Do not set a production `DATABASE_URL` until the PostgreSQL schema has been verified and the separately approved SQLite-to-PostgreSQL import has completed.

The Render Blueprint uses its free web-service plan to avoid choosing a paid plan on your behalf. Free services can spin down when idle; choose a paid plan only if you need always-on availability. No external service, database, or deployment is created by adding this configuration.

### SQLite-to-PostgreSQL import

The separate `migrate_sqlite_to_postgres.py` utility only reads the specified SQLite backup. It refuses to use `instance/fintrack.db`, requires a PostgreSQL target from `DATABASE_URL`, and defaults to a read-only preflight. The preflight checks SQLite integrity, foreign keys, the four imported tables' columns, target schema compatibility, and that the imported tables in the target are empty. It does not create or alter target tables.

Use the verified backup—not the active database—and run the preflight from a trusted local terminal after configuring the Neon URL privately (do not send it in chat or commit it):

```powershell
python migrate_sqlite_to_postgres.py --source "instance\fintrack.verified-backup.db"
```

For the inspected backup, the preflight should report 1 Admin account, 24 categories (12 shared and 12 account-owned), and no transactions or budgets. The import preserves all rows, primary keys, password hashes, preferences, and foreign-key relationships in `users`, `categories`, `transactions`, and `budgets`; it creates the application schema from the existing SQLAlchemy models when the target has no FinTrack schema, verifies the imported tables, and records the source fingerprint to block re-importing the same backup. The newer `contact_messages` table is not present in the original backup and is not part of this import. The utility refuses partial imported schemas and targets that already contain records in the imported tables.

Do not use the execution flags until the target is verified and you have explicitly approved the migration. The utility requires both `--execute` and `--confirm-import`; no migration was run as part of this preparation.

### Hosting and data durability

Render's current [free-plan documentation](https://render.com/docs/free) says free web services use an ephemeral filesystem and can spin down when idle; persistent disks are available only on paid services. FinTrack must use Neon for its database and must not point its SQLite database at Render's ephemeral filesystem. Check the current Neon plan's retention, backup, and availability limits before using it for important financial data.

PythonAnywhere currently lists a no-cost Beginner account with one web app, two consoles, and restricted outbound access on its [pricing page](https://www.pythonanywhere.com/pricing/). Confirm its current storage, database persistence, and account limits directly before considering it for personal financial records.

The application accepts PostgreSQL URLs using the included Psycopg driver. A separate SQLite-to-PostgreSQL importer is available and has been exercised against the verified SQLite backup and an isolated SQLite target; a live PostgreSQL/Neon connection has not been tested. Run its read-only preflight against the actual Neon target and review the counts before deciding whether to approve an import. No migration or deployment has been run, and no paid service has been selected.

## Screenshots

No screenshots are included in this repository.
