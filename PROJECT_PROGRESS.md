# FinTrack Progress

## Stage 1 - Project Setup

- [x] Created the modular Flask project scaffold.
- [x] Added environment-based configuration.
- [x] Added dependency manifest and environment example.
- [x] Added a minimal home route and template.
- [x] Create database models and SQLite setup (Stage 2).

## Stage 2 - Database

- [x] Added User, Category, Transaction, and Budget models.
- [x] Configured SQLite through Flask-SQLAlchemy.
- [x] Added shared default category seeding.
- [x] Added CRUD coverage for all models.
- [x] Add authentication and user registration (Stage 3).

## Stage 3 - Authentication and Security

- [x] Added registration with server-side validation and password hashing.
- [x] Added email login, remember-me sessions, logout, and safe redirects.
- [x] Enabled CSRF protection and secure development session settings.
- [x] Protected the dashboard route with Flask-Login.
- [x] Added user-specific default category creation.
- [x] Added authentication, duplicate-account, and ownership-isolation tests.
- [x] Add responsive application layout and dashboard placeholder (Stage 4).

## Stage 4 - Frontend Foundation

- [x] Added reusable authenticated layout with desktop sidebar and mobile menu.
- [x] Added top navigation, account identity, flash messages, and CSRF logout.
- [x] Added shared design tokens and responsive authentication styling.
- [x] Added a dashboard placeholder with clearly labeled unavailable values.
- [x] Added temporary navigation labels for budgets, reports, and settings.
- [x] Added layout, static asset, and authentication regression coverage.
- [x] Add complete transaction management (Stage 5).
- [x] Add real dashboard calculations and summaries (Stage 6).

## Stage 5 - Transaction Management

- [x] Added income and expense creation with amount, category, description, date, and payment method validation.
- [x] Added user-owned transaction listing, editing, and CSRF-protected deletion.
- [x] Added combined description, type, category, date-range, and sorting filters.
- [x] Added responsive desktop table and mobile transaction cards.
- [x] Enforced transaction ownership and category owner/type checks on the server.
- [x] Added confirmation before deletion and switched the sidebar Transactions link to the live page.
- [x] Added tests for CRUD, filters, sorting, invalid data, CSRF, and cross-user access.
- [x] Add dashboard calculations and analytics (Stage 6).
- [x] Add budgets, reports, exports, and settings (Stages 7-9).
- [ ] Complete final testing and documentation (Stage 10).

### Stage 5 files

- Modified: `forms.py`, `routes/transactions.py`, `templates/base.html`,
  `templates/dashboard.html`, `static/css/style.css`, `static/js/main.js`,
  `requirements.txt`, and this progress file.
- Added: `templates/transactions.html`, `templates/add_transaction.html`,
  `templates/edit_transaction.html`, `templates/_transaction_form.html`, and
  `tests/test_transactions.py`.

### Verification

- `python -m unittest discover -s tests -v`: 21 tests passed.
- Python compilation and `node --check static\js\main.js` passed.
- Flask route discovery confirmed the transaction list, add, edit, delete, and
  ownership-checked detail routes.
- Temporary browser verification confirmed category switching, responsive
  transaction cards/table, add flow, and delete confirmation.
- Stage 5 did not implement dashboard calculations, budgets, analytics, or exports.

## Stage 6 - Real Dashboard and Financial Calculations

- [x] Replaced financial placeholders with all-time income, expenses, and balance totals through today.
- [x] Added current-month, previous-month, and current-year-to-date totals based on transaction dates.
- [x] Added current-month transaction count, recent eight transactions, and category expense totals.
- [x] Added highest spending category and current-month overall budget remaining once Stage 7 budgets were implemented.
- [x] Scoped aggregate, recent-transaction, and category queries to the authenticated user.
- [x] Excluded future-dated transactions from totals and recent activity.
- [x] Added tests for empty, income-only, expense-only, mixed, monthly/yearly, category, isolation, edit, and delete scenarios.
- [x] Implement budgets and budget remaining (Stage 7).
- [x] Add reports and analytics (Stage 8).
- [x] Add exports and settings (Stage 9).
- [ ] Complete final testing and documentation (Stage 10).

### Stage 6 files

- Added: `services/calculations.py` and `tests/test_dashboard.py`.
- Modified: `routes/dashboard.py`, `templates/dashboard.html`,
  `static/css/style.css`, `tests/test_auth.py`, and this progress file.

### Stage 6 verification

- `python -m unittest discover -s tests -v`: 28 tests passed.
- Dashboard tests cover January year rollover and future-dated entries.
- Python syntax diagnostics and application tests passed.

## Stage 7 - Budget Management and Spending Alerts

- [x] Added creation, editing, deletion, and month-based viewing for overall and category expense budgets.
- [x] Enforced authenticated ownership, positive amounts, expense-category ownership/type, and duplicate prevention.
- [x] Added the SQLite partial unique index required to prevent duplicate overall budgets with nullable categories.
- [x] Calculated actual spending, remaining amounts, percentages, and all four budget statuses for the selected month.
- [x] Kept overall spending independent from category budget amounts and excluded income, other users, and transactions outside the selected month.
- [x] Added status-change flash alerts that do not repeat on refresh.
- [x] Added responsive budget cards, progress indicators, warnings, navigation, and dashboard links.
- [x] Replaced the dashboard's budget placeholder with remaining funds from the current month's overall budget.
- [x] Added tests for CRUD, thresholds, selected months, duplicate budgets, validation, ownership, CSRF, alert deduplication, and dashboard remaining-balance behavior.

### Stage 7 files

- Added: `routes/budgets.py`, `services/budgets.py`, `templates/budgets.html`,
  `templates/budget_form.html`, and `tests/test_budgets.py`.
- Modified: `app.py`, `forms.py`, `models/budget.py`, `services/calculations.py`,
  `templates/base.html`, `templates/dashboard.html`, `static/css/style.css`,
  `tests/test_dashboard.py`, and this progress file.

### Stage 7 verification

- `python -m unittest discover -s tests -v`: 39 tests passed.
- Python compilation and `node --check static\js\main.js` passed.
- Flask route discovery confirmed authenticated budget list/create/edit/delete routes.

## Stage 8 - Reports, Analytics, and Smart Financial Insights

- [x] Added weekly, monthly, yearly, and validated custom date-range reports.
- [x] Added income, expenses, net savings, savings percentage, transaction count, and average daily expenses.
- [x] Added user-scoped SQLAlchemy aggregates and category summaries with future dates excluded.
- [x] Added four responsive Chart.js visualizations using locally hosted Chart.js 4.4.7.
- [x] Added rule-based current-month insights for spending categories, same-period comparisons, category budgets, cash flow, savings, and expense concentration.
- [x] Omitted unsupported comparisons when prior-period data is absent and provided empty states when records are missing.
- [x] Added Reports navigation, mobile custom-range controls, and responsive report cards and charts.
- [x] Added tests for date ranges, totals, savings, charts, insights, validation, and user isolation.

### Stage 8 files

- Added: `routes/reports.py`, `services/reports.py`, `templates/reports.html`,
  `static/js/reports.js`, `static/js/vendor/chart.umd.js`,
  `static/js/vendor/CHARTJS-LICENSE.md`, and `tests/test_reports.py`.
- Modified: `app.py`, `forms.py`, `templates/base.html`, `static/css/style.css`,
  and this progress file.

### Stage 8 verification

- `python -m unittest discover -s tests -v`: 48 tests passed.
- Python compilation and `node --check` passed for the shared and reports scripts.
- Flask route discovery confirmed the authenticated `/reports/` route.
- Browser verification initialized all four charts without page errors and confirmed the mobile layout had no horizontal overflow.

## Stage 9 - CSV/PDF Export and User Settings

- [x] Added authenticated CSV export with standard headers, UTF-8 output, current transaction filters, owner-only records, and spreadsheet-formula protection.
- [x] Added dynamic PDF reports with generation date, selected range, financial totals, category expenses, and income/expense transaction counts.
- [x] Kept PDF generation in memory and provided a readable empty-report state.
- [x] Added settings for account details, email, username, preferred currency, and password changes.
- [x] Verified current passwords before updates, hashed new passwords with Werkzeug, and rejected duplicate usernames and emails.
- [x] Added INR, USD, EUR, and GBP display formatting without converting or modifying stored transaction amounts.
- [x] Added CSV/PDF actions, Settings navigation, form messages, and the currency display-only explanation.
- [x] Added tests for exports, filters, ownership, empty PDFs, settings validation, password security, and currency persistence.

### Stage 9 files

- Added: `routes/settings.py`, `services/currency.py`, `services/pdf_reports.py`,
  `templates/settings.html`, and `tests/test_settings_exports.py`.
- Modified: `app.py`, `forms.py`, `routes/transactions.py`, `routes/reports.py`,
  `services/reports.py`, `templates/base.html`, `templates/dashboard.html`,
  `templates/transactions.html`, `templates/budgets.html`, `templates/reports.html`,
  `static/css/style.css`, `tests/test_auth.py`, `tests/test_dashboard.py`,
  `tests/test_reports.py`, and this progress file.
- ReportLab was already present in `requirements.txt`; no dependency changes were needed.

### Stage 9 verification

- `python -m unittest discover -s tests -v`: 58 tests passed.
- Python compilation, Pylance syntax checks, and JavaScript syntax checks passed.
- Flask route discovery confirmed authenticated CSV, PDF, and settings endpoints.
- Browser smoke testing confirmed the Settings page renders and a currency preference change updates dashboard display without changing stored amounts or causing mobile overflow.

## Stage 10 - Final Development, Roles, and Deployment Preparation

- [x] Replaced public email registration/login with username registration and FinTrack User ID/password login; preserved old email values in a nullable, unused compatibility column.
- [x] Added cryptographically random `FT-XXXXXXXX` public IDs, database uniqueness, collision retries, and ID display after registration/login and in account/admin pages.
- [x] Added User/Admin roles, active status, a partial unique Admin index, Admin-only CLI initialization/recovery, and server-side Admin authorization.
- [x] Added aggregate-only Admin user management, search, active/inactive status, database health, and aggregate transaction counts; account actions require the Admin password and are logged without financial details.
- [x] Added password-confirmed User self-deletion and Admin activation/deactivation/deletion actions.
- [x] Added Light, Dark, and System theme preferences with CSS variables, system preference support, and theme-aware Chart.js labels/axes.
- [x] Added accessible password visibility buttons to password fields without clearing their values.
- [x] Added five-attempt per-IP login throttling for a five-minute window.
- [x] Required a strong environment-provided `SECRET_KEY`; session and remember cookies now default to `Secure`.
- [x] Added a timestamped, integrity-checked backup and a SQLite migration command that preserves existing users and finance records while adding roles, public IDs, active state, and themes.
- [x] Updated the dependency manifest, environment example, ignore rules, README, and final report. Removed the email validation dependency.
- [x] Evaluated current free hosting limits and documented why ephemeral free storage is unsuitable for durable financial data.
- [x] Complete final testing and documentation; record the remaining owner-controlled setup separately.
- [ ] Initialize the single Admin account after the project owner chooses credentials; no credentials were requested or hardcoded.
- [ ] Review Git state and publish only after Git is available, a repository URL is provided, and the owner explicitly approves.
- [ ] Deploy only after selecting durable hosting and receiving explicit approval.

### Stage 10 files

- Added: `routes/admin.py`, `templates/admin/dashboard.html`, `cli.py`,
  `migrations.py`, `services/login_limits.py`, `wsgi.py`,
  `tests/test_stage10.py`, `README.md`, and `FINAL_PROJECT_REPORT.md`.
- Modified: `app.py`, `config.py`, `forms.py`, `models/user.py`,
  `models/__init__.py`, `models/budget.py`, `routes/auth.py`,
  `routes/settings.py`, `routes/reports.py`, `templates/base.html`,
  `templates/auth/login.html`, `templates/auth/register.html`,
  `templates/settings.html`, `static/css/style.css`, `static/js/main.js`,
  `static/js/reports.js`, `tests/test_auth.py`,
  `tests/test_settings_exports.py`, `requirements.txt`, `.env.example`,
  `.gitignore`, and this progress file.
- Removed the email field from public account forms and removed
  `email-validator` from `requirements.txt`. Existing stored email values are
  preserved but no longer used for login or displayed in the UI.
- No SMTP, newsletter, or dummy financial-record features were found. Existing
  default categories were preserved.
- Backups created before modifying the existing SQLite schema:
  `instance/fintrack.pre-stage10-20261123-150313.db` and
  `instance/fintrack.pre-migration-20261123-150952.db`.

### Stage 10 verification

- Full test suite: `python -m unittest discover -s tests -v` — 68 tests passed.
- `python -m compileall -q app.py config.py cli.py migrations.py forms.py extensions.py models routes services tests wsgi.py` passed.
- `node --check static\js\main.js` and `node --check static\js\reports.js` passed; `python -m pip check` reported no broken requirements.
- Flask route discovery listed all authentication, Admin, budget, dashboard, report/export, settings, and transaction endpoints.
- Production defaults were checked directly: session and remember cookies both use `Secure=True`; tests explicitly set `SESSION_COOKIE_SECURE=0` for local HTTP.
- The final test run exposed an Admin-template CSRF field rendering error; the template now emits the Flask-WTF CSRF token correctly, and the full suite passes.
- Read-only checks of `instance/fintrack.db` reported `integrity_check=ok`, zero foreign-key violations, 12 categories, and no user/Admin rows; both migration backups are present.
- Migration test preserved the user, category, transaction, and budget rows and passed `PRAGMA foreign_key_check`.
- Targeted tests cover User ID login, collision retry, no public email/role assignment, inactive accounts, rate limiting, Admin CLI uniqueness, Admin 403 behavior, password-confirmed account operations, and role isolation.
- Browser smoke tests confirmed registration and User ID login, password visibility toggle without clearing the field, persisted dark/system themes, four rendered charts with dark-theme colors, the Admin aggregate dashboard, and a 375px layout without page-level horizontal overflow.
- `SECRET_KEY` and Secure-cookie defaults were verified directly; Python compilation and JavaScript syntax checks passed.
- The isolated browser-test database was removed after testing. The migrated project database and both timestamped migration backups remain in `instance/`.
- Security review findings: the public fallback key and insecure default cookies were fixed. No penetration test was performed.

### Stage 10 remaining limitations and approvals at that time

- The local database currently has no Admin account. Run `python -m flask --app app initialize-admin` with `SECRET_KEY` configured to create it.
- The Git executable is unavailable and the workspace has no `.git` directory; branch, remote, history, and staged-diff checks could not be completed. No commit or push was made.
- No GitHub URL was supplied and no repository was published.
- No deployment was performed. SQLite-to-PostgreSQL data transfer is not implemented. See `README.md` and `FINAL_PROJECT_REPORT.md` for current hosting constraints.

## Migration and quality audit follow-up

This update supersedes the earlier testing, Git, and database-transfer status
above:

- Added the SQLite-to-PostgreSQL importer for verified backups, including
  `contact_messages`, with source integrity/schema checks, target schema and
  emptiness checks, transactional copying, row-count validation, and duplicate
  import protection.
- Moved the Stage 10 foreign-key check before commit; a detected violation now
  rolls the migration back and leaves the verified backup intact.
- Added temporary-database tests for importer and migration edge cases,
  including invalid sources, source changes, populated targets, duplicate
  imports, duplicate usernames, invalid roles, multiple Admins, and orphaned
  foreign keys.
- Added [MIGRATIONS.md](./MIGRATIONS.md) with backup, preflight, execution, and
  validation procedures. The PostgreSQL importer has not been tested against a
  PostgreSQL server; no live migration or production import was performed.
- Current test run: **91 tests passed** with `DATABASE_URL=sqlite:///:memory:`.
  Python compilation, JavaScript syntax checks, `pip check`, route discovery,
  Pylance syntax checks, and `git diff --check` also passed.
- Repository state: local `main` is one commit ahead and zero behind
  `origin/main`. The worktree contains uncommitted changes; no files were
  staged, committed, or pushed.
- SHA-256 hashes for all six local SQLite database files match the audit
  baseline. No application database was used for testing, and no live
  migration or database write was performed.
