"""Medicine Management screen: search, add, edit, delete medicines and view batches."""

from datetime import date, timedelta
from typing import Any, Dict, Optional

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.list import (
    MDListItem,
    MDListItemHeadlineText,
    MDListItemLeadingIcon,
    MDListItemSupportingText,
    MDListItemTertiaryText,
)
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from medibill.config import format_inr, paise_to_rupees, rupees_to_paise
from medibill.ui.widgets import (
    make_button,
    make_text_field,
    show_confirm_dialog,
    show_form_dialog,
    show_toast,
)


class MedicinesScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx

        root = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        top = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(54))
        self.search_field = make_text_field("Search name, generic, brand, barcode...")
        self.search_field.bind(text=lambda _w, v: self.refresh(v))
        top.add_widget(self.search_field)
        top.add_widget(make_button("Add", lambda *_: self.open_medicine_form(), icon="plus"))
        root.add_widget(top)

        scroll = MDScrollView()
        self.list_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll.add_widget(self.list_box)
        root.add_widget(scroll)

        self.add_widget(root)

    def on_pre_enter(self, *_args):
        self.refresh(self.search_field.text)

    def refresh(self, query: str = ""):
        self.list_box.clear_widgets()
        meds = self.app_ctx.medicines.list_medicines(query)
        if not meds:
            self.list_box.add_widget(
                MDLabel(
                    text="No medicines found. Tap 'Add' to add your first medicine.",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height=dp(44),
                )
            )
            return

        for m in meds:
            low_flag = " [LOW]" if m["total_stock"] <= m["min_stock_alert"] else ""
            item = MDListItem(
                MDListItemLeadingIcon(icon="pill"),
                MDListItemHeadlineText(text=f"{m['name']}  •  Stock: {m['total_stock']}{low_flag}"),
                MDListItemSupportingText(
                    text=f"{m['generic_name'] or '-'} | {m['brand_name'] or '-'} | GST {m['gst_percent']:.0f}%"
                ),
                MDListItemTertiaryText(
                    text=f"Rack: {m['rack_location'] or '-'} | Barcode: {m['barcode'] or '-'} | Exp: {m['nearest_expiry'] or '-'}"
                ),
                on_release=lambda _w, med=m: self.open_medicine_actions(med),
            )
            self.list_box.add_widget(item)

    def open_medicine_actions(self, med: Dict[str, Any]):
        batches = self.app_ctx.medicines.get_batches_for_medicine(med["id"])
        scroll = MDScrollView(size_hint_y=None, height=dp(260))
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(
            MDLabel(
                text=f"Generic: {med['generic_name']} | Brand: {med['brand_name']}\n"
                     f"Category: {med['category']} | Rack: {med['rack_location']} | GST: {med['gst_percent']:.0f}%",
                size_hint_y=None,
                height=dp(46),
            )
        )

        btn_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(42))
        dlg_ref = []

        def _edit(*_args):
            if dlg_ref:
                dlg_ref[0].dismiss()
            self.open_medicine_form(med)

        def _delete(*_args):
            if dlg_ref:
                dlg_ref[0].dismiss()
            show_confirm_dialog(
                "Delete Medicine",
                f"Delete '{med['name']}'? (If used in past bills, it will be archived safely.)",
                lambda: self._do_delete(med["id"]),
                confirm_label="Delete",
            )

        btn_row.add_widget(make_button("Edit Medicine", _edit, style="tonal", icon="pencil"))
        btn_row.add_widget(make_button("Delete", _delete, style="outlined", icon="delete"))
        box.add_widget(btn_row)

        box.add_widget(
            MDLabel(text=f"Batches ({len(batches)})", bold=True, size_hint_y=None, height=dp(24))
        )
        for b in batches:
            box.add_widget(
                MDLabel(
                    text=f"• Batch {b['batch_number']} | Qty: {b['quantity']} | Exp: {b['expiry_date']} | Sell: {format_inr(b['selling_price_paise'])}",
                    font_style="Body",
                    role="small",
                    size_hint_y=None,
                    height=dp(24),
                )
            )

        scroll.add_widget(box)
        dlg = show_form_dialog(med["name"], scroll, lambda: True, save_label="Done")
        dlg_ref.append(dlg)

    def _do_delete(self, medicine_id: int):
        res = self.app_ctx.medicines.delete_medicine(medicine_id)
        show_toast(f"Medicine {res}.")
        self.refresh(self.search_field.text)

    def open_medicine_form(self, med: Optional[Dict[str, Any]] = None):
        is_edit = med is not None
        scroll = MDScrollView(size_hint_y=None, height=dp(360))
        form = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, padding=(0, dp(4)))
        form.bind(minimum_height=form.setter("height"))

        default_gst = self.app_ctx.settings.get("default_gst_percent", "12")
        f_name = make_text_field("Medicine Name *", med["name"] if is_edit else "")
        f_gen = make_text_field("Generic Name", med["generic_name"] if is_edit else "")
        f_brand = make_text_field("Brand Name", med["brand_name"] if is_edit else "")
        f_cat = make_text_field("Category (Tablet/Syrup/etc.)", med["category"] if is_edit else "Tablet")
        f_bar = make_text_field("Barcode", med["barcode"] if is_edit else "")
        f_gst = make_text_field("GST %", str(med["gst_percent"]) if is_edit else default_gst, input_filter="float")
        f_rack = make_text_field("Rack / Storage Location", med["rack_location"] if is_edit else "")
        f_min = make_text_field("Min Stock Alert", str(med["min_stock_alert"]) if is_edit else "10", input_filter="int")

        for w in (f_name, f_gen, f_brand, f_cat, f_bar, f_gst, f_rack, f_min):
            form.add_widget(w)

        if not is_edit:
            default_exp = (date.today() + timedelta(days=365)).strftime("%Y-%m-%d")
            form.add_widget(
                MDLabel(text="Initial Batch (Optional)", bold=True, size_hint_y=None, height=dp(26))
            )
            f_batch = make_text_field("Batch Number", "")
            f_qty = make_text_field("Opening Quantity", "0", input_filter="int")
            f_pprice = make_text_field("Purchase Price (₹)", "0", input_filter="float")
            f_sprice = make_text_field("Selling Price (₹)", "0", input_filter="float")
            f_mrp = make_text_field("MRP (₹)", "0", input_filter="float")
            f_exp = make_text_field("Expiry Date (YYYY-MM-DD)", default_exp)
            for w in (f_batch, f_qty, f_pprice, f_sprice, f_mrp, f_exp):
                form.add_widget(w)

        scroll.add_widget(form)

        def _save():
            try:
                if is_edit:
                    self.app_ctx.medicines.update_medicine(
                        medicine_id=med["id"],
                        name=f_name.text,
                        generic_name=f_gen.text,
                        brand_name=f_brand.text,
                        category=f_cat.text,
                        barcode=f_bar.text,
                        gst_percent=float(f_gst.text or "12"),
                        rack_location=f_rack.text,
                        min_stock_alert=int(f_min.text or "10"),
                    )
                    show_toast("Medicine updated.")
                else:
                    self.app_ctx.medicines.add_medicine(
                        name=f_name.text,
                        generic_name=f_gen.text,
                        brand_name=f_brand.text,
                        category=f_cat.text,
                        barcode=f_bar.text,
                        gst_percent=float(f_gst.text or "12"),
                        rack_location=f_rack.text,
                        min_stock_alert=int(f_min.text or "10"),
                        batch_number=f_batch.text,
                        quantity=int(f_qty.text or "0"),
                        purchase_price_paise=rupees_to_paise(f_pprice.text or "0"),
                        selling_price_paise=rupees_to_paise(f_sprice.text or "0"),
                        mrp_paise=rupees_to_paise(f_mrp.text or "0"),
                        expiry_date=f_exp.text,
                    )
                    show_toast("Medicine added.")
                self.refresh(self.search_field.text)
                return True
            except Exception as exc:
                show_toast(str(exc))
                return False

        show_form_dialog("Edit Medicine" if is_edit else "Add Medicine", scroll, _save)
