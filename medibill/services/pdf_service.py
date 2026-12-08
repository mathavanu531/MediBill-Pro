"""PDF Invoice (A4 & Thermal 80mm) and PDF/CSV Report export service using pure-Python fpdf2."""

import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fpdf import FPDF

from medibill.config import format_inr, get_invoices_dir, get_reports_dir


def _find_unicode_font() -> Optional[str]:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/system/fonts/Roboto-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _setup_font(pdf: FPDF) -> str:
    font_path = _find_unicode_font()
    if font_path:
        try:
            pdf.add_font("UniFont", "", font_path)
            pdf.add_font("UniFont", "B", font_path)
            return "UniFont"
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

        inv_format = settings.get("invoice_format", "A4")
        is_thermal = inv_format.lower().startswith("thermal")

        if output_path is None:
            output_path = get_invoices_dir() / f"{sale['invoice_number']}.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if is_thermal:
            page_h = max(160, 105 + len(items) * 14)
            pdf = FPDF(orientation="P", unit="mm", format=(80, page_h))
            pdf.set_margins(4, 5, 4)
        else:
            pdf = FPDF(orientation="P", unit="mm", format="A4")
            pdf.set_margins(14, 14, 14)

        pdf.set_auto_page_break(auto=True, margin=10)
        pdf.add_page()
        font_name = _setup_font(pdf)

        # Pharmacy Header
        logo_path = settings.get("logo_path", "")
        if not is_thermal and logo_path and Path(logo_path).exists():
            try:
                pdf.image(logo_path, x=14, y=14, w=16, h=16)
                pdf.set_xy(34, 14)
            except Exception:
                pass

        pdf.set_font(font_name, "B", 11 if is_thermal else 16)
        pdf.set_text_color(0, 105, 92)
        pdf.cell(0, 7, settings.get("pharmacy_name", "MediBill Pro Pharmacy"), ln=True)

        pdf.set_font(font_name, "", 7 if is_thermal else 9.5)
        pdf.set_text_color(50, 50, 50)
        if not is_thermal and logo_path and Path(logo_path).exists():
            pdf.set_x(34)
        pdf.multi_cell(
            0,
            4.5,
            f"{settings.get('pharmacy_address', '')}\n"
            f"Ph: {settings.get('pharmacy_phone', '')} | GSTIN: {settings.get('pharmacy_gstin', '')}",
        )
        pdf.ln(3)

        pdf.set_font(font_name, "B", 10 if is_thermal else 13)
        pdf.set_text_color(0, 105, 92)
        pdf.cell(0, 6, "TAX INVOICE", ln=True)

        pdf.set_font(font_name, "", 7 if is_thermal else 9.5)
        pdf.set_text_color(20, 20, 20)
        cust_phone = f" ({sale['customer_phone']})" if sale.get("customer_phone") else ""
        pdf.multi_cell(
            0,
            4.5,
            f"Invoice No: {sale['invoice_number']}   Date: {sale['sale_date']}\n"
            f"Customer: {sale['customer_name']}{cust_phone}\n"
            f"Payment: {sale['payment_method']}   Status: {sale['status']}",
        )
        pdf.ln(3)

        # Items Table
        pdf.set_fill_color(0, 105, 92)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(font_name, "B", 6.8 if is_thermal else 8.5)

        if is_thermal:
            widths = [42, 10, 20]
            headers = ["Item", "Qty", "Amount"]
            for w, h in zip(widths, headers):
                pdf.cell(w, 6, h, border=1, fill=True, align="L" if h == "Item" else "R")
            pdf.ln()
            pdf.set_text_color(20, 20, 20)
            pdf.set_font(font_name, "", 6.8)
            for it in items:
                label = f"{it['medicine_name'][:18]} ({it['batch_number']})"
                pdf.cell(widths[0], 5.5, label, border=1)
                pdf.cell(widths[1], 5.5, str(it["quantity"]), border=1, align="R")
                pdf.cell(widths[2], 5.5, _fmt_money(it["line_total_paise"], font_name), border=1, align="R")
                pdf.ln()
        else:
            widths = [8, 48, 28, 12, 22, 18, 20, 26]
            headers = ["#", "Medicine", "Batch/Exp", "Qty", "Rate", "Disc", "GST", "Total"]
            for idx, (w, h) in enumerate(zip(widths, headers)):
                pdf.cell(w, 7, h, border=1, fill=True, align="L" if idx < 3 else "R")
            pdf.ln()
            pdf.set_text_color(20, 20, 20)
            pdf.set_font(font_name, "", 8.2)
            for idx, it in enumerate(items, start=1):
                pdf.cell(widths[0], 6.5, str(idx), border=1)
                pdf.cell(widths[1], 6.5, it["medicine_name"][:26], border=1)
                pdf.cell(widths[2], 6.5, f"{it['batch_number']} / {it['expiry_date']}", border=1)
                pdf.cell(widths[3], 6.5, str(it["quantity"]), border=1, align="R")
                pdf.cell(widths[4], 6.5, _fmt_money(it["unit_price_paise"], font_name), border=1, align="R")
                pdf.cell(widths[5], 6.5, _fmt_money(it["discount_paise"], font_name), border=1, align="R")
                pdf.cell(widths[6], 6.5, f"{it['gst_percent']:.0f}%", border=1, align="R")
                pdf.cell(widths[7], 6.5, _fmt_money(it["line_total_paise"], font_name), border=1, align="R")
                pdf.ln()

        pdf.ln(3)
        cgst = sale["gst_paise"] // 2
        sgst = sale["gst_paise"] - cgst

        summary_rows = [
            ("Subtotal:", _fmt_money(sale["subtotal_paise"], font_name)),
            ("Discount:", "-" + _fmt_money(sale["discount_paise"], font_name)),
            ("CGST + SGST:", f"{_fmt_money(cgst, font_name)} + {_fmt_money(sgst, font_name)}"),
            ("Grand Total:", _fmt_money(sale["total_paise"], font_name)),
            ("Paid:", _fmt_money(sale["paid_paise"], font_name)),
        ]
        if sale["balance_paise"] > 0:
            summary_rows.append(("Balance Due:", _fmt_money(sale["balance_paise"], font_name)))

        label_w = 36 if is_thermal else 132
        val_w = 36 if is_thermal else 50
        for lbl, val in summary_rows:
            is_bold = lbl == "Grand Total:"
            pdf.set_font(font_name, "B" if is_bold else "", 7.5 if is_thermal else 9.5)
            pdf.cell(label_w, 6, lbl, align="R")
            pdf.cell(val_w, 6, val, align="R", ln=True)

        pdf.ln(4)
        pdf.set_font(font_name, "", 6.8 if is_thermal else 8.5)
        pdf.set_text_color(90, 90, 90)
        pdf.cell(0, 5, "Thank you for visiting! Wishing you good health.", ln=True, align="C")

        pdf.output(str(output_path))
        return output_path

    @staticmethod
    def export_report_pdf(report: Dict[str, Any], filename: str = "") -> Path:
        if not filename:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{stamp}.pdf"
        out = get_reports_dir() / filename
        out.parent.mkdir(parents=True, exist_ok=True)

        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_margins(12, 14, 12)
        pdf.set_auto_page_break(auto=True, margin=12)
        pdf.add_page()
        font_name = _setup_font(pdf)

        pdf.set_font(font_name, "B", 14)
        pdf.set_text_color(0, 105, 92)
        pdf.cell(0, 8, report["title"], ln=True)

        pdf.set_font(font_name, "", 9)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 6, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | {report.get('summary', '')}", ln=True)
        pdf.ln(3)

        headers = report["headers"]
        rows = report["rows"] or [["No records found"] + [""] * (len(headers) - 1)]
        col_w = 186.0 / max(1, len(headers))

        pdf.set_fill_color(0, 105, 92)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(font_name, "B", 8)
        for h in headers:
            pdf.cell(col_w, 6.5, str(h)[:22], border=1, fill=True)
        pdf.ln()

        pdf.set_text_color(20, 20, 20)
        pdf.set_font(font_name, "", 8)
        for row in rows:
            for val in row:
                pdf.cell(col_w, 6, str(val)[:24], border=1)
            pdf.ln()

        pdf.output(str(out))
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
