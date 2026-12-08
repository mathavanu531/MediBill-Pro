"""Purchase Management screen: record supplier purchases and auto-increase batch stock."""

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.list import (
    MDListItem,
    MDListItemHeadlineText,
    MDListItemLeadingIcon,
    MDListItemSupportingText,
)
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from medibill.config import format_inr, rupees_to_paise
from medibill.ui.widgets import make_button, make_text_field, show_form_dialog, show_toast


class PurchasesScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx

        root = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        top = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(44))
        top.add_widget(MDLabel(text="Purchase Invoices", font_style="Title", role="medium", bold=True))
        top.add_widget(make_button("New Purchase", lambda *_: self.open_purchase_dialog(), icon="truck-plus"))
        root.add_widget(top)

        scroll = MDScrollView()
        self.list_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll.add_widget(self.list_box)
        root.add_widget(scroll)

        self.add_widget(root)

    def on_pre_enter(self, *_args):
        self.refresh()

    def refresh(self):
        self.list_box.clear_widgets()
        purchases = self.app_ctx.purchases.list_purchases()
        if not purchases:
            self.list_box.add_widget(
                MDLabel(
                    text="No purchases recorded yet. Tap 'New Purchase' to add stock from a supplier.",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height=dp(44),
                )
            )
            return

        for p in purchases:
            self.list_box.add_widget(
                MDListItem(
                    MDListItemLeadingIcon(icon="truck-delivery"),
                    MDListItemHeadlineText(
                        text=f"{p['purchase_invoice_no']}  •  {format_inr(p['total_paise'])}"
                    ),
                    MDListItemSupportingText(
                        text=f"{p['supplier_name']} | Bal: {format_inr(p['balance_paise'])} | {p['purchase_date']}"
                    ),
                )
            )

    def open_purchase_dialog(self):
        suppliers = self.app_ctx.parties.list_suppliers()
        medicines = self.app_ctx.medicines.list_medicines()
        if not suppliers:
            show_toast("Please add a supplier first in Customers & Suppliers.")
            return
        if not medicines:
            show_toast("Please add a medicine first in Medicines.")
            return

        selected_sup: Dict[str, Any] = {"id": suppliers[0]["id"], "name": suppliers[0]["name"]}
        selected_med: Dict[str, Any] = {"id": medicines[0]["id"], "name": medicines[0]["name"], "gst": medicines[0]["gst_percent"]}

        scroll = MDScrollView(size_hint_y=None, height=dp(360))
        form = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, padding=(0, dp(4)))
        form.bind(minimum_height=form.setter("height"))

        sup_lbl = MDLabel(text=f"Supplier: {selected_sup['name']}", bold=True, size_hint_y=None, height=dp(28))
        med_lbl = MDLabel(text=f"Medicine: {selected_med['name']}", bold=True, size_hint_y=None, height=dp(28))

        def _cycle_sup(*_a):
            idx = next((i for i, s in enumerate(suppliers) if s["id"] == selected_sup["id"]), 0)
            nxt = suppliers[(idx + 1) % len(suppliers)]
            selected_sup["id"] = nxt["id"]
            selected_sup["name"] = nxt["name"]
            sup_lbl.text = f"Supplier: {nxt['name']}"

        def _cycle_med(*_a):
            idx = next((i for i, m in enumerate(medicines) if m["id"] == selected_med["id"]), 0)
            nxt = medicines[(idx + 1) % len(medicines)]
            selected_med["id"] = nxt["id"]
            selected_med["name"] = nxt["name"]
            selected_med["gst"] = nxt["gst_percent"]
            med_lbl.text = f"Medicine: {nxt['name']}"
            f_gst.text = str(nxt["gst_percent"])

        sup_row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(40))
        sup_row.add_widget(sup_lbl)
        sup_row.add_widget(make_button("Switch", _cycle_sup, style="tonal"))
        form.add_widget(sup_row)

        med_row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(40))
        med_row.add_widget(med_lbl)
        med_row.add_widget(make_button("Switch", _cycle_med, style="tonal"))
        form.add_widget(med_row)

        default_exp = (date.today() + timedelta(days=365)).strftime("%Y-%m-%d")
        f_inv = make_text_field("Purchase Invoice No *", f"PINV-{date.today().strftime('%Y%m%d')}-01")
        f_batch = make_text_field("Batch Number *", "")
        f_qty = make_text_field("Quantity *", "10", input_filter="int")
        f_pprice = make_text_field("Purchase Price (₹) *", "0", input_filter="float")
        f_sprice = make_text_field("Selling Price (₹) *", "0", input_filter="float")
        f_mrp = make_text_field("MRP (₹)", "0", input_filter="float")
        f_gst = make_text_field("GST %", str(selected_med["gst"]), input_filter="float")
        f_exp = make_text_field("Expiry Date (YYYY-MM-DD) *", default_exp)
        f_paid = make_text_field("Amount Paid Now (₹)", "0", input_filter="float")

        for w in (f_inv, f_batch, f_qty, f_pprice, f_sprice, f_mrp, f_gst, f_exp, f_paid):
            form.add_widget(w)

        scroll.add_widget(form)

        def _save():
            try:
                self.app_ctx.purchases.record_purchase(
                    supplier_id=selected_sup["id"],
                    purchase_invoice_no=f_inv.text,
                    items=[
                        {
                            "medicine_id": selected_med["id"],
                            "batch_number": f_batch.text,
                            "expiry_date": f_exp.text,
                            "quantity": int(f_qty.text or "0"),
                            "purchase_price_paise": rupees_to_paise(f_pprice.text or "0"),
                            "selling_price_paise": rupees_to_paise(f_sprice.text or "0"),
                            "mrp_paise": rupees_to_paise(f_mrp.text or "0"),
                            "gst_percent": float(f_gst.text or "12"),
                        }
                    ],
                    paid_paise=rupees_to_paise(f_paid.text or "0"),
                )
                show_toast("Purchase recorded and stock updated!")
                self.refresh()
                return True
            except Exception as exc:
                show_toast(str(exc))
                return False

        show_form_dialog("Record Medicine Purchase", scroll, _save)
