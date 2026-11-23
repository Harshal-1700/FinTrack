import re

import click
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from extensions import db
from migrations import migrate_stage10_users
from models import User, generate_public_user_id, seed_default_categories


def register_cli_commands(app):
    @app.cli.command("migrate-stage10")
    def migrate_stage10():
        """Back up and migrate existing SQLite user accounts."""
        try:
            backup = migrate_stage10_users(db.engine)
        except RuntimeError as error:
            raise click.ClickException(str(error)) from error
        if backup is None:
            click.echo("User schema is already migrated.")
        else:
            db.session.remove()
            click.echo(f"Migration complete. Verified backup: {backup}")

    @app.cli.command("initialize-admin")
    @click.option("--username", prompt=True)
    def initialize_admin(username):
        """Create the one-time Admin account; the password is hidden at the prompt."""
        if db.session.scalar(db.select(User.id).where(User.role == "admin")):
            raise click.ClickException("An Admin account already exists.")
        username = username.strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,80}", username):
            raise click.ClickException(
                "Username must contain 3 to 80 letters, numbers, or underscores."
            )
        if db.session.scalar(
            db.select(User.id).where(db.func.lower(User.username) == username.lower())
        ):
            raise click.ClickException("That username is already in use.")
        password = click.prompt("Admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 8 or len(password) > 128:
            raise click.ClickException("Password must contain 8 to 128 characters.")
        for _ in range(5):
            admin = User(
                public_user_id=generate_public_user_id(),
                username=username,
                password_hash=generate_password_hash(password),
                role="admin",
            )
            db.session.add(admin)
            try:
                db.session.flush()
            except IntegrityError as error:
                db.session.rollback()
                if "public_user_id" in str(error.orig):
                    continue
                raise click.ClickException("Admin initialization failed.") from error
            seed_default_categories(admin.id)
            db.session.commit()
            break
        else:
            raise click.ClickException(
                "Could not generate a unique FinTrack User ID. Try again."
            )
        click.echo(f"Admin account created. FinTrack User ID: {admin.public_user_id}")

    @app.cli.command("recover-admin-password")
    @click.option("--user-id", prompt="Admin FinTrack User ID")
    def recover_admin_password(user_id):
        """Reset the Admin password from a trusted local console."""
        admin = db.session.scalar(
            db.select(User).where(
                User.public_user_id == user_id.strip().upper(),
                User.role == "admin",
            )
        )
        if admin is None:
            raise click.ClickException("No Admin account matches that FinTrack User ID.")
        password = click.prompt("New Admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 8 or len(password) > 128:
            raise click.ClickException("Password must contain 8 to 128 characters.")
        admin.password_hash = generate_password_hash(password)
        db.session.commit()
        click.echo("Admin password reset successfully.")
