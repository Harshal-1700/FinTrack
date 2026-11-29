from urllib.parse import urljoin, urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from forms import LoginForm, RegistrationForm
from models import User, generate_public_user_id, seed_default_categories
from services.login_limits import (
    clear_login_failures,
    is_login_limited,
    record_login_failure,
)
from services.registration_limits import (
    is_registration_limited,
    record_registration_attempt,
)


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _is_safe_url(target: str | None) -> bool:
    if not target:
        return False
    host_url = urlsplit(request.host_url)
    redirect_url = urlsplit(urljoin(request.host_url, target))
    return (
        redirect_url.scheme in {"http", "https"}
        and redirect_url.netloc == host_url.netloc
        and not redirect_url.path.startswith("//")
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = RegistrationForm()
    client_key = request.remote_addr or "unknown"
    if request.method == "POST" and is_registration_limited(client_key):
        flash("Too many accounts were created from this connection. Please try again later.", "error")
        return render_template("auth/register.html", form=form), 429
    if form.validate_on_submit():
        record_registration_attempt(client_key)
        username = form.username.data.strip()
        duplicate = db.session.scalar(
            db.select(User.id).where(func.lower(User.username) == username.lower())
        )
        if duplicate:
            form.username.errors.append("That username is already in use.")
        else:
            for _ in range(5):
                user = User(
                    public_user_id=generate_public_user_id(),
                    username=username,
                    password_hash=generate_password_hash(form.password.data),
                    role="user",
                )
                db.session.add(user)
                try:
                    db.session.flush()
                except IntegrityError as error:
                    db.session.rollback()
                    if "public_user_id" in str(error.orig):
                        continue
                    form.username.errors.append("That username is already in use.")
                    break
                seed_default_categories(user.id)
                db.session.commit()
                return render_template(
                    "auth/registration_success.html",
                    public_user_id=user.public_user_id,
                )
            else:
                flash("Could not generate a unique FinTrack User ID. Please try again.", "error")

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(
            url_for("admin.index") if current_user.role == "admin"
            else url_for("dashboard.index")
        )

    form = LoginForm()
    client_key = request.remote_addr or "unknown"
    if request.method == "POST" and is_login_limited(client_key):
        flash("Too many login attempts. Try again in a few minutes.", "error")
        return render_template("auth/login.html", form=form), 429
    if form.validate_on_submit():
        user_id = form.user_id.data.strip().upper()
        user = db.session.scalar(
            db.select(User).where(User.public_user_id == user_id)
        )
        if (
            user
            and user.is_active
            and check_password_hash(user.password_hash, form.password.data)
        ):
            clear_login_failures(client_key)
            login_user(user, remember=form.remember.data)
            flash(f"Welcome, {user.username}. Your FinTrack User ID is {user.public_user_id}.", "success")
            next_url = request.args.get("next")
            if _is_safe_url(next_url):
                return redirect(next_url)
            return redirect(
                url_for("admin.index") if user.role == "admin"
                else url_for("dashboard.index")
            )
        record_login_failure(client_key)
        flash("Invalid FinTrack User ID or password.", "error")

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
