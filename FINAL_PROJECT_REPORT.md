# FinTrack - Final Development Report

## 1. Project overview

FinTrack is a Flask application for personal income and expense tracking, budgets, reports, exports, and account preferences. Stage 10 adds public FinTrack User IDs, Admin/User roles, account controls, theme preferences, a safe SQLite schema migration, and deployment documentation.

## 2. Implemented features

- Username/password registration; login by permanent FinTrack User ID.
- Admin and User roles, with no public Admin registration.
- User-scoped transactions, budgets, dashboard calculations, reports, insights, CSV exports, and PDF exports.
- Account username, password, currency, and theme settings; confirmed self-deletion for normal Users.
- Light, dark, and system theme options, including CSS-token based chart colors.
- User activation/deactivation and deletion through a password-confirmed Admin interface.
- Aggregate-only Admin statistics and database health display; no transaction descriptions or per-user budgets/reports are displayed.
- Password visibility controls and process-local login rate limiting.

## 3. Technology stack

Python, Flask, Flask-Login, Flask-WTF, Flask-SQLAlchemy/SQLAlchemy, SQLite,
ReportLab, Chart.js, Waitress, and Psycopg. An explicit SQLite-backup to
PostgreSQL importer is included, but its PostgreSQL execution path has not been
integration-tested.

## 4. Database architecture

The `users` table now includes an internal primary key, unique public FinTrack User ID, username, optional legacy email column, password hash, role, active status, currency/theme preferences, and timestamps. Transactions, categories, and budgets retain their ownership relationships.

The migration command creates and verifies a database backup before rebuilding the SQLite users table. A temporary legacy database containing a user, category, transaction, and budget was migrated successfully; row counts and foreign-key checks passed. The existing `instance/fintrack.db` was backed up before migration and migrated without resetting its 12 category rows. At migration time it had no user, transaction, or budget rows.

The SQLite-to-PostgreSQL importer includes `contact_messages` alongside users,
categories, transactions, and budgets. It validates the source, target schema,
row counts, and import hash; tests use temporary SQLite databases. No live
database migration or PostgreSQL integration test has been performed. See
[MIGRATIONS.md](./MIGRATIONS.md) for its scope and safe operating procedure.

## 5. Admin/User role system

Public registration always creates a User. The one-time `flask initialize-admin` CLI command prompts for a username and hidden password; a partial unique database index prevents a second Admin. Admin operations require the Admin's current password and are logged without passwords or financial descriptions.

The current local database has **zero Admin accounts**. Admin setup was intentionally not run because no Admin username/password was supplied. Run the CLI command locally to create the account before using the Admin dashboard.

## 6. Unique FinTrack User ID system

IDs use the `FT-XXXXXXXX` format and cryptographic randomness. A database uniqueness constraint and collision retry protect registration and CLI initialization. IDs are shown after registration/login, in Settings, and in Admin user listings. Internal user primary keys are not presented as public IDs.

## 7. Authentication and security

- Passwords use Werkzeug password hashes; password changes verify the current password.
- Missing or short `SECRET_KEY` configuration now stops startup.
- Session and remember cookies default to `Secure`; local HTTP development must explicitly set `SESSION_COOKIE_SECURE=0`.
- CSRF protection remains enabled.
- Inactive accounts cannot authenticate or remain authenticated.
- Admin routes return HTTP 403 to normal Users.
- The Admin dashboard uses aggregate transaction counts and does not display transaction descriptions.
- Login failures are limited to five per IP address per five-minute window in the current process.

### Security review findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | config.py | 9 | Public fallback SECRET_KEY allowed forged sessions and CSRF tokens | 10/10 |
| 2 | 🟡 MEDIUM | config.py | 20-22 | Session and remember cookies defaulted to Secure=False | 9/10 |

Both findings were fixed: no fallback signing key is accepted, and cookies default to Secure. The review also recommended production debug-mode checks, avoiding distinguishable account-registration errors, and shared throttling for multi-worker hosting. These are not represented as confirmed vulnerabilities; login, registration, and contact throttles are process-local and should use shared storage before scaling to multiple workers.

## 8. Theme implementation

Theme preference is stored per account. Light, dark, and system modes are applied through a body theme attribute and CSS variables. Report charts read the current theme variables. Password visibility buttons are keyboard-accessible and do not clear field values.

## 9. Features removed or retained during cleanup

- Removed email from registration, login, and Settings; removed the `email-validator` dependency.
- Existing email values are retained in a nullable, unused database column to avoid discarding account data during migration.
- No SMTP configuration, email delivery, newsletter subscription, or dummy financial records were found in the inspected project/database. The existing 12 default categories were retained.

## 10. Testing results

The full test suite is intended to be run with an ephemeral `SECRET_KEY` and `SESSION_COOKIE_SECURE=0` for the local HTTP test client:

```powershell
$env:SECRET_KEY = "test-only-secret-key-value-at-least-32-characters"
$env:DATABASE_URL = "sqlite:///:memory:"
$env:SESSION_COOKIE_SECURE = "0"
python -m unittest discover -s tests -v
```

Audit run: **91 tests passed** with the in-memory database override. Python compilation, `node --check` for both JavaScript files, Flask route discovery, Pylance syntax checks, `git diff --check`, and `pip check` also passed. SHA-256 hashes for all six local SQLite database files matched the audit baseline. No PostgreSQL server was used, and no live database migration or write was performed. The app's production defaults were verified to set both session and remember cookies to `Secure=True`; the test run explicitly used `SESSION_COOKIE_SECURE=0` for local HTTP.

Tests cover transactions, budgets, dashboard calculations, reports, exports, settings, authentication, role management, login throttling, and migration. The final run caught an Admin template CSRF-field rendering error; it was corrected and the complete suite passed afterward. Browser checks confirmed registration and User ID login, password visibility, persisted themes, four rendered charts, Admin dashboard rendering, and no page-level horizontal overflow at 375px. Detailed results are recorded in `PROJECT_PROGRESS.md`.

## 11. Security audit results

The read-only security review found the two configuration issues listed above. Both were fixed and tested. Existing ownership tests, new Admin authorization tests, inactive-account tests, and CSRF tests passed. This is a code review and test pass, not a penetration test or external security certification.

## 12. Git state

The repository is on local `main` at `5819fe5d674ebc2bdc737233a6c386417376d37e`;
the fetched `origin/main` is `f7f0a0eaf0f9b5c21b015cc7ec728e0273ed2b70`. Local
`main` is one commit ahead and zero behind. The worktree contains pre-existing
uncommitted changes and audit changes. No files were staged, committed, or
pushed during this audit.

## 13. GitHub publishing status

The configured repository is `Harshal-1700/FinTrack`. No audit changes were
published; they remain in the local worktree. No commit or push was performed.

## 14. Deployment status

**No deployment performed.** `wsgi:app`, Waitress, PostgreSQL URL
normalization, production environment guidance, and hosting limitations are
documented. The importer requires isolated PostgreSQL integration testing and
a tested restore procedure before use with important or production data.

Do not switch an existing installation's `DATABASE_URL` until a separate,
backed-up, validated transfer is prepared.

## 15. Known limitations

- The Admin account must still be initialized by the project owner through the CLI.
- Login, registration, and contact throttling use in-process memory and are not shared across multiple server workers or restarts.
- The Stage 10 user-schema migration supports file-based SQLite only. The separate PostgreSQL importer has not been integration-tested against a PostgreSQL server.
- No deployment provider or production secrets have been selected.

## 16. Future improvements

- Use a shared rate-limit backend for multi-worker deployments.
- Integration-test the SQLite-to-PostgreSQL importer against a disposable PostgreSQL instance; rehearse backup restoration and validate record counts and ownership.
- Select a durable host and database, then test backups, restores, monitoring, and recovery before production use.
- Perform a deployment-specific security review after the hosting configuration is chosen.

## Final acceptance status

| # | Acceptance condition | Status |
|---|---|---|
| 1 | Existing features still work | COMPLETED - regression tests passed |
| 2 | Exactly one Admin exists | WAITING FOR USER APPROVAL - initialize Admin through the CLI |
| 3 | Multiple Users can register | COMPLETED - covered by registration tests |
| 4 | Users log in using unique FinTrack IDs | COMPLETED - covered by auth tests |
| 5 | Password visibility toggles work | COMPLETED - browser confirmed the field value remains after toggling |
| 6 | Light, Dark, and System themes work | COMPLETED - persistence and rendering rules implemented |
| 7 | User financial data is isolated | COMPLETED - ownership tests passed |
| 8 | Admin dashboard works | COMPLETED - CLI/Admin route tests passed |
| 9 | Security tests pass | COMPLETED - targeted tests pass; no penetration test performed |
| 10 | Migration preserves existing records | COMPLETED - backup, migration fixture, and foreign-key checks passed |
| 11 | GitHub publishing is prepared and verified if approved | WAITING FOR USER APPROVAL - URL not supplied; Git unavailable |
| 12 | Deployment is completed and verified if approved | WAITING FOR USER APPROVAL - no deployment authorized |
