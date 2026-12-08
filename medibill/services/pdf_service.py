"""PDF Invoice (A4 & Thermal 80mm) and PDF/CSV Report export service."""

import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

from medibill.config import format_inr, get_invoices_dir, get_reports_dir


def _register_unicode_font() -> str:
    """Register a Unicode TTF font supporting ₹ if available; else fall back to Helvetica."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/system/fonts/Roboto-Regular.ttf",
    ]
    for path in candidates:
        p = Path(path)
        if p.exists():
            try:
                if "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("DejaVuSans", str(p)))
                return "DejaVuSans"
            except Exception:
                pass
    return "Helvetica"


def _fmt_money(paise: int, font_name: str) -> str:
    if font_name == "Helvetica":
        return "Rs." + format_inr(paise, include_symbol=False)
    return format_inr(paise, include_symbol=True)


class PdfService:
    @staticmethod
    def generate_invoice_pdf(
        sale_data: Dict[str, Any],
        settings: Dict[str, str],
        output_path: Optional[Path] = None,
    ) -> Path:
        sale = sale_data["sale"]
        items = sale_data["items"]
        font_name = _register_unicode_font()

        inv_format = settings.get("invoice_format", "A4")
        is_thermal = inv_format.lower().startswith("thermal")

        if output_path is None:
            output_path = get_invoices_dir() / f"{sale['invoice_number']}.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if is_thermal:
            page_size = (80 * mm, max(160 * mm, (95 + len(items) * 14) * mm))
            margins = dict(leftMargin=4 * mm, rightMargin=4 * mm, topMargin=5 * mm, bottomMargin=5 * mm)
        else:
            page_size = A4
            margins = dict(leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)

        doc = SimpleDocTemplate(str(output_path), pagesize=page_size, **margins)
        styles = getSampleStyleSheet()
        base_style = ParagraphStyle(
            "MediBase",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=7.5 if is_thermal else 9.5,
            leading=10 if is_thermal else 13,
        )
        title_style = ParagraphStyle(
            "MediTitle",
            parent=base_style,
            fontName=font_name,
            fontSize=11 if is_thermal else 16,
            leading=14 if is_thermal else 20,
            textColor=colors.HexColor("#00695C"),
        )
        small_style = ParagraphStyle(
            "MediSmall",
            parent=base_style,
            fontName=font_name,
            fontSize=6.8 if is_thermal else 8.5,
            leading=9 if is_thermal else 11,
            textColor=colors.HexColor("#444444"),
        )

        elements: List[Any] = []

        # Pharmacy Header
        logo_path = settings.get("logo_path", "")
        if not is_thermal and logo_path and Path(logo_path).exists():
            try:
                img = Image(logo_path, width=16 * mm, height=16 * mm)
                hdr_tbl = Table(
                    [
                        [
                            img,
                            Paragraph(
                                f"<b>{settings.get('pharmacy_name', 'MediBill Pro Pharmacy')}</b><br/>"
                                f"{settings.get('pharmacy_address', '')}<br/>"
                                f"Phone: {settings.get('pharmacy_phone', '')} | GSTIN: {settings.get('pharmacy_gstin', '')}",
                                base_style,
                            ),
                        ]
                    ],
                    colWidths=[20 * mm, 160 * mm],
                )
                hdr_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
                elements.append(hdr_tbl)
            except Exception:
                elements.append(Paragraph(f"<b>{settings.get('pharmacy_name', 'MediBill Pro Pharmacy')}</b>", title_style))
        else:
            elements.append(Paragraph(f"<b>{settings.get('pharmacy_name', 'MediBill Pro Pharmacy')}</b>", title_style))
            elements.append(
                Paragraph(
                    f"{settings.get('pharmacy_address', '')}<br/>"
                    f"Ph: {settings.get('pharmacy_phone', '')} | GSTIN: {settings.get('pharmacy_gstin', '')}",
                    small_style,
                )
            )

        elements.append(Spacer(1, 4 * mm))
        elements.append(Paragraph("<b>TAX INVOICE</b>", title_style))
        elements.append(Spacer(1, 2 * mm))

        meta_text = (
            f"<b>Invoice No:</b> {sale['invoice_number']} &nbsp;&nbsp; "
            f"<b>Date:</b> {sale['sale_date']}<br/>"
            f"<b>Customer:</b> {sale['customer_name']} "
            f"{'(' + sale['customer_phone'] + ')' if sale.get('customer_phone') else ''}<br/>"
            f"<b>Payment:</b> {sale['payment_method']} &nbsp;&nbsp; "
            f"<b>Status:</b> {sale['status']}"
        )
        elements.append(Paragraph(meta_text, base_style))
        elements.append(Spacer(1, 4 * mm))

        if is_thermal:
            rows = [["Item", "Qty", "Amt"]]
            for it in items:
                rows.append(
                    [
                        f"{it['medicine_name'][:18]}\nB:{it['batch_number']} E:{it['expiry_date']}",
                        str(it["quantity"]),
                        _fmt_money(it["line_total_paise"], font_name),
                    ]
                )
            col_widths = [40 * mm, 10 * mm, 22 * mm]
        else:
            rows = [["#", "Medicine", "Batch / Exp", "Qty", "Rate", "Disc", "GST", "Total"]]
            for idx, it in enumerate(items, start=1):
                rows.append(
                    [
                        str(idx),
                        it["medicine_name"],
                        f"{it['batch_number']}\n{it['expiry_date']}",
                        str(it["quantity"]),
                        _fmt_money(it["unit_price_paise"], font_name),
                        _fmt_money(it["discount_paise"], font_name),
                        f"{it['gst_percent']:.0f}%\n{_fmt_money(it['gst_paise'], font_name)}",
                        _fmt_money(it["line_total_paise"], font_name),
                    ]
                )
            col_widths = [8 * mm, 46 * mm, 26 * mm, 12 * mm, 22 * mm, 20 * mm, 22 * mm, 26 * mm]

        tbl = Table(rows, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 6.8 if is_thermal else 8.5),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#00695C")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(tbl)
        elements.append(Spacer(1, 4 * mm))

        cgst = sale["gst_paise"] // 2
        sgst = sale["gst_paise"] - cgst
        totals_rows = [
            ["Subtotal:", _fmt_money(sale["subtotal_paise"], font_name)],
            ["Discount:", "-" + _fmt_money(sale["discount_paise"], font_name)],
            ["CGST + SGST:", f"{_fmt_money(cgst, font_name)} + {_fmt_money(sgst, font_name)}"],
            ["Grand Total:", _fmt_money(sale["total_paise"], font_name)],
            ["Paid:", _fmt_money(sale["paid_paise"], font_name)],
        ]
        if sale["balance_paise"] > 0:
            totals_rows.append(["Balance Due:", _fmt_money(sale["balance_paise"], font_name)])

        t_widths = [36 * mm, 36 * mm] if is_thermal else [130 * mm, 52 * mm]
        tot_tbl = Table(totals_rows, colWidths=t_widths)
        tot_tbl.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5 if is_thermal else 9.5),
                    ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                    ("LINEABOVE", (0, 3), (-1, 3), 0.8, colors.HexColor("#00695C")),
                    ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#E0F2F1")),
                ]
            )
        )
        elements.append(tot_tbl)
        elements.append(Spacer(1, 6 * mm))
        elements.append(
            Paragraph("Thank you for visiting! Wishing you good health.", small_style)
        )

        doc.build(elements)
        return output_path

    @staticmethod
    def export_report_pdf(report: Dict[str, Any], filename: str = "") -> Path:
        font_name = _register_unicode_font()
        if not filename:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{stamp}.pdf"
        out = get_reports_dir() / filename
        out.parent.mkdir(parents=True, exist_ok=True)

        doc = SimpleDocTemplate(
            str(out),
            pagesize=A4,
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=14 * mm,
            bottomMargin=14 * mm,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "RepTitle", parent=styles["Normal"], fontName=font_name, fontSize=14, textColor=colors.HexColor("#00695C")
        )
        sub_style = ParagraphStyle(
            "RepSub", parent=styles["Normal"], fontName=font_name, fontSize=9.5, spaceAfter=6
        )

        elements = [
            Paragraph(f"<b>{report['title']}</b>", title_style),
            Spacer(1, 2 * mm),
            Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | {report.get('summary', '')}", sub_style),
            Spacer(1, 3 * mm),
        ]

        data = [report["headers"]] + (report["rows"] or [["No records found"] + [""] * (len(report["headers"]) - 1)])
        col_w = (186 * mm) / max(1, len(report["headers"]))
        tbl = Table(data, colWidths=[col_w] * len(report["headers"]), repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#00695C")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(tbl)
        doc.build(elements)
        return out

    @staticmethod
    def export_report_csv(report: Dict[str, Any], filename: str = "") -> Path:
        if not filename:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{stamp}.csv"
        out = get_reports_dir() / filename
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([report["title"]])
            writer.writerow([report.get("summary", "")])
            writer.writerow(report["headers"])
            writer.writerows(report["rows"])
        return out
