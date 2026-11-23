import unittest
from datetime import date, timedelta
from decimal import Decimal

from app import create_app
from flask import g
from extensions import db
from models import Budget, Category, Transaction, User
from services.calculations import get_dashboard_data


class DashboardCalculationTestCase(unittest.TestCase):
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
            username="dashboard-owner",
            email="dashboard-owner@example.com",
            password_hash="owner-hash",
        )
        self.other = User(
            username="dashboard-other",
            email="dashboard-other@example.com",
            password_hash="other-hash",
        )
        db.session.add_all([self.owner, self.other])
        db.session.commit()
        self.salary = self.create_category(self.owner, "Salary", "income")
        self.food = self.create_category(self.owner, "Food", "expense")
        self.transport = self.create_category(self.owner, "Transport", "expense")
        self.other_salary = self.create_category(self.other, "Salary", "income")
        self.login_as(self.owner)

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
        transaction_date,
        description="",
    ):
        transaction = Transaction(
            user_id=user.id,
            category_id=category.id,
            transaction_type=transaction_type,
            amount=amount,
            transaction_date=transaction_date,
            description=description,
            payment_method="UPI" if transaction_type == "expense" else None,
        )
        db.session.add(transaction)
        db.session.commit()
        return transaction

    def test_dashboard_with_no_transactions(self):
        response = self.client.get("/dashboard")
        data = get_dashboard_data(self.owner.id)

        self.assertEqual(response.status_code, 200)
        self.assertIn("₹0.00", response.get_data(as_text=True))
        self.assertIn(b"No transactions yet", response.data)
        self.assertIn(b"No overall budget for this month", response.data)
        self.assertIsNone(data["monthly_budget_remaining"])
        self.assertEqual(data["current_balance"], Decimal("0.00"))
        self.assertEqual(data["month_transaction_count"], 0)
        self.assertIsNone(data["highest_spending_category"])

    def test_income_only_and_expense_only_totals(self):
        today = date.today()
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "120.00",
            today,
            "Pay",
        )
        income_data = get_dashboard_data(self.owner.id, today)
        self.assertEqual(income_data["total_income"], Decimal("120.00"))
        self.assertEqual(income_data["total_expenses"], Decimal("0.00"))
        self.assertEqual(income_data["current_balance"], Decimal("120.00"))

        db.session.execute(
            db.delete(Transaction).where(Transaction.user_id == self.owner.id)
        )
        db.session.commit()
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "35.25",
            today,
            "Lunch",
        )
        expense_data = get_dashboard_data(self.owner.id, today)
        self.assertEqual(expense_data["total_income"], Decimal("0.00"))
        self.assertEqual(expense_data["total_expenses"], Decimal("35.25"))
        self.assertEqual(expense_data["current_balance"], Decimal("-35.25"))

    def test_month_previous_month_year_and_future_date_ranges(self):
        today = date.today()
        current_month_start = today.replace(day=1)
        previous_month_day = current_month_start - timedelta(days=1)
        last_year_day = date(today.year - 1, 12, 31)
        tomorrow = today + timedelta(days=1)
        self.add_transaction(
            self.owner, self.salary, "income", "1000", today, "Current income"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "100", today, "Current expense"
        )
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "700",
            previous_month_day,
            "Previous income",
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "150",
            previous_month_day,
            "Previous expense",
        )
        self.add_transaction(
            self.owner, self.salary, "income", "200", last_year_day, "Last year"
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "999",
            tomorrow,
            "Future expense",
        )

        data = get_dashboard_data(self.owner.id, today)

        self.assertEqual(data["total_income"], Decimal("1900.00"))
        self.assertEqual(data["total_expenses"], Decimal("250.00"))
        self.assertEqual(data["month_income"], Decimal("1000.00"))
        self.assertEqual(data["month_expenses"], Decimal("100.00"))
        self.assertEqual(data["previous_month_income"], Decimal("700.00"))
        self.assertEqual(data["previous_month_expenses"], Decimal("150.00"))
        self.assertEqual(
            data["year_income"],
            Decimal("1700.00") if previous_month_day.year == today.year else Decimal("1000.00"),
        )
        self.assertEqual(
            data["year_expenses"],
            Decimal("250.00") if previous_month_day.year == today.year else Decimal("100.00"),
        )
        self.assertEqual(data["month_transaction_count"], 2)
        self.assertNotIn("Future expense", [item.description for item in data["recent_transactions"]])

    def test_january_periods_roll_over_to_previous_year(self):
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "400",
            date(2025, 12, 20),
            "December income",
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "75",
            date(2025, 12, 21),
            "December expense",
        )
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "120",
            date(2026, 1, 10),
            "January income",
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "25",
            date(2026, 1, 11),
            "January expense",
        )
        self.add_transaction(
            self.owner,
            self.salary,
            "income",
            "900",
            date(2026, 12, 1),
            "Future in the year",
        )

        data = get_dashboard_data(self.owner.id, date(2026, 1, 15))

        self.assertEqual(data["month_income"], Decimal("120.00"))
        self.assertEqual(data["month_expenses"], Decimal("25.00"))
        self.assertEqual(data["previous_month_income"], Decimal("400.00"))
        self.assertEqual(data["previous_month_expenses"], Decimal("75.00"))
        self.assertEqual(data["year_income"], Decimal("120.00"))
        self.assertEqual(data["year_expenses"], Decimal("25.00"))
        self.assertEqual(data["total_income"], Decimal("520.00"))

    def test_category_spending_totals_and_highest_category(self):
        today = date.today()
        self.add_transaction(
            self.owner, self.food, "expense", "25", today, "Groceries"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "30", today, "Market"
        )
        self.add_transaction(
            self.owner, self.transport, "expense", "40", today, "Transit"
        )

        data = get_dashboard_data(self.owner.id, today)

        self.assertEqual(data["highest_spending_category"], "Food")
        self.assertEqual(data["highest_spending_amount"], Decimal("55.00"))
        self.assertEqual(
            [(item["name"], item["amount"]) for item in data["category_spending"]],
            [("Food", Decimal("55.00")), ("Transport", Decimal("40.00"))],
        )

    def test_dashboard_data_is_scoped_to_logged_in_user(self):
        today = date.today()
        self.add_transaction(
            self.owner, self.salary, "income", "100", today, "Owner income"
        )
        self.add_transaction(
            self.other, self.other_salary, "income", "900", today, "Other income"
        )

        owner_page = self.client.get("/dashboard")
        self.login_as(self.other)
        other_page = self.client.get("/dashboard")

        self.assertIn("₹100.00", owner_page.get_data(as_text=True))
        self.assertNotIn("₹900.00", owner_page.get_data(as_text=True))
        self.assertIn("₹900.00", other_page.get_data(as_text=True))
        self.assertNotIn(b"Owner income", other_page.data)

    def test_dashboard_budget_remaining_uses_only_users_overall_budget(self):
        today = date.today()
        month = today.replace(day=1)
        overall_budget = Budget(
            user_id=self.owner.id,
            category_id=None,
            budget_month=month,
            amount="500.00",
        )
        category_budget = Budget(
            user_id=self.owner.id,
            category_id=self.food.id,
            budget_month=month,
            amount="1000.00",
        )
        other_budget = Budget(
            user_id=self.other.id,
            category_id=None,
            budget_month=month,
            amount="25.00",
        )
        db.session.add_all([overall_budget, category_budget, other_budget])
        db.session.commit()
        self.add_transaction(
            self.owner, self.food, "expense", "125.00", today, "Current expense"
        )

        data = get_dashboard_data(self.owner.id, today)
        page = self.client.get("/dashboard")

        self.assertEqual(data["monthly_budget_remaining"], Decimal("375.00"))
        self.assertIn("₹375.00", page.get_data(as_text=True))
        self.assertNotIn(">₹25.00<", page.get_data(as_text=True))

    def test_dashboard_updates_after_transaction_edit_and_delete(self):
        today = date.today()
        transaction = self.add_transaction(
            self.owner, self.food, "expense", "75", today, "Editable"
        )
        before = get_dashboard_data(self.owner.id, today)
        self.assertEqual(before["month_expenses"], Decimal("75.00"))

        response = self.client.post(
            f"/transactions/{transaction.id}/edit",
            data={
                "transaction_type": "expense",
                "amount": "90.00",
                "category_id": str(self.food.id),
                "description": "Edited",
                "transaction_date": today.isoformat(),
                "payment_method": "UPI",
            },
        )
        self.assertEqual(response.status_code, 302)
        after_edit = get_dashboard_data(self.owner.id, today)
        self.assertEqual(after_edit["month_expenses"], Decimal("90.00"))
        self.assertEqual(after_edit["category_spending"][0]["amount"], Decimal("90.00"))

        response = self.client.post(f"/transactions/{transaction.id}/delete")
        self.assertEqual(response.status_code, 302)
        after_delete = get_dashboard_data(self.owner.id, today)
        self.assertEqual(after_delete["month_expenses"], Decimal("0.00"))
        self.assertEqual(after_delete["month_transaction_count"], 0)


if __name__ == "__main__":
    unittest.main()
