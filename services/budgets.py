from datetime import date
from decimal import Decimal
from typing import TypedDict

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import joinedload

from extensions import db
from models import Budget, Category, Transaction


class BudgetSummary(TypedDict):
    id: int
    category_id: int | None
    name: str
    is_overall: bool
    amount: Decimal
    amount_spent: Decimal
    remaining: Decimal
    percentage: Decimal
    progress_percentage: Decimal
    status: str
    status_label: str


def _budget_status(percentage: Decimal) -> tuple[str, str]:
    if percentage < Decimal("70"):
        return "normal", "Normal"
    if percentage < Decimal("90"):
        return "approaching", "Approaching limit"
    if percentage < Decimal("100"):
        return "almost", "Almost reached"
    return "exceeded", "Exceeded"


def calculate_budget_summaries(
    user_id: int,
    budget_month: date,
    today: date | None = None,
) -> list[BudgetSummary]:
    month_start = budget_month.replace(day=1)
    if month_start.month == 12:
        next_month_start = date(month_start.year + 1, 1, 1)
    else:
        next_month_start = date(month_start.year, month_start.month + 1, 1)
    as_of = today or date.today()

    budgets = list(
        db.session.scalars(
            db.select(Budget)
            .options(joinedload(Budget.category))
            .where(
                Budget.user_id == user_id,
                Budget.budget_month == month_start,
                or_(
                    Budget.category_id.is_(None),
                    Budget.category.has(
                        and_(
                            Category.user_id == user_id,
                            Category.category_type == "expense",
                        )
                    ),
                ),
            )
            .order_by(Budget.category_id.is_not(None), Budget.id)
        )
    )
    if not budgets:
        return []

    spending_rows = db.session.execute(
        db.select(
            Transaction.category_id,
            func.sum(Transaction.amount).label("amount_spent"),
        )
        .join(Category, Category.id == Transaction.category_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= month_start,
            Transaction.transaction_date < next_month_start,
            Transaction.transaction_date <= as_of,
            Category.user_id == user_id,
            Category.category_type == "expense",
        )
        .group_by(Transaction.category_id)
    ).all()
    spending_by_category = {
        category_id: Decimal(amount_spent)
        for category_id, amount_spent in spending_rows
    }
    overall_spending = sum(spending_by_category.values(), Decimal("0.00"))

    summaries = []
    for budget in budgets:
        amount = Decimal(budget.amount)
        is_overall = budget.category_id is None
        amount_spent = (
            overall_spending
            if is_overall
            else spending_by_category.get(budget.category_id, Decimal("0.00"))
        )
        percentage = amount_spent * Decimal("100") / amount
        status, status_label = _budget_status(percentage)
        summaries.append(
            {
                "id": budget.id,
                "category_id": budget.category_id,
                "name": (
                    "Overall monthly budget"
                    if is_overall
                    else budget.category.name
                ),
                "is_overall": is_overall,
                "amount": amount,
                "amount_spent": amount_spent,
                "remaining": amount - amount_spent,
                "percentage": percentage,
                "progress_percentage": min(percentage, Decimal("100")),
                "status": status,
                "status_label": status_label,
            }
        )
    return summaries
