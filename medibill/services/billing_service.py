"""Medical Billing / POS service with GST, discounts, stock enforcement, and cancellation."""

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from medibill.config import DATE_FORMAT, DATETIME_FORMAT
from medibill.database import DatabaseManager

VALID_PAYMENT_METHODS = ("Cash", "UPI", "Card", "Credit")


def _pct_paise(base_paise: int, pct: float) -> int:
    val = (Decimal(int(base_paise)) * Decimal(str(pct))) / Decimal("100")
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class BillingService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    @staticmethod
    def calculate_line(
        quantity: int,
        unit_price_paise: int,
        discount_percent: float = 0.0,
        gst_percent: float = 0.0,
    ) -> Dict[str, int]:
        qty = int(quantity)
        unit = int(unit_price_paise)
        gross = qty * unit
        disc = _pct_paise(gross, discount_percent)
        taxable = gross - disc
        gst = _pct_paise(taxable, gst_percent)
        total = taxable + gst
        return {
            "gross_paise": gross,
            "discount_paise": disc,
            "taxable_paise": taxable,
            "gst_paise": gst,
            "line_total_paise": total,
        }

    @classmethod
    def calculate_bill_preview(
        cls, items: List[Dict[str, Any]], bill_discount_percent: float = 0.0
    ) -> Dict[str, Any]:
        subtotal = 0
        line_disc_total = 0
        gst_total = 0
        computed_items = []

        for item in items:
            calc = cls.calculate_line(
                quantity=item["quantity"],
                unit_price_paise=item["unit_price_paise"],
                discount_percent=item.get("discount_percent", 0.0),
                gst_percent=item.get("gst_percent", 0.0),
            )
            subtotal += calc["gross_paise"]
            line_disc_total += calc["discount_paise"]
            gst_total += calc["gst_paise"]
            computed_items.append({**item, **calc})

        after_line_disc = subtotal - line_disc_total
        extra_disc = _pct_paise(after_line_disc, bill_discount_percent)
        total_discount = line_disc_total + extra_disc
        # Proportionally adjust GST if overall bill discount is applied
        if bill_discount_percent > 0 and after_line_disc > 0:
            gst_total = _pct_paise(gst_total, 100.0 - float(bill_discount_percent))

        final_total = max(0, subtotal - total_discount + gst_total)
        return {
            "items": computed_items,
            "subtotal_paise": subtotal,
            "discount_paise": total_discount,
            "gst_paise": gst_total,
            "total_paise": final_total,
        }

    def _next_invoice_number(self, conn) -> str:
        prefix = f"INV-{date.today().strftime('%Y%m%d')}-"
        row = conn.execute(
            "SELECT invoice_number FROM sales WHERE invoice_number LIKE ? ORDER BY id DESC LIMIT 1",
            (f"{prefix}%",),
        ).fetchone()
        if row:
            try:
                last_seq = int(row["invoice_number"].split("-")[-1])
            except ValueError:
                last_seq = 0
            seq = last_seq + 1
        else:
            seq = 1
        while True:
            candidate = f"{prefix}{seq:04d}"
            exists = conn.execute(
                "SELECT 1 FROM sales WHERE invoice_number = ?", (candidate,)
            ).fetchone()
            if not exists:
                return candidate
            seq += 1

    def create_bill(
        self,
        items: List[Dict[str, Any]],
        payment_method: str = "Cash",
        customer_id: Optional[int] = None,
        customer_name: str = "Walk-in Customer",
        customer_phone: str = "",
        bill_discount_percent: float = 0.0,
        paid_paise: Optional[int] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        if not items:
            raise ValueError("Cannot create an empty bill. Add at least one medicine.")
        if payment_method not in VALID_PAYMENT_METHODS:
            raise ValueError(f"Unsupported payment method: {payment_method}")
        if payment_method == "Credit" and not customer_id:
            raise ValueError("Please select a registered customer for Credit billing.")

        today_str = date.today().strftime(DATE_FORMAT)
        now_str = datetime.now().strftime(DATETIME_FORMAT)

        with self.db.transaction() as conn:
            resolved_name = customer_name.strip() or "Walk-in Customer"
            resolved_phone = customer_phone.strip()

            if customer_id is not None:
                cust = conn.execute(
                    "SELECT * FROM customers WHERE id = ?", (customer_id,)
                ).fetchone()
                if not cust:
                    raise ValueError(f"Customer #{customer_id} not found.")
                resolved_name = cust["name"]
                resolved_phone = cust["phone"] or resolved_phone

            verified_items = []
            # Aggregate quantities per batch_id in case same batch appears twice
            batch_requested: Dict[int, int] = {}
            for item in items:
                bid = int(item["batch_id"])
                qty = int(item["quantity"])
                if qty <= 0:
                    raise ValueError("Item quantity must be greater than zero.")
                batch_requested[bid] = batch_requested.get(bid, 0) + qty

            batch_cache: Dict[int, Any] = {}
            for bid, total_req_qty in batch_requested.items():
                batch = conn.execute(
                    """
                    SELECT b.*, m.name AS medicine_name, m.gst_percent AS med_gst
                    FROM medicine_batches b
                    JOIN medicines m ON m.id = b.medicine_id
                    WHERE b.id = ?
                    """,
                    (bid,),
                ).fetchone()
                if not batch:
                    raise ValueError(f"Medicine batch #{bid} not found.")
                if batch["expiry_date"] < today_str:
                    raise ValueError(
                        f"Expired medicine blocked: {batch['medicine_name']} "
                        f"(Batch {batch['batch_number']}, expired {batch['expiry_date']})."
                    )
                if int(batch["quantity"]) < total_req_qty:
                    raise ValueError(
                        f"Insufficient stock for {batch['medicine_name']} "
                        f"(Batch {batch['batch_number']}): available {batch['quantity']}, requested {total_req_qty}."
                    )
                batch_cache[bid] = batch

            for item in items:
                batch = batch_cache[int(item["batch_id"])]
                unit_price = int(item.get("unit_price_paise") or batch["selling_price_paise"])
                gst_pct = float(
                    item["gst_percent"]
                    if item.get("gst_percent") is not None
                    else batch["gst_percent"]
                )
                verified_items.append(
                    {
                        "medicine_id": batch["medicine_id"],
                        "batch_id": batch["id"],
                        "medicine_name": batch["medicine_name"],
                        "batch_number": batch["batch_number"],
                        "expiry_date": batch["expiry_date"],
                        "quantity": int(item["quantity"]),
                        "unit_price_paise": unit_price,
                        "purchase_price_paise": int(batch["purchase_price_paise"]),
                        "mrp_paise": int(batch["mrp_paise"]),
                        "discount_percent": float(item.get("discount_percent", 0.0)),
                        "gst_percent": gst_pct,
                    }
                )

            preview = self.calculate_bill_preview(verified_items, bill_discount_percent)
            total_paise = preview["total_paise"]

            if payment_method == "Credit":
                actual_paid = max(0, min(int(paid_paise or 0), total_paise))
            else:
                actual_paid = total_paise if paid_paise is None else max(0, min(int(paid_paise), total_paise))

            balance_paise = total_paise - actual_paid
            invoice_no = self._next_invoice_number(conn)

            cur = conn.execute(
                """
                INSERT INTO sales (
                    invoice_number, customer_id, customer_name, customer_phone,
                    sale_date, subtotal_paise, discount_paise, gst_paise, total_paise,
                    paid_paise, balance_paise, payment_method, status, notes, pdf_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED', ?, '', ?)
                """,
                (
                    invoice_no,
                    customer_id,
                    resolved_name,
                    resolved_phone,
                    now_str,
                    preview["subtotal_paise"],
                    preview["discount_paise"],
                    preview["gst_paise"],
                    total_paise,
                    actual_paid,
                    balance_paise,
                    payment_method,
                    notes.strip(),
                    now_str,
                ),
            )
            sale_id = cur.lastrowid

            for ci in preview["items"]:
                conn.execute(
                    """
                    INSERT INTO sale_items (
                        sale_id, medicine_id, batch_id, medicine_name, batch_number,
                        expiry_date, quantity, unit_price_paise, purchase_price_paise,
                        mrp_paise, discount_percent, discount_paise, gst_percent,
                        gst_paise, line_total_paise
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sale_id,
                        ci["medicine_id"],
                        ci["batch_id"],
                        ci["medicine_name"],
                        ci["batch_number"],
                        ci["expiry_date"],
                        ci["quantity"],
                        ci["unit_price_paise"],
                        ci["purchase_price_paise"],
                        ci["mrp_paise"],
                        ci["discount_percent"],
                        ci["discount_paise"],
                        ci["gst_percent"],
                        ci["gst_paise"],
                        ci["line_total_paise"],
                    ),
                )
                conn.execute(
                    "UPDATE medicine_batches SET quantity = quantity - ?, updated_at = ? WHERE id = ?",
                    (ci["quantity"], now_str, ci["batch_id"]),
                )
                conn.execute(
                    """
                    INSERT INTO stock_movements (
                        medicine_id, batch_id, movement_type, quantity_change,
                        reference_id, reason, created_at
                    ) VALUES (?, ?, 'SALE', ?, ?, ?, ?)
                    """,
                    (
                        ci["medicine_id"],
                        ci["batch_id"],
                        -ci["quantity"],
                        sale_id,
                        f"Bill {invoice_no}",
                        now_str,
                    ),
                )

            if balance_paise > 0 and customer_id is not None:
                conn.execute(
                    "UPDATE customers SET outstanding_paise = outstanding_paise + ?, updated_at = ? WHERE id = ?",
                    (balance_paise, now_str, customer_id),
                )

            if actual_paid > 0 and customer_id is not None:
                conn.execute(
                    """
                    INSERT INTO payments (
                        party_type, party_id, reference_type, reference_id,
                        amount_paise, payment_method, payment_date, notes, created_at
                    ) VALUES ('CUSTOMER', ?, 'SALE', ?, ?, ?, ?, ?, ?)
                    """,
                    (customer_id, sale_id, actual_paid, payment_method, now_str, f"Bill {invoice_no}", now_str),
                )

            return {
                "sale_id": sale_id,
                "invoice_number": invoice_no,
                "total_paise": total_paise,
                "paid_paise": actual_paid,
                "balance_paise": balance_paise,
            }

    def cancel_bill(self, sale_id: int, reason: str = "Customer cancellation") -> None:
        now_str = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
            if not sale:
                raise ValueError(f"Bill #{sale_id} not found.")
            if sale["status"] == "CANCELLED":
                raise ValueError(f"Bill {sale['invoice_number']} is already cancelled.")

            items = conn.execute(
                "SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)
            ).fetchall()

            for item in items:
                conn.execute(
                    "UPDATE medicine_batches SET quantity = quantity + ?, updated_at = ? WHERE id = ?",
                    (item["quantity"], now_str, item["batch_id"]),
                )
                conn.execute(
                    """
                    INSERT INTO stock_movements (
                        medicine_id, batch_id, movement_type, quantity_change,
                        reference_id, reason, created_at
                    ) VALUES (?, ?, 'SALE_CANCEL', ?, ?, ?, ?)
                    """,
                    (
                        item["medicine_id"],
                        item["batch_id"],
                        item["quantity"],
                        sale_id,
                        f"Cancelled {sale['invoice_number']}: {reason}",
                        now_str,
                    ),
                )

            if sale["balance_paise"] > 0 and sale["customer_id"] is not None:
                conn.execute(
                    """
                    UPDATE customers
                    SET outstanding_paise = MAX(0, outstanding_paise - ?), updated_at = ?
                    WHERE id = ?
                    """,
                    (sale["balance_paise"], now_str, sale["customer_id"]),
                )

            conn.execute(
                "UPDATE sales SET status = 'CANCELLED', notes = ? WHERE id = ?",
                (f"{sale['notes']} [CANCELLED: {reason}]".strip(), sale_id),
            )

    def get_sale_details(self, sale_id: int) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
            if not sale:
                raise ValueError(f"Bill #{sale_id} not found.")
            items = conn.execute(
                "SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id ASC", (sale_id,)
            ).fetchall()
            return {"sale": dict(sale), "items": [dict(i) for i in items]}
        finally:
            conn.close()

    def set_pdf_path(self, sale_id: int, pdf_path: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE sales SET pdf_path = ? WHERE id = ?", (pdf_path, sale_id))

    def list_sales(self, query: str = "", limit: int = 100) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            q = query.strip()
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT * FROM sales
                    WHERE invoice_number LIKE ? OR customer_name LIKE ? OR customer_phone LIKE ?
                    ORDER BY sale_date DESC LIMIT ?
                    """,
                    (like, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM sales ORDER BY sale_date DESC LIMIT ?", (limit,)
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
