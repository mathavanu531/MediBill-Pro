"""Customer and Supplier management service including credit/outstanding tracking."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from medibill.config import DATETIME_FORMAT
from medibill.database import DatabaseManager


class PartyService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    # --- Customers ---
    def add_customer(self, name: str, phone: str = "", address: str = "") -> int:
        name = name.strip()
        if not name:
            raise ValueError("Customer name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO customers (name, phone, address, outstanding_paise, created_at, updated_at)
                VALUES (?, ?, ?, 0, ?, ?)
                """,
                (name, phone.strip(), address.strip(), now, now),
            )
            return cur.lastrowid

    def update_customer(self, customer_id: int, name: str, phone: str = "", address: str = "") -> None:
        name = name.strip()
        if not name:
            raise ValueError("Customer name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            res = conn.execute(
                "UPDATE customers SET name = ?, phone = ?, address = ?, updated_at = ? WHERE id = ?",
                (name, phone.strip(), address.strip(), now, customer_id),
            )
            if res.rowcount == 0:
                raise ValueError(f"Customer #{customer_id} not found.")

    def list_customers(self, query: str = "") -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            q = query.strip()
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    "SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? ORDER BY name ASC",
                    (like, like),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM customers ORDER BY name ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_customer_history(self, customer_id: int) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            cust = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if not cust:
                raise ValueError(f"Customer #{customer_id} not found.")
            sales = conn.execute(
                "SELECT * FROM sales WHERE customer_id = ? ORDER BY sale_date DESC", (customer_id,)
            ).fetchall()
            payments = conn.execute(
                "SELECT * FROM payments WHERE party_type = 'CUSTOMER' AND party_id = ? ORDER BY payment_date DESC",
                (customer_id,),
            ).fetchall()
            return {
                "customer": dict(cust),
                "sales": [dict(s) for s in sales],
                "payments": [dict(p) for p in payments],
            }
        finally:
            conn.close()

    def record_customer_payment(
        self, customer_id: int, amount_paise: int, payment_method: str = "Cash", notes: str = ""
    ) -> int:
        if amount_paise <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            cust = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if not cust:
                raise ValueError(f"Customer #{customer_id} not found.")
            new_balance = max(0, int(cust["outstanding_paise"]) - int(amount_paise))
            conn.execute(
                "UPDATE customers SET outstanding_paise = ?, updated_at = ? WHERE id = ?",
                (new_balance, now, customer_id),
            )
            cur = conn.execute(
                """
                INSERT INTO payments (
                    party_type, party_id, reference_type, reference_id,
                    amount_paise, payment_method, payment_date, notes, created_at
                ) VALUES ('CUSTOMER', ?, 'SETTLEMENT', NULL, ?, ?, ?, ?, ?)
                """,
                (customer_id, int(amount_paise), payment_method, now, notes.strip(), now),
            )
            return cur.lastrowid

    # --- Suppliers ---
    def add_supplier(
        self, name: str, phone: str = "", address: str = "", gstin: str = ""
    ) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Supplier name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO suppliers (name, phone, address, gstin, outstanding_paise, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (name, phone.strip(), address.strip(), gstin.strip().upper(), now, now),
            )
            return cur.lastrowid

    def update_supplier(
        self, supplier_id: int, name: str, phone: str = "", address: str = "", gstin: str = ""
    ) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Supplier name is required.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            res = conn.execute(
                """
                UPDATE suppliers SET name = ?, phone = ?, address = ?, gstin = ?, updated_at = ?
                WHERE id = ?
                """,
                (name, phone.strip(), address.strip(), gstin.strip().upper(), now, supplier_id),
            )
            if res.rowcount == 0:
                raise ValueError(f"Supplier #{supplier_id} not found.")

    def list_suppliers(self, query: str = "") -> List[Dict[str, Any]]:
        conn = self.db.connect()
        try:
            q = query.strip()
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    "SELECT * FROM suppliers WHERE name LIKE ? OR phone LIKE ? ORDER BY name ASC",
                    (like, like),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM suppliers ORDER BY name ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_supplier_history(self, supplier_id: int) -> Dict[str, Any]:
        conn = self.db.connect()
        try:
            sup = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
            if not sup:
                raise ValueError(f"Supplier #{supplier_id} not found.")
            purchases = conn.execute(
                "SELECT * FROM purchases WHERE supplier_id = ? ORDER BY purchase_date DESC",
                (supplier_id,),
            ).fetchall()
            payments = conn.execute(
                "SELECT * FROM payments WHERE party_type = 'SUPPLIER' AND party_id = ? ORDER BY payment_date DESC",
                (supplier_id,),
            ).fetchall()
            return {
                "supplier": dict(sup),
                "purchases": [dict(p) for p in purchases],
                "payments": [dict(p) for p in payments],
            }
        finally:
            conn.close()

    def record_supplier_payment(
        self, supplier_id: int, amount_paise: int, payment_method: str = "UPI", notes: str = ""
    ) -> int:
        if amount_paise <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            sup = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
            if not sup:
                raise ValueError(f"Supplier #{supplier_id} not found.")
            new_balance = max(0, int(sup["outstanding_paise"]) - int(amount_paise))
            conn.execute(
                "UPDATE suppliers SET outstanding_paise = ?, updated_at = ? WHERE id = ?",
                (new_balance, now, supplier_id),
            )
            cur = conn.execute(
                """
                INSERT INTO payments (
                    party_type, party_id, reference_type, reference_id,
                    amount_paise, payment_method, payment_date, notes, created_at
                ) VALUES ('SUPPLIER', ?, 'SETTLEMENT', NULL, ?, ?, ?, ?, ?)
                """,
                (supplier_id, int(amount_paise), payment_method, now, notes.strip(), now),
            )
            return cur.lastrowid
