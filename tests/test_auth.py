import unittest
from datetime import date

from app import create_app
from extensions import db
from models import Category, Transaction, User
from werkzeug.security import check_password_hash


class AuthenticationTestCase(unittest.TestCase):
    def test_app_rejects_missing_or_short_secret_keys(self):
        for secret_key in (None, "too-short"):
            with self.subTest(secret_key=secret_key):
                with self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
                    create_app(
                        {
                            "TESTING": True,
                            "SECRET_KEY": secret_key,
                            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                        }
                    )

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": False,
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def register(self, username="harshal"):
        return self.client.post(
            "/auth/register",
            data={
                "username": username,
                "password": "secure-password",
                "confirm_password": "secure-password",
            },
            follow_redirects=True,
        )

    def login(self, username="harshal", password="secure-password"):
        user = db.session.scalar(db.select(User).where(User.username == username))
        return self.client.post(
            "/auth/login",
            data={"user_id": user.public_user_id, "password": password},
            follow_redirects=True,
        )

    def test_registration_hashes_password_and_creates_categories(self):
        response = self.register()

        self.assertEqual(response.status_code, 200)
        user = db.session.scalar(db.select(User).where(User.username == "harshal"))
        self.assertIsNotNone(user)
        self.assertRegex(user.public_user_id, r"^FT-[A-Z0-9]{8}$")
        self.assertEqual(user.role, "user")
        self.assertTrue(user.is_active)
        self.assertNotEqual(user.password_hash, "secure-password")
        self.assertTrue(check_password_hash(user.password_hash, "secure-password"))
        self.assertIn(user.public_user_id.encode(), response.data)
        self.assertIn(
            b"Your FinTrack ID is required to log in.",
            response.data,
        )
        self.assertIn(b"Copy FinTrack ID", response.data)
        self.assertEqual(
            db.session.scalar(
                db.select(db.func.count(Category.id)).where(Category.user_id == user.id)
            ),
            12,
        )

    def test_duplicate_username_is_rejected(self):
        self.assertEqual(self.register().status_code, 200)

        duplicate_username = self.register(username="harshal")

        self.assertIn(b"already in use", duplicate_username.data)
        self.assertEqual(db.session.scalar(db.select(db.func.count(User.id))), 1)

    def test_login_success_failure_and_logout(self):
        self.register()
        response = self.login()
        self.assertIn(b"Welcome, harshal", response.data)
        self.client.post("/auth/logout")

        user = db.session.scalar(db.select(User).where(User.username == "harshal"))
        failed = self.client.post(
            "/auth/login",
            data={"user_id": user.public_user_id, "password": "wrong-password"},
            follow_redirects=True,
        )
        self.assertIn(b"Invalid FinTrack User ID or password", failed.data)

        logged_out = self.client.post("/auth/logout", follow_redirects=True)
        self.assertIn(b"You have been logged out", logged_out.data)

    def test_protected_dashboard_redirects_when_logged_out(self):
        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login?next=%2Fdashboard", response.headers["Location"])

    def test_dashboard_layout_and_static_assets_render(self):
        self.register()
        dashboard = self.login()

        self.assertIn(b"Overview", dashboard.data)
        self.assertIn(b'id="dashboard-month"', dashboard.data)
        self.assertIn(b"Add transaction", dashboard.data)
        self.assertIn(b"Recent transactions", dashboard.data)
        self.assertIn(b"Income this month", dashboard.data)
        self.assertIn(b"Monthly budget remaining", dashboard.data)
        self.assertIn(b"Transactions", dashboard.data)
        self.assertIn(b'href="/reports/"', dashboard.data)
        self.assertIn(b'href="/settings/"', dashboard.data)
        self.assertNotIn(b"Coming soon", dashboard.data)

        css = self.client.get("/static/css/style.css")
        javascript = self.client.get("/static/js/main.js")
        self.assertEqual(css.status_code, 200)
        self.assertIn(b"@media (max-width: 760px)", css.data)
        self.assertEqual(javascript.status_code, 200)
        self.assertIn(b"data-sidebar-toggle", dashboard.data)
        css.close()
        javascript.close()

    def test_dashboard_category_progress_uses_native_progress_element(self):
        self.register()
        self.login()
        user = db.session.scalar(db.select(User).where(User.username == "harshal"))
        category = db.session.scalar(
            db.select(Category).where(
                Category.user_id == user.id,
                Category.category_type == "expense",
            )
        )
        db.session.add(
            Transaction(
                user_id=user.id,
                category_id=category.id,
                transaction_type="expense",
                description="Progress test",
                amount="25.00",
                transaction_date=date.today(),
            )
        )
        db.session.commit()

        response = self.client.get("/dashboard")

        self.assertIn(b'<progress class="category-bar"', response.data)
        self.assertIn(b'value="100"', response.data)
        self.assertNotIn(b'style="width:', response.data)

    def test_security_headers_allow_only_local_assets(self):
        response = self.client.get("/")

        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(
            response.headers["Content-Security-Policy"],
            "default-src 'self'; img-src 'self'; script-src 'self'; "
            "style-src 'self'; font-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )

    def test_another_users_transaction_is_not_accessible(self):
        owner = User(
            username="owner",
            email="owner@example.com",
            password_hash="owner-password-hash",
        )
        other = User(
            username="other",
            email="other@example.com",
            password_hash="hash",
        )
        db.session.add_all([owner, other])
        db.session.commit()
        category = Category(
            user_id=other.id,
            name="Private",
            category_type="expense",
        )
        db.session.add(category)
        db.session.commit()
        transaction = Transaction(
            user_id=other.id,
            category_id=category.id,
            transaction_type="expense",
            description="Private expense",
            amount="10",
            transaction_date=date(2026, 11, 23),
        )
        db.session.add(transaction)
        db.session.commit()

        with self.client.session_transaction() as session:
            session["_user_id"] = str(owner.id)
            session["_fresh"] = True

        response = self.client.get(f"/transactions/{transaction.id}")
        self.assertEqual(response.status_code, 404)

    def test_csrf_rejects_missing_token(self):
        csrf_app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": True,
            }
        )
        response = csrf_app.test_client().post(
            "/auth/login",
            data={"user_id": "FT-ABCDEFG1", "password": "password"},
        )

        self.assertEqual(response.status_code, 400)
        response.close()
        with csrf_app.app_context():
            db.engine.dispose()


if __name__ == "__main__":
    unittest.main()
