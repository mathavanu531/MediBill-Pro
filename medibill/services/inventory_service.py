"""Inventory management service for stock levels, alerts, expiry, adjustments, and movements."""

from datetime import date, datetime, timedelta
from typing import Any, Dict, List

from medibill.config import DATE_FORMAT, DATETIME_FORMAT, EXPIRY_WARNING_DAYS
from medibill.database import DatabaseManager


class InventoryService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_batch_wise_stock(self) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            soon = (date.today() + timedelta(days=EXPIRY_WARNING_DAYS)).strftime(DATE_FORMAT)
            rows = conn.execute(
                """
                SELECT b.*, m.name AS medicine_name, m.generic_name, m.rack_location,
                       m.min_stock_alert, s.name AS supplier_name,
                       CASE
                           WHEN b.expiry_date < ? THEN 'EXPIRED'
                           WHEN b.expiry_date <= ? THEN 'EXPIRING_SOON'
                           ELSE 'OK'
                       END AS expiry_status
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                LEFT JOIN suppliers s ON s.id = b.supplier_id
                WHERE m.is_active = 1
                ORDER BY b.expiry_date ASC, m.name ASC
                """,
                (today, soon),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_low_stock_medicines(self) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT m.id, m.name, m.generic_name, m.rack_location, m.min_stock_alert,
                       COALESCE(SUM(b.quantity), 0) AS total_stock
                FROM medicines m
                LEFT JOIN medicine_batches b ON b.medicine_id = m.id
                WHERE m.is_active = 1
                GROUP BY m.id
                HAVING total_stock <= m.min_stock_alert
                ORDER BY total_stock ASC, m.name ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_expiring_medicines(self, days: int = EXPIRY_WARNING_DAYS) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            cutoff = (date.today() + timedelta(days=days)).strftime(DATE_FORMAT)
            rows = conn.execute(
                """
                SELECT b.*, m.name AS medicine_name, m.rack_location
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                WHERE m.is_active = 1 AND b.quantity > 0
                  AND b.expiry_date >= ? AND b.expiry_date <= ?
                ORDER BY b.expiry_date ASC
                """,
                (today, cutoff),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_expired_medicines(self) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            today = date.today().strftime(DATE_FORMAT)
            rows = conn.execute(
                """
                SELECT b.*, m.name AS medicine_name, m.rack_location
                FROM medicine_batches b
                JOIN medicines m ON m.id = b.medicine_id
                WHERE m.is_active = 1 AND b.quantity > 0 AND b.expiry_date < ?
                ORDER BY b.expiry_date ASC
                """,
                (today,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def adjust_stock(self, batch_id: int, quantity_change: int, reason: str = "Manual adjustment") -> int:
        if quantity_change == 0:
            raise ValueError("Adjustment quantity cannot be zero.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            batch = conn.execute(
                "SELECT * FROM medicine_batches WHERE id = ?", (batch_id,)
            ).fetchone()
            if not batch:
                raise ValueError(f"Batch #{batch_id} not found.")
            new_qty = int(batch["quantity"]) + int(quantity_change)
            if new_qty < 0:
                raise ValueError(
                    f"Cannot reduce stock below 0 (current: {batch['quantity']}, change: {quantity_change})."
                )
            conn.execute(
                "UPDATE medicine_batches SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_qty, now, batch_id),
            )
            mtype = "ADJUSTMENT_IN" if quantity_change > 0 else "ADJUSTMENT_OUT"
            conn.execute(
                """
                INSERT INTO stock_movements (
                    medicine_id, batch_id, movement_type, quantity_change,
                    reference_id, reason, created_at
                ) VALUES (?, ?, ?, ?, NULL, ?, ?)
                """,
                (batch["medicine_id"], batch_id, mtype, int(quantity_change), reason.strip(), now),
            )
            return new_qty

    def get_stock_movements(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT sm.*, m.name AS medicine_name, b.batch_number
                FROM stock_movements sm
                JOIN medicines m ON m.id = sm.medicine_id
                JOIN medicine_batches b ON b.id = sm.batch_id
                ORDER BY sm.created_at DESC, sm.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
