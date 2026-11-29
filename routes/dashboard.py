import calendar
import re
from datetime import date

from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from services.calculations import get_dashboard_data

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/dashboard")
@login_required
def index():
    month = request.args.get("month", "").strip()
    as_of = date.today()
    if month:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            return redirect(url_for("dashboard.index"))
        year, month_number = (int(value) for value in month.split("-"))
        selected_month = date(year, month_number, 1)
        if selected_month > date.today().replace(day=1):
            return redirect(url_for("dashboard.index"))
        if selected_month.year == as_of.year and selected_month.month == as_of.month:
            as_of = date.today()
        else:
            as_of = date(
                selected_month.year,
                selected_month.month,
                calendar.monthrange(selected_month.year, selected_month.month)[1],
            )
    dashboard = get_dashboard_data(current_user.id, as_of)
    return render_template("dashboard.html", dashboard=dashboard)
