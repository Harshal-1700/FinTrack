import csv
import io
import unittest
from datetime import date
from decimal import Decimal

from app import create_app
from flask import g
from extensions import db
from models import Category, Transaction, User
from services.currency import format_currency
from werkzeug.security import check_password_hash, generate_password_hash


class SettingsAndExportsTestCase(unittest.TestCase):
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
        self.owner = User(
            username="settings_owner",
            email="settings-owner@example.com",
            password_hash=generate_password_hash("CurrentPass123!"),
        )
        self.other = User(
            username="settings_other",
            email="settings-other@example.com",
            password_hash=generate_password_hash("OtherPass123!"),
        )
        db.session.add_all([self.owner, self.other])
        db.session.commit()
        self.salary = self.create_category(self.owner, "Salary", "income")
        self.food = self.create_category(self.owner, "Food", "expense")
        self.other_salary = self.create_category(self.other, "Other salary", "income")
        self.login_as(self.owner)
        self.today = date.today()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def create_category(self, user, name, category_type):
        category = Category(
            user_id=user.id,
            name=name,
            category_type=category_type,
        )
        db.session.add(category)
        db.session.commit()
        return category

    def login_as(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
            session["_fresh"] = True
        g.pop("_login_user", None)

    def add_transaction(
        self,
        user,
        category,
        transaction_type,
        amount,
        description,
        transaction_date=None,
    ):
        transaction = Transaction(
            user_id=user.id,
            category_id=category.id,
            transaction_type=transaction_type,
            amount=amount,
            transaction_date=transaction_date or self.today,
            description=description,
            payment_method="UPI" if transaction_type == "expense" else None,
        )
        db.session.add(transaction)
        db.session.commit()
        return transaction

    def account_data(self, **overrides):
        data = {
            "username": self.owner.username,
            "currency": self.owner.currency,
            "theme_preference": self.owner.theme_preference,
        }
        data.update(overrides)
        return data

    def test_csv_export_contains_utf8_headers_and_only_current_user_transactions(self):
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "12.35",
            "Café lunch",
        )
        self.add_transaction(
            self.other,
            self.other_salary,
            "income",
            "900.00",
            "Other user transaction",
        )

        response = self.client.get("/transactions/export.csv")
        decoded = response.get_data(as_text=True)
        rows = list(csv.reader(io.StringIO(decoded)))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "text/csv; charset=utf-8")
        self.assertIn("attachment;", response.headers["Content-Disposition"])
        self.assertEqual(
            rows[0],
            [
                "Transaction ID",
                "Type",
                "Amount",
                "Category",
                "Description",
                "Date",
                "Payment method",
            ],
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][1:], ["Expense", "12.35", "Food", "Café lunch", self.today.isoformat(), "UPI"])
        self.assertNotIn("Other user transaction", decoded)

    def test_csv_export_applies_type_category_description_and_date_filters(self):
        target = self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "45.00",
            "Weekly groceries",
        )
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "900.00",
            "Monthly groceries income",
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "20.00",
            "Previous groceries",
            date(self.today.year - 1, self.today.month, self.today.day),
        )

        response = self.client.get(
            "/transactions/export.csv",
            query_string={
                "transaction_type": "expense",
                "category_id": str(self.food.id),
                "description": "Weekly",
                "start_date": self.today.isoformat(),
                "end_date": self.today.isoformat(),
                "sort": "newest",
            },
        )
        rows = list(csv.reader(io.StringIO(response.get_data(as_text=True))))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], str(target.id))
        self.assertEqual(rows[1][4], "Weekly groceries")

    def test_csv_export_rejects_invalid_filters_and_escapes_spreadsheet_formulas(self):
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "12.00",
            "=HYPERLINK(\"https://example.test\")",
        )
        invalid = self.client.get(
            "/transactions/export.csv",
            query_string={"start_date": "not-a-date"},
        )
        safe = self.client.get("/transactions/export.csv")

        self.assertEqual(invalid.status_code, 400)
        self.assertIn("Invalid transaction filters", invalid.get_data(as_text=True))
        self.assertIn("'=HYPERLINK", safe.get_data(as_text=True))

    def test_pdf_export_and_empty_report_are_generated_dynamically(self):
        self.add_transaction(
            self.owner, self.salary, "income", "300.00", "Salary"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "50.00", "Groceries"
        )
        response = self.client.get("/reports/export.pdf")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn(".pdf", response.headers["Content-Disposition"])
        self.assertTrue(response.data.startswith(b"%PDF-"))

        selected_range = self.client.get(
            "/reports/export.pdf",
            query_string={
                "period": "custom",
                "start_date": self.today.isoformat(),
                "end_date": self.today.isoformat(),
            },
        )
        self.assertEqual(selected_range.status_code, 200)
        self.assertTrue(selected_range.data.startswith(b"%PDF-"))

        db.session.execute(db.delete(Transaction).where(Transaction.user_id == self.owner.id))
        db.session.commit()
        empty_response = self.client.get(
            "/reports/export.pdf",
            query_string={
                "period": "custom",
                "start_date": self.today.isoformat(),
                "end_date": self.today.isoformat(),
            },
        )
        self.assertEqual(empty_response.status_code, 200)
        self.assertTrue(empty_response.data.startswith(b"%PDF-"))

    def test_settings_page_shows_public_id_without_private_password_or_email(self):
        response = self.client.get("/settings/")
        page = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(self.owner.username, page)
        self.assertIn(self.owner.public_user_id, page)
        self.assertNotIn(self.owner.email, page)
        self.assertIn("Currency changes only the display preference", page)
        self.assertNotIn(self.owner.password_hash, page)
        self.assertNotIn("password_hash", page)
        self.assertIn("INR (₹)", page)
        self.assertIn("USD ($)", page)
        self.assertIn("EUR (€)", page)
        self.assertIn("GBP (£)", page)

    def test_username_currency_and_theme_settings_persist_without_changing_amounts(self):
        transaction = self.add_transaction(
            self.owner, self.food, "expense", "1234.56", "Groceries"
        )

        response = self.client.post(
            "/settings/account",
            data=self.account_data(
                username="updated_owner",
                currency="USD",
                theme_preference="dark",
            ),
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Account settings updated.", response.get_data(as_text=True))
        db.session.refresh(self.owner)
        db.session.refresh(transaction)
        self.assertEqual(self.owner.username, "updated_owner")
        self.assertEqual(self.owner.currency, "USD")
        self.assertEqual(self.owner.theme_preference, "dark")
        self.assertEqual(transaction.amount, Decimal("1234.56"))
        self.assertEqual(format_currency(transaction.amount, self.owner.currency), "$1,234.56")
        dashboard = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("$1,234.56", dashboard)

    def test_currency_formatting_supports_the_configured_display_currencies(self):
        self.assertEqual(format_currency(1234.5, "INR"), "₹1,234.50")
        self.assertEqual(format_currency(1234.5, "USD"), "$1,234.50")
        self.assertEqual(format_currency(1234.5, "EUR"), "€1,234.50")
        self.assertEqual(format_currency(1234.5, "GBP"), "£1,234.50")
        self.assertEqual(format_currency(-1234.5, "INR"), "-₹1,234.50")
        with self.assertRaises(ValueError):
            format_currency(1234.5, "CAD")

        invalid_currency = self.client.post(
            "/settings/account",
            data=self.account_data(currency="CAD"),
        )
        self.assertEqual(invalid_currency.status_code, 400)

    def test_duplicate_usernames_are_rejected(self):
        duplicate_username = self.client.post(
            "/settings/account",
            data=self.account_data(username=self.other.username),
        )

        self.assertEqual(duplicate_username.status_code, 200)
        self.assertIn("That username is already in use", duplicate_username.get_data(as_text=True))
        db.session.refresh(self.owner)
        self.assertEqual(self.owner.username, "settings_owner")
        self.assertEqual(self.owner.email, "settings-owner@example.com")

    def test_password_change_requires_current_password_and_hashes_new_password(self):
        original_hash = self.owner.password_hash
        incorrect = self.client.post(
            "/settings/password",
            data={
                "current_password": "wrong-password",
                "new_password": "NewSecure123!",
                "confirm_password": "NewSecure123!",
            },
        )
        self.assertEqual(incorrect.status_code, 200)
        self.assertIn("current password is incorrect", incorrect.get_data(as_text=True))
        db.session.refresh(self.owner)
        self.assertEqual(self.owner.password_hash, original_hash)

        changed = self.client.post(
            "/settings/password",
            data={
                "current_password": "CurrentPass123!",
                "new_password": "NewSecure123!",
                "confirm_password": "NewSecure123!",
            },
            follow_redirects=True,
        )
        self.assertEqual(changed.status_code, 200)
        self.assertIn("Password changed successfully.", changed.get_data(as_text=True))
        db.session.refresh(self.owner)
        self.assertNotEqual(self.owner.password_hash, original_hash)
        self.assertTrue(check_password_hash(self.owner.password_hash, "NewSecure123!"))
        self.assertFalse(check_password_hash(self.owner.password_hash, "CurrentPass123!"))

    def test_user_can_delete_own_account_after_password_confirmation(self):
        transaction = self.add_transaction(
            self.owner, self.food, "expense", "50", "Private record"
        )
        response = self.client.post(
            "/settings/delete",
            data={"current_password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(db.session.get(Transaction, transaction.id))

        response = self.client.post(
            "/settings/delete",
            data={"current_password": "CurrentPass123!"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.get(User, self.owner.id))
        self.assertIsNone(db.session.get(Transaction, transaction.id))

    def test_settings_and_exports_require_authentication(self):
        with self.client.session_transaction() as session:
            session.clear()
        g.pop("_login_user", None)

        for path in (
            "/settings/",
            "/settings/account",
            "/settings/password",
            "/transactions/export.csv",
            "/reports/export.pdf",
        ):
            response = self.client.get(path) if path.endswith("/") or path.endswith(".csv") or path.endswith(".pdf") else self.client.post(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/auth/login", response.location)


if __name__ == "__main__":
    unittest.main()
