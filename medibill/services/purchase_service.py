"""Purchase management service with automatic batch creation and stock increase."""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List

from medibill.config import DATETIME_FORMAT
from medibill.database import DatabaseManager


def _pct_paise(base_paise: int, pct: float) -> int:
    val = (Decimal(int(base_paise)) * Decimal(str(pct))) / Decimal("100")
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class PurchaseService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def record_purchase(
        self,
        supplier_id: int,
        purchase_invoice_no: str,
        items: List[Dict[str, Any]],
        paid_paise: int = 0,
        notes: str = "",
    ) -> int:
        inv_no = purchase_invoice_no.strip()
        if not inv_no:
            raise ValueError("Purchase invoice number is required.")
        if not items:
            raise ValueError("At least one medicine item is required for purchase.")

        now = datetime.now().strftime(DATETIME_FORMAT)

        with self.db.transaction() as conn:
            sup = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
            if not sup:
                raise ValueError(f"Supplier #{supplier_id} not found.")

            dup = conn.execute(
                "SELECT 1 FROM purchases WHERE purchase_invoice_no = ?", (inv_no,)
            ).fetchone()
            if dup:
                raise ValueError(f"Purchase invoice '{inv_no}' already exists.")

            subtotal_paise = 0
            gst_paise = 0
            prepared_items = []

            for item in items:
                med_id = int(item["medicine_id"])
                batch_no = str(item["batch_number"]).strip()
                expiry = str(item["expiry_date"]).strip()
                qty = int(item["quantity"])
                p_price = int(item["purchase_price_paise"])
                s_price = int(item.get("selling_price_paise") or p_price)
                mrp = int(item.get("mrp_paise") or s_price)
                gst_pct = float(item.get("gst_percent", 12.0))

                if not batch_no:
                    raise ValueError("Batch number is required for all purchase items.")
                if not expiry:
                    raise ValueError("Expiry date (YYYY-MM-DD) is required.")
                if qty <= 0:
                    raise ValueError("Purchase quantity must be greater than zero.")

                line_sub = qty * p_price
                line_gst = _pct_paise(line_sub, gst_pct)
                line_total = line_sub + line_gst
                subtotal_paise += line_sub
                gst_paise += line_gst

                prepared_items.append(
                    {
                        "medicine_id": med_id,
                        "batch_number": batch_no,
                        "expiry_date": expiry,
                        "quantity": qty,
                        "purchase_price_paise": p_price,
                        "selling_price_paise": s_price,
                        "mrp_paise": mrp,
                        "gst_percent": gst_pct,
                        "gst_paise": line_gst,
                        "line_total_paise": line_total,
                    }
                )

            total_paise = subtotal_paise + gst_paise
            paid = max(0, min(int(paid_paise), total_paise))
            balance_paise = total_paise - paid

            cur = conn.execute(
                """
                INSERT INTO purchases (
                    purchase_invoice_no, supplier_id, purchase_date,
                    subtotal_paise, gst_paise, total_paise, paid_paise, balance_paise,
                    notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_no,
                    supplier_id,
                    now,
                    subtotal_paise,
                    gst_paise,
                    total_paise,
                    paid,
                    balance_paise,
                    notes.strip(),
                    now,
                ),
            )
            purchase_id = cur.lastrowid

            for pi in prepared_items:
                existing_batch = conn.execute(
                    "SELECT * FROM medicine_batches WHERE medicine_id = ? AND batch_number = ?",
                    (pi["medicine_id"], pi["batch_number"]),
                ).fetchone()

                if existing_batch:
                    batch_id = existing_batch["id"]
                    new_qty = int(existing_batch["quantity"]) + pi["quantity"]
                    conn.execute(
                        """
                        UPDATE medicine_batches SET
                            supplier_id = ?, purchase_price_paise = ?, selling_price_paise = ?,
                            mrp_paise = ?, gst_percent = ?, quantity = ?, expiry_date = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            supplier_id,
                            pi["purchase_price_paise"],
                            pi["selling_price_paise"],
                            pi["mrp_paise"],
                            pi["gst_percent"],
                            new_qty,
                            pi["expiry_date"],
                            now,
                            batch_id,
                        ),
                    )
                else:
                    bcur = conn.execute(
                        """
                        INSERT INTO medicine_batches (
                            medicine_id, batch_number, supplier_id,
                            purchase_price_paise, selling_price_paise, mrp_paise,
                            gst_percent, quantity, expiry_date, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            pi["medicine_id"],
                            pi["batch_number"],
                            supplier_id,
                            pi["purchase_price_paise"],
                            pi["selling_price_paise"],
                            pi["mrp_paise"],
                            pi["gst_percent"],
                            pi["quantity"],
                            pi["expiry_date"],
                            now,
                            now,
                        ),
                    )
                    batch_id = bcur.lastrowid

                conn.execute(
                    """
                    INSERT INTO purchase_items (
                        purchase_id, medicine_id, batch_id, batch_number, expiry_date,
                        quantity, purchase_price_paise, selling_price_paise, mrp_paise,
                        gst_percent, gst_paise, line_total_paise
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        purchase_id,
                        pi["medicine_id"],
                        batch_id,
                        pi["batch_number"],
                        pi["expiry_date"],
                        pi["quantity"],
                        pi["purchase_price_paise"],
                        pi["selling_price_paise"],
                        pi["mrp_paise"],
                        pi["gst_percent"],
                        pi["gst_paise"],
                        pi["line_total_paise"],
                    ),
                )

                conn.execute(
                    """
                    INSERT INTO stock_movements (
                        medicine_id, batch_id, movement_type, quantity_change,
                        reference_id, reason, created_at
                    ) VALUES (?, ?, 'PURCHASE', ?, ?, ?, ?)
                    """,
                    (
                        pi["medicine_id"],
                        batch_id,
                        pi["quantity"],
                        purchase_id,
                        f"Purchase {inv_no}",
                        now,
                    ),
                )

            if balance_paise > 0:
                conn.execute(
                    "UPDATE suppliers SET outstanding_paise = outstanding_paise + ?, updated_at = ? WHERE id = ?",
                    (balance_paise, now, supplier_id),
                )

            if paid > 0:
                conn.execute(
                    """
                    INSERT INTO payments (
                        party_type, party_id, reference_type, reference_id,
                        amount_paise, payment_method, payment_date, notes, created_at
                    ) VALUES ('SUPPLIER', ?, 'PURCHASE', ?, ?, 'Cash', ?, ?, ?)
                    """,
                    (supplier_id, purchase_id, paid, now, f"Paid on {inv_no}", now),
                )

            return purchase_id

    def list_purchases(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT p.*, s.name AS supplier_name
                FROM purchases p
                JOIN suppliers s ON s.id = p.supplier_id
                ORDER BY p.purchase_date DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
