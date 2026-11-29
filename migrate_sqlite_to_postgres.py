import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import (
    Boolean,
    Column,
    CheckConstraint,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    String,
    UniqueConstraint,
    BigInteger,
    SmallInteger,
    Table,
    Text,
    create_engine,
    inspect,
    func,
    select,
    text,
)
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from config import Config
from extensions import db
from models import Budget, Category, ContactMessage, Transaction, User


_MODELS = (User, Category, Transaction, Budget, ContactMessage)
_APP_TABLES = {model.__tablename__ for model in _MODELS}
_MIGRATION_TABLES = tuple(
    table
    for table in db.metadata.sorted_tables
    if table.name in _APP_TABLES
)
_IMPORT_LOG = Table(
    "fintrack_data_imports",
    MetaData(),
    Column("source_sha256", String(64), primary_key=True),
    Column("imported_at", DateTime(timezone=True), nullable=False),
    Column("row_counts", Text, nullable=False),
)
_BATCH_SIZE = 500


class MigrationError(Exception):
    pass


@dataclass(frozen=True)
class SourceSummary:
    path: Path
    sha256: str
    row_counts: dict[str, int]
    admin_count: int


def _source_uri(path: Path) -> str:
    return f"file:{quote(path.as_posix(), safe='/:')}?mode=ro"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_source(path: Path) -> SourceSummary:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise MigrationError("The SQLite source file does not exist.")
    primary_database = (
        Path(__file__).resolve().parent / "instance" / "fintrack.db"
    ).resolve()
    if path == primary_database:
        raise MigrationError(
            "Refusing to use the primary SQLite database; select a verified backup."
        )

    tables = _APP_TABLES
    try:
        with closing(sqlite3.connect(_source_uri(path), uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise MigrationError("The SQLite source failed its integrity check.")
            if connection.execute("PRAGMA foreign_key_check").fetchone():
                raise MigrationError(
                    "The SQLite source contains foreign-key violations."
                )

            source_tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            if source_tables != tables:
                raise MigrationError(
                    "The SQLite source tables do not match the current FinTrack models."
                )

            for table in _MIGRATION_TABLES:
                source_columns = {
                    row[1]
                    for row in connection.execute(
                        f'PRAGMA table_info("{table.name}")'
                    )
                }
                if source_columns != set(table.columns.keys()):
                    raise MigrationError(
                        f"The SQLite source schema for {table.name} does not match "
                        "the current FinTrack models."
                    )

            counts = {
                table.name: connection.execute(
                    f'SELECT COUNT(*) FROM "{table.name}"'
                ).fetchone()[0]
                for table in _MIGRATION_TABLES
            }
            admin_count = connection.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'admin'"
            ).fetchone()[0]
            if admin_count > 1:
                raise MigrationError(
                    "The SQLite source contains more than one Admin account."
                )
    except sqlite3.Error as error:
        raise MigrationError(
            "The SQLite source could not be read or validated."
        ) from error

    return SourceSummary(
        path=path,
        sha256=_file_sha256(path),
        row_counts=counts,
        admin_count=admin_count,
    )


def _assert_column_type(actual, expected, dialect_name: str) -> bool:
    if isinstance(expected, Boolean):
        return isinstance(actual, Boolean)
    if isinstance(expected, Integer):
        return (
            isinstance(actual, Integer)
            and not isinstance(actual, (BigInteger, SmallInteger))
        )
    if isinstance(expected, Numeric):
        return (
            isinstance(actual, Numeric)
            and actual.precision == expected.precision
            and actual.scale == expected.scale
        )
    if isinstance(expected, DateTime):
        return (
            isinstance(actual, DateTime)
            and (
                dialect_name == "sqlite"
                or actual.timezone == expected.timezone
            )
        )
    if isinstance(expected, Date):
        return isinstance(actual, Date)
    if isinstance(expected, String):
        return isinstance(actual, String) and actual.length == expected.length
    return isinstance(actual, type(expected))


def _normalize_index_predicate(value) -> str | None:
    if value is None:
        return None
    normalized = re.sub(r"\s+", "", str(value).lower())
    normalized = normalized.replace('"', "").replace("::text", "")
    while normalized.startswith("(") and normalized.endswith(")"):
        normalized = normalized[1:-1]
    return normalized


def _verify_table_schema(connection: Connection, table: Table) -> None:
    inspector = inspect(connection)
    actual_columns = {
        column["name"]: column
        for column in inspector.get_columns(table.name)
    }
    if set(actual_columns) != set(table.columns.keys()):
        raise MigrationError(
            f"Target table {table.name} has unexpected columns."
        )

    for column in table.columns:
        actual = actual_columns[column.name]
        if (
            not _assert_column_type(
                actual["type"],
                column.type,
                connection.dialect.name,
            )
            or actual["nullable"] != column.nullable
        ):
            raise MigrationError(
                f"Target column {table.name}.{column.name} does not match "
                "the FinTrack model."
            )

    expected_primary_key = tuple(column.name for column in table.primary_key.columns)
    actual_primary_key = tuple(
        inspector.get_pk_constraint(table.name).get("constrained_columns") or ()
    )
    if actual_primary_key != expected_primary_key:
        raise MigrationError(
            f"Target primary key for {table.name} does not match the FinTrack model."
        )

    expected_foreign_keys = {
        (
            tuple(column.name for column in constraint.columns),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
            (constraint.ondelete or "").upper(),
        )
        for constraint in table.foreign_key_constraints
    }
    actual_foreign_keys = {
        (
            tuple(key["constrained_columns"]),
            key["referred_table"],
            tuple(key["referred_columns"]),
            (key.get("options", {}).get("ondelete") or "").upper(),
        )
        for key in inspector.get_foreign_keys(table.name)
    }
    if actual_foreign_keys != expected_foreign_keys:
        raise MigrationError(
            f"Target foreign keys for {table.name} do not match the FinTrack model."
        )

    expected_checks = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    actual_checks = {
        constraint["name"]
        for constraint in inspector.get_check_constraints(table.name)
    }
    if not expected_checks.issubset(actual_checks):
        raise MigrationError(
            f"Target check constraints for {table.name} do not match the FinTrack model."
        )

    expected_unique_constraints = {
        frozenset(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    actual_unique_constraints = {
        frozenset(constraint["column_names"])
        for constraint in inspector.get_unique_constraints(table.name)
    }
    if expected_unique_constraints != actual_unique_constraints:
        raise MigrationError(
            f"Target unique constraints for {table.name} do not match the FinTrack model."
        )

    expected_indexes = {
        index.name: (
            tuple(column.name for column in index.columns),
            index.unique,
            _normalize_index_predicate(
                index.dialect_options[connection.dialect.name].get("where")
            ),
        )
        for index in table.indexes
    }
    actual_indexes = {
        index["name"]: (
            tuple(index["column_names"]),
            index["unique"],
            _normalize_index_predicate(
                index.get("dialect_options", {}).get(
                    f"{connection.dialect.name}_where"
                )
            ),
        )
        for index in inspector.get_indexes(table.name)
    }
    if any(
        actual_indexes.get(name) != definition
        for name, definition in expected_indexes.items()
    ):
        raise MigrationError(
            f"Target indexes for {table.name} do not match the FinTrack model."
        )

    if connection.dialect.name == "postgresql":
        for column in table.primary_key.columns:
            if column.autoincrement and isinstance(column.type, Integer):
                sequence = connection.scalar(
                    text(
                        "SELECT pg_get_serial_sequence(:table_name, :column_name)"
                    ),
                    {"table_name": table.name, "column_name": column.name},
                )
                if sequence is None:
                    raise MigrationError(
                        f"Target primary key {table.name}.{column.name} "
                        "has no PostgreSQL sequence."
                    )


def _target_has_schema(connection: Connection) -> bool:
    existing_tables = set(inspect(connection).get_table_names())
    present_app_tables = existing_tables & _APP_TABLES
    if present_app_tables and present_app_tables != _APP_TABLES:
        raise MigrationError(
            "The target has a partial FinTrack schema; refusing to alter it."
        )

    if present_app_tables:
        for table in _MIGRATION_TABLES:
            _verify_table_schema(connection, table)
    return bool(present_app_tables)


def _check_import_log(connection: Connection, source_sha256: str) -> None:
    if _IMPORT_LOG.name not in inspect(connection).get_table_names():
        return
    if connection.execute(
        select(_IMPORT_LOG.c.source_sha256).where(
            _IMPORT_LOG.c.source_sha256 == source_sha256
        )
    ).first():
        raise MigrationError(
            "This exact SQLite backup has already been imported into the target."
        )


def _assert_target_empty(
    connection: Connection,
    source_sha256: str,
) -> bool:
    has_schema = _target_has_schema(connection)
    _check_import_log(connection, source_sha256)
    if has_schema:
        populated = [
            table.name
            for table in _MIGRATION_TABLES
            if connection.scalar(
                select(func.count()).select_from(table)
            )
        ]
        if populated:
            raise MigrationError(
                "The target already contains FinTrack records; refusing to import."
            )
    return has_schema


def inspect_target(engine: Engine, source_sha256: str) -> bool:
    with engine.connect() as connection:
        return _assert_target_empty(connection, source_sha256)


def _coerce_source_value(column, value):
    if value is None:
        return None
    if isinstance(column.type, Boolean):
        return bool(value)
    if isinstance(column.type, Integer):
        return int(value)
    if isinstance(column.type, Numeric):
        return Decimal(str(value))
    if isinstance(column.type, DateTime):
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if column.type.timezone and parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    if isinstance(column.type, Date):
        return date.fromisoformat(str(value))
    if isinstance(column.type, String):
        return str(value)
    return value


def _copy_table(
    source_path: Path,
    target: Connection,
    table: Table,
) -> None:
    with closing(sqlite3.connect(_source_uri(source_path), uri=True)) as source:
        source.row_factory = sqlite3.Row
        cursor = source.execute(f'SELECT * FROM "{table.name}"')
        while rows := cursor.fetchmany(_BATCH_SIZE):
            batch = [
                {
                    column.name: _coerce_source_value(
                        column,
                        row[column.name],
                    )
                    for column in table.columns
                }
                for row in rows
            ]
            target.execute(table.insert(), batch)


def _target_counts(connection: Connection) -> dict[str, int]:
    return {
        table.name: connection.scalar(select(func.count()).select_from(table))
        for table in _MIGRATION_TABLES
    }


def _sync_postgres_sequences(connection: Connection) -> None:
    for table in _MIGRATION_TABLES:
        primary_key = list(table.primary_key.columns)
        if len(primary_key) != 1 or not isinstance(primary_key[0].type, Integer):
            continue
        quoted_table = connection.dialect.identifier_preparer.quote(table.name)
        quoted_column = connection.dialect.identifier_preparer.quote(
            primary_key[0].name
        )
        connection.execute(
            text(
                "SELECT setval("
                "pg_get_serial_sequence(:table_name, :column_name), "
                "COALESCE(MAX(id), 1), MAX(id) IS NOT NULL"
                f") FROM {quoted_table}"
            ),
            {"table_name": table.name, "column_name": primary_key[0].name},
        )


def import_database(source: SourceSummary, target_engine: Engine) -> None:
    if target_engine.dialect.name not in {"postgresql", "sqlite"}:
        raise MigrationError("The target must use PostgreSQL.")

    with target_engine.begin() as connection:
        if target_engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        has_schema = _assert_target_empty(connection, source.sha256)
        if not has_schema:
            db.metadata.create_all(connection)
            _target_has_schema(connection)
        _IMPORT_LOG.create(connection, checkfirst=True)

        for table in _MIGRATION_TABLES:
            _copy_table(source.path, connection, table)

        if _file_sha256(source.path) != source.sha256:
            raise MigrationError(
                "The SQLite source changed during import; the target transaction "
                "has been rolled back."
            )

        target_counts = _target_counts(connection)
        if target_counts != source.row_counts:
            raise MigrationError(
                "Imported row counts do not match the SQLite source; "
                "the target transaction has been rolled back."
            )

        if target_engine.dialect.name == "sqlite":
            violations = connection.exec_driver_sql(
                "PRAGMA foreign_key_check"
            ).fetchall()
            if violations:
                raise MigrationError(
                    "The target contains foreign-key violations; "
                    "the target transaction has been rolled back."
                )
        else:
            _sync_postgres_sequences(connection)

        connection.execute(
            _IMPORT_LOG.insert().values(
                source_sha256=source.sha256,
                imported_at=datetime.now(timezone.utc),
                row_counts=json.dumps(source.row_counts, sort_keys=True),
            )
        )


def _render_summary(source: SourceSummary, target_has_schema: bool) -> None:
    print("SQLite source integrity: verified")
    print("SQLite source foreign keys: verified")
    print(f"Admin accounts in source: {source.admin_count}")
    print("Source rows:")
    for table, count in sorted(source.row_counts.items()):
        print(f"  {table}: {count}")
    print(
        "Target schema: verified"
        if target_has_schema
        else "Target schema: empty; FinTrack tables will be created on import"
    )
    print("Target FinTrack tables: empty")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Preflight or explicitly import a verified SQLite backup into PostgreSQL."
        )
    )
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform the import instead of a read-only preflight.",
    )
    parser.add_argument(
        "--confirm-import",
        action="store_true",
        help="Required together with --execute to prevent accidental imports.",
    )
    args = parser.parse_args(argv)
    if args.confirm_import and not args.execute:
        parser.error("--confirm-import can only be used with --execute.")
    if args.execute and not args.confirm_import:
        parser.error("Both --execute and --confirm-import are required to import.")
    if not os.environ.get("DATABASE_URL"):
        parser.error("Set DATABASE_URL to the PostgreSQL target; value is not displayed.")

    if not Config.SQLALCHEMY_DATABASE_URI.startswith("postgresql+psycopg://"):
        parser.error("DATABASE_URL must be a PostgreSQL connection string.")

    engine = create_engine(
        Config.SQLALCHEMY_DATABASE_URI,
        pool_pre_ping=True,
    )
    try:
        source = inspect_source(args.source)
        if args.execute:
            import_database(source, engine)
            print("Import committed and verified.")
        else:
            target_has_schema = inspect_target(engine, source.sha256)
            _render_summary(source, target_has_schema)
            print("Preflight only; no target data or schema was changed.")
        return 0
    except (MigrationError, OSError, sqlite3.Error) as error:
        print(f"Migration stopped: {error}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Migration stopped: the target database operation failed; "
            "connection details are suppressed.",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
