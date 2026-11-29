import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import TypedDict

from sqlalchemy import and_, case, extract, func

from extensions import db
from models import Category, Transaction
from services.budgets import calculate_budget_summaries


ZERO = Decimal("0.00")


class ReportData(TypedDict):
    start_date: date
    end_date: date
    income: Decimal
    expenses: Decimal
    net_savings: Decimal
    savings_percentage: Decimal | None
    transaction_count: int
    income_transaction_count: int
    expense_transaction_count: int
    average_daily_expenses: Decimal
    category_breakdown: list[dict[str, Decimal | str]]
    chart_data: dict[str, dict[str, list[str | float]]]
    insights: list[dict[str, str]]


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _shift_month(month_start: date, offset: int) -> date:
    month_index = month_start.year * 12 + month_start.month - 1 + offset
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def get_report_date_range(
    period: str,
    start_date: date | None = None,
    end_date: date | None = None,
    today: date | None = None,
) -> tuple[date, date]:
    as_of = today or date.today()
    if period == "weekly":
        return as_of - timedelta(days=as_of.weekday()), as_of
    if period == "monthly":
        return _month_start(as_of), as_of
    if period == "yearly":
        return date(as_of.year, 1, 1), as_of
    if period == "custom" and start_date and end_date:
        if end_date < start_date:
            raise ValueError("The report end date must be on or after its start date.")
        if end_date > as_of:
            raise ValueError("Reports cannot include future dates.")
        return start_date, end_date
    raise ValueError("Choose a supported report period and date range.")


def _money(value) -> Decimal:
    return Decimal(value or ZERO)


def get_financial_insights(
    user_id: int,
    currency: str,
    today: date | None = None,
) -> list[dict[str, str]]:
    as_of = today or date.today()
    current_start = _month_start(as_of)
    previous_start = _shift_month(current_start, -1)
    previous_end = previous_start.replace(
        day=min(as_of.day, calendar.monthrange(previous_start.year, previous_start.month)[1])
    )
    current_period = and_(
        Transaction.transaction_date >= current_start,
        Transaction.transaction_date <= as_of,
    )
    previous_period = and_(
        Transaction.transaction_date >= previous_start,
        Transaction.transaction_date <= previous_end,
    )

    activity = db.session.execute(
        db.select(
            func.count(Transaction.id),
            func.sum(
                case(
                    (
                        and_(
                            current_period,
                            Transaction.transaction_type == "income",
                        ),
                        Transaction.amount,
                    ),
                    else_=ZERO,
                )
            ),
            func.sum(
                case(
                    (
                        and_(
                            current_period,
                            Transaction.transaction_type == "expense",
                        ),
                        Transaction.amount,
                    ),
                    else_=ZERO,
                )
            ),
            func.sum(case((current_period, 1), else_=0)),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date <= as_of,
        )
    ).one()
    if activity[0] == 0:
        return []

    current_income = _money(activity[1])
    current_expenses = _money(activity[2])
    current_count = int(activity[3] or 0)
    category_rows = db.session.execute(
        db.select(
            Category.id,
            Category.name,
            func.sum(
                case((current_period, Transaction.amount), else_=ZERO)
            ).label("current_spent"),
            func.sum(
                case((previous_period, Transaction.amount), else_=ZERO)
            ).label("previous_spent"),
        )
        .join(Category, Category.id == Transaction.category_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= previous_start,
            Transaction.transaction_date <= as_of,
            Category.user_id == user_id,
            Category.category_type == "expense",
        )
        .group_by(Category.id, Category.name)
        .order_by(Category.name)
    ).all()
    category_data = [
        {
            "id": category_id,
            "name": name,
            "current": _money(current_spent),
            "previous": _money(previous_spent),
        }
        for category_id, name, current_spent, previous_spent in category_rows
    ]
    current_categories = [
        category for category in category_data if category["current"] > ZERO
    ]
    previous_total = sum(
        (category["previous"] for category in category_data),
        ZERO,
    )
    insights: list[dict[str, str]] = []

    def add(kind: str, message: str) -> None:
        insights.append({"kind": kind, "message": message})

    if current_count == 0:
        add("neutral", "No transactions have been recorded so far this month.")
        return insights

    current_categories.sort(
        key=lambda category: (-category["current"], category["name"])
    )
    current_total = sum(
        (category["current"] for category in current_categories),
        ZERO,
    )
    if current_categories:
        highest = current_categories[0]
        add(
            "neutral",
            f"{highest['name']} is your highest spending category this month "
            f"at {highest['current']:.2f} {currency}.",
        )

    if previous_total > ZERO:
        changes = sorted(
            (
                category
                for category in category_data
                if category["previous"] > ZERO
                and category["current"] != category["previous"]
            ),
            key=lambda category: (
                -abs(category["current"] - category["previous"]),
                category["name"],
            ),
        )
        for category in changes[:3]:
            previous = category["previous"]
            current = category["current"]
            change_percentage = abs(current - previous) * Decimal("100") / previous
            direction = "increased" if current > previous else "decreased"
            add(
                "warning" if current > previous else "positive",
                f"{category['name']} spending {direction} by "
                f"{change_percentage:.0f}% compared with the same period last month.",
            )

    if current_total > ZERO:
        for budget in calculate_budget_summaries(
            user_id,
            current_start,
            today=as_of,
        ):
            if budget["is_overall"]:
                continue
            if budget["status"] == "exceeded":
                add(
                    "warning",
                    f"{budget['name']} spending has exceeded its category budget "
                    f"by {abs(budget['remaining']):.2f} {currency}.",
                )
            elif budget["status"] in {"approaching", "almost"}:
                add(
                    "warning",
                    f"{budget['name']} spending has reached "
                    f"{budget['percentage']:.0f}% of its category budget.",
                )

    if current_expenses > current_income:
        add(
            "warning",
            f"This month's expenses exceed income by "
            f"{current_expenses - current_income:.2f} {currency}.",
        )
    elif current_income > current_expenses:
        savings_percentage = (
            (current_income - current_expenses) * Decimal("100") / current_income
        )
        add(
            "positive",
            f"You have a positive savings rate of {savings_percentage:.1f}% this month.",
        )

    if current_total > ZERO and current_categories:
        leading_share = current_categories[0]["current"] * Decimal("100") / current_total
        if leading_share >= Decimal("40"):
            add(
                "neutral",
                f"{current_categories[0]['name']} accounts for "
                f"{leading_share:.0f}% of this month's expenses.",
            )

    return insights


def get_report_data(
    user_id: int,
    start_date: date,
    end_date: date,
    currency: str,
    today: date | None = None,
) -> ReportData:
    as_of = today or date.today()
    if end_date < start_date:
        raise ValueError("The report end date must be on or after its start date.")
    if end_date > as_of:
        raise ValueError("Reports cannot include future dates.")

    income_expression = case(
        (Transaction.transaction_type == "income", Transaction.amount),
        else_=ZERO,
    )
    expense_expression = case(
        (Transaction.transaction_type == "expense", Transaction.amount),
        else_=ZERO,
    )
    totals = db.session.execute(
        db.select(
            func.coalesce(func.sum(income_expression), ZERO),
            func.coalesce(func.sum(expense_expression), ZERO),
            func.count(Transaction.id),
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "income", 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "expense", 1),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
            Transaction.transaction_date <= as_of,
        )
    ).one()
    income = _money(totals[0])
    expenses = _money(totals[1])
    net_savings = income - expenses
    savings_percentage = (
        net_savings * Decimal("100") / income if income > ZERO else None
    )
    period_days = Decimal((end_date - start_date).days + 1)
    average_daily_expenses = expenses / period_days

    category_rows = db.session.execute(
        db.select(Category.name, func.sum(Transaction.amount).label("total"))
        .join(Category, Category.id == Transaction.category_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
            Transaction.transaction_date <= as_of,
            Category.user_id == user_id,
            Category.category_type == "expense",
        )
        .group_by(Category.id, Category.name)
        .order_by(func.sum(Transaction.amount).desc(), Category.name)
    ).all()
    category_breakdown = [
        {"name": name, "amount": _money(amount)}
        for name, amount in category_rows
    ]

    current_month = _month_start(as_of)
    trend_start = _shift_month(current_month, -11)
    year_expression = extract("year", Transaction.transaction_date)
    month_expression = extract("month", Transaction.transaction_date)

    monthly_rows = db.session.execute(
        db.select(
            year_expression,
            month_expression,
            func.coalesce(func.sum(income_expression), ZERO),
            func.coalesce(func.sum(expense_expression), ZERO),
        )
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= trend_start,
            Transaction.transaction_date <= as_of,
        )
        .group_by(year_expression, month_expression)
        .order_by(year_expression, month_expression)
    ).all()

    monthly_totals = {
        f"{int(year):04d}-{int(month):02d}": (
            _money(month_income),
            _money(month_expenses),
        )
        for year, month, month_income, month_expenses in monthly_rows
    }
    trend_months = [_shift_month(trend_start, offset) for offset in range(12)]
    trend_labels = [month.strftime("%b %Y") for month in trend_months]
    trend_keys = [month.strftime("%Y-%m") for month in trend_months]
    trend_income = [float(monthly_totals.get(key, (ZERO, ZERO))[0]) for key in trend_keys]
    trend_expenses = [float(monthly_totals.get(key, (ZERO, ZERO))[1]) for key in trend_keys]
    comparison_start = _shift_month(current_month, -5)
    comparison_offset = (comparison_start.year - trend_start.year) * 12 + (
        comparison_start.month - trend_start.month
    )
    comparison_slice = slice(comparison_offset, comparison_offset + 6)

    category_labels = [item["name"] for item in category_breakdown]
    category_values = [float(item["amount"]) for item in category_breakdown]
    chart_data: dict[str, dict[str, list[str | float]]] = {
        "income_expenses": {
            "labels": trend_labels[comparison_slice],
            "income": trend_income[comparison_slice],
            "expenses": trend_expenses[comparison_slice],
        },
        "expense_breakdown": {
            "labels": category_labels,
            "values": category_values,
        },
        "monthly_trend": {
            "labels": trend_labels,
            "expenses": trend_expenses,
        },
        "category_comparison": {
            "labels": category_labels,
            "values": category_values,
        },
    }
    return {
        "start_date": start_date,
        "end_date": end_date,
        "income": income,
        "expenses": expenses,
        "net_savings": net_savings,
        "savings_percentage": savings_percentage,
        "transaction_count": int(totals[2]),
        "income_transaction_count": int(totals[3]),
        "expense_transaction_count": int(totals[4]),
        "average_daily_expenses": average_daily_expenses,
        "category_breakdown": category_breakdown,
        "chart_data": chart_data,
        "insights": get_financial_insights(user_id, currency, as_of),
    }
