import unittest
from datetime import date
from decimal import Decimal

from app import create_app
from extensions import db
from models import Budget, Category, Transaction, User
from services.budgets import calculate_budget_summaries


class BudgetManagementTestCase(unittest.TestCase):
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
            username="budget-owner",
            email="budget-owner@example.com",
            password_hash="owner-hash",
        )
        self.other = User(
            username="budget-other",
            email="budget-other@example.com",
            password_hash="other-hash",
        )
        db.session.add_all([self.owner, self.other])
        db.session.commit()
        self.food = self.create_category(self.owner, "Food", "expense")
        self.transport = self.create_category(self.owner, "Transport", "expense")
        self.salary = self.create_category(self.owner, "Salary", "income")
        self.other_food = self.create_category(self.other, "Other food", "expense")
        self.login_as(self.owner)
        self.month = date.today().replace(day=1)
        self.month_text = self.month.strftime("%Y-%m")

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

    def budget_data(self, **overrides):
        data = {
            "category_id": "0",
            "budget_month": self.month_text,
            "amount": "500.00",
        }
        data.update(overrides)
        return data

    def create_budget(self, category_id, amount, budget_month=None, user=None):
        budget = Budget(
            user_id=(user or self.owner).id,
            category_id=category_id,
            budget_month=budget_month or self.month,
            amount=amount,
        )
        db.session.add(budget)
        db.session.commit()
        return budget

    def add_expense(self, category, amount, transaction_date=None, user=None):
        transaction = Transaction(
            user_id=(user or self.owner).id,
            category_id=category.id,
            transaction_type="expense",
            description="Budget test expense",
            amount=amount,
            transaction_date=transaction_date or date.today(),
            payment_method="UPI",
        )
        db.session.add(transaction)
        db.session.commit()
        return transaction

    def test_create_overall_and_category_budgets(self):
        overall = self.client.post(
            "/budgets/new",
            data=self.budget_data(amount="1000.00"),
        )
        category = self.client.post(
            "/budgets/new",
            data=self.budget_data(
                category_id=str(self.food.id),
                amount="250.00",
            ),
        )

        self.assertEqual(overall.status_code, 302)
        self.assertEqual(category.status_code, 302)
        budgets = db.session.scalars(
            db.select(Budget).where(Budget.user_id == self.owner.id)
        ).all()
        self.assertEqual(len(budgets), 2)
        self.assertIn(None, [budget.category_id for budget in budgets])
        self.assertIn(self.food.id, [budget.category_id for budget in budgets])

    def test_edit_and_delete_budget(self):
        budget = self.create_budget(None, "500.00")
        page = self.client.get(f"/budgets/{budget.id}/edit")
        self.assertIn(b"500.00", page.data)

        updated = self.client.post(
            f"/budgets/{budget.id}/edit",
            data=self.budget_data(amount="750.00"),
        )
        self.assertEqual(updated.status_code, 302)
        self.assertEqual(db.session.get(Budget, budget.id).amount, Decimal("750.00"))

        deleted = self.client.post(f"/budgets/{budget.id}/delete")
        self.assertEqual(deleted.status_code, 302)
        self.assertIsNone(db.session.get(Budget, budget.id))

    def test_budget_progress_uses_native_progress_element(self):
        self.create_budget(None, "100.00")
        self.add_expense(self.food, "30.00")

        response = self.client.get("/budgets/")

        self.assertIn(b'<progress class="budget-progress-track"', response.data)
        self.assertIn(b'value="30"', response.data)
        self.assertNotIn(b'style="width:', response.data)

    def test_spending_remaining_and_overall_are_calculated_without_double_counting(self):
        overall = self.create_budget(None, "500.00")
        food_budget = self.create_budget(self.food.id, "100.00")
        self.add_expense(self.food, "60.00")
        self.add_expense(self.transport, "40.00")
        self.add_expense(self.other_food, "90.00", user=self.other)
        income = Transaction(
            user_id=self.owner.id,
            category_id=self.salary.id,
            transaction_type="income",
            description="Not spending",
            amount="1000.00",
            transaction_date=date.today(),
        )
        previous_month = self.month.replace(day=1)
        previous_month = (
            date(previous_month.year - 1, 12, 31)
            if previous_month.month == 1
            else date(previous_month.year, previous_month.month - 1, 28)
        )
        outside_month = Transaction(
            user_id=self.owner.id,
            category_id=self.food.id,
            transaction_type="expense",
            description="Outside selected month",
            amount="200.00",
            transaction_date=previous_month,
            payment_method="Cash",
        )
        db.session.add_all([income, outside_month])
        db.session.commit()

        summaries = calculate_budget_summaries(self.owner.id, self.month)
        by_id = {summary["id"]: summary for summary in summaries}

        self.assertEqual(by_id[overall.id]["amount_spent"], Decimal("100.00"))
        self.assertEqual(by_id[overall.id]["remaining"], Decimal("400.00"))
        self.assertEqual(by_id[food_budget.id]["amount_spent"], Decimal("60.00"))
        self.assertEqual(by_id[food_budget.id]["remaining"], Decimal("40.00"))
        self.assertEqual(by_id[food_budget.id]["percentage"], Decimal("60"))

    def test_all_four_budget_statuses_and_thresholds(self):
        spend_values = ("69.99", "70.00", "89.99", "90.00", "99.99", "100.00")
        categories = [
            self.create_category(self.owner, f"Category {index}", "expense")
            for index in range(len(spend_values))
        ]
        budgets = [
            self.create_budget(category.id, "100.00")
            for category in categories
        ]
        for category, spend in zip(categories, spend_values):
            self.add_expense(category, spend)

        summaries = calculate_budget_summaries(self.owner.id, self.month)
        statuses = {
            summary["category_id"]: summary["status"] for summary in summaries
        }

        self.assertEqual(statuses[categories[0].id], "normal")
        self.assertEqual(statuses[categories[1].id], "approaching")
        self.assertEqual(statuses[categories[2].id], "approaching")
        self.assertEqual(statuses[categories[3].id], "almost")
        self.assertEqual(statuses[categories[4].id], "almost")
        self.assertEqual(statuses[categories[5].id], "exceeded")
        self.assertEqual(len(budgets), 6)

    def test_month_and_year_selection(self):
        previous_year_month = date(self.month.year - 1, self.month.month, 1)
        current_budget = self.create_budget(None, "111.00")
        previous_budget = self.create_budget(
            None,
            "222.00",
            previous_year_month,
        )

        current_page = self.client.get(
            "/budgets/",
            query_string={"month": self.month_text},
        )
        previous_page = self.client.get(
            "/budgets/",
            query_string={"month": previous_year_month.strftime("%Y-%m")},
        )

        self.assertIn(b"111.00", current_page.data)
        self.assertNotIn(b"222.00", current_page.data)
        self.assertIn(b"222.00", previous_page.data)
        self.assertNotIn(b"111.00", previous_page.data)
        self.assertIsNotNone(db.session.get(Budget, current_budget.id))
        self.assertIsNotNone(db.session.get(Budget, previous_budget.id))

    def test_duplicate_overall_and_category_budgets_are_rejected(self):
        self.create_budget(None, "500.00")
        self.create_budget(self.food.id, "100.00")

        duplicate_overall = self.client.post(
            "/budgets/new",
            data=self.budget_data(amount="700.00"),
        )
        duplicate_category = self.client.post(
            "/budgets/new",
            data=self.budget_data(
                category_id=str(self.food.id),
                amount="200.00",
            ),
        )

        self.assertEqual(duplicate_overall.status_code, 409)
        self.assertEqual(duplicate_category.status_code, 409)
        self.assertEqual(
            db.session.scalar(
                db.select(db.func.count(Budget.id)).where(
                    Budget.user_id == self.owner.id,
                    Budget.budget_month == self.month,
                )
            ),
            2,
        )

    def test_invalid_budget_values_and_categories_are_rejected(self):
        for amount in ("0", "-1.00"):
            response = self.client.post(
                "/budgets/new",
                data=self.budget_data(amount=amount),
            )
            self.assertEqual(response.status_code, 200)

        foreign_category = self.client.post(
            "/budgets/new",
            data=self.budget_data(category_id=str(self.other_food.id)),
        )
        income_category = self.client.post(
            "/budgets/new",
            data=self.budget_data(category_id=str(self.salary.id)),
        )

        self.assertEqual(foreign_category.status_code, 200)
        self.assertEqual(income_category.status_code, 200)
        self.assertEqual(db.session.scalar(db.select(db.func.count(Budget.id))), 0)

    def test_users_cannot_view_or_modify_other_users_budgets(self):
        budget = self.create_budget(None, "500.00", user=self.other)

        page = self.client.get("/budgets/", query_string={"month": self.month_text})
        edit = self.client.get(f"/budgets/{budget.id}/edit")
        delete = self.client.post(f"/budgets/{budget.id}/delete")

        self.assertNotIn(b"500.00", page.data)
        self.assertEqual(edit.status_code, 404)
        self.assertEqual(delete.status_code, 404)
        self.assertIsNotNone(db.session.get(Budget, budget.id))

    def test_budget_alerts_are_not_repeated_on_refresh(self):
        self.create_budget(None, "100.00")
        self.add_expense(self.food, "80.00")

        first = self.client.get("/budgets/", query_string={"month": self.month_text})
        second = self.client.get("/budgets/", query_string={"month": self.month_text})

        self.assertIn(b"has used 80% of its budget", first.data)
        self.assertNotIn(b"has used 80% of its budget", second.data)

    def test_budget_deletion_requires_csrf_token(self):
        budget = self.create_budget(None, "500.00")
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post(f"/budgets/{budget.id}/delete")

        self.assertEqual(response.status_code, 400)
        self.assertIsNotNone(db.session.get(Budget, budget.id))


if __name__ == "__main__":
    unittest.main()
