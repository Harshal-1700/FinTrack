import sqlite3
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path

from flask import current_app
from sqlalchemy.engine import Engine

from models.user import generate_public_user_id


_REQUIRED_COLUMNS = {
    "public_user_id",
    "username",
    "email",
    "password_hash",
    "role",
    "is_active",
    "currency_preference",
    "theme_preference",
    "date_format",
    "created_at",
    "updated_at",
}


def _database_path(engine: Engine) -> Path | None:
    if engine.dialect.name != "sqlite" or engine.url.database in {None, ":memory:"}:
        return None
    path = Path(engine.url.database)
    if not path.is_absolute():
        path = Path(current_app.instance_path) / path
    return path.resolve()


def _backup_database(path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = path.with_name(f"{path.stem}.pre-migration-{timestamp}{path.suffix}")
    counter = 1
    while backup_path.exists():
        backup_path = path.with_name(
            f"{path.stem}.pre-migration-{timestamp}-{counter}{path.suffix}"
        )
        counter += 1
    with closing(sqlite3.connect(path)) as source, closing(
        sqlite3.connect(backup_path)
    ) as backup:
        source.backup(backup)
    with closing(sqlite3.connect(backup_path)) as backup:
        result = backup.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        backup_path.unlink(missing_ok=True)
        raise RuntimeError(f"Database backup integrity check failed: {result}")
    return backup_path


def migrate_stage10_users(engine: Engine) -> Path | None:
    path = _database_path(engine)
    if path is None:
        raise RuntimeError("Stage 10 migration currently supports file-based SQLite only.")
    if not path.is_file():
        raise RuntimeError(f"SQLite database does not exist: {path}")

    with closing(sqlite3.connect(path)) as connection:
        table_exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()
        if not table_exists:
            return None
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(users)")
        }
        if _REQUIRED_COLUMNS.issubset(columns):
            return None

    backup_path = _backup_database(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=OFF")
        try:
            connection.execute("BEGIN IMMEDIATE")
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            existing_users = connection.execute("SELECT * FROM users").fetchall()
            admin_count = sum(
                row["role"] == "admin" for row in existing_users
            ) if "role" in columns else 0
            if admin_count > 1:
                raise RuntimeError(
                    "Migration stopped: multiple Admin accounts already exist."
                )

            connection.execute(
                """
                CREATE TABLE users_stage10 (
                    id INTEGER NOT NULL PRIMARY KEY,
                    public_user_id VARCHAR(11) NOT NULL UNIQUE,
                    username VARCHAR(80) NOT NULL UNIQUE,
                    email VARCHAR(255) UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(10) NOT NULL DEFAULT 'user'
                        CHECK (role IN ('admin', 'user')),
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    currency_preference VARCHAR(3) NOT NULL DEFAULT 'INR',
                    theme_preference VARCHAR(10) NOT NULL DEFAULT 'system'
                        CHECK (theme_preference IN ('light', 'dark', 'system')),
                    date_format VARCHAR(32) NOT NULL DEFAULT 'DD/MM/YYYY',
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
            assigned_ids: set[str] = set()
            assigned_names: set[str] = set()
            reserved_ids = {
                row["public_user_id"]
                for row in existing_users
                if "public_user_id" in columns
                and re.fullmatch(r"FT-[A-Z0-9]{8}", row["public_user_id"] or "")
            }
            for row in existing_users:
                row_data = dict(row)
                user_id = row_data["id"]
                public_user_id = row_data.get("public_user_id")
                if (
                    not public_user_id
                    or not re.fullmatch(r"FT-[A-Z0-9]{8}", public_user_id)
                    or public_user_id in assigned_ids
                ):
                    public_user_id = generate_public_user_id()
                    while public_user_id in assigned_ids or public_user_id in reserved_ids:
                        public_user_id = generate_public_user_id()
                assigned_ids.add(public_user_id)

                username = (row_data.get("username") or "").strip()
                if not username:
                    username = f"user_{user_id}"
                if username.lower() in assigned_names:
                    raise RuntimeError(
                        f"Migration stopped: duplicate username for user {user_id}."
                    )
                assigned_names.add(username.lower())

                role = row_data.get("role", "user") or "user"
                if role not in {"admin", "user"}:
                    raise RuntimeError(
                        f"Migration stopped: invalid role for user {user_id}."
                    )
                currency = row_data.get("currency_preference") or row_data.get("currency") or "INR"
                theme = row_data.get("theme_preference") or "system"
                if theme not in {"light", "dark", "system"}:
                    theme = "system"
                created_at = row_data.get("created_at") or datetime.now().isoformat()
                updated_at = row_data.get("updated_at") or created_at
                connection.execute(
                    """
                    INSERT INTO users_stage10 (
                        id, public_user_id, username, email, password_hash,
                        role, is_active, currency_preference, theme_preference,
                        date_format, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        public_user_id,
                        username,
                        row_data.get("email") or None,
                        row_data["password_hash"],
                        role,
                        row_data.get("is_active", 1),
                        currency,
                        theme,
                        row_data.get("date_format") or "DD/MM/YYYY",
                        created_at,
                        updated_at,
                    ),
                )
            connection.execute("DROP TABLE users")
            connection.execute("ALTER TABLE users_stage10 RENAME TO users")
            connection.execute(
                "CREATE UNIQUE INDEX uq_single_admin ON users(role) WHERE role = 'admin'"
            )
            connection.execute("CREATE INDEX ix_users_username ON users(username)")
            connection.execute("CREATE INDEX ix_users_public_user_id ON users(public_user_id)")
            connection.execute("CREATE INDEX ix_users_email ON users(email)")
            violations = connection.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(
                    "Migration stopped before commit: foreign-key violations were found."
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.execute("PRAGMA foreign_keys=ON")
    return backup_path
