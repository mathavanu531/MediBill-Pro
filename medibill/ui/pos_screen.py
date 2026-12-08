"""Medical Billing / POS Screen with search, barcode lookup, cart, GST/discount, and PDF invoice."""

from typing import Any, Dict, List, Optional

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.list import (
    MDListItem,
    MDListItemHeadlineText,
    MDListItemLeadingIcon,
    MDListItemSupportingText,
)
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.segmentedbutton import (
    MDSegmentedButton,
    MDSegmentedButtonItem,
    MDSegmentButtonLabel,
)

from medibill.config import format_inr
from medibill.services.billing_service import BillingService
from medibill.ui.widgets import make_button, make_text_field, show_form_dialog, show_toast


class POSScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx
        self.cart: List[Dict[str, Any]] = []
        self.selected_customer_id: Optional[int] = None
        self.selected_payment_method: str = "Cash"

        main = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        # Search & Barcode bar
        search_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(54))
        self.search_field = make_text_field("Search medicine name or scan barcode...")
        self.search_field.bind(text=self._on_search_change)
        search_row.add_widget(self.search_field)
        search_row.add_widget(
            make_button("Clear", self._clear_search, style="text")
        )
        main.add_widget(search_row)

        # Scrollable content (Search Results + Cart + Totals)
        scroll = MDScrollView()
        self.body = MDBoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
        self.body.bind(minimum_height=self.body.setter("height"))

        self.results_label = MDLabel(
            text="Available Medicines (Tap to Add)",
            font_style="Label",
            role="large",
            bold=True,
            size_hint_y=None,
            height=dp(24),
        )
        self.body.add_widget(self.results_label)

        self.results_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.results_box.bind(minimum_height=self.results_box.setter("height"))
        self.body.add_widget(self.results_box)

        self.cart_label = MDLabel(
            text="Current Bill Cart (0 items)",
            font_style="Title",
            role="medium",
            bold=True,
            size_hint_y=None,
            height=dp(28),
        )
        self.body.add_widget(self.cart_label)

        self.cart_box = MDBoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.cart_box.bind(minimum_height=self.cart_box.setter("height"))
        self.body.add_widget(self.cart_box)

        # Customer & Discount Card
        cust_card = MDCard(
            orientation="vertical",
            padding=dp(10),
            spacing=dp(8),
            radius=[dp(12)],
            style="outlined",
            size_hint_y=None,
            height=dp(130),
        )
        cust_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(44))
        self.cust_label = MDLabel(text="Customer: Walk-in Customer", bold=True, shorten=True)
        cust_row.add_widget(self.cust_label)
        cust_row.add_widget(make_button("Select", self._open_customer_picker, style="tonal"))
        cust_row.add_widget(make_button("Walk-in", self._reset_walkin, style="text"))
        cust_card.add_widget(cust_row)

        disc_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(54))
        self.bill_disc_field = make_text_field("Overall Bill Discount %", text="0", input_filter="float")
        self.bill_disc_field.bind(text=lambda *_: self._update_totals())
        disc_row.add_widget(self.bill_disc_field)
        cust_card.add_widget(disc_row)
        self.body.add_widget(cust_card)

        # Payment Method Selector
        self.body.add_widget(
            MDLabel(text="Payment Method", font_style="Label", role="large", bold=True, size_hint_y=None, height=dp(22))
        )
        self.pay_seg = MDSegmentedButton(size_hint_y=None, height=dp(44))
        for idx, method in enumerate(("Cash", "UPI", "Card", "Credit")):
            btn = MDSegmentedButtonItem(
                MDSegmentButtonLabel(text=method),
                active=(idx == 0),
                on_release=lambda _w, m=method: self._set_payment_method(m),
            )
            self.pay_seg.add_widget(btn)
        self.body.add_widget(self.pay_seg)

        # Totals Summary Card
        self.totals_card = MDCard(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(4),
            radius=[dp(12)],
            style="elevated",
            size_hint_y=None,
            height=dp(150),
        )
        self.lbl_sub = MDLabel(text="Subtotal: ₹0.00", size_hint_y=None, height=dp(22))
        self.lbl_disc = MDLabel(text="Discount: ₹0.00", size_hint_y=None, height=dp(22))
        self.lbl_gst = MDLabel(text="GST (CGST+SGST): ₹0.00", size_hint_y=None, height=dp(22))
        self.lbl_total = MDLabel(
            text="Grand Total: ₹0.00",
            font_style="Title",
            role="large",
            bold=True,
            theme_text_color="Custom",
            text_color=(0.0, 0.45, 0.39, 1.0),
            size_hint_y=None,
            height=dp(30),
        )
        self.totals_card.add_widget(self.lbl_sub)
        self.totals_card.add_widget(self.lbl_disc)
        self.totals_card.add_widget(self.lbl_gst)
        self.totals_card.add_widget(self.lbl_total)
        self.body.add_widget(self.totals_card)

        # Checkout Action Buttons
        btn_row = MDBoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48))
        btn_row.add_widget(make_button("Clear Cart", self._clear_cart, style="outlined", size_hint_x=0.35))
        btn_row.add_widget(make_button("Generate Bill & PDF", self._checkout, icon="check-circle", size_hint_x=0.65))
        self.body.add_widget(btn_row)

        scroll.add_widget(self.body)
        main.add_widget(scroll)
        self.add_widget(main)

    def on_pre_enter(self, *_args):
        self._load_search_results(self.search_field.text)
        self._render_cart()

    def _clear_search(self, *_args):
        self.search_field.text = ""
        self._load_search_results("")

    def _on_search_change(self, _instance, value: str):
        self._load_search_results(value)

    def _load_search_results(self, query: str):
        self.results_box.clear_widgets()
        batches = self.app_ctx.medicines.search_sellable_batches(query)[:15]
        if not batches:
            self.results_box.add_widget(
                MDLabel(
                    text="No matching medicines in stock.",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height=dp(34),
                )
            )
            return

        for b in batches:
            exp_tag = " [EXPIRED - BLOCKED]" if b["is_expired"] else ""
            item = MDListItem(
                MDListItemLeadingIcon(icon="alert" if b["is_expired"] else "pill"),
                MDListItemHeadlineText(
                    text=f"{b['medicine_name']} ({b['batch_number']})  •  {format_inr(b['selling_price_paise'])}{exp_tag}"
                ),
                MDListItemSupportingText(
                    text=f"Stock: {b['quantity']} | Exp: {b['expiry_date']} | GST: {b['gst_percent']:.0f}% | Rack: {b['rack_location'] or '-'}"
                ),
                on_release=lambda _w, batch=b: self._add_to_cart(batch),
            )
            self.results_box.add_widget(item)

    def _add_to_cart(self, batch: Dict[str, Any]):
        if batch["is_expired"]:
            show_toast(f"Blocked: {batch['medicine_name']} (Batch {batch['batch_number']}) is expired!")
            return
        for entry in self.cart:
            if entry["batch_id"] == batch["id"]:
                if entry["quantity"] + 1 > batch["quantity"]:
                    show_toast(f"Insufficient stock! Max available: {batch['quantity']}")
                    return
                entry["quantity"] += 1
                self._render_cart()
                return

        self.cart.append(
            {
                "batch_id": batch["id"],
                "medicine_id": batch["medicine_id"],
                "medicine_name": batch["medicine_name"],
                "batch_number": batch["batch_number"],
                "expiry_date": batch["expiry_date"],
                "available_qty": batch["quantity"],
                "quantity": 1,
                "unit_price_paise": batch["selling_price_paise"],
                "discount_percent": 0.0,
                "gst_percent": batch["gst_percent"],
            }
        )
        self._render_cart()

    def _render_cart(self):
        self.cart_box.clear_widgets()
        self.cart_label.text = f"Current Bill Cart ({len(self.cart)} items)"

        if not self.cart:
            self.cart_box.add_widget(
                MDLabel(
                    text="Cart is empty. Tap any medicine above to add.",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height=dp(36),
                )
            )
            self._update_totals()
            return

        for idx, item in enumerate(self.cart):
            calc = BillingService.calculate_line(
                item["quantity"],
                item["unit_price_paise"],
                item["discount_percent"],
                item["gst_percent"],
            )
            card = MDCard(
                orientation="vertical",
                padding=dp(8),
                spacing=dp(4),
                radius=[dp(10)],
                style="outlined",
                size_hint_y=None,
                height=dp(88),
            )
            top = MDBoxLayout(orientation="horizontal", spacing=dp(6))
            top.add_widget(
                MDLabel(
                    text=f"{item['medicine_name']} ({item['batch_number']})",
                    bold=True,
                    shorten=True,
                )
            )
            top.add_widget(
                MDLabel(
                    text=format_inr(calc["line_total_paise"]),
                    halign="right",
                    bold=True,
                    size_hint_x=0.35,
                )
            )
            card.add_widget(top)

            ctrl = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(36))
            ctrl.add_widget(
                MDLabel(
                    text=f"Rate: {format_inr(item['unit_price_paise'])} | Disc: {item['discount_percent']:.0f}% | GST: {item['gst_percent']:.0f}%",
                    font_style="Body",
                    role="small",
                    shorten=True,
                )
            )
            ctrl.add_widget(make_button("-", lambda _w, i=idx: self._change_qty(i, -1), style="tonal"))
            ctrl.add_widget(MDLabel(text=str(item["quantity"]), halign="center", size_hint_x=None, width=dp(28), bold=True))
            ctrl.add_widget(make_button("+", lambda _w, i=idx: self._change_qty(i, 1), style="tonal"))
            ctrl.add_widget(make_button("Disc", lambda _w, i=idx: self._edit_item_disc(i), style="text"))
            card.add_widget(ctrl)
            self.cart_box.add_widget(card)

        self._update_totals()

    def _change_qty(self, index: int, delta: int):
        item = self.cart[index]
        new_qty = item["quantity"] + delta
        if new_qty <= 0:
            self.cart.pop(index)
        elif new_qty > item["available_qty"]:
            show_toast(f"Max stock available is {item['available_qty']}.")
            return
        else:
            item["quantity"] = new_qty
        self._render_cart()

    def _edit_item_disc(self, index: int):
        item = self.cart[index]
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(64))
        tf = make_text_field("Item Discount % (0-100)", text=str(item["discount_percent"]), input_filter="float")
        box.add_widget(tf)

        def _save():
            try:
                val = float(tf.text or "0")
                if val < 0 or val > 100:
                    show_toast("Discount must be between 0% and 100%.")
                    return False
                item["discount_percent"] = val
                self._render_cart()
                return True
            except ValueError:
                show_toast("Invalid discount number.")
                return False

        show_form_dialog(f"Discount for {item['medicine_name']}", box, _save)

    def _update_totals(self):
        try:
            bill_disc = float(self.bill_disc_field.text or "0")
        except ValueError:
            bill_disc = 0.0
        preview = BillingService.calculate_bill_preview(self.cart, bill_disc)
        self.lbl_sub.text = f"Subtotal: {format_inr(preview['subtotal_paise'])}"
        self.lbl_disc.text = f"Discount: -{format_inr(preview['discount_paise'])}"
        self.lbl_gst.text = f"GST (CGST+SGST): {format_inr(preview['gst_paise'])}"
        self.lbl_total.text = f"Grand Total: {format_inr(preview['total_paise'])}"

    def _set_payment_method(self, method: str):
        self.selected_payment_method = method

    def _reset_walkin(self, *_args):
        self.selected_customer_id = None
        self.cust_label.text = "Customer: Walk-in Customer"

    def _open_customer_picker(self, *_args):
        customers = self.app_ctx.parties.list_customers()
        if not customers:
            show_toast("No customers saved yet. Add one in Customers & Suppliers.")
            return
        scroll = MDScrollView(size_hint_y=None, height=dp(260))
        lst = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        lst.bind(minimum_height=lst.setter("height"))
        dlg_ref = []

        def _pick(c):
            self.selected_customer_id = c["id"]
            self.cust_label.text = f"Customer: {c['name']} ({c['phone']})"
            if dlg_ref:
                dlg_ref[0].dismiss()

        for c in customers:
            lst.add_widget(
                MDListItem(
                    MDListItemHeadlineText(text=c["name"]),
                    MDListItemSupportingText(text=f"{c['phone']} | Due: {format_inr(c['outstanding_paise'])}"),
                    on_release=lambda _w, cust=c: _pick(cust),
                )
            )
        scroll.add_widget(lst)
        dlg = show_form_dialog("Select Customer", scroll, lambda: True, save_label="Close")
        dlg_ref.append(dlg)

    def _clear_cart(self, *_args):
        self.cart.clear()
        self.bill_disc_field.text = "0"
        self._render_cart()

    def _checkout(self, *_args):
        if not self.cart:
            show_toast("Add at least one medicine to the bill.")
            return
        try:
            bill_disc = float(self.bill_disc_field.text or "0")
        except ValueError:
            bill_disc = 0.0

        try:
            result = self.app_ctx.billing.create_bill(
                items=self.cart,
                payment_method=self.selected_payment_method,
                customer_id=self.selected_customer_id,
                bill_discount_percent=bill_disc,
            )
            sale_id = result["sale_id"]
            sale_data = self.app_ctx.billing.get_sale_details(sale_id)
            settings = self.app_ctx.settings.get_all()
            from medibill.services.pdf_service import PdfService

            pdf_path = PdfService.generate_invoice_pdf(sale_data, settings)
            self.app_ctx.billing.set_pdf_path(sale_id, str(pdf_path))

            self._clear_cart()
            self._load_search_results(self.search_field.text)
            show_toast(f"Bill {result['invoice_number']} saved! Total {format_inr(result['total_paise'])}")
            self.app_ctx.open_invoice_viewer(sale_id)
        except Exception as exc:
            show_toast(str(exc))
