from io import BytesIO
from datetime import date

from flask import Blueprint, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from forms import ReportFilterForm
from services.pdf_reports import build_pdf_report
from services.reports import get_report_data, get_report_date_range


reports_bp = Blueprint("reports", __name__, url_prefix="/reports")

EMPTY_CHART_DATA = {
    "income_expenses": {"labels": [], "income": [], "expenses": []},
    "expense_breakdown": {"labels": [], "values": []},
    "monthly_trend": {"labels": [], "expenses": []},
    "category_comparison": {"labels": [], "values": []},
}


@reports_bp.get("/")
@login_required
def index():
    form = ReportFilterForm(
        formdata=request.args,
        meta={"csrf": False},
    )
    if "period" not in request.args:
        form.period.data = "monthly"

    if not form.validate():
        return (
            render_template(
                "reports.html",
                form=form,
                report=None,
                chart_data=EMPTY_CHART_DATA,
            ),
            400,
        )

    start_date, end_date = get_report_date_range(
        form.period.data,
        form.start_date.data,
        form.end_date.data,
        today=date.today(),
    )
    report = get_report_data(
        current_user.id,
        start_date,
        end_date,
        current_user.currency,
    )
    pdf_export_url = url_for(
        "reports.export_pdf",
        **request.args.to_dict(),
    )
    return render_template(
        "reports.html",
        form=form,
        report=report,
        chart_data=report["chart_data"],
        pdf_export_url=pdf_export_url,
    )


@reports_bp.get("/export.pdf")
@login_required
def export_pdf():
    form = ReportFilterForm(
        formdata=request.args,
        meta={"csrf": False},
    )
    if "period" not in request.args:
        form.period.data = "monthly"
    if not form.validate():
        return "Invalid report filters. Update the date range and try again.", 400

    start_date, end_date = get_report_date_range(
        form.period.data,
        form.start_date.data,
        form.end_date.data,
        today=date.today(),
    )
    report = get_report_data(
        current_user.id,
        start_date,
        end_date,
        current_user.currency,
    )
    pdf = build_pdf_report(
        report,
        current_user.username,
        current_user.currency,
    )
    return send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"fintrack-report-{date.today().isoformat()}.pdf",
    )
