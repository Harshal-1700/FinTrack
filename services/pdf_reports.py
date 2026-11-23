from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from services.currency import CURRENCY_SYMBOLS, format_currency
from services.reports import ReportData


NAVY = colors.HexColor("#192733")
MUTED = colors.HexColor("#6f7a82")
BORDER = colors.HexColor("#e4e3dc")


def _register_unicode_fonts(currency: str) -> tuple[str, str] | None:
    font_candidates = [
        (
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
        (
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ),
    ]
    required_glyph = ord(CURRENCY_SYMBOLS[currency])
    for regular_path, bold_path in font_candidates:
        if not regular_path.exists():
            continue
        regular_font = TTFont("FinTrackUnicode", str(regular_path))
        if required_glyph not in regular_font.face.charWidths:
            continue
        if "FinTrackUnicode" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(regular_font)
        if bold_path.exists():
            bold_font = TTFont("FinTrackUnicodeBold", str(bold_path))
            if required_glyph in bold_font.face.charWidths:
                if "FinTrackUnicodeBold" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(bold_font)
                return "FinTrackUnicode", "FinTrackUnicodeBold"
        return "FinTrackUnicode", "FinTrackUnicode"
    return None


def _pdf_currency(amount, currency: str, supports_symbol: bool) -> str:
    if supports_symbol:
        return format_currency(amount, currency)
    value = Decimal(str(amount))
    sign = "-" if value < 0 else ""
    return f"{sign}{currency} {abs(value):,.2f}"


def _styled_table(rows, widths, font_names, amount_columns=()):
    regular_font, bold_font = font_names
    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold_font),
        ("FONTNAME", (0, 1), (-1, -1), regular_font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LEADING", (0, 0), (-1, -1), 13),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]
    for row_index in range(1, len(rows)):
        if row_index % 2 == 0:
            style.append(
                ("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#f6f5f0"))
            )
    for column in amount_columns:
        style.append(("ALIGN", (column, 1), (column, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    return table


def build_pdf_report(
    report: ReportData,
    username: str,
    currency: str,
    generated_on: date | None = None,
) -> bytes:
    if currency not in CURRENCY_SYMBOLS:
        raise ValueError(f"Unsupported currency: {currency}")
    font_names = _register_unicode_fonts(currency) or ("Helvetica", "Helvetica-Bold")
    regular_font, bold_font = font_names
    supports_symbol = font_names[0] != "Helvetica"
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="FinTrack Financial Report",
        author="FinTrack",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "FinTrackTitle",
        parent=styles["Title"],
        textColor=NAVY,
        fontName=bold_font,
        fontSize=20,
        leading=25,
        alignment=0,
        spaceAfter=5,
    )
    section_style = ParagraphStyle(
        "FinTrackSection",
        parent=styles["Heading2"],
        textColor=NAVY,
        fontName=bold_font,
        fontSize=12,
        leading=15,
        spaceBefore=12,
        spaceAfter=7,
    )
    meta_style = ParagraphStyle(
        "FinTrackMeta",
        parent=styles["BodyText"],
        textColor=MUTED,
        fontName=regular_font,
        fontSize=9,
        leading=13,
    )
    category_style = ParagraphStyle(
        "FinTrackCategory",
        parent=styles["BodyText"],
        fontName=regular_font,
    )

    generated = generated_on or date.today()
    story = [
        Paragraph("FinTrack Financial Report", title_style),
        Paragraph(f"Prepared for {escape(username)}", meta_style),
        Paragraph(f"Generated on {generated.strftime('%d %b %Y')}", meta_style),
        Paragraph(
            "Selected range: "
            f"{report['start_date'].strftime('%d %b %Y')} – "
            f"{report['end_date'].strftime('%d %b %Y')}",
            meta_style,
        ),
        Spacer(1, 12),
        Paragraph("Financial summary", section_style),
    ]

    savings_percentage = (
        f"{report['savings_percentage']:.1f}%"
        if report["savings_percentage"] is not None
        else "Not available"
    )
    summary_rows = [
        ["Metric", "Amount"],
        ["Total income", _pdf_currency(report["income"], currency, supports_symbol)],
        ["Total expenses", _pdf_currency(report["expenses"], currency, supports_symbol)],
        ["Net savings", _pdf_currency(report["net_savings"], currency, supports_symbol)],
        ["Savings percentage", savings_percentage],
        [
            "Average daily expenses",
            _pdf_currency(report["average_daily_expenses"], currency, supports_symbol),
        ],
    ]
    story.append(_styled_table(summary_rows, [330, 165], font_names, (1,)))

    story.extend(
        [
            Paragraph("Category-wise expenses", section_style),
        ]
    )
    category_rows = [["Category", "Expenses"]]
    if report["category_breakdown"]:
        category_rows.extend(
            [
                [
                    Paragraph(escape(str(item["name"])), category_style),
                    _pdf_currency(item["amount"], currency, supports_symbol),
                ]
                for item in report["category_breakdown"]
            ]
        )
    else:
        category_rows.append(["No expenses in the selected date range.", "—"])
    story.append(_styled_table(category_rows, [330, 165], font_names, (1,)))

    story.extend(
        [
            Paragraph("Transaction summary", section_style),
            _styled_table(
                [
                    ["Type", "Transactions", "Amount"],
                    [
                        "Income",
                        str(report["income_transaction_count"]),
                        _pdf_currency(report["income"], currency, supports_symbol),
                    ],
                    [
                        "Expenses",
                        str(report["expense_transaction_count"]),
                        _pdf_currency(report["expenses"], currency, supports_symbol),
                    ],
                    [
                        "Total",
                        str(report["transaction_count"]),
                        _pdf_currency(
                            report["income"] + report["expenses"],
                            currency,
                            supports_symbol,
                        ),
                    ],
                ],
                [180, 130, 185],
                font_names,
                (1, 2),
            ),
        ]
    )
    if report["transaction_count"] == 0:
        story.append(
            Paragraph(
                "No transactions were recorded in the selected date range.",
                meta_style,
            )
        )

    document.build(story)
    return output.getvalue()
