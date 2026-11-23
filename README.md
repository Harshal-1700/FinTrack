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

For local HTTP development, set `SESSION_COOKIE_SECURE=0` in `.env`; browsers do not send Secure cookies over plain HTTP. For HTTPS production, leave it unset or set it to `1`.

## Database setup

New databases are created by the application. For an existing pre-Stage-10 SQLite database, first configure `SECRET_KEY`, then run:

```powershell
python -m flask --app app migrate-stage10
```

The migration creates and integrity-checks a timestamped backup next to the SQLite file before changing the user table. It preserves existing user IDs, email values (as legacy, unused data), transactions, categories, and budgets while adding FinTrack User IDs, roles, active status, and theme preferences. The command supports file-based SQLite only. It does not migrate SQLite data to PostgreSQL.

The application's local database and migration backups are under `instance/` and are excluded from Git.

## Create the Admin account

After setting up or migrating the database, create the single Admin from a trusted local terminal:

```powershell
python -m flask --app app initialize-admin
```

Choose a username when prompted, then enter and confirm the password at the hidden prompt. Save the FinTrack User ID printed by the command. A database constraint and the CLI both prevent a second Admin.

For local console recovery if the Admin password is lost:

```powershell
python -m flask --app app recover-admin-password
```

This command requires trusted access to the project and database.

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

No deployment has been performed. A WSGI entry point is available as `wsgi:app`; the build command is `pip install -r requirements.txt`. A Waitress start command for an HTTPS-terminating host is:

```sh
waitress-serve --host=0.0.0.0 --port="$PORT" wsgi:app
```

Set `SECRET_KEY` to a new random value, `FLASK_DEBUG=0`, `SESSION_COOKIE_SECURE=1`, and a durable `DATABASE_URL` in the provider's secret environment settings. Never commit production credentials.

### Hosting and data durability

Render's current [free-plan documentation](https://render.com/docs/free) says free web services use an ephemeral filesystem and free Postgres expires 30 days after creation. Its [persistent disks](https://render.com/docs/disks) are available only on paid services. Therefore, a Render free deployment is suitable only for a disposable demo, not durable financial data. Do not point FinTrack's SQLite database at Render's ephemeral filesystem.

PythonAnywhere currently lists a no-cost Beginner account with one web app, two consoles, and restricted outbound access on its [pricing page](https://www.pythonanywhere.com/pricing/). Confirm its current storage, database persistence, and account limits directly before considering it for personal financial records.

The application accepts PostgreSQL URLs using the included Psycopg driver, but SQLite-to-PostgreSQL data transfer has not been implemented or verified. Do not change `DATABASE_URL` to PostgreSQL for an existing installation until a separately backed-up and tested data migration is prepared. No paid service has been selected, and deployment awaits explicit approval.

## GitHub publishing

Git publishing has not been performed. This workspace currently has no `.git` directory and the `git` executable is unavailable. The project is prepared with a `.gitignore`, but Git history, remotes, and staged files cannot be reviewed until a Git repository and Git installation are available. The repository URL has not been provided. No files have been pushed.

## Screenshots

No screenshots are included in this repository.
