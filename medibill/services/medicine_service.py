"""Medicine and batch management service."""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from medibill.config import DATE_FORMAT, DATETIME_FORMAT
from medibill.database import DatabaseManager


class MedicineService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def add_medicine(
        self,
        name: str,
        generic_name: str = "",
        brand_name: str = "",
        category: str = "Tablet",
        barcode: str = "",
        hsn_code: str = "3004",
        gst_percent: float = 12.0,
        rack_location: str = "",
        min_stock_alert: int = 10,
        # Optional initial batch
        batch_number: str = "",
        supplier_id: Optional[int] = None,
        purchase_price_paise: int = 0,
        selling_price_paise: int = 0,
        mrp_paise: int = 0,
        quantity: int = 0,
        expiry_date: str = "",
    ) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Medicine name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)

        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO medicines (
                    name, generic_name, brand_name, category, barcode,
                    hsn_code, gst_percent, rack_location, min_stock_alert,
                    is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    name,
                    generic_name.strip(),
                    brand_name.strip(),
                    category.strip() or "Tablet",
                    barcode.strip(),
                    hsn_code.strip() or "3004",
                    float(gst_percent),
                    rack_location.strip(),
                    int(min_stock_alert),
                    now,
                    now,
                ),
            )
            med_id = cur.lastrowid

            if batch_number.strip():
                if not expiry_date.strip():
                    raise ValueError("Expiry date (YYYY-MM-DD) is required for a batch.")
                batch_cur = conn.execute(
                    """
                    INSERT INTO medicine_batches (
                        medicine_id, batch_number, supplier_id,
                        purchase_price_paise, selling_price_paise, mrp_paise,
                        gst_percent, quantity, expiry_date, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        med_id,
                        batch_number.strip(),
                        supplier_id,
                        int(purchase_price_paise),
                        int(selling_price_paise),
                        int(mrp_paise),
                        float(gst_percent),
                        int(quantity),
                        expiry_date.strip(),
                        now,
                        now,
                    ),
                )
                batch_id = batch_cur.lastrowid
                if int(quantity) != 0:
                    conn.execute(
                        """
                        INSERT INTO stock_movements (
                            medicine_id, batch_id, movement_type, quantity_change,
                            reference_id, reason, created_at
                        ) VALUES (?, ?, 'ADJUSTMENT_IN', ?, NULL, 'Initial opening stock', ?)
                        """,
                        (med_id, batch_id, int(quantity), now),
                    )
            return med_id

    def update_medicine(
        self,
        medicine_id: int,
        name: str,
        generic_name: str = "",
        brand_name: str = "",
        category: str = "Tablet",
        barcode: str = "",
        hsn_code: str = "3004",
        gst_percent: float = 12.0,
        rack_location: str = "",
        min_stock_alert: int = 10,
    ) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Medicine name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            res = conn.execute(
                """
                UPDATE medicines SET
                    name = ?, generic_name = ?, brand_name = ?, category = ?,
                    barcode = ?, hsn_code = ?, gst_percent = ?, rack_location = ?,
                    min_stock_alert = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    generic_name.strip(),
                    brand_name.strip(),
                    category.strip() or "Tablet",
                    barcode.strip(),
                    hsn_code.strip() or "3004",
                    float(gst_percent),
                    rack_location.strip(),
                    int(min_stock_alert),
                    now,
                    medicine_id,
                ),
            )
            if res.rowcount == 0:
                raise ValueError(f"Medicine #{medicine_id} not found.")

    def update_batch(
        self,
        batch_id: int,
        batch_number: str,
        supplier_id: Optional[int],
        purchase_price_paise: int,
        selling_price_paise: int,
        mrp_paise: int,
        gst_percent: float,
        expiry_date: str,
    ) -> None:
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            res = conn.execute(
                """
                UPDATE medicine_batches SET
                    batch_number = ?, supplier_id = ?, purchase_price_paise = ?,
                    selling_price_paise = ?, mrp_paise = ?, gst_percent = ?,
                    expiry_date = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    batch_number.strip(),
                    supplier_id,
                    int(purchase_price_paise),
                    int(selling_price_paise),
                    int(mrp_paise),
                    float(gst_percent),
                    expiry_date.strip(),
                    now,
                    batch_id,
                ),
            )
            if res.rowcount == 0:
                raise ValueError(f"Batch #{batch_id} not found.")

    def delete_medicine(self, medicine_id: int) -> str:
        """Delete medicine if unused, or soft-deactivate if referenced by historical bills/purchases."""
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            used_sales = conn.execute(
                "SELECT 1 FROM sale_items WHERE medicine_id = ? LIMIT 1", (medicine_id,)
            ).fetchone()
            used_purch = conn.execute(
                "SELECT 1 FROM purchase_items WHERE medicine_id = ? LIMIT 1", (medicine_id,)
            ).fetchone()
            if used_sales or used_purch:
                conn.execute(
                    "UPDATE medicines SET is_active = 0, updated_at = ? WHERE id = ?",
                    (now, medicine_id),
                )
                return "deactivated"
            conn.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))
            return "deleted"

    def get_medicine(self, medicine_id: int) -> Optional[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            row = conn.execute(
                """
                SELECT m.*, COALESCE(SUM(b.quantity), 0) AS total_stock
                FROM medicines m
                LEFT JOIN medicine_batches b ON b.medicine_id = m.id
                WHERE m.id = ?
                GROUP BY m.id
                """,
                (medicine_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def list_medicines(self, query: str = "", include_inactive: bool = False) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            where = []
            params: List[Any] = []
            if not include_inactive:
                where.append("m.is_active = 1")
            q = query.strip()
            if q:
                where.append(
                    "(m.name LIKE ? OR m.generic_name LIKE ? OR m.brand_name LIKE ? OR m.barcode = ? OR m.category LIKE ?)"
                )
                like = f"%{q}%"
                params.extend([like, like, like, q, like])
            where_sql = ("WHERE " + " AND ".join(where)) if where else ""
            rows = conn.execute(
                f"""
                SELECT m.*,
                       COALESCE(SUM(b.quantity), 0) AS total_stock,
                       MIN(CASE WHEN b.quantity > 0 THEN b.expiry_date END) AS nearest_expiry
                FROM medicines m
                LEFT JOIN medicine_batches b ON b.medicine_id = m.id
                {where_sql}
                GROUP BY m.id
                ORDER BY m.name ASC
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def search_sellable_batches(self, query: str = "") -> List[Dict[str, Any]]:
        """Search batches for POS billing (includes expired flag so UI/billing can warn & block)."""
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            q = query.strip()
            params: List[Any] = [today]
            filter_sql = ""
            if q:
                filter_sql = """
                    AND (m.name LIKE ? OR m.generic_name LIKE ? OR m.brand_name LIKE ? OR m.barcode = ? OR b.batch_number LIKE ?)
                """
                like = f"%{q}%"
                params.extend([like, like, like, q, like])
            rows = conn.execute(
                f"""
                SELECT b.*, m.name AS medicine_name, m.generic_name, m.brand_name,
                       m.category, m.barcode, m.rack_location,
                       s.name AS supplier_name,
                       CASE WHEN b.expiry_date < ? THEN 1 ELSE 0 END AS is_expired
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                LEFT JOIN suppliers s ON s.id = b.supplier_id
                WHERE m.is_active = 1 AND b.quantity > 0
                {filter_sql}
                ORDER BY m.name ASC, b.expiry_date ASC
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_batches_for_medicine(self, medicine_id: int) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT b.*, s.name AS supplier_name
                FROM medicine_batches b
                LEFT JOIN suppliers s ON s.id = b.supplier_id
                WHERE b.medicine_id = ?
                ORDER BY b.expiry_date ASC
                """,
                (medicine_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
