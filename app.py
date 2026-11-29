from flask import Flask, render_template
from sqlalchemy import inspect, text

from config import Config
from extensions import csrf, db, login_manager
from models import Budget, User, seed_default_categories
from services.currency import format_currency


def _ensure_overall_budget_unique_index() -> None:
    if db.engine.dialect.name == "sqlite":
        db.session.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_budget_overall_user_month "
                "ON budgets (user_id, budget_month) "
                "WHERE category_id IS NULL"
            )
        )
        db.session.commit()


def create_app(test_config=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    secret_key = app.config.get("SECRET_KEY")
    if not isinstance(secret_key, str) or len(secret_key) < 32:
        raise RuntimeError(
            "Set SECRET_KEY to a randomly generated value of at least 32 characters."
        )
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        if not user_id.isdecimal():
            return None
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    with app.app_context():
        db.create_all()
        if inspect(db.engine).has_table(Budget.__tablename__):
            _ensure_overall_budget_unique_index()
        seed_default_categories()

    from cli import register_cli_commands
    from routes.admin import admin_bp
    from routes.auth import auth_bp
    from routes.budgets import budgets_bp
    from routes.dashboard import dashboard_bp
    from routes.public import public_bp
    from routes.reports import reports_bp
    from routes.transactions import transactions_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(public_bp)
    app.register_blueprint(reports_bp)
    from routes.settings import settings_bp
    app.register_blueprint(settings_bp)
    app.register_blueprint(transactions_bp)
    app.add_template_filter(format_currency, "currency")
    register_cli_commands(app)

    @app.context_processor
    def inject_current_year():
        from datetime import date

        return {"current_year": date.today().year}

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self'; script-src 'self'; "
            "style-src 'self'; font-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        return response

    @app.get("/")
    def index():
        return render_template("public/home.html")

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_server_error(error):
        return render_template("errors/500.html"), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
