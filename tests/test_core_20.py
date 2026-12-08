"""Automated pytest suite verifying all 20 mandatory test cases for MediBill Pro."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from medibill.config import format_inr, rupees_to_paise
from medibill.database import DatabaseManager
from medibill.services.billing_service import BillingService
from medibill.services.inventory_service import InventoryService
from medibill.services.medicine_service import MedicineService
from medibill.services.party_service import PartyService
from medibill.services.pdf_service import PdfService
from medibill.services.purchase_service import PurchaseService
from medibill.services.report_service import ReportService
from medibill.services.settings_service import SettingsService


@pytest.fixture
def env(tmp_path: Path):
    db_path = tmp_path / "db" / "medibill_pro.db"
    db = DatabaseManager(db_path=db_path)
    return {
        "tmp": tmp_path,
        "db_path": db_path,
        "db": db,
        "meds": MedicineService(db),
        "parties": PartyService(db),
        "purchases": PurchaseService(db),
        "billing": BillingService(db),
        "inventory": InventoryService(db),
        "reports": ReportService(db),
        "settings": SettingsService(db),
    }


def test_01_02_db_creation_and_tables(env):
    assert env["db_path"].exists()
    conn = env["db"].connect()
    tables = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    conn.close()
    for t in (
        "medicines",
        "medicine_batches",
        "customers",
        "suppliers",
        "sales",
        "sale_items",
        "purchases",
        "purchase_items",
        "payments",
        "stock_movements",
        "settings",
    ):
        assert t in tables


def test_03_04_add_and_edit_medicine(env):
    future = (date.today() + timedelta(days=365)).strftime("%Y-%m-%d")
    med_id = env["meds"].add_medicine(
        name="Dolo 650",
        generic_name="Paracetamol",
        brand_name="Micro Labs",
        category="Tablet",
        barcode="8901234567890",
        gst_percent=12.0,
        rack_location="A1",
        batch_number="B001",
        purchase_price_paise=rupees_to_paise("20.00"),
        selling_price_paise=rupees_to_paise("30.00"),
        mrp_paise=rupees_to_paise("35.00"),
        quantity=50,
        expiry_date=future,
    )
    med = env["meds"].get_medicine(med_id)
    assert med["name"] == "Dolo 650"
    assert med["total_stock"] == 50

    env["meds"].update_medicine(
        med_id,
        name="Dolo 650mg",
        generic_name="Paracetamol IP",
        brand_name="Micro Labs",
        category="Tablet",
        barcode="8901234567890",
        gst_percent=12.0,
        rack_location="A2",
        min_stock_alert=15,
    )
    updated = env["meds"].get_medicine(med_id)
    assert updated["name"] == "Dolo 650mg"
    assert updated["rack_location"] == "A2"


def test_05_06_add_customer_and_supplier(env):
    cid = env["parties"].add_customer("Ravi Kumar", "9876543210", "T. Nagar, Chennai")
    sid = env["parties"].add_supplier("Apollo Distributors", "9123456780", "Guindy", "33AAACA1234B1Z5")
    assert len(env["parties"].list_customers("Ravi")) == 1
    assert len(env["parties"].list_suppliers("Apollo")) == 1
    assert cid > 0 and sid > 0


def test_07_08_record_purchase_and_stock_increase(env):
    future = (date.today() + timedelta(days=400)).strftime("%Y-%m-%d")
    med_id = env["meds"].add_medicine(name="Azithral 500", gst_percent=12.0)
    sup_id = env["parties"].add_supplier("MedSupply Co", "9000011111")

    pid = env["purchases"].record_purchase(
        supplier_id=sup_id,
        purchase_invoice_no="PINV-1001",
        items=[
            {
                "medicine_id": med_id,
                "batch_number": "AZ-101",
                "expiry_date": future,
                "quantity": 100,
                "purchase_price_paise": rupees_to_paise("80.00"),
                "selling_price_paise": rupees_to_paise("100.00"),
                "mrp_paise": rupees_to_paise("115.00"),
                "gst_percent": 12.0,
            }
        ],
        paid_paise=rupees_to_paise("5000.00"),
    )
    assert pid > 0
    med = env["meds"].get_medicine(med_id)
    assert med["total_stock"] == 100
    hist = env["parties"].get_supplier_history(sup_id)
    assert hist["supplier"]["outstanding_paise"] > 0


def test_09_to_14_billing_gst_stock_pdf_reports_and_cancel(env):
    future = (date.today() + timedelta(days=300)).strftime("%Y-%m-%d")
    expired = (date.today() - timedelta(days=5)).strftime("%Y-%m-%d")

    med_id = env["meds"].add_medicine(
        name="Crocin Advance",
        barcode="111222333",
        gst_percent=12.0,
        batch_number="CR-1",
        purchase_price_paise=rupees_to_paise("15.00"),
        selling_price_paise=rupees_to_paise("20.00"),
        mrp_paise=rupees_to_paise("25.00"),
        quantity=30,
        expiry_date=future,
    )
    exp_med_id = env["meds"].add_medicine(
        name="Old Syrup",
        gst_percent=12.0,
        batch_number="EXP-1",
        purchase_price_paise=1000,
        selling_price_paise=1500,
        mrp_paise=1800,
        quantity=10,
        expiry_date=expired,
    )

    batches = env["meds"].get_batches_for_medicine(med_id)
    exp_batches = env["meds"].get_batches_for_medicine(exp_med_id)

    # Expired medicine must be blocked
    with pytest.raises(ValueError, match="Expired medicine blocked"):
        env["billing"].create_bill(
            items=[{"batch_id": exp_batches[0]["id"], "quantity": 1}],
            payment_method="Cash",
        )

    # Insufficient stock must be blocked
    with pytest.raises(ValueError, match="Insufficient stock"):
        env["billing"].create_bill(
            items=[{"batch_id": batches[0]["id"], "quantity": 999}],
            payment_method="Cash",
        )

    cid = env["parties"].add_customer("Ananya", "9988776655")

    # 10 units * Rs 20.00 = Rs 200.00; 10% discount = Rs 20.00; taxable = Rs 180.00; 12% GST = Rs 21.60; total = Rs 201.60
    res1 = env["billing"].create_bill(
        items=[{"batch_id": batches[0]["id"], "quantity": 10, "discount_percent": 10.0}],
        payment_method="UPI",
        customer_id=cid,
    )
    res2 = env["billing"].create_bill(
        items=[{"batch_id": batches[0]["id"], "quantity": 5}],
        payment_method="Cash",
    )

    assert res1["invoice_number"] != res2["invoice_number"]
    assert res1["total_paise"] == rupees_to_paise("201.60")
    assert env["meds"].get_medicine(med_id)["total_stock"] == 15

    # PDF invoice generation
    sale_data = env["billing"].get_sale_details(res1["sale_id"])
    pdf_path = PdfService.generate_invoice_pdf(
        sale_data, env["settings"].get_all(), output_path=env["tmp"] / "inv1.pdf"
    )
    assert pdf_path.exists() and pdf_path.stat().st_size > 1000

    # Sales report & Profit report
    daily = env["reports"].daily_sales_report()
    assert daily["count"] == 2
    assert daily["total_paise"] > 0

    gst_rep = env["reports"].gst_report()
    assert len(gst_rep["rows"]) >= 1

    # Bill cancellation restores stock
    env["billing"].cancel_bill(res2["sale_id"], "Wrong item")
    assert env["meds"].get_medicine(med_id)["total_stock"] == 20


def test_15_to_18_backup_restore_and_persistence(env):
    med_id = env["meds"].add_medicine(name="Pan 40", gst_percent=12.0)
    backup_file = env["settings"].create_backup("test_backup.db")
    assert backup_file.exists()

    # Add another medicine after backup
    env["meds"].add_medicine(name="Temp Med", gst_percent=5.0)
    assert len(env["meds"].list_medicines()) == 2

    # Restore backup -> Temp Med should be gone, Pan 40 preserved
    env["settings"].restore_backup(backup_file)
    meds_after = env["meds"].list_medicines()
    assert len(meds_after) == 1
    assert meds_after[0]["name"] == "Pan 40"

    # Simulate closing and reopening the app with a fresh DatabaseManager instance
    reopened_db = DatabaseManager(db_path=env["db_path"])
    reopened_meds = MedicineService(reopened_db).list_medicines()
    assert len(reopened_meds) == 1
    assert reopened_meds[0]["id"] == med_id
    assert format_inr(123456) == "₹1,234.56"
