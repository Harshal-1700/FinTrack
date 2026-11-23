import calendar
import unittest
from datetime import date, timedelta
from decimal import Decimal

from app import create_app
from flask import g
from extensions import db
from models import Budget, Category, Transaction, User
from services.reports import (
    get_financial_insights,
    get_report_data,
    get_report_date_range,
)


class ReportsTestCase(unittest.TestCase):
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
            username="reports-owner",
            email="reports-owner@example.com",
            password_hash="owner-hash",
        )
        self.other = User(
            username="reports-other",
            email="reports-other@example.com",
            password_hash="other-hash",
        )
        db.session.add_all([self.owner, self.other])
        db.session.commit()
        self.salary = self.create_category(self.owner, "Salary", "income")
        self.food = self.create_category(self.owner, "Food", "expense")
        self.transport = self.create_category(self.owner, "Transport", "expense")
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

    def previous_comparison_date(self):
        previous_month = self.today.replace(day=1) - timedelta(days=1)
        return previous_month.replace(
            day=min(
                self.today.day,
                calendar.monthrange(previous_month.year, previous_month.month)[1],
            )
        )

    def test_weekly_monthly_and_yearly_ranges(self):
        week_start, week_end = get_report_date_range("weekly", today=self.today)
        month_start, month_end = get_report_date_range("monthly", today=self.today)
        year_start, year_end = get_report_date_range("yearly", today=self.today)
        self.assertEqual(week_start, self.today - timedelta(days=self.today.weekday()))
        self.assertEqual(week_end, self.today)
        self.assertEqual(month_start, self.today.replace(day=1))
        self.assertEqual(month_end, self.today)
        self.assertEqual(year_start, date(self.today.year, 1, 1))
        self.assertEqual(year_end, self.today)

        outside_week = week_start - timedelta(days=1)
        previous_month = month_start - timedelta(days=1)
        start_of_year = date(self.today.year, 1, 1)
        self.add_transaction(
            self.owner, self.salary, "income", "150.00", start_of_year, "Year income"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "30.00", self.today, "Current expense"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "500.00", outside_week, "Outside week"
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "700.00",
            previous_month,
            "Outside month",
        )

        weekly_page = self.client.get("/reports/?period=weekly")
        monthly_page = self.client.get("/reports/?period=monthly")
        yearly_page = self.client.get("/reports/?period=yearly")
        weekly_report = get_report_data(
            self.owner.id, week_start, week_end, self.owner.currency, today=self.today
        )
        monthly_report = get_report_data(
            self.owner.id, month_start, month_end, self.owner.currency, today=self.today
        )
        yearly_report = get_report_data(
            self.owner.id, year_start, year_end, self.owner.currency, today=self.today
        )

        self.assertEqual(weekly_page.status_code, 200)
        self.assertEqual(weekly_report["expenses"], Decimal("30.00"))
        self.assertEqual(monthly_page.status_code, 200)
        self.assertEqual(monthly_report["expenses"], Decimal("530.00"))
        self.assertEqual(yearly_page.status_code, 200)
        self.assertEqual(yearly_report["income"], Decimal("150.00"))

    def test_custom_range_totals_savings_and_average_daily_expenses(self):
        start = self.today - timedelta(days=4)
        self.add_transaction(
            self.owner, self.salary, "income", "200.00", start, "Custom income"
        )
        self.add_transaction(
            self.owner, self.food, "expense", "50.00", self.today, "Custom expense"
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "100.00",
            start - timedelta(days=1),
            "Outside custom range",
        )

        response = self.client.get(
            "/reports/",
            query_string={
                "period": "custom",
                "start_date": start.isoformat(),
                "end_date": self.today.isoformat(),
            },
        )
        report = get_report_data(
            self.owner.id,
            start,
            self.today,
            self.owner.currency,
            today=self.today,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(report["income"], Decimal("200.00"))
        self.assertEqual(report["expenses"], Decimal("50.00"))
        self.assertEqual(report["net_savings"], Decimal("150.00"))
        self.assertEqual(report["savings_percentage"], Decimal("75.00"))
        self.assertEqual(report["transaction_count"], 2)
        self.assertEqual(report["average_daily_expenses"], Decimal("10.00"))
        self.assertNotIn(b"Outside custom range", response.data)

    def test_custom_range_validation_rejects_missing_reversed_and_future_dates(self):
        missing = self.client.get("/reports/?period=custom")
        reversed_range = self.client.get(
            "/reports/",
            query_string={
                "period": "custom",
                "start_date": self.today.isoformat(),
                "end_date": (self.today - timedelta(days=1)).isoformat(),
            },
        )
        future_range = self.client.get(
            "/reports/",
            query_string={
                "period": "custom",
                "start_date": self.today.isoformat(),
                "end_date": (self.today + timedelta(days=1)).isoformat(),
            },
        )

        self.assertEqual(missing.status_code, 400)
        self.assertIn(b"Choose a start date", missing.data)
        self.assertEqual(reversed_range.status_code, 400)
        self.assertIn(b"End date must be on or after", reversed_range.data)
        self.assertEqual(future_range.status_code, 400)
        self.assertIn(b"Reports cannot include future dates", future_range.data)

    def test_category_breakdown_and_monthly_chart_data_are_real_and_scoped(self):
        previous_date = self.previous_comparison_date()
        self.add_transaction(
            self.owner, self.food, "expense", "40.00", self.today, "Food today"
        )
        self.add_transaction(
            self.owner, self.transport, "expense", "20.00", self.today, "Transit today"
        )
        self.add_transaction(
            self.owner, self.salary, "income", "90.00", self.today, "Income today"
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "10.00",
            previous_date,
            "Food last month",
        )
        self.add_transaction(
            self.other,
            self.other_salary,
            "income",
            "900.00",
            self.today,
            "Other user income",
        )

        report = get_report_data(
            self.owner.id,
            self.today.replace(day=1),
            self.today,
            self.owner.currency,
            today=self.today,
        )
        chart_data = report["chart_data"]

        self.assertEqual(
            report["category_breakdown"],
            [
                {"name": "Food", "amount": Decimal("40.00")},
                {"name": "Transport", "amount": Decimal("20.00")},
            ],
        )
        self.assertEqual(chart_data["expense_breakdown"]["values"], [40.0, 20.0])
        self.assertEqual(chart_data["category_comparison"]["values"], [40.0, 20.0])
        self.assertEqual(chart_data["monthly_trend"]["expenses"][-1], 60.0)
        self.assertEqual(len(chart_data["monthly_trend"]["labels"]), 12)
        self.assertEqual(len(chart_data["income_expenses"]["labels"]), 6)
        self.assertEqual(chart_data["income_expenses"]["income"][-1], 90.0)
        self.assertNotIn("Other user income", str(report))

    def test_insights_include_comparisons_budget_and_savings_supported_by_data(self):
        previous_date = self.previous_comparison_date()
        food_budget = Budget(
            user_id=self.owner.id,
            category_id=self.food.id,
            budget_month=self.today.replace(day=1),
            amount="50.00",
        )
        db.session.add(food_budget)
        db.session.commit()
        self.add_transaction(
            self.owner, self.food, "expense", "60.00", self.today, "Food this month"
        )
        self.add_transaction(
            self.owner,
            self.transport,
            "expense",
            "20.00",
            self.today,
            "Transit this month",
        )
        self.add_transaction(
            self.owner, self.salary, "income", "30.00", self.today, "Income this month"
        )
        self.add_transaction(
            self.owner,
            self.food,
            "expense",
            "30.00",
            previous_date,
            "Food previous period",
        )
        self.add_transaction(
            self.owner,
            self.transport,
            "expense",
            "40.00",
            previous_date,
            "Transit previous period",
        )

        insights = get_financial_insights(
            self.owner.id,
            self.owner.currency,
            today=self.today,
        )
        messages = [insight["message"] for insight in insights]

        self.assertTrue(any("highest spending category" in message for message in messages))
        self.assertTrue(any("increased" in message for message in messages))
        self.assertTrue(any("decreased" in message for message in messages))
        self.assertTrue(any("exceeded its category budget" in message for message in messages))
        self.assertTrue(any("expenses exceed income" in message for message in messages))
        self.assertTrue(any("accounts for" in message for message in messages))

    def test_insights_do_not_compare_when_previous_period_data_is_missing(self):
        self.add_transaction(
            self.owner, self.food, "expense", "60.00", self.today, "Recent expense"
        )

        insights = get_financial_insights(
            self.owner.id,
            self.owner.currency,
            today=self.today,
        )

        self.assertTrue(insights)
        self.assertFalse(
            any("compared with the same period last month" in item["message"] for item in insights)
        )

    def test_insights_include_positive_savings_and_approaching_budget(self):
        db.session.add(
            Budget(
                user_id=self.owner.id,
                category_id=self.food.id,
                budget_month=self.today.replace(day=1),
                amount="100.00",
            )
        )
        db.session.commit()
        self.add_transaction(
            self.owner, self.food, "expense", "80.00", self.today, "Food spending"
        )
        self.add_transaction(
            self.owner, self.salary, "income", "200.00", self.today, "Income"
        )

        insights = get_financial_insights(
            self.owner.id,
            self.owner.currency,
            today=self.today,
        )
        messages = [insight["message"] for insight in insights]

        self.assertTrue(any("reached 80% of its category budget" in message for message in messages))
        self.assertTrue(any("positive savings rate of 60.0%" in message for message in messages))

    def test_empty_data_has_chart_empty_states_and_no_personalized_insights(self):
        response = self.client.get("/reports/")
        report = get_report_data(
            self.owner.id,
            self.today.replace(day=1),
            self.today,
            self.owner.currency,
            today=self.today,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No expenses in this date range", response.data)
        self.assertIn(b"Add transactions to see personalized insights", response.data)
        self.assertIn(b"chart.umd.js", response.data)
        self.assertIn(b"reports.js", response.data)
        self.assertEqual(
            get_financial_insights(self.owner.id, self.owner.currency, self.today),
            [],
        )
        self.assertIsNone(report["savings_percentage"])

    def test_reports_require_login_and_are_isolated_by_user(self):
        self.add_transaction(
            self.owner, self.salary, "income", "100.00", self.today, "Owner income"
        )
        self.add_transaction(
            self.other,
            self.other_salary,
            "income",
            "900.00",
            self.today,
            "Other user income",
        )
        owner_page = self.client.get("/reports/")
        self.assertIn("₹100.00", owner_page.get_data(as_text=True))
        self.assertNotIn("₹900.00", owner_page.get_data(as_text=True))

        self.login_as(self.other)
        other_page = self.client.get("/reports/")
        self.assertIn("₹900.00", other_page.get_data(as_text=True))
        self.assertNotIn(b"Owner income", other_page.data)

        with self.client.session_transaction() as session:
            session.clear()
        g.pop("_login_user", None)
        logged_out = self.client.get("/reports/")
        self.assertEqual(logged_out.status_code, 302)
        self.assertIn("/auth/login", logged_out.location)


if __name__ == "__main__":
    unittest.main()
