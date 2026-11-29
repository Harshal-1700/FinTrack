# Database migrations and SQLite-to-PostgreSQL imports

This guide covers the Stage 10 SQLite user-table migration and the explicit
SQLite-backup-to-PostgreSQL importer. FinTrack does not use Alembic or another
general-purpose schema migration framework. `db.create_all()` creates missing
tables; it does not upgrade the columns or constraints of existing tables.

## Safety requirements

- Stop the application and any other process that writes to the database before
  creating a backup or running a migration.
- Make a separate, verified backup before every database-changing operation.
  Keep the original and backup unchanged until the migrated database has been
  independently checked.
- Use a new backup filename. Do not overwrite or delete an earlier backup.
- Never test against a production database. Use the isolated test command below
  or a disposable SQLite/PostgreSQL database.
- FinTrack's current local SQLite database may already have the Stage 10 user
  schema. Inspect it before deciding whether a migration is needed.

## Stage 10 SQLite user migration

The `migrate-stage10` command rebuilds the legacy `users` table to add or
normalize the Stage 10 fields and indexes. It preserves user IDs, password
hashes, valid FinTrack IDs, usernames, email values, roles, active status, and
timestamps. It generates IDs where the legacy ID is absent or invalid, uses
`user_<id>` for a blank username, and supplies defaults for missing preferences.
It stops on duplicate usernames, multiple Admin accounts, invalid roles, or
foreign-key violations.

The migration creates a timestamped backup beside the SQLite database and
checks the backup's SQLite integrity before rebuilding the table. The rebuild
and foreign-key validation are transactional: a failure before commit rolls
back the schema change and leaves the backup in place. If the required Stage 10
columns already exist, the migration function returns without making a backup.

Before using the CLI, make an independent backup and verify that it is readable.
The Flask CLI imports `app.py`; normal app initialization calls `db.create_all()`
and seeds missing default categories before the command runs. Consequently, the
CLI is not a read-only schema-inspection command, even when the user migration
itself is unnecessary.

For the default Windows database path, stop the application and run this
PowerShell backup procedure from the repository root. It chooses a new
timestamped filename, refuses to overwrite an existing file, uses SQLite's
backup API, and verifies integrity and foreign keys:

```powershell
$source = (Resolve-Path .\instance\fintrack.db).Path
$backup = Join-Path (Get-Location) (
    "instance\fintrack.pre-migration-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".db"
)
if (Test-Path $backup) { throw "Backup already exists: $backup" }
$env:FINTRACK_SOURCE_PATH = $source
$env:FINTRACK_BACKUP_PATH = $backup
@'
import os
import sqlite3
from pathlib import Path
from urllib.parse import quote

def readonly_connection(path):
    uri = f"file:{quote(Path(path).resolve().as_posix(), safe='/:')}?mode=ro"
    return sqlite3.connect(uri, uri=True)

source = readonly_connection(os.environ["FINTRACK_SOURCE_PATH"])
destination = sqlite3.connect(os.environ["FINTRACK_BACKUP_PATH"])
try:
    source.backup(destination)
finally:
    destination.close()
    source.close()

backup = readonly_connection(os.environ["FINTRACK_BACKUP_PATH"])
try:
    integrity = backup.execute("PRAGMA integrity_check").fetchone()[0]
    foreign_key_violations = backup.execute("PRAGMA foreign_key_check").fetchall()
finally:
    backup.close()
if integrity != "ok" or foreign_key_violations:
    raise SystemExit("Backup verification failed; preserve it and investigate.")
print("Backup integrity and foreign keys verified.")
'@ | python -
if ($LASTEXITCODE -ne 0) { throw "SQLite backup verification failed." }
Remove-Item Env:FINTRACK_SOURCE_PATH, Env:FINTRACK_BACKUP_PATH
```

If verification fails, preserve the file for investigation and do not use it as
a migration source. The generated filename is also the independent backup to
retain; the migration command creates its own separate backup.

With the application stopped, a strong `SECRET_KEY` configured privately in
the local environment, and the intended SQLite `DATABASE_URL` selected, run:

```powershell
python -m flask --app app migrate-stage10
```

The command reports either that the user schema is already migrated or the
path to the verified backup it created. It does not migrate a PostgreSQL
database; this Stage 10 migration supports file-based SQLite only.

After a migration, verify the live SQLite database and the backup separately:

```sql
PRAGMA integrity_check;
PRAGMA foreign_key_check;
PRAGMA table_info(users);
```

The integrity check must return `ok`, the foreign-key check must return no
rows, and `users` must contain the expected Stage 10 columns. Compare row
counts for `users`, `categories`, `transactions`, `budgets`, and
`contact_messages` with the pre-migration backup. Keep the backup until the
application and its records have been checked.

## Preparing a SQLite source backup

The PostgreSQL importer refuses the primary `instance/fintrack.db`; it accepts
a separate backup file only. Stop all application writers, create a new backup
with SQLite's online backup API (for example, Python's
`sqlite3.Connection.backup()`), and do not overwrite an existing backup.
Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check` against that backup
before using it.

The source must match the current five-table FinTrack schema exactly:
`users`, `categories`, `transactions`, `budgets`, and `contact_messages`.
Its columns must match the current models, its SQLite integrity and foreign
keys must pass, and it may contain at most one Admin account. A backup from
before contact submissions were introduced will be rejected; do not edit the
backup merely to make it pass.

## SQLite-to-PostgreSQL importer

The importer reads the SQLite source in read-only mode. It checks source
integrity, foreign keys, table and column sets, and row counts. It validates
the target FinTrack schema when present, refuses partial FinTrack schemas,
non-empty FinTrack tables, and repeated imports of the same source hash, and
records a successful source hash in `fintrack_data_imports`.

Configure `DATABASE_URL` privately as a PostgreSQL connection URL before
running the importer. Do not paste credentials into commands, documentation,
logs, or support requests. The importer does not print the URL. Do not start
the FinTrack application against the target as a substitute for preflight:
application startup may create tables and seed categories.

First run the read-only preflight:

```powershell
python migrate_sqlite_to_postgres.py --source .\instance\fintrack.pre-migration-YYYYMMDD-HHMMSS.db
```

Replace the example filename with the exact verified backup path. Review the
printed source row counts and target status. Preflight makes no target schema
or data changes. The target must have either no FinTrack tables
or the complete, empty FinTrack schema with matching columns, types, keys,
constraints, indexes, and PostgreSQL sequences. Use a dedicated target
database; do not point this command at a live or otherwise populated FinTrack
database.

Only after reviewing the preflight and confirming that the target is disposable
or specifically designated for this import, run the explicit execution form:

```powershell
python migrate_sqlite_to_postgres.py --source .\instance\fintrack.pre-migration-YYYYMMDD-HHMMSS.db --execute --confirm-import
```

Both `--execute` and `--confirm-import` are required. The import creates the
FinTrack schema if needed, copies all five tables in dependency order, checks
that the source file did not change, compares destination and source row
counts, synchronizes PostgreSQL ID sequences, and writes the import record.
These operations are performed in one target transaction; an error rolls back
the target changes. A successful run prints `Import committed and verified.`

Afterward, independently compare the five table counts with the preflight
output with this read-only query on the PostgreSQL target:

```sql
SELECT 'users' AS table_name, COUNT(*) FROM users
UNION ALL SELECT 'categories', COUNT(*) FROM categories
UNION ALL SELECT 'transactions', COUNT(*) FROM transactions
UNION ALL SELECT 'budgets', COUNT(*) FROM budgets
UNION ALL SELECT 'contact_messages', COUNT(*) FROM contact_messages;
```

Also check application behavior against the imported database. Keep the SQLite
source backup unchanged. Do not run a second import to validate the first; the
importer intentionally rejects the same source hash.

## Validation status and limitations

The importer has automated tests using temporary SQLite source and target
databases, including record preservation, relationships, contact messages,
row counts, invalid sources, source changes, populated targets, duplicate
imports, and rollback. The PostgreSQL execution path has **not** been
integration-tested against a PostgreSQL server, and no production import or
live migration is authorized by this guide. Before relying on it for important
data, validate it against a disposable PostgreSQL instance and test a restore
procedure.

The importer transfers data; it is not a recurring synchronization tool, a
backup system, or a rollback mechanism. Preserve the source backup and target
backup according to the operator's retention policy.
