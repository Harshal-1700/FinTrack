import csv
import io
from decimal import Decimal

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    Response,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload
from wtforms.fields import SelectChoice

from extensions import db
from forms import TransactionFilterForm, TransactionForm
from models import Category, Transaction


transactions_bp = Blueprint("transactions", __name__, url_prefix="/transactions")


def get_owned_transaction_or_404(transaction_id: int) -> Transaction:
    transaction = db.session.scalar(
        db.select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id,
        )
    )
    if transaction is None:
        abort(404)
    return transaction


def _owned_categories(category_type: str | None = None) -> list[Category]:
    statement = db.select(Category).where(Category.user_id == current_user.id)
    if category_type in {"income", "expense"}:
        statement = statement.where(Category.category_type == category_type)
    return list(db.session.scalars(statement.order_by(Category.name)))


def _set_category_choices(form: TransactionForm) -> list[Category]:
    categories = _owned_categories()
    form.category_id.choices = [
        SelectChoice(str(category.id), category.name) for category in categories
    ]
    return categories


def _find_owned_category(category_id: int, category_type: str) -> Category | None:
    return db.session.scalar(
        db.select(Category).where(
            Category.id == category_id,
            Category.user_id == current_user.id,
            Category.category_type == category_type,
        )
    )


def _transaction_filter_form() -> tuple[list[Category], TransactionFilterForm, bool]:
    categories = _owned_categories()
    filters = TransactionFilterForm(
        formdata=request.args,
        meta={"csrf": False},
    )
    filters.category_id.choices = [SelectChoice("0", "All categories")] + [
        SelectChoice(str(category.id), category.name) for category in categories
    ]
    return categories, filters, filters.validate()


def _filtered_transaction_statement(filters: TransactionFilterForm):
    statement = (
        db.select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.user_id == current_user.id)
    )
    if not filters.description.errors and filters.description.data:
        statement = statement.where(
            func.lower(Transaction.description).contains(
                filters.description.data.strip().lower(),
                autoescape=True,
            )
        )
    if not filters.transaction_type.errors and filters.transaction_type.data:
        statement = statement.where(
            Transaction.transaction_type == filters.transaction_type.data
        )
    if not filters.category_id.errors and filters.category_id.data:
        statement = statement.where(Transaction.category_id == filters.category_id.data)
    if not filters.start_date.errors and filters.start_date.data:
        statement = statement.where(
            Transaction.transaction_date >= filters.start_date.data
        )
    if not filters.end_date.errors and filters.end_date.data:
        statement = statement.where(Transaction.transaction_date <= filters.end_date.data)

    sort = filters.sort.data if not filters.sort.errors else "newest"
    if sort == "oldest":
        return statement.order_by(
            Transaction.transaction_date.asc(),
            Transaction.id.asc(),
        )
    if sort == "amount_desc":
        return statement.order_by(Transaction.amount.desc(), Transaction.id.desc())
    if sort == "amount_asc":
        return statement.order_by(Transaction.amount.asc(), Transaction.id.asc())
    return statement.order_by(
        Transaction.transaction_date.desc(),
        Transaction.id.desc(),
    )


@transactions_bp.get("/")
@login_required
def index():
    categories, filters, filters_valid = _transaction_filter_form()
    if not filters_valid:
        flash("Some filters were invalid and have been ignored.", "error")

    transactions = db.session.scalars(_filtered_transaction_statement(filters)).all()
    csv_export_url = url_for(
        "transactions.export_csv",
        **request.args.to_dict(),
    )
    return render_template(
        "transactions.html",
        transactions=transactions,
        categories=categories,
        filters=filters,
        csv_export_url=csv_export_url,
    )


def _csv_text(value: str) -> str:
    if value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


@transactions_bp.get("/export.csv")
@login_required
def export_csv():
    _, filters, filters_valid = _transaction_filter_form()
    if not filters_valid:
        return "Invalid transaction filters. Update the filters and try again.", 400

    transactions = db.session.scalars(_filtered_transaction_statement(filters)).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "Transaction ID",
            "Type",
            "Amount",
            "Category",
            "Description",
            "Date",
            "Payment method",
        ]
    )
    for transaction in transactions:
        writer.writerow(
            [
                transaction.id,
                transaction.transaction_type.title(),
                format(transaction.amount, ".2f"),
                _csv_text(transaction.category.name),
                _csv_text(transaction.description),
                transaction.transaction_date.isoformat(),
                _csv_text(transaction.payment_method or ""),
            ]
        )

    return Response(
        output.getvalue(),
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=fintrack-transactions.csv"
        },
    )


@transactions_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    form = TransactionForm()
    categories = _set_category_choices(form)
    if request.method == "GET" and categories:
        form.category_id.data = next(
            (
                category.id
                for category in categories
                if category.category_type == form.transaction_type.data
            ),
            categories[0].id,
        )
    category_types = {
        category.id: category.category_type for category in categories
    }

    if form.validate_on_submit():
        category = _find_owned_category(
            form.category_id.data,
            form.transaction_type.data,
        )
        if category is None:
            form.category_id.errors.append(
                "Choose a category belonging to your account and transaction type."
            )
            return render_template(
                "add_transaction.html",
                form=form,
                categories=categories,
                category_types=category_types,
            ), 400

        transaction = Transaction(
            user_id=current_user.id,
            category_id=category.id,
            transaction_type=form.transaction_type.data,
            amount=form.amount.data,
            description=(form.description.data or "").strip(),
            transaction_date=form.transaction_date.data,
            payment_method=form.payment_method.data or None,
        )
        db.session.add(transaction)
        db.session.commit()
        flash("Transaction added.", "success")
        return redirect(url_for("transactions.index"))

    return render_template(
        "add_transaction.html",
        form=form,
        categories=categories,
        category_types=category_types,
    )


@transactions_bp.route("/<int:transaction_id>/edit", methods=["GET", "POST"])
@login_required
def edit(transaction_id: int):
    transaction = get_owned_transaction_or_404(transaction_id)
    form = TransactionForm(obj=transaction)
    categories = _set_category_choices(form)
    category_types = {
        category.id: category.category_type for category in categories
    }

    if form.validate_on_submit():
        category = _find_owned_category(
            form.category_id.data,
            form.transaction_type.data,
        )
        if category is None:
            form.category_id.errors.append(
                "Choose a category belonging to your account and transaction type."
            )
            return render_template(
                "edit_transaction.html",
                form=form,
                transaction=transaction,
                categories=categories,
                category_types=category_types,
            ), 400

        transaction.category_id = category.id
        transaction.transaction_type = form.transaction_type.data
        transaction.amount = Decimal(form.amount.data)
        transaction.description = (form.description.data or "").strip()
        transaction.transaction_date = form.transaction_date.data
        transaction.payment_method = form.payment_method.data or None
        db.session.commit()
        flash("Transaction updated.", "success")
        return redirect(url_for("transactions.index"))

    return render_template(
        "edit_transaction.html",
        form=form,
        transaction=transaction,
        categories=categories,
        category_types=category_types,
    )


@transactions_bp.post("/<int:transaction_id>/delete")
@login_required
def delete(transaction_id: int):
    transaction = get_owned_transaction_or_404(transaction_id)
    db.session.delete(transaction)
    db.session.commit()
    flash("Transaction deleted.", "success")
    return redirect(url_for("transactions.index"))


@transactions_bp.get("/<int:transaction_id>")
@login_required
def transaction_access_check(transaction_id: int):
    transaction = get_owned_transaction_or_404(transaction_id)
    return jsonify({"id": transaction.id, "description": transaction.description})
