from datetime import date, timedelta
from decimal import Decimal
from typing import TypedDict

from sqlalchemy import and_, case, func
from sqlalchemy.orm import joinedload

from extensions import db
from models import Budget, Category, Transaction


class DashboardData(TypedDict):
    as_of: date
    total_income: Decimal
    total_expenses: Decimal
    current_balance: Decimal
    month_income: Decimal
    month_expenses: Decimal
    monthly_budget_remaining: Decimal | None
    previous_month_income: Decimal
    previous_month_expenses: Decimal
    year_income: Decimal
    year_expenses: Decimal
    month_transaction_count: int
    highest_spending_category: str | None
    highest_spending_amount: Decimal
    category_spending: list[dict[str, Decimal | str]]
    recent_transactions: list[Transaction]
    month_label: str
    previous_month_label: str
    year_label: int


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _previous_month_start(month_start: date) -> date:
    return (month_start - timedelta(days=1)).replace(day=1)


def get_dashboard_data(user_id: int, today: date | None = None) -> DashboardData:
    as_of = today or date.today()
    current_month_start = _month_start(as_of)
    next_month_start = (
        date(as_of.year + 1, 1, 1)
        if as_of.month == 12
        else date(as_of.year, as_of.month + 1, 1)
    )
    previous_month_start = _previous_month_start(current_month_start)
    year_start = date(as_of.year, 1, 1)
    zero = Decimal("0.00")

    income_amount = case(
        (Transaction.transaction_type == "income", Transaction.amount),
        else_=zero,
    )
    expense_amount = case(
        (Transaction.transaction_type == "expense", Transaction.amount),
        else_=zero,
    )
    current_period = and_(
        Transaction.transaction_date >= current_month_start,
        Transaction.transaction_date < next_month_start,
    )
    previous_period = and_(
        Transaction.transaction_date >= previous_month_start,
        Transaction.transaction_date < current_month_start,
    )
    year_period = and_(
        Transaction.transaction_date >= year_start,
        Transaction.transaction_date <= as_of,
    )
    totals = db.session.execute(
        db.select(
            func.coalesce(func.sum(income_amount), zero),
            func.coalesce(func.sum(expense_amount), zero),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                current_period,
                                Transaction.transaction_type == "income",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                current_period,
                                Transaction.transaction_type == "expense",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                previous_period,
                                Transaction.transaction_type == "income",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                previous_period,
                                Transaction.transaction_type == "expense",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                year_period,
                                Transaction.transaction_type == "income",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                year_period,
                                Transaction.transaction_type == "expense",
                            ),
                            Transaction.amount,
                        ),
                        else_=zero,
                    )
                ),
                zero,
            ),
            func.count(case((current_period, Transaction.id), else_=None)),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date <= as_of,
        )
    ).one()

    total_income = Decimal(totals[0])
    total_expenses = Decimal(totals[1])
    month_income = Decimal(totals[2])
    month_expenses = Decimal(totals[3])
    overall_budget_amount = db.session.scalar(
        db.select(Budget.amount).where(
            Budget.user_id == user_id,
            Budget.category_id.is_(None),
            Budget.budget_month == current_month_start,
        )
    )

    category_rows = db.session.execute(
        db.select(Category.name, func.sum(Transaction.amount).label("total"))
        .join(Category, Category.id == Transaction.category_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= current_month_start,
            Transaction.transaction_date <= as_of,
            Category.user_id == user_id,
        )
        .group_by(Category.id, Category.name)
        .order_by(func.sum(Transaction.amount).desc(), Category.name.asc())
        .limit(5)
    ).all()
    category_spending = [
        {
            "name": name,
            "amount": Decimal(amount),
            "percentage": (
                Decimal(amount) * Decimal("100") / month_expenses
                if month_expenses
                else zero
            ),
        }
        for name, amount in category_rows
    ]

    recent_transactions = list(
        db.session.scalars(
            db.select(Transaction)
            .options(joinedload(Transaction.category))
            .where(
                Transaction.user_id == user_id,
                Transaction.transaction_date <= as_of,
            )
            .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
            .limit(8)
        )
    )

    previous_month = previous_month_start
    return {
        "as_of": as_of,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "current_balance": total_income - total_expenses,
        "month_income": month_income,
        "month_expenses": month_expenses,
        "monthly_budget_remaining": (
            Decimal(overall_budget_amount) - month_expenses
            if overall_budget_amount is not None
            else None
        ),
        "previous_month_income": Decimal(totals[4]),
        "previous_month_expenses": Decimal(totals[5]),
        "year_income": Decimal(totals[6]),
        "year_expenses": Decimal(totals[7]),
        "month_transaction_count": int(totals[8]),
        "highest_spending_category": (
            category_spending[0]["name"] if category_spending else None
        ),
        "highest_spending_amount": (
            category_spending[0]["amount"] if category_spending else zero
        ),
        "category_spending": category_spending,
        "recent_transactions": recent_transactions,
        "month_label": as_of.strftime("%B %Y"),
        "previous_month_label": previous_month.strftime("%B %Y"),
        "year_label": as_of.year,
    }
