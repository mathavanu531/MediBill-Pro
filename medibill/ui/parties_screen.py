"""Customers & Suppliers Management screen with history and credit settlement."""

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
from kivymd.uix.segmentedbutton import (
    MDSegmentedButton,
    MDSegmentedButtonItem,
    MDSegmentButtonLabel,
)

from medibill.config import format_inr, rupees_to_paise
from medibill.ui.widgets import make_button, make_text_field, show_form_dialog, show_toast


class PartiesScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx
        self.mode = "customers"

        root = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        seg = MDSegmentedButton(size_hint_y=None, height=dp(42))
        seg.add_widget(
            MDSegmentedButtonItem(
                MDSegmentButtonLabel(text="Customers"),
                active=True,
                on_release=lambda *_: self._set_mode("customers"),
            )
        )
        seg.add_widget(
            MDSegmentedButtonItem(
                MDSegmentButtonLabel(text="Suppliers"),
                active=False,
                on_release=lambda *_: self._set_mode("suppliers"),
            )
        )
        root.add_widget(seg)

        top = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(54))
        self.search_field = make_text_field("Search name or phone...")
        self.search_field.bind(text=lambda _w, v: self.refresh(v))
        top.add_widget(self.search_field)
        top.add_widget(make_button("Add", lambda *_: self.open_add_dialog(), icon="plus"))
        root.add_widget(top)

        scroll = MDScrollView()
        self.list_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll.add_widget(self.list_box)
        root.add_widget(scroll)

        self.add_widget(root)

    def on_pre_enter(self, *_args):
        self.refresh(self.search_field.text)

    def _set_mode(self, mode: str):
        self.mode = mode
        self.refresh(self.search_field.text)

    def refresh(self, query: str = ""):
        self.list_box.clear_widgets()
        if self.mode == "customers":
            rows = self.app_ctx.parties.list_customers(query)
            if not rows:
                self.list_box.add_widget(
                    MDLabel(text="No customers yet. Tap 'Add' to create one.", theme_text_color="Secondary", size_hint_y=None, height=dp(44))
                )
                return
            for c in rows:
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="account"),
                        MDListItemHeadlineText(text=f"{c['name']}  •  Due: {format_inr(c['outstanding_paise'])}"),
                        MDListItemSupportingText(text=f"{c['phone'] or '-'} | {c['address'] or '-'}"),
                        on_release=lambda _w, cust=c: self._open_customer_detail(cust["id"]),
                    )
                )
        else:
            rows = self.app_ctx.parties.list_suppliers(query)
            if not rows:
                self.list_box.add_widget(
                    MDLabel(text="No suppliers yet. Tap 'Add' to create one.", theme_text_color="Secondary", size_hint_y=None, height=dp(44))
                )
                return
            for s in rows:
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="truck"),
                        MDListItemHeadlineText(text=f"{s['name']}  •  Payable: {format_inr(s['outstanding_paise'])}"),
                        MDListItemSupportingText(text=f"{s['phone'] or '-'} | GSTIN: {s['gstin'] or '-'}"),
                        on_release=lambda _w, sup=s: self._open_supplier_detail(sup["id"]),
                    )
                )

    def open_add_dialog(self):
        is_cust = self.mode == "customers"
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(240 if is_cust else 300))
        f_name = make_text_field("Name *")
        f_phone = make_text_field("Phone Number")
        f_addr = make_text_field("Address")
        box.add_widget(f_name)
        box.add_widget(f_phone)
        box.add_widget(f_addr)
        f_gstin = make_text_field("GSTIN") if not is_cust else None
        if f_gstin:
            box.add_widget(f_gstin)

        def _save():
            try:
                if is_cust:
                    self.app_ctx.parties.add_customer(f_name.text, f_phone.text, f_addr.text)
                    show_toast("Customer added.")
                else:
                    self.app_ctx.parties.add_supplier(f_name.text, f_phone.text, f_addr.text, f_gstin.text)
                    show_toast("Supplier added.")
                self.refresh(self.search_field.text)
                return True
            except Exception as exc:
                show_toast(str(exc))
                return False

        show_form_dialog("Add Customer" if is_cust else "Add Supplier", box, _save)

    def _open_customer_detail(self, customer_id: int):
        hist = self.app_ctx.parties.get_customer_history(customer_id)
        cust = hist["customer"]
        scroll = MDScrollView(size_hint_y=None, height=dp(280))
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(
            MDLabel(
                text=f"Phone: {cust['phone']}\nOutstanding Balance: {format_inr(cust['outstanding_paise'])}",
                bold=True,
                size_hint_y=None,
                height=dp(44),
            )
        )
        if cust["outstanding_paise"] > 0:
            f_pay = make_text_field("Receive Payment (₹)", input_filter="float")
            box.add_widget(f_pay)
            dlg_ref = []

            def _pay(*_a):
                try:
                    amt = rupees_to_paise(f_pay.text)
                    self.app_ctx.parties.record_customer_payment(customer_id, amt, "Cash", "Credit settlement")
                    show_toast("Payment recorded.")
                    if dlg_ref:
                        dlg_ref[0].dismiss()
                    self.refresh(self.search_field.text)
                except Exception as exc:
                    show_toast(str(exc))

            box.add_widget(make_button("Record Payment", _pay, icon="cash"))
        else:
            dlg_ref = []

        box.add_widget(MDLabel(text=f"Purchase History ({len(hist['sales'])})", bold=True, size_hint_y=None, height=dp(24)))
        for s in hist["sales"][:15]:
            box.add_widget(
                MDLabel(
                    text=f"• {s['invoice_number']} | {s['sale_date'][:10]} | {format_inr(s['total_paise'])} ({s['payment_method']})",
                    font_style="Body",
                    role="small",
                    size_hint_y=None,
                    height=dp(22),
                )
            )
        scroll.add_widget(box)
        dlg = show_form_dialog(cust["name"], scroll, lambda: True, save_label="Close")
        dlg_ref.append(dlg)

    def _open_supplier_detail(self, supplier_id: int):
        hist = self.app_ctx.parties.get_supplier_history(supplier_id)
        sup = hist["supplier"]
        scroll = MDScrollView(size_hint_y=None, height=dp(280))
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(
            MDLabel(
                text=f"Phone: {sup['phone']} | GSTIN: {sup['gstin']}\nPayable Balance: {format_inr(sup['outstanding_paise'])}",
                bold=True,
                size_hint_y=None,
                height=dp(44),
            )
        )
        dlg_ref = []
        if sup["outstanding_paise"] > 0:
            f_pay = make_text_field("Pay Supplier (₹)", input_filter="float")
            box.add_widget(f_pay)

            def _pay(*_a):
                try:
                    amt = rupees_to_paise(f_pay.text)
                    self.app_ctx.parties.record_supplier_payment(supplier_id, amt, "UPI", "Supplier settlement")
                    show_toast("Supplier payment recorded.")
                    if dlg_ref:
                        dlg_ref[0].dismiss()
                    self.refresh(self.search_field.text)
                except Exception as exc:
                    show_toast(str(exc))

            box.add_widget(make_button("Record Payment", _pay, icon="cash"))

        box.add_widget(MDLabel(text=f"Purchases ({len(hist['purchases'])})", bold=True, size_hint_y=None, height=dp(24)))
        for p in hist["purchases"][:15]:
            box.add_widget(
                MDLabel(
                    text=f"• {p['purchase_invoice_no']} | {p['purchase_date'][:10]} | {format_inr(p['total_paise'])}",
                    font_style="Body",
                    role="small",
                    size_hint_y=None,
                    height=dp(22),
                )
            )
        scroll.add_widget(box)
        dlg = show_form_dialog(sup["name"], scroll, lambda: True, save_label="Close")
        dlg_ref.append(dlg)
