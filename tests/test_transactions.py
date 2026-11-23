import unittest
from datetime import date
from decimal import Decimal

from app import create_app
from extensions import db
from models import Category, Transaction, User


class TransactionManagementTestCase(unittest.TestCase):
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
            username="owner",
            email="owner@example.com",
            password_hash="owner-hash",
        )
        self.other = User(
            username="other",
            email="other@example.com",
            password_hash="other-hash",
        )
        db.session.add_all([self.owner, self.other])
        db.session.commit()

        self.salary = Category(
            user_id=self.owner.id,
            name="Salary",
            category_type="income",
        )
        self.food = Category(
            user_id=self.owner.id,
            name="Food",
            category_type="expense",
        )
        self.transport = Category(
            user_id=self.owner.id,
            name="Transport",
            category_type="expense",
        )
        self.other_food = Category(
            user_id=self.other.id,
            name="Food",
            category_type="expense",
        )
        db.session.add_all(
            [self.salary, self.food, self.transport, self.other_food]
        )
        db.session.commit()
        self.login_as(self.owner)

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def login_as(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
            session["_fresh"] = True

    def transaction_data(self, **overrides):
        data = {
            "transaction_type": "expense",
            "amount": "25.50",
            "category_id": str(self.food.id),
            "description": "Lunch",
            "transaction_date": "2026-11-23",
            "payment_method": "UPI",
        }
        data.update(overrides)
        return data

    def add_record(
        self,
        description,
        amount,
        category=None,
        transaction_type="expense",
        transaction_date=date(2026, 11, 23),
        user=None,
    ):
        category = category or self.food
        transaction = Transaction(
            user_id=(user or self.owner).id,
            category_id=category.id,
            transaction_type=transaction_type,
            amount=amount,
            description=description,
            transaction_date=transaction_date,
            payment_method="UPI" if transaction_type == "expense" else None,
        )
        db.session.add(transaction)
        db.session.commit()
        return transaction

    def test_add_income_and_expense(self):
        income = self.client.post(
            "/transactions/new",
            data=self.transaction_data(
                transaction_type="income",
                amount="2500.00",
                category_id=str(self.salary.id),
                payment_method="",
                description="Monthly salary",
            ),
        )
        expense = self.client.post(
            "/transactions/new",
            data=self.transaction_data(description="Groceries"),
        )

        self.assertEqual(income.status_code, 302)
        self.assertEqual(expense.status_code, 302)
        records = db.session.scalars(
            db.select(Transaction).where(Transaction.user_id == self.owner.id)
        ).all()
        self.assertEqual(len(records), 2)
        self.assertEqual(
            {(record.transaction_type, record.description) for record in records},
            {("income", "Monthly salary"), ("expense", "Groceries")},
        )
        expense_record = next(record for record in records if record.description == "Groceries")
        self.assertEqual(expense_record.payment_method, "UPI")

    def test_list_shows_only_current_users_transactions(self):
        self.add_record("Owner lunch", "12.00")
        self.add_record(
            "Other private record",
            "99.00",
            category=self.other_food,
            user=self.other,
        )

        response = self.client.get("/transactions/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Owner lunch", response.data)
        self.assertNotIn(b"Other private record", response.data)
        self.assertIn(b"Add transaction", response.data)

    def test_edit_prefills_and_updates_owned_transaction(self):
        record = self.add_record("Initial description", "20.00")
        page = self.client.get(f"/transactions/{record.id}/edit")
        self.assertIn(b"Initial description", page.data)
        self.assertIn(b'value="20.00"', page.data)

        response = self.client.post(
            f"/transactions/{record.id}/edit",
            data=self.transaction_data(
                amount="35.75",
                description="Updated description",
                category_id=str(self.transport.id),
            ),
        )

        self.assertEqual(response.status_code, 302)
        updated = db.session.get(Transaction, record.id)
        self.assertEqual(updated.description, "Updated description")
        self.assertEqual(updated.amount, Decimal("35.75"))
        self.assertEqual(updated.category_id, self.transport.id)

    def test_delete_removes_selected_owned_transaction(self):
        record = self.add_record("To remove", "10.00")

        response = self.client.post(f"/transactions/{record.id}/delete")

        self.assertEqual(response.status_code, 302)
        self.assertIsNone(db.session.get(Transaction, record.id))

    def test_search_filters_by_description(self):
        self.add_record("Coffee shop", "8.00")
        self.add_record("Weekly groceries", "42.00")

        response = self.client.get("/transactions/", query_string={"description": "COFF"})

        self.assertIn(b"Coffee shop", response.data)
        self.assertNotIn(b"Weekly groceries", response.data)

    def test_type_category_and_date_filters_combine(self):
        matching = self.add_record(
            "Bus pass",
            "35.00",
            category=self.transport,
            transaction_date=date(2026, 11, 12),
        )
        self.add_record("Food expense", "22.00", transaction_date=date(2026, 11, 12))
        self.add_record(
            "Older transport",
            "40.00",
            category=self.transport,
            transaction_date=date(2026, 10, 31),
        )
        self.add_record(
            "Transport refund",
            "12.00",
            category=self.salary,
            transaction_type="income",
            transaction_date=date(2026, 11, 12),
        )

        response = self.client.get(
            "/transactions/",
            query_string={
                "transaction_type": "expense",
                "category_id": self.transport.id,
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
        )

        self.assertIn(b"Bus pass", response.data)
        self.assertNotIn(b"Food expense", response.data)
        self.assertNotIn(b"Older transport", response.data)
        self.assertNotIn(b"Transport refund", response.data)
        self.assertEqual(matching.transaction_type, "expense")

    def test_sorting_by_date_and_amount(self):
        self.add_record("Small newest", "5.00", transaction_date=date(2026, 11, 23))
        self.add_record("Large older", "50.00", transaction_date=date(2026, 11, 20))
        self.add_record("Medium", "20.00", transaction_date=date(2026, 11, 21))

        newest = self.client.get("/transactions/", query_string={"sort": "newest"}).data
        oldest = self.client.get("/transactions/", query_string={"sort": "oldest"}).data
        highest = self.client.get(
            "/transactions/", query_string={"sort": "amount_desc"}
        ).data
        lowest = self.client.get(
            "/transactions/", query_string={"sort": "amount_asc"}
        ).data

        self.assertLess(newest.index(b"Small newest"), newest.index(b"Large older"))
        self.assertLess(oldest.index(b"Large older"), oldest.index(b"Small newest"))
        self.assertLess(highest.index(b"Large older"), highest.index(b"Medium"))
        self.assertLess(lowest.index(b"Small newest"), lowest.index(b"Medium"))

    def test_zero_and_negative_amounts_are_rejected(self):
        for amount in ("0", "-1.00"):
            response = self.client.post(
                "/transactions/new",
                data=self.transaction_data(amount=amount),
            )
            self.assertEqual(response.status_code, 200)

        self.assertEqual(
            db.session.scalar(
                db.select(db.func.count(Transaction.id)).where(
                    Transaction.user_id == self.owner.id
                )
            ),
            0,
        )

    def test_expense_requires_payment_method(self):
        response = self.client.post(
            "/transactions/new",
            data=self.transaction_data(payment_method=""),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Select a payment method", response.data)
        self.assertEqual(db.session.scalar(db.select(db.func.count(Transaction.id))), 0)

    def test_invalid_or_foreign_categories_are_rejected(self):
        foreign_category = self.client.post(
            "/transactions/new",
            data=self.transaction_data(category_id=str(self.other_food.id)),
        )
        wrong_type_category = self.client.post(
            "/transactions/new",
            data=self.transaction_data(category_id=str(self.salary.id)),
        )

        self.assertEqual(foreign_category.status_code, 200)
        self.assertEqual(wrong_type_category.status_code, 400)
        self.assertEqual(db.session.scalar(db.select(db.func.count(Transaction.id))), 0)

    def test_foreign_transactions_cannot_be_viewed_edited_or_deleted(self):
        record = self.add_record(
            "Other private",
            "12.00",
            category=self.other_food,
            user=self.other,
        )

        for path, method in (
            (f"/transactions/{record.id}", "get"),
            (f"/transactions/{record.id}/edit", "get"),
            (f"/transactions/{record.id}/edit", "post"),
            (f"/transactions/{record.id}/delete", "post"),
        ):
            response = getattr(self.client, method)(path)
            self.assertEqual(response.status_code, 404)

        self.assertIsNotNone(db.session.get(Transaction, record.id))

    def test_invalid_transaction_id_returns_not_found(self):
        response = self.client.get("/transactions/9999/edit")
        self.assertEqual(response.status_code, 404)

    def test_delete_requires_csrf_token(self):
        record = self.add_record("Protected delete", "10.00")
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post(f"/transactions/{record.id}/delete")

        self.assertEqual(response.status_code, 400)
        self.assertIsNotNone(db.session.get(Transaction, record.id))


if __name__ == "__main__":
    unittest.main()
