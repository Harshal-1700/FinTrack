from flask import Blueprint, render_template
from flask_login import current_user, login_required

from services.calculations import get_dashboard_data

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/dashboard")
@login_required
def index():
    dashboard = get_dashboard_data(current_user.id)
    return render_template("dashboard.html", dashboard=dashboard)
