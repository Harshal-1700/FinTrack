import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from sqlalchemy import create_engine

from app import create_app
from extensions import db
from migrations import migrate_stage10_users
from models import Category, Transaction, User
from services.login_limits import clear_login_failures
from werkzeug.security import generate_password_hash


class Stage10TestCase(unittest.TestCase):
    def setUp(self):
        clear_login_failures("127.0.0.1")
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "stage10-test-secret-key-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": False,
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()
        self.client = self.app.test_client()
        self.user = User(
            username="stage10_user",
            password_hash=generate_password_hash("UserPass123!"),
        )
        db.session.add(self.user)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def login(self, client, user, password):
        return client.post(
            "/auth/login",
            data={"user_id": user.public_user_id, "password": password},
            follow_redirects=True,
        )

    def _create_legacy_user_database(self, database_path, users, orphan_user_id=None):
        with closing(sqlite3.connect(database_path)) as connection:
            connection.execute(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    username VARCHAR(80),
                    password_hash VARCHAR(255),
                    role VARCHAR(10)
                )
                """
            )
            connection.executemany(
                "INSERT INTO users (id, username, password_hash, role) "
                "VALUES (?, ?, ?, ?)",
                users,
            )
            if orphan_user_id is not None:
                connection.execute(
                    """
                    CREATE TABLE legacy_records (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id)
                    )
                    """
                )
                connection.execute("PRAGMA foreign_keys=OFF")
                connection.execute(
                    "INSERT INTO legacy_records (id, user_id) VALUES (1, ?)",
                    (orphan_user_id,),
                )
            connection.commit()

    def _migrate_temp_database(self, database_path):
        migration_app = Flask(
            "stage10-migration-test",
            instance_path=str(database_path.parent),
            instance_relative_config=True,
        )
        engine = create_engine(f"sqlite:///{database_path.as_posix()}")
        try:
            with migration_app.app_context():
                return migrate_stage10_users(engine)
        finally:
            engine.dispose()

    def test_user_id_login_and_public_id_are_stable_after_profile_update(self):
        original_id = self.user.public_user_id
        response = self.login(self.client, self.user, "UserPass123!")
        self.assertIn(original_id.encode(), response.data)

        updated = self.client.post(
            "/settings/account",
            data={
                "username": "stage10_updated",
                "currency": "USD",
                "theme_preference": "dark",
            },
            follow_redirects=True,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertIn(b'data-theme="dark"', updated.data)
        self.assertEqual(self.user.public_user_id, original_id)

    def test_registration_ignores_email_and_cannot_assign_admin_role(self):
        response = self.client.post(
            "/auth/register",
            data={
                "username": "public_signup",
                "password": "PublicPass123!",
                "confirm_password": "PublicPass123!",
                "email": "must-not-be-saved@example.invalid",
                "role": "admin",
            },
            follow_redirects=True,
        )
        created = db.session.scalar(
            db.select(User).where(User.username == "public_signup")
        )
        self.assertIsNotNone(created)
        self.assertIsNone(created.email)
        self.assertEqual(created.role, "user")
        self.assertIn(created.public_user_id.encode(), response.data)

    def test_registration_retries_a_public_id_collision(self):
        with patch(
            "routes.auth.generate_public_user_id",
            side_effect=[self.user.public_user_id, "FT-OTHER002"],
        ):
            response = self.client.post(
                "/auth/register",
                data={
                    "username": "collision_signup",
                    "password": "PublicPass123!",
                    "confirm_password": "PublicPass123!",
                },
                follow_redirects=True,
            )
        created = db.session.scalar(
            db.select(User).where(User.username == "collision_signup")
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(created.public_user_id, "FT-OTHER002")

    def test_inactive_users_cannot_log_in_or_use_an_existing_session(self):
        self.login(self.client, self.user, "UserPass123!")
        self.user.is_active = False
        db.session.commit()

        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 302)
        self.assertIn("/auth/login", dashboard.headers["Location"])
        failed_login = self.login(self.app.test_client(), self.user, "UserPass123!")
        self.assertIn(b"Invalid FinTrack User ID or password", failed_login.data)

    def test_login_attempts_are_rate_limited(self):
        for _ in range(5):
            response = self.client.post(
                "/auth/login",
                data={"user_id": self.user.public_user_id, "password": "wrong"},
            )
            self.assertEqual(response.status_code, 200)
        limited = self.client.post(
            "/auth/login",
            data={"user_id": self.user.public_user_id, "password": "wrong"},
        )
        self.assertEqual(limited.status_code, 429)

    def test_user_cannot_access_admin_or_promote_self(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.user.id)
            session["_fresh"] = True
        self.assertEqual(self.client.get("/admin/").status_code, 403)

        response = self.client.post(
            "/settings/account",
            data={
                "username": self.user.username,
                "currency": "INR",
                "theme_preference": "system",
                "role": "admin",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.user.role, "user")

    def test_one_time_admin_creation_and_aggregate_only_dashboard(self):
        category = Category(
            user_id=self.user.id,
            name="Private stage10 expense",
            category_type="expense",
        )
        db.session.add(category)
        db.session.flush()
        db.session.add(
            Transaction(
                user_id=self.user.id,
                category_id=category.id,
                transaction_type="expense",
                description="Private description must not be shown",
                amount="25",
                transaction_date=date.today(),
            )
        )
        db.session.commit()

        runner = self.app.test_cli_runner()
        created = runner.invoke(
            args=["initialize-admin", "--username", "fintrack_admin"],
            input="AdminPass123!\nAdminPass123!\n",
        )
        self.assertEqual(created.exit_code, 0, created.output)
        admin = db.session.scalar(db.select(User).where(User.role == "admin"))
        self.assertIsNotNone(admin)
        self.assertNotEqual(admin.password_hash, "AdminPass123!")
        self.assertIn(admin.public_user_id, created.output)

        second = runner.invoke(
            args=["initialize-admin", "--username", "another_admin"],
            input="AdminPass123!\nAdminPass123!\n",
        )
        self.assertNotEqual(second.exit_code, 0)
        self.assertEqual(
            db.session.scalar(db.select(db.func.count(User.id)).where(User.role == "admin")),
            1,
        )

        admin_client = self.app.test_client()
        dashboard = self.login(admin_client, admin, "AdminPass123!")
        self.assertIn(b"Application transactions", dashboard.data)
        self.assertNotIn(b"Private description must not be shown", dashboard.data)
        self.assertEqual(
            admin_client.post(
                f"/admin/users/{self.user.public_user_id}/status/deactivate",
                data={
                    "target_user_id": self.user.public_user_id,
                    "current_password": "wrong-password",
                },
            ).status_code,
            403,
        )
        self.assertEqual(
            admin_client.post(
                f"/admin/users/{self.user.public_user_id}/status/deactivate",
                data={
                    "target_user_id": self.user.public_user_id,
                    "current_password": "AdminPass123!",
                },
            ).status_code,
            302,
        )
        db.session.refresh(self.user)
        self.assertFalse(self.user.is_active)
        self.assertEqual(
            admin_client.post(
                f"/admin/users/{self.user.public_user_id}/status/activate",
                data={
                    "target_user_id": self.user.public_user_id,
                    "current_password": "AdminPass123!",
                },
            ).status_code,
            302,
        )
        self.assertEqual(
            admin_client.post(
                f"/admin/users/{self.user.public_user_id}/delete",
                data={
                    "target_user_id": self.user.public_user_id,
                    "current_password": "AdminPass123!",
                },
            ).status_code,
            302,
        )
        self.assertIsNone(db.session.get(User, self.user.id))

    def test_migration_preserves_user_and_financial_records(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "legacy.db"
            timestamp = datetime.now().isoformat()
            with closing(sqlite3.connect(database_path)) as connection:
                connection.execute(
                    """
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY,
                        email VARCHAR(255) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        currency VARCHAR(3) NOT NULL,
                        date_format VARCHAR(32) NOT NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        username VARCHAR(80)
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE categories (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                        name VARCHAR(100) NOT NULL,
                        category_type VARCHAR(10) NOT NULL,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE transactions (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        category_id INTEGER NOT NULL REFERENCES categories(id),
                        transaction_type VARCHAR(10) NOT NULL,
                        description VARCHAR(255) NOT NULL,
                        amount NUMERIC(12,2) NOT NULL,
                        transaction_date DATE NOT NULL,
                        payment_method VARCHAR(50),
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE budgets (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        category_id INTEGER REFERENCES categories(id),
                        budget_month DATE NOT NULL,
                        amount NUMERIC(12,2) NOT NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                connection.execute(
                    "INSERT INTO users VALUES (7, ?, ?, 'EUR', 'DD/MM/YYYY', ?, ?, ?)",
                    ("legacy@example.invalid", "old-hash", timestamp, timestamp, "legacy_user"),
                )
                connection.execute(
                    "INSERT INTO categories VALUES (9, 7, 'Legacy food', 'expense', ?)",
                    (timestamp,),
                )
                connection.execute(
                    """
                    INSERT INTO transactions VALUES (
                        11, 7, 9, 'expense', 'Preserved expense', 42.50,
                        '2025-01-02', 'Cash', ?, ?
                    )
                    """,
                    (timestamp, timestamp),
                )
                connection.execute(
                    """
                    INSERT INTO budgets VALUES (
                        13, 7, 9, '2025-01-01', 100.00, ?, ?
                    )
                    """,
                    (timestamp, timestamp),
                )
                connection.commit()

            uri = "sqlite:///" + database_path.as_posix()
            migration_app = Flask(
                "migration-test",
                instance_path=directory,
                instance_relative_config=True,
            )
            engine = create_engine(uri)
            try:
                from migrations import migrate_stage10_users

                with migration_app.app_context():
                    backup = migrate_stage10_users(engine)
                    self.assertIsNotNone(backup)
                    with closing(sqlite3.connect(backup)) as backup_connection:
                        self.assertEqual(
                            backup_connection.execute(
                                "PRAGMA integrity_check"
                            ).fetchone()[0],
                            "ok",
                        )
                        self.assertEqual(
                            backup_connection.execute(
                                "SELECT password_hash FROM users WHERE id=7"
                            ).fetchone()[0],
                            "old-hash",
                        )
                    with closing(sqlite3.connect(database_path)) as connection:
                        user = connection.execute(
                            "SELECT public_user_id,username,email,role,currency_preference "
                            "FROM users WHERE id=7"
                        ).fetchone()
                        financial_counts = tuple(
                            connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                            for table in ("categories", "transactions", "budgets")
                        )
                        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
                    self.assertEqual(
                        user[1:],
                        ("legacy_user", "legacy@example.invalid", "user", "EUR"),
                    )
                    self.assertRegex(user[0], r"^FT-[A-Z0-9]{8}$")
                    self.assertEqual(financial_counts[1:], (1, 1))
                    self.assertEqual(violations, [])
            finally:
                engine.dispose()

    def test_foreign_key_violation_rolls_back_stage10_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "legacy-with-orphan.db"
            self._create_legacy_user_database(
                database_path,
                [(7, "legacy_user", "legacy-hash", "user")],
                orphan_user_id=999,
            )

            with self.assertRaisesRegex(RuntimeError, "foreign-key violations"):
                self._migrate_temp_database(database_path)

            with closing(sqlite3.connect(database_path)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(users)")
                }
                username = connection.execute(
                    "SELECT username FROM users WHERE id=7"
                ).fetchone()[0]
                self.assertNotIn("public_user_id", columns)
                self.assertEqual(username, "legacy_user")
                self.assertEqual(
                    connection.execute("PRAGMA foreign_key_check").fetchall(),
                    [("legacy_records", 1, "users", 0)],
                )

            backups = list(Path(directory).glob("legacy-with-orphan.pre-migration-*.db"))
            self.assertEqual(len(backups), 1)
            with closing(sqlite3.connect(backups[0])) as backup_connection:
                self.assertEqual(
                    backup_connection.execute("PRAGMA integrity_check").fetchone()[0],
                    "ok",
                )

    def test_already_migrated_schema_does_not_create_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "already-migrated.db"
            engine = create_engine(f"sqlite:///{database_path.as_posix()}")
            try:
                db.metadata.create_all(engine)
                migration_app = Flask(
                    "stage10-already-migrated-test",
                    instance_path=directory,
                    instance_relative_config=True,
                )
                with migration_app.app_context():
                    self.assertIsNone(migrate_stage10_users(engine))
            finally:
                engine.dispose()

            self.assertEqual(list(Path(directory).glob("*.pre-migration-*.db")), [])

    def test_duplicate_usernames_stop_migration_and_keep_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "duplicate-usernames.db"
            self._create_legacy_user_database(
                database_path,
                [
                    (1, "duplicate", "first-hash", "user"),
                    (2, "DUPLICATE", "second-hash", "user"),
                ],
            )

            with self.assertRaisesRegex(RuntimeError, "duplicate username"):
                self._migrate_temp_database(database_path)

            with closing(sqlite3.connect(database_path)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(users)")
                }
                usernames = connection.execute(
                    "SELECT username FROM users ORDER BY id"
                ).fetchall()
            self.assertNotIn("public_user_id", columns)
            self.assertEqual(usernames, [("duplicate",), ("DUPLICATE",)])
            backups = list(Path(directory).glob("duplicate-usernames.pre-migration-*.db"))
            self.assertEqual(len(backups), 1)

    def test_multiple_admin_accounts_stop_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "multiple-admins.db"
            self._create_legacy_user_database(
                database_path,
                [
                    (1, "first_admin", "first-hash", "admin"),
                    (2, "second_admin", "second-hash", "admin"),
                ],
            )

            with self.assertRaisesRegex(RuntimeError, "multiple Admin accounts"):
                self._migrate_temp_database(database_path)

            with closing(sqlite3.connect(database_path)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(users)")
                }
            self.assertNotIn("public_user_id", columns)

    def test_invalid_role_stops_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "invalid-role.db"
            self._create_legacy_user_database(
                database_path,
                [(1, "invalid_role", "test-hash", "owner")],
            )

            with self.assertRaisesRegex(RuntimeError, "invalid role"):
                self._migrate_temp_database(database_path)

            with closing(sqlite3.connect(database_path)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(users)")
                }
            self.assertNotIn("public_user_id", columns)


if __name__ == "__main__":
    unittest.main()
