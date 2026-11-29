import unittest
import uuid

from flask import abort
from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import ContactMessage, User
from services.public_content import ARTICLES


class PublicPagesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "public-pages-test-secret-key-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "WTF_CSRF_ENABLED": False,
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.app.add_url_rule(
            "/test-internal-error",
            "raise_internal_error",
            lambda: abort(500),
        )
        with self.app.app_context():
            db.drop_all()
            db.create_all()
            user = User(
                public_user_id="FT-TESTUSER",
                username="public_user",
                password_hash=generate_password_hash("test-password"),
                role="user",
            )
            admin = User(
                public_user_id="FT-TESTADM1",
                username="public_admin",
                password_hash=generate_password_hash("test-password"),
                role="admin",
            )
            db.session.add_all([user, admin])
            db.session.commit()
            self.user_id = user.id
            self.admin_id = admin.id
            self.user_public_id = user.public_user_id
            self.admin_public_id = admin.public_user_id
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()

    def login_as(self, client, public_user_id):
        response = client.post(
            "/auth/login",
            data={
                "user_id": public_user_id,
                "password": "test-password",
            },
        )
        self.assertEqual(response.status_code, 302)

    def message_count(self):
        with self.app.app_context():
            return db.session.scalar(
                db.select(db.func.count(ContactMessage.id))
            )

    def test_public_pages_and_all_articles_load_without_login(self):
        for path in (
            "/",
            "/about",
            "/blog/",
            "/contact",
            "/privacy",
            "/terms",
            "/data-information",
            "/auth/login",
            "/auth/register",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"Public navigation", response.data)

        for article in ARTICLES:
            with self.subTest(article=article["slug"]):
                response = self.client.get(f"/blog/{article['slug']}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(article["title"].encode(), response.data)

    def test_public_pages_and_styles_have_no_images(self):
        paths = (
            "/",
            "/about",
            "/blog/",
            "/contact",
            "/privacy",
            "/terms",
            "/data-information",
            "/auth/login",
            "/auth/register",
            *(f"/blog/{article['slug']}" for article in ARTICLES),
        )
        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertNotIn(b"<img", response.data.lower())

        styles = self.client.get("/static/css/style.css")
        self.assertNotIn(b"url(", styles.data.lower())
        styles.close()

    def test_blog_search_category_filter_and_empty_state(self):
        budget_search = self.client.get("/blog/?q=monthly%20budget")
        self.assertIn(b"How to Create a Monthly Budget", budget_search.data)
        self.assertNotIn(b"Income vs Expenses", budget_search.data)

        category_filter = self.client.get("/blog/?category=Planning")
        self.assertIn(b"How to Create a Monthly Budget", category_filter.data)
        self.assertNotIn(b"Why Tracking Daily Expenses Matters", category_filter.data)

        no_matches = self.client.get("/blog/?q=not-an-article")
        self.assertIn(b"No articles match those filters", no_matches.data)

    def test_contact_validation_storage_honeypot_and_rate_limit(self):
        empty_submission = self.client.post(
            "/contact",
            data={"name": "", "subject": "", "message": ""},
        )
        self.assertEqual(empty_submission.status_code, 400)
        self.assertEqual(self.message_count(), 0)

        client_key = str(uuid.uuid4())
        self.client.environ_base["REMOTE_ADDR"] = client_key
        form_data = {
            "name": "  Visitor Name  ",
            "subject": "  Product feedback  ",
            "message": "A useful message with enough detail.",
        }
        accepted = self.client.post(
            "/contact",
            data=form_data,
            follow_redirects=True,
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertIn(b"saved for Admin review", accepted.data)
        with self.app.app_context():
            submission = db.session.scalar(db.select(ContactMessage))
        self.assertEqual(submission.name, "Visitor Name")
        self.assertEqual(submission.subject, "Product feedback")
        self.assertEqual(submission.message, form_data["message"])

        spam = self.client.post(
            "/contact",
            data={**form_data, "website": "https://spam.example"},
        )
        self.assertEqual(spam.status_code, 400)
        self.assertEqual(self.message_count(), 1)

        for _ in range(2):
            self.client.post("/contact", data=form_data)
        limited = self.client.post("/contact", data=form_data)
        self.assertEqual(limited.status_code, 429)

    def test_contact_form_is_explicit_about_storage_and_no_email(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        response = self.client.get("/contact")
        self.assertIn(b"required", response.data)
        self.assertIn(b"stored in FinTrack", response.data)
        self.assertIn(b"No email is sent", response.data)
        self.assertIn(b"csrf_token", response.data)
        rejected = self.client.post(
            "/contact",
            data={
                "name": "Visitor",
                "subject": "Question",
                "message": "A message without a CSRF token.",
            },
        )
        self.assertEqual(rejected.status_code, 400)

    def test_admin_only_contact_inbox_and_delete(self):
        with self.app.app_context():
            submission = ContactMessage(
                name="Private visitor",
                subject="Private subject",
                message="<script>alert(1)</script>Private contact content",
            )
            db.session.add(submission)
            db.session.commit()
            submission_id = submission.id

        anonymous = self.client.get("/admin/messages")
        self.assertEqual(anonymous.status_code, 302)

        user_client = self.app.test_client()
        self.login_as(user_client, self.user_public_id)
        self.assertEqual(user_client.get("/admin/messages").status_code, 403)

        admin_client = self.app.test_client()
        self.login_as(admin_client, self.admin_public_id)
        inbox = admin_client.get("/admin/messages")
        self.assertEqual(inbox.status_code, 200)
        self.assertIn(b"Private contact content", inbox.data)
        self.assertIn(b"&lt;script&gt;alert(1)&lt;/script&gt;", inbox.data)
        self.assertNotIn(b"<script>alert(1)</script>", inbox.data)
        self.assertEqual(
            admin_client.post(
                f"/admin/messages/{submission_id}/delete"
            ).status_code,
            302,
        )
        with self.app.app_context():
            self.assertIsNone(db.session.get(ContactMessage, submission_id))

    def test_public_nav_respects_user_role_and_saved_theme(self):
        user_client = self.app.test_client()
        self.login_as(user_client, self.user_public_id)
        user_page = user_client.get("/")
        self.assertIn(b"Dashboard", user_page.data)
        self.assertIn(b"Account", user_page.data)
        self.assertNotIn(b"Admin dashboard", user_page.data)
        self.assertNotIn(b"Contact submissions", user_page.data)

        admin_client = self.app.test_client()
        self.login_as(admin_client, self.admin_public_id)
        admin_page = admin_client.get("/")
        self.assertIn(b"Admin dashboard", admin_page.data)
        self.assertIn(b"Contact submissions", admin_page.data)

        with self.app.app_context():
            user = db.session.get(User, self.user_id)
            user.theme_preference = "dark"
            db.session.commit()
        self.assertIn(b'data-theme="dark"', user_client.get("/about").data)
        self.assertIn(b'data-theme="system"', self.client.get("/about").data)

    def test_missing_and_internal_error_pages_are_custom(self):
        missing = self.client.get("/blog/not-a-published-article")
        self.assertEqual(missing.status_code, 404)
        self.assertIn(b"This page isn", missing.data)

        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        error = self.client.get("/test-internal-error")
        self.assertEqual(error.status_code, 500)
        self.assertIn(b"No technical details are shown", error.data)


if __name__ == "__main__":
    unittest.main()
