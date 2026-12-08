"""Dashboard analytics and all 10 pharmacy & GST reports."""

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from medibill.config import DATE_FORMAT, format_inr
from medibill.database import DatabaseManager


class ReportService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_dashboard_summary(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            month_prefix = date.today().strftime("%Y-%m")

            today_sales = conn.execute(
                "SELECT COALESCE(SUM(total_paise), 0) AS s FROM sales WHERE status = 'COMPLETED' AND sale_date LIKE ?",
                (f"{today}%",),
            ).fetchone()["s"]

            month_sales = conn.execute(
                "SELECT COALESCE(SUM(total_paise), 0) AS s FROM sales WHERE status = 'COMPLETED' AND sale_date LIKE ?",
                (f"{month_prefix}%",),
            ).fetchone()["s"]

            total_bills = conn.execute(
                "SELECT COUNT(*) AS c FROM sales WHERE status = 'COMPLETED'"
            ).fetchone()["c"]

            # Gross profit = sum((unit_price - purchase_price) * qty - discount) on completed sales
            profit_row = conn.execute(
                """
                SELECT COALESCE(SUM((si.unit_price_paise - si.purchase_price_paise) * si.quantity - si.discount_paise), 0) AS p
                FROM sale_items si
                JOIN sales s ON s.id = si.sale_id
                WHERE s.status = 'COMPLETED'
                """
            ).fetchone()
            total_profit = profit_row["p"]

            total_medicines = conn.execute(
                "SELECT COUNT(*) AS c FROM medicines WHERE is_active = 1"
            ).fetchone()["c"]

            low_stock_count = conn.execute(
                """
                SELECT COUNT(*) AS c FROM (
                    SELECT m.id, m.min_stock_alert, COALESCE(SUM(b.quantity), 0) AS qty
                    FROM medicines m
                    LEFT JOIN medicine_batches b ON b.medicine_id = m.id
                    WHERE m.is_active = 1
                    GROUP BY m.id
                    HAVING qty <= m.min_stock_alert
                )
                """
            ).fetchone()["c"]

            expired_count = conn.execute(
                """
                SELECT COUNT(*) AS c
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                WHERE m.is_active = 1 AND b.quantity > 0 AND b.expiry_date < ?
                """,
                (today,),
            ).fetchone()["c"]

            recent = conn.execute(
                """
                SELECT id, invoice_number, customer_name, sale_date, total_paise, payment_method, status
                FROM sales
                ORDER BY sale_date DESC, id DESC
                LIMIT 8
                """
            ).fetchall()

            # Last 7 days sales for dashboard bar chart
            chart_days = []
            for offset in range(6, -1, -1):
                d = (date.today() - timedelta(days=offset)).strftime(DATE_FORMAT)
                val = conn.execute(
                    "SELECT COALESCE(SUM(total_paise), 0) AS s FROM sales WHERE status = 'COMPLETED' AND sale_date LIKE ?",
                    (f"{d}%",),
                ).fetchone()["s"]
                chart_days.append({"date": d, "label": d[5:], "total_paise": val})

            return {
                "today_sales_paise": today_sales,
                "month_sales_paise": month_sales,
                "total_profit_paise": total_profit,
                "total_bills": total_bills,
                "total_medicines": total_medicines,
                "low_stock_count": low_stock_count,
                "expired_count": expired_count,
                "recent_transactions": [dict(r) for r in recent],
                "chart_7_days": chart_days,
            }
        finally:
            conn.close()

    def daily_sales_report(self, target_date: Optional[str] = None) -> Dict[str, Any]:
        d = target_date or date.today().strftime(DATE_FORMAT)
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT invoice_number, customer_name, sale_date, payment_method,
                       subtotal_paise, discount_paise, gst_paise, total_paise, status
                FROM sales
                WHERE sale_date LIKE ?
                ORDER BY sale_date DESC
                """,
                (f"{d}%",),
            ).fetchall()
            completed = [r for r in rows if r["status"] == "COMPLETED"]
            total = sum(r["total_paise"] for r in completed)
            return {
                "title": f"Daily Sales Report ({d})",
                "headers": ["Invoice #", "Customer", "Method", "GST", "Total", "Status"],
                "rows": [
                    [
                        r["invoice_number"],
                        r["customer_name"],
                        r["payment_method"],
                        format_inr(r["gst_paise"]),
                        format_inr(r["total_paise"]),
                        r["status"],
                    ]
                    for r in rows
                ],
                "summary": f"Completed Bills: {len(completed)} | Total Sales: {format_inr(total)}",
                "total_paise": total,
                "count": len(completed),
            }
        finally:
            conn.close()

    def monthly_sales_report(self, year_month: Optional[str] = None) -> Dict[str, Any]:
        ym = year_month or date.today().strftime("%Y-%m")
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT substr(sale_date, 1, 10) AS day,
                       COUNT(*) AS bills,
                       COALESCE(SUM(subtotal_paise), 0) AS sub,
                       COALESCE(SUM(discount_paise), 0) AS disc,
                       COALESCE(SUM(gst_paise), 0) AS gst,
                       COALESCE(SUM(total_paise), 0) AS total
                FROM sales
                WHERE status = 'COMPLETED' AND sale_date LIKE ?
                GROUP BY day
                ORDER BY day DESC
                """,
                (f"{ym}%",),
            ).fetchall()
            grand = sum(r["total"] for r in rows)
            return {
                "title": f"Monthly Sales Report ({ym})",
                "headers": ["Date", "Bills", "Subtotal", "Discount", "GST", "Total"],
                "rows": [
                    [
                        r["day"],
                        str(r["bills"]),
                        format_inr(r["sub"]),
                        format_inr(r["disc"]),
                        format_inr(r["gst"]),
                        format_inr(r["total"]),
                    ]
                    for r in rows
                ],
                "summary": f"Month Total: {format_inr(grand)}",
                "total_paise": grand,
            }
        finally:
            conn.close()

    def yearly_sales_report(self, year: Optional[str] = None) -> Dict[str, Any]:
        yr = year or date.today().strftime("%Y")
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT substr(sale_date, 1, 7) AS month,
                       COUNT(*) AS bills,
                       COALESCE(SUM(gst_paise), 0) AS gst,
                       COALESCE(SUM(total_paise), 0) AS total
                FROM sales
                WHERE status = 'COMPLETED' AND sale_date LIKE ?
                GROUP BY month
                ORDER BY month DESC
                """,
                (f"{yr}%",),
            ).fetchall()
            grand = sum(r["total"] for r in rows)
            return {
                "title": f"Yearly Sales Report ({yr})",
                "headers": ["Month", "Bills", "GST", "Total Sales"],
                "rows": [
                    [r["month"], str(r["bills"]), format_inr(r["gst"]), format_inr(r["total"])]
                    for r in rows
                ],
                "summary": f"Year {yr} Total: {format_inr(grand)}",
                "total_paise": grand,
            }
        finally:
            conn.close()

    def profit_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT s.invoice_number, substr(s.sale_date, 1, 10) AS day,
                       COALESCE(SUM(si.unit_price_paise * si.quantity - si.discount_paise), 0) AS revenue,
                       COALESCE(SUM(si.purchase_price_paise * si.quantity), 0) AS cost,
                       COALESCE(SUM((si.unit_price_paise - si.purchase_price_paise) * si.quantity - si.discount_paise), 0) AS profit
                FROM sales s
                JOIN sale_items si ON si.sale_id = s.id
                WHERE s.status = 'COMPLETED'
                GROUP BY s.id
                ORDER BY s.sale_date DESC
                """
            ).fetchall()
            total_profit = sum(r["profit"] for r in rows)
            return {
                "title": "Profit Report",
                "headers": ["Invoice #", "Date", "Net Revenue", "Cost", "Profit"],
                "rows": [
                    [
                        r["invoice_number"],
                        r["day"],
                        format_inr(r["revenue"]),
                        format_inr(r["cost"]),
                        format_inr(r["profit"]),
                    ]
                    for r in rows
                ],
                "summary": f"Total Gross Profit: {format_inr(total_profit)}",
                "total_profit_paise": total_profit,
            }
        finally:
            conn.close()

    def purchase_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT p.purchase_invoice_no, s.name AS supplier_name,
                       substr(p.purchase_date, 1, 10) AS day,
                       p.subtotal_paise, p.gst_paise, p.total_paise, p.balance_paise
                FROM purchases p
                JOIN suppliers s ON s.id = p.supplier_id
                ORDER BY p.purchase_date DESC
                """
            ).fetchall()
            total = sum(r["total_paise"] for r in rows)
            return {
                "title": "Purchase Report",
                "headers": ["Purchase Inv", "Supplier", "Date", "GST", "Total", "Balance"],
                "rows": [
                    [
                        r["purchase_invoice_no"],
                        r["supplier_name"],
                        r["day"],
                        format_inr(r["gst_paise"]),
                        format_inr(r["total_paise"]),
                        format_inr(r["balance_paise"]),
                    ]
                    for r in rows
                ],
                "summary": f"Total Purchases: {format_inr(total)}",
            }
        finally:
            conn.close()

    def stock_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT m.name, b.batch_number, b.expiry_date, b.quantity,
                       b.purchase_price_paise, b.selling_price_paise,
                       (b.quantity * b.purchase_price_paise) AS stock_val
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                WHERE m.is_active = 1 AND b.quantity > 0
                ORDER BY m.name ASC, b.expiry_date ASC
                """
            ).fetchall()
            total_val = sum(r["stock_val"] for r in rows)
            return {
                "title": "Current Stock Valuation Report",
                "headers": ["Medicine", "Batch", "Expiry", "Qty", "Sell Price", "Stock Value"],
                "rows": [
                    [
                        r["name"],
                        r["batch_number"],
                        r["expiry_date"],
                        str(r["quantity"]),
                        format_inr(r["selling_price_paise"]),
                        format_inr(r["stock_val"]),
                    ]
                    for r in rows
                ],
                "summary": f"Total Stock Cost Value: {format_inr(total_val)}",
            }
        finally:
            conn.close()

    def expiry_report(self, days: int = 60) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            cutoff = (date.today() + timedelta(days=days)).strftime(DATE_FORMAT)
            rows = conn.execute(
                """
                SELECT m.name, b.batch_number, b.expiry_date, b.quantity,
                       CASE WHEN b.expiry_date < ? THEN 'EXPIRED' ELSE 'EXPIRING SOON' END AS status
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                WHERE m.is_active = 1 AND b.quantity > 0 AND b.expiry_date <= ?
                ORDER BY b.expiry_date ASC
                """,
                (today, cutoff),
            ).fetchall()
            return {
                "title": f"Expiry Report (Expired & Next {days} Days)",
                "headers": ["Medicine", "Batch", "Expiry Date", "Qty", "Status"],
                "rows": [
                    [r["name"], r["batch_number"], r["expiry_date"], str(r["quantity"]), r["status"]]
                    for r in rows
                ],
                "summary": f"Flagged Batches: {len(rows)}",
            }
        finally:
            conn.close()

    def gst_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT si.gst_percent,
                       COALESCE(SUM(si.unit_price_paise * si.quantity - si.discount_paise), 0) AS taxable,
                       COALESCE(SUM(si.gst_paise), 0) AS gst_total
                FROM sale_items si
                JOIN sales s ON s.id = si.sale_id
                WHERE s.status = 'COMPLETED'
                GROUP BY si.gst_percent
                ORDER BY si.gst_percent ASC
                """
            ).fetchall()
            total_gst = sum(r["gst_total"] for r in rows)
            return {
                "title": "GST Summary Report (CGST + SGST)",
                "headers": ["GST Slab %", "Taxable Value", "CGST", "SGST", "Total GST"],
                "rows": [
                    [
                        f"{r['gst_percent']:.1f}%",
                        format_inr(r["taxable"]),
                        format_inr(r["gst_total"] // 2),
                        format_inr(r["gst_total"] - (r["gst_total"] // 2)),
                        format_inr(r["gst_total"]),
                    ]
                    for r in rows
                ],
                "summary": f"Total Output GST: {format_inr(total_gst)}",
            }
        finally:
            conn.close()

    def customer_outstanding_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                "SELECT name, phone, address, outstanding_paise FROM customers WHERE outstanding_paise > 0 ORDER BY outstanding_paise DESC"
            ).fetchall()
            total = sum(r["outstanding_paise"] for r in rows)
            return {
                "title": "Customer Outstanding Report",
                "headers": ["Customer", "Phone", "Address", "Outstanding"],
                "rows": [
                    [r["name"], r["phone"], r["address"], format_inr(r["outstanding_paise"])]
                    for r in rows
                ],
                "summary": f"Total Receivable: {format_inr(total)}",
            }
        finally:
            conn.close()

    def supplier_outstanding_report(self) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                "SELECT name, phone, gstin, outstanding_paise FROM suppliers WHERE outstanding_paise > 0 ORDER BY outstanding_paise DESC"
            ).fetchall()
            total = sum(r["outstanding_paise"] for r in rows)
            return {
                "title": "Supplier Outstanding Report",
                "headers": ["Supplier", "Phone", "GSTIN", "Outstanding"],
                "rows": [
                    [r["name"], r["phone"], r["gstin"], format_inr(r["outstanding_paise"])]
                    for r in rows
                ],
                "summary": f"Total Payable: {format_inr(total)}",
            }
        finally:
            conn.close()
