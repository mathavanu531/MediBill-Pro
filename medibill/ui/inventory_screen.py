"""Inventory Management screen: batch stock, low stock, expiry alerts, adjustments, and movements."""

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

from medibill.config import format_inr
from medibill.ui.widgets import make_text_field, show_form_dialog, show_toast


class InventoryScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx
        self.mode = "batches"

        root = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        seg = MDSegmentedButton(size_hint_y=None, height=dp(42))
        tabs = [
            ("batches", "Stock"),
            ("low", "Low"),
            ("expiry", "Expiry"),
            ("moves", "Moves"),
        ]
        for idx, (key, label) in enumerate(tabs):
            seg.add_widget(
                MDSegmentedButtonItem(
                    MDSegmentButtonLabel(text=label),
                    active=(idx == 0),
                    on_release=lambda _w, k=key: self._set_mode(k),
                )
            )
        root.add_widget(seg)

        scroll = MDScrollView()
        self.list_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll.add_widget(self.list_box)
        root.add_widget(scroll)

        self.add_widget(root)

    def on_pre_enter(self, *_args):
        self.refresh()

    def _set_mode(self, mode: str):
        self.mode = mode
        self.refresh()

    def refresh(self):
        self.list_box.clear_widgets()
        inv = self.app_ctx.inventory

        if self.mode == "batches":
            rows = inv.get_batch_wise_stock()
            if not rows:
                self._empty("No batches in inventory.")
                return
            for b in rows:
                tag = f" [{b['expiry_status']}]" if b["expiry_status"] != "OK" else ""
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="package-variant" if b["expiry_status"] == "OK" else "alert"),
                        MDListItemHeadlineText(text=f"{b['medicine_name']} ({b['batch_number']}){tag}"),
                        MDListItemSupportingText(
                            text=f"Qty: {b['quantity']} | Exp: {b['expiry_date']} | Sell: {format_inr(b['selling_price_paise'])} | Tap to adjust"
                        ),
                        on_release=lambda _w, batch=b: self._open_adjust_dialog(batch),
                    )
                )
        elif self.mode == "low":
            rows = inv.get_low_stock_medicines()
            if not rows:
                self._empty("No low-stock medicines.")
                return
            for m in rows:
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="alert-circle"),
                        MDListItemHeadlineText(text=f"{m['name']}  •  Stock: {m['total_stock']}"),
                        MDListItemSupportingText(text=f"Min Alert: {m['min_stock_alert']} | Rack: {m['rack_location'] or '-'}"),
                    )
                )
        elif self.mode == "expiry":
            expired = inv.get_expired_medicines()
            soon = inv.get_expiring_medicines(30)
            if not expired and not soon:
                self._empty("No expired or expiring-soon batches.")
                return
            for b in expired:
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="calendar-remove"),
                        MDListItemHeadlineText(text=f"[EXPIRED] {b['medicine_name']} ({b['batch_number']})"),
                        MDListItemSupportingText(text=f"Expired: {b['expiry_date']} | Qty: {b['quantity']} (Blocked from POS)"),
                    )
                )
            for b in soon:
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="calendar-alert"),
                        MDListItemHeadlineText(text=f"[EXPIRING] {b['medicine_name']} ({b['batch_number']})"),
                        MDListItemSupportingText(text=f"Expires: {b['expiry_date']} | Qty: {b['quantity']}"),
                    )
                )
        else:
            moves = inv.get_stock_movements(100)
            if not moves:
                self._empty("No stock movements recorded yet.")
                return
            for mv in moves:
                sign = "+" if mv["quantity_change"] > 0 else ""
                self.list_box.add_widget(
                    MDListItem(
                        MDListItemLeadingIcon(icon="swap-vertical"),
                        MDListItemHeadlineText(
                            text=f"{mv['medicine_name']} ({mv['batch_number']})  {sign}{mv['quantity_change']}"
                        ),
                        MDListItemSupportingText(
                            text=f"{mv['movement_type']} | {mv['reason']} | {mv['created_at']}"
                        ),
                    )
                )

    def _empty(self, text: str):
        self.list_box.add_widget(
            MDLabel(text=text, theme_text_color="Secondary", size_hint_y=None, height=dp(44))
        )

    def _open_adjust_dialog(self, batch):
        box = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(130))
        f_delta = make_text_field("Quantity Change (e.g. +5 or -2)", "0")
        f_reason = make_text_field("Reason", "Physical stock audit")
        box.add_widget(f_delta)
        box.add_widget(f_reason)

        def _save():
            try:
                delta = int(f_delta.text.strip())
                self.app_ctx.inventory.adjust_stock(batch["id"], delta, f_reason.text)
                show_toast("Stock adjusted.")
                self.refresh()
                return True
            except Exception as exc:
                show_toast(str(exc))
                return False

        show_form_dialog(f"Adjust {batch['medicine_name']} ({batch['batch_number']})", box, _save)
