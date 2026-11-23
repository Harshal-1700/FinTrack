from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required, logout_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from forms import AccountDeleteForm, AccountSettingsForm, PasswordChangeForm
from models import User


settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def _settings_page(
    account_form: AccountSettingsForm | None = None,
    password_form: PasswordChangeForm | None = None,
    delete_form: AccountDeleteForm | None = None,
    status: int = 200,
):
    return (
        render_template(
            "settings.html",
            account_form=account_form or AccountSettingsForm(obj=current_user),
            password_form=password_form or PasswordChangeForm(),
            delete_form=delete_form or AccountDeleteForm(),
        ),
        status,
    )


@settings_bp.get("/")
@login_required
def index():
    return _settings_page()


@settings_bp.post("/account")
@login_required
def update_account():
    form = AccountSettingsForm()
    if not form.validate_on_submit():
        return _settings_page(account_form=form, status=400)

    username = form.username.data.strip()
    duplicate_username = db.session.scalar(
        db.select(User.id).where(
            User.id != current_user.id,
            func.lower(User.username) == username.lower(),
        )
    )
    if duplicate_username:
        form.username.errors.append("That username is already in use.")
        return _settings_page(account_form=form)

    current_user.username = username
    current_user.currency_preference = form.currency.data
    current_user.theme_preference = form.theme_preference.data
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("That username is already in use.", "error")
        return _settings_page(account_form=form, status=409)

    flash("Account settings updated.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.post("/password")
@login_required
def update_password():
    form = PasswordChangeForm()
    if not form.validate_on_submit():
        return _settings_page(password_form=form, status=400)

    if not check_password_hash(current_user.password_hash, form.current_password.data):
        form.current_password.errors.append("The current password is incorrect.")
        return _settings_page(password_form=form)

    current_user.password_hash = generate_password_hash(form.new_password.data)
    db.session.commit()
    flash("Password changed successfully.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.post("/delete")
@login_required
def delete_account():
    form = AccountDeleteForm()
    if not form.validate_on_submit():
        return _settings_page(delete_form=form, status=400)
    if not check_password_hash(current_user.password_hash, form.current_password.data):
        form.current_password.errors.append("The current password is incorrect.")
        return _settings_page(delete_form=form)
    if current_user.role == "admin":
        flash("The Admin account cannot be deleted from Settings.", "error")
        return redirect(url_for("settings.index"))

    db.session.delete(current_user)
    db.session.commit()
    logout_user()
    flash("Your account and its financial records have been deleted.", "success")
    return redirect(url_for("auth.login"))
