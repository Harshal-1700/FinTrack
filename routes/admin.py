from functools import wraps

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import check_password_hash

from extensions import db
from forms import AdminUserActionForm
from models import ContactMessage, Transaction, User


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _admin_form():
    return AdminUserActionForm()


@admin_bp.get("/")
@admin_required
def index():
    search = request.args.get("q", "").strip()[:80]
    users_query = db.select(User).where(User.role == "user")
    if search:
        users_query = users_query.where(
            func.lower(User.username).contains(search.lower(), autoescape=True)
            | (User.public_user_id == search.upper())
        )
    users = db.session.scalars(users_query.order_by(User.created_at.desc())).all()
    total_users = db.session.scalar(
        db.select(func.count(User.id)).where(User.role == "user")
    )
    active_users = db.session.scalar(
        db.select(func.count(User.id)).where(User.role == "user", User.is_active.is_(True))
    )
    total_transactions = db.session.scalar(db.select(func.count(Transaction.id)))
    contact_message_count = db.session.scalar(
        db.select(func.count(ContactMessage.id))
    )
    try:
        db.session.execute(text("SELECT 1"))
        database_status = "Connected"
    except SQLAlchemyError:
        current_app.logger.exception("Database health check failed for Admin dashboard")
        database_status = "Unavailable"
    return render_template(
        "admin/dashboard.html",
        users=users,
        search=search,
        total_users=total_users,
        active_users=active_users,
        inactive_users=total_users - active_users,
        total_transactions=total_transactions,
        contact_message_count=contact_message_count,
        database_status=database_status,
        action_forms={
            user.public_user_id: AdminUserActionForm(
                target_user_id=user.public_user_id
            )
            for user in users
        },
    )


@admin_bp.get("/messages")
@admin_required
def messages():
    submissions = db.session.scalars(
        db.select(ContactMessage).order_by(
            ContactMessage.submitted_at.desc(),
            ContactMessage.id.desc(),
        )
    ).all()
    return render_template("admin/messages.html", submissions=submissions)


@admin_bp.post("/messages/<int:message_id>/delete")
@admin_required
def delete_message(message_id: int):
    submission = db.session.get(ContactMessage, message_id)
    if submission is None:
        abort(404)
    db.session.delete(submission)
    db.session.commit()
    flash("Contact submission deleted.", "success")
    return redirect(url_for("admin.messages"))


def _authorized_admin_action(public_user_id, form):
    if not form.validate_on_submit():
        abort(400)
    if form.target_user_id.data != public_user_id:
        abort(400)
    if not check_password_hash(current_user.password_hash, form.current_password.data):
        abort(403)
    target = db.session.scalar(
        db.select(User).where(
            User.public_user_id == public_user_id,
            User.role == "user",
        )
    )
    if target is None:
        abort(404)
    return target


@admin_bp.post("/users/<string:public_user_id>/status/<string:status>")
@admin_required
def set_user_status(public_user_id, status):
    if status not in {"activate", "deactivate"}:
        abort(404)
    target = _authorized_admin_action(public_user_id, _admin_form())
    target.is_active = status == "activate"
    db.session.commit()
    current_app.logger.info(
        "Admin %s %s user %s",
        current_user.public_user_id,
        status,
        target.public_user_id,
    )
    flash(f"User {target.username} was {status}d.", "success")
    return redirect(url_for("admin.index", q=request.args.get("q", "")))


@admin_bp.post("/users/<string:public_user_id>/delete")
@admin_required
def delete_user(public_user_id):
    target = _authorized_admin_action(public_user_id, _admin_form())
    target_id = target.public_user_id
    db.session.delete(target)
    db.session.commit()
    current_app.logger.info(
        "Admin %s deleted user %s",
        current_user.public_user_id,
        target_id,
    )
    flash("The user account was deleted.", "success")
    return redirect(url_for("admin.index"))
