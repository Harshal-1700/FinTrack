from datetime import date
from decimal import Decimal

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError
from wtforms.fields import SelectChoice

from extensions import db
from forms import BudgetForm, BudgetMonthFilterForm
from models import Budget, Category
from services.budgets import calculate_budget_summaries


budgets_bp = Blueprint("budgets", __name__, url_prefix="/budgets")


def _owned_budget_or_404(budget_id: int) -> Budget:
    budget = db.session.scalar(
        db.select(Budget).where(
            Budget.id == budget_id,
            Budget.user_id == current_user.id,
        )
    )
    if budget is None:
        abort(404)
    return budget


def _set_category_choices(form: BudgetForm) -> list[Category]:
    categories = list(
        db.session.scalars(
            db.select(Category)
            .where(
                Category.user_id == current_user.id,
                Category.category_type == "expense",
            )
            .order_by(Category.name)
        )
    )
    form.category_id.choices = [
        SelectChoice("0", "Overall monthly budget"),
        *[
            SelectChoice(str(category.id), category.name)
            for category in categories
        ],
    ]
    return categories


def _selected_category_id(form: BudgetForm) -> tuple[bool, int | None]:
    if form.category_id.data == 0:
        return True, None
    category = db.session.scalar(
        db.select(Category.id).where(
            Category.id == form.category_id.data,
            Category.user_id == current_user.id,
            Category.category_type == "expense",
        )
    )
    if category is None:
        form.category_id.errors.append(
            "Choose an expense category belonging to your account."
        )
        return False, None
    return True, category


def _has_duplicate_budget(
    category_id: int | None,
    budget_month: date,
    exclude_budget_id: int | None = None,
) -> bool:
    statement = db.select(Budget.id).where(
        Budget.user_id == current_user.id,
        Budget.budget_month == budget_month,
    )
    if category_id is None:
        statement = statement.where(Budget.category_id.is_(None))
    else:
        statement = statement.where(Budget.category_id == category_id)
    if exclude_budget_id is not None:
        statement = statement.where(Budget.id != exclude_budget_id)
    return db.session.scalar(statement.limit(1)) is not None


def _budget_month(value: str) -> date:
    year, month = (int(part) for part in value.split("-"))
    return date(year, month, 1)


def _render_budget_form(template: str, form: BudgetForm, categories, budget=None):
    return render_template(
        template,
        form=form,
        categories=categories,
        budget=budget,
    )


def _flash_budget_alerts(summaries, budget_month: date) -> None:
    alert_state = session.get("budget_alert_state", {})
    month_key = budget_month.strftime("%Y-%m")
    categories = {
        "approaching": "budget-warning",
        "almost": "budget-almost",
        "exceeded": "budget-exceeded",
    }

    for summary in summaries:
        key = f"{current_user.id}:{month_key}:{summary['id']}"
        status = summary["status"]
        if status == "normal":
            alert_state.pop(key, None)
            continue
        if alert_state.get(key) == status:
            continue

        flash(
            f"{summary['name']} has used {summary['percentage']:.0f}% of its budget "
            f"({summary['status_label'].lower()}).",
            categories[status],
        )
        alert_state[key] = status

    if len(alert_state) > 100:
        alert_state = {
            key: alert_state[key]
            for key in list(alert_state)[-100:]
        }
    session["budget_alert_state"] = alert_state


@budgets_bp.get("/")
@login_required
def index():
    current_month = date.today().replace(day=1)
    month_form = BudgetMonthFilterForm(
        formdata=request.args,
        meta={"csrf": False},
    )
    if "month" not in request.args:
        month_form.month.data = current_month.strftime("%Y-%m")

    if month_form.validate():
        selected_month = _budget_month(month_form.month.data)
    else:
        selected_month = current_month
        month_form.month.data = current_month.strftime("%Y-%m")
        flash("The selected month was invalid. Showing the current month.", "error")

    summaries = calculate_budget_summaries(current_user.id, selected_month)
    _flash_budget_alerts(summaries, selected_month)
    overall_budget = next(
        (summary for summary in summaries if summary["is_overall"]),
        None,
    )
    category_budgets = [
        summary for summary in summaries if not summary["is_overall"]
    ]
    return render_template(
        "budgets.html",
        summaries=summaries,
        overall_budget=overall_budget,
        category_budgets=category_budgets,
        budget_month=selected_month,
        month_form=month_form,
    )


@budgets_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    form = BudgetForm()
    categories = _set_category_choices(form)
    if request.method == "GET":
        requested_month = request.args.get("month")
        if requested_month:
            month_filter = BudgetMonthFilterForm(
                formdata=request.args,
                meta={"csrf": False},
            )
            if month_filter.validate():
                form.budget_month.data = month_filter.month.data
            else:
                form.budget_month.data = date.today().strftime("%Y-%m")
        else:
            form.budget_month.data = date.today().strftime("%Y-%m")

    if form.validate_on_submit():
        valid_category, category_id = _selected_category_id(form)
        if not valid_category:
            return _render_budget_form("budget_form.html", form, categories), 400
        budget_month = _budget_month(form.budget_month.data)
        if _has_duplicate_budget(category_id, budget_month):
            form.category_id.errors.append(
                "A budget of this type already exists for the selected month."
            )
            return _render_budget_form("budget_form.html", form, categories), 409

        budget = Budget(
            user_id=current_user.id,
            category_id=category_id,
            budget_month=budget_month,
            amount=form.amount.data,
        )
        db.session.add(budget)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.category_id.errors.append(
                "A budget of this type already exists for the selected month."
            )
            return _render_budget_form("budget_form.html", form, categories), 409
        flash("Budget created.", "success")
        return redirect(
            url_for("budgets.index", month=budget_month.strftime("%Y-%m"))
        )

    return _render_budget_form("budget_form.html", form, categories)


@budgets_bp.route("/<int:budget_id>/edit", methods=["GET", "POST"])
@login_required
def edit(budget_id: int):
    budget = _owned_budget_or_404(budget_id)
    form = BudgetForm(obj=budget)
    categories = _set_category_choices(form)
    if request.method == "GET":
        form.category_id.data = budget.category_id or 0
        form.budget_month.data = budget.budget_month.strftime("%Y-%m")

    if form.validate_on_submit():
        valid_category, category_id = _selected_category_id(form)
        if not valid_category:
            return _render_budget_form(
                "budget_form.html",
                form,
                categories,
                budget,
            ), 400
        budget_month = _budget_month(form.budget_month.data)
        if _has_duplicate_budget(category_id, budget_month, budget.id):
            form.category_id.errors.append(
                "A budget of this type already exists for the selected month."
            )
            return _render_budget_form(
                "budget_form.html",
                form,
                categories,
                budget,
            ), 409

        budget.category_id = category_id
        budget.budget_month = budget_month
        budget.amount = Decimal(form.amount.data)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.category_id.errors.append(
                "A budget of this type already exists for the selected month."
            )
            return _render_budget_form(
                "budget_form.html",
                form,
                categories,
                budget,
            ), 409
        flash("Budget updated.", "success")
        return redirect(
            url_for("budgets.index", month=budget_month.strftime("%Y-%m"))
        )

    return _render_budget_form(
        "budget_form.html",
        form,
        categories,
        budget,
    )


@budgets_bp.post("/<int:budget_id>/delete")
@login_required
def delete(budget_id: int):
    budget = _owned_budget_or_404(budget_id)
    budget_month = budget.budget_month
    db.session.delete(budget)
    db.session.commit()
    flash("Budget deleted.", "success")
    return redirect(
        url_for("budgets.index", month=budget_month.strftime("%Y-%m"))
    )
