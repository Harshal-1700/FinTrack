import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, inspect

import migrate_sqlite_to_postgres as importer
from extensions import db
from migrate_sqlite_to_postgres import (
    MigrationError,
    import_database,
    inspect_source,
    inspect_target,
)
from models import Budget, Category, ContactMessage, Transaction, User


class SqliteToPostgresMigrationTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source_path = Path(self.temp_dir.name) / "verified-backup.db"
        self.source_engine = create_engine(
            f"sqlite:///{self.source_path.as_posix()}"
        )
        migration_tables = {
            "users",
            "categories",
            "transactions",
            "budgets",
            "contact_messages",
        }
        source_tables = [
            table
            for table in db.metadata.sorted_tables
            if table.name in migration_tables
        ]
        db.metadata.create_all(self.source_engine, tables=source_tables)
        self._populate_source()

    def tearDown(self):
        self.source_engine.dispose()
        self.temp_dir.cleanup()

    def _populate_source(self):
        timestamp = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
        with self.source_engine.begin() as connection:
            connection.execute(
                User.__table__.insert(),
                {
                    "id": 51,
                    "public_user_id": "FT-ABCD1234",
                    "username": "test_admin",
                    "email": None,
                    "password_hash": "opaque-test-password-hash",
                    "role": "admin",
                    "is_active": True,
                    "currency_preference": "INR",
                    "theme_preference": "system",
                    "date_format": "DD/MM/YYYY",
                    "created_at": timestamp,
                    "updated_at": timestamp,
                },
            )
            connection.execute(
                Category.__table__.insert(),
                [
                    {
                        "id": 101,
                        "user_id": None,
                        "name": "Shared expense",
                        "category_type": "expense",
                        "created_at": timestamp,
                    },
                    {
                        "id": 102,
                        "user_id": 51,
                        "name": "Account expense",
                        "category_type": "expense",
                        "created_at": timestamp,
                    },
                ],
            )
            connection.execute(
                Transaction.__table__.insert(),
                {
                    "id": 201,
                    "user_id": 51,
                    "category_id": 102,
                    "transaction_type": "expense",
                    "description": "test record",
                    "amount": Decimal("12.34"),
                    "transaction_date": date(2026, 11, 23),
                    "payment_method": "Cash",
                    "created_at": timestamp,
                    "updated_at": timestamp,
                },
            )
            connection.execute(
                Budget.__table__.insert(),
                {
                    "id": 301,
                    "user_id": 51,
                    "category_id": 102,
                    "budget_month": date(2026, 11, 1),
                    "amount": Decimal("100.00"),
                    "created_at": timestamp,
                    "updated_at": timestamp,
                },
            )
            connection.execute(
                ContactMessage.__table__.insert(),
                {
                    "id": 401,
                    "name": "Test sender",
                    "subject": "Test subject",
                    "message": "Test contact message",
                    "submitted_at": timestamp,
                },
            )

    def test_import_preserves_ids_relationships_hashes_and_amounts(self):
        timestamp = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
        source_hash_before = inspect_source(self.source_path).sha256
        summary = inspect_source(self.source_path)
        self.assertEqual(
            set(summary.row_counts),
            {"users", "categories", "transactions", "budgets", "contact_messages"},
        )
        target_engine = create_engine("sqlite:///:memory:")
        try:
            self.assertFalse(inspect_target(target_engine, summary.sha256))
            self.assertEqual(inspect(target_engine).get_table_names(), [])

            import_database(summary, target_engine)

            with target_engine.connect() as connection:
                imported_user = connection.execute(
                    User.__table__.select().where(User.id == 51)
                ).mappings().one()
                imported_transaction = connection.execute(
                    Transaction.__table__.select().where(Transaction.id == 201)
                ).mappings().one()
                imported_budget = connection.execute(
                    Budget.__table__.select().where(Budget.id == 301)
                ).mappings().one()
                imported_message = connection.execute(
                    ContactMessage.__table__.select().where(ContactMessage.id == 401)
                ).mappings().one()
                category_count = connection.scalar(
                    db.select(db.func.count()).select_from(Category)
                )
                target_counts = {
                    table_name: connection.scalar(
                        db.select(db.func.count()).select_from(
                            db.metadata.tables[table_name]
                        )
                    )
                    for table_name in summary.row_counts
                }
                foreign_key_violations = connection.exec_driver_sql(
                    "PRAGMA foreign_key_check"
                ).fetchall()
                self.assertEqual(imported_user["password_hash"], "opaque-test-password-hash")
                self.assertEqual(imported_user["public_user_id"], "FT-ABCD1234")
                self.assertEqual(imported_transaction["user_id"], 51)
                self.assertEqual(imported_transaction["category_id"], 102)
                self.assertEqual(imported_transaction["amount"], Decimal("12.34"))
                self.assertEqual(imported_budget["user_id"], 51)
                self.assertEqual(imported_budget["category_id"], 102)
                self.assertEqual(category_count, 2)
                self.assertEqual(imported_message["name"], "Test sender")
                self.assertEqual(imported_message["subject"], "Test subject")
                self.assertEqual(imported_message["message"], "Test contact message")
                self.assertEqual(
                    imported_message["submitted_at"],
                    timestamp.replace(tzinfo=None),
                )
                self.assertEqual(target_counts, summary.row_counts)
                self.assertEqual(foreign_key_violations, [])

            self.assertEqual(inspect_source(self.source_path).sha256, source_hash_before)
            with self.assertRaisesRegex(MigrationError, "already been imported"):
                import_database(summary, target_engine)
        finally:
            target_engine.dispose()

    def test_import_refuses_a_populated_target(self):
        summary = inspect_source(self.source_path)
        target_engine = create_engine("sqlite:///:memory:")
        try:
            db.metadata.create_all(target_engine)
            with target_engine.begin() as connection:
                connection.execute(
                    User.__table__.insert(),
                    {
                        "id": 1,
                        "public_user_id": "FT-XYZ12345",
                        "username": "existing_user",
                        "password_hash": "existing-hash",
                        "role": "user",
                        "is_active": True,
                        "currency_preference": "INR",
                        "theme_preference": "system",
                        "date_format": "DD/MM/YYYY",
                        "created_at": datetime(2026, 11, 23),
                        "updated_at": datetime(2026, 11, 23),
                    },
                )

            with self.assertRaisesRegex(MigrationError, "already contains"):
                import_database(summary, target_engine)

            with target_engine.connect() as connection:
                self.assertEqual(
                    connection.scalar(
                        db.select(db.func.count()).select_from(User)
                    ),
                    1,
                )
        finally:
            target_engine.dispose()

    def test_source_preflight_rejects_foreign_key_violations(self):
        with closing(sqlite3.connect(self.source_path)) as connection:
            connection.execute("PRAGMA foreign_keys=OFF")
            connection.execute(
                """
                INSERT INTO transactions (
                    id, user_id, category_id, transaction_type, description,
                    amount, transaction_date, created_at, updated_at
                ) VALUES (
                    999, 999, 999, 'expense', 'orphan', 1.00,
                    '2026-11-23', '2026-11-23 12:00:00',
                    '2026-11-23 12:00:00'
                )
                """
            )
            connection.commit()

        with self.assertRaisesRegex(MigrationError, "foreign-key violations"):
            inspect_source(self.source_path)

    def test_source_preflight_rejects_unexpected_schema(self):
        with closing(sqlite3.connect(self.source_path)) as connection:
            connection.execute(
                "ALTER TABLE transactions ADD COLUMN unexpected TEXT"
            )
            connection.commit()

        with self.assertRaisesRegex(MigrationError, "schema for transactions"):
            inspect_source(self.source_path)

    def test_source_preflight_rejects_backup_without_contact_messages(self):
        with closing(sqlite3.connect(self.source_path)) as connection:
            connection.execute("DROP TABLE contact_messages")
            connection.commit()

        with self.assertRaisesRegex(MigrationError, "tables do not match"):
            inspect_source(self.source_path)

    def test_source_changes_during_import_roll_back_the_target(self):
        summary = inspect_source(self.source_path)
        target_engine = create_engine("sqlite:///:memory:")
        original_copy = importer._copy_table
        source_changed = False

        def copy_and_change_source(source_path, target, table):
            nonlocal source_changed
            original_copy(source_path, target, table)
            if not source_changed:
                with closing(sqlite3.connect(source_path)) as connection:
                    connection.execute(
                        "UPDATE users SET username = ? WHERE id = ?",
                        ("changed_during_import", 51),
                    )
                    connection.commit()
                source_changed = True

        try:
            with patch.object(importer, "_copy_table", side_effect=copy_and_change_source):
                with self.assertRaisesRegex(MigrationError, "changed during import"):
                    import_database(summary, target_engine)

            self.assertEqual(inspect(target_engine).get_table_names(), [])
        finally:
            target_engine.dispose()

    def test_failed_import_rolls_back_created_schema(self):
        summary = inspect_source(self.source_path)
        target_engine = create_engine("sqlite:///:memory:")
        try:
            with patch.object(
                importer,
                "_copy_table",
                side_effect=MigrationError("simulated copy failure"),
            ):
                with self.assertRaisesRegex(MigrationError, "simulated copy failure"):
                    import_database(summary, target_engine)

            self.assertEqual(inspect(target_engine).get_table_names(), [])
        finally:
            target_engine.dispose()


if __name__ == "__main__":
    unittest.main()
