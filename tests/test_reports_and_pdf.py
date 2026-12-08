"""Extended tests for all 10 reports, thermal PDF invoice, CSV/PDF report exports, and credit settlements."""

from datetime import date, timedelta
from pathlib import Path

from medibill.config import rupees_to_paise
from medibill.database import DatabaseManager
from medibill.services.billing_service import BillingService
from medibill.services.inventory_service import InventoryService
from medibill.services.medicine_service import MedicineService
from medibill.services.party_service import PartyService
from medibill.services.pdf_service import PdfService
from medibill.services.purchase_service import PurchaseService
from medibill.services.report_service import ReportService
from medibill.services.settings_service import SettingsService


def test_all_10_reports_and_exports(tmp_path: Path):
    db = DatabaseManager(db_path=tmp_path / "db" / "test.db")
    meds = MedicineService(db)
    parties = PartyService(db)
    purchases = PurchaseService(db)
    billing = BillingService(db)
    inventory = InventoryService(db)
    reports = ReportService(db)
    settings = SettingsService(db)

    future = (date.today() + timedelta(days=20)).strftime("%Y-%m-%d")
    sup_id = parties.add_supplier("Sun Pharma Dist", "9876500000", "Chennai", "33AABCS1234F1Z2")
    cust_id = parties.add_customer("Karthik", "9840011223", "Adyar")
    med_id = meds.add_medicine(name="Augmentin 625", generic_name="Amoxicillin", gst_percent=12.0)

    purchases.record_purchase(
        supplier_id=sup_id,
        purchase_invoice_no="SUP-501",
        items=[
            {
                "medicine_id": med_id,
                "batch_number": "AUG-01",
                "expiry_date": future,
                "quantity": 40,
                "purchase_price_paise": rupees_to_paise("150.00"),
                "selling_price_paise": rupees_to_paise("200.00"),
                "mrp_paise": rupees_to_paise("220.00"),
                "gst_percent": 12.0,
            }
        ],
        paid_paise=rupees_to_paise("2000.00"),
    )

    batches = meds.get_batches_for_medicine(med_id)
    sale_res = billing.create_bill(
        items=[{"batch_id": batches[0]["id"], "quantity": 5}],
        payment_method="Credit",
        customer_id=cust_id,
    )
    assert sale_res["balance_paise"] > 0

    # Settle partial customer credit
    parties.record_customer_payment(cust_id, rupees_to_paise("500.00"), "UPI")
    assert parties.get_customer_history(cust_id)["customer"]["outstanding_paise"] < sale_res["balance_paise"]

    # Adjust stock manually
    new_qty = inventory.adjust_stock(batches[0]["id"], -2, "Damaged strip")
    assert new_qty == 33
    assert len(inventory.get_stock_movements()) >= 3

    # Verify Dashboard & all 10 reports
    dash = reports.get_dashboard_summary()
    assert dash["total_bills"] == 1
    assert len(dash["chart_7_days"]) == 7

    all_reports = [
        reports.daily_sales_report(),
        reports.monthly_sales_report(),
        reports.yearly_sales_report(),
        reports.profit_report(),
        reports.purchase_report(),
        reports.stock_report(),
        reports.expiry_report(),
        reports.gst_report(),
        reports.customer_outstanding_report(),
        reports.supplier_outstanding_report(),
    ]
    for rep in all_reports:
        assert rep["title"]
        assert len(rep["rows"]) >= 1

    # Thermal 80mm invoice PDF + report PDF & CSV export
    settings.update_many({"invoice_format": "Thermal 80mm"})
    sale_data = billing.get_sale_details(sale_res["sale_id"])
    th_pdf = PdfService.generate_invoice_pdf(
        sale_data, settings.get_all(), output_path=tmp_path / "thermal.pdf"
    )
    assert th_pdf.exists() and th_pdf.stat().st_size > 800

    rep_pdf = PdfService.export_report_pdf(all_reports[0], "daily.pdf")
    rep_csv = PdfService.export_report_csv(all_reports[0], "daily.csv")
    assert rep_pdf.exists() and rep_csv.exists()
