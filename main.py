"""MediBill Pro - Complete Offline Medical Billing & Pharmacy Management Android App."""

from pathlib import Path

from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.appbar import (
    MDActionTopAppBarButton,
    MDTopAppBar,
    MDTopAppBarLeadingButtonContainer,
    MDTopAppBarTitle,
    MDTopAppBarTrailingButtonContainer,
)
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.navigationbar import (
    MDNavigationBar,
    MDNavigationItem,
    MDNavigationItemIcon,
    MDNavigationItemLabel,
)
from kivymd.uix.navigationdrawer import (
    MDNavigationDrawer,
    MDNavigationDrawerDivider,
    MDNavigationDrawerHeader,
    MDNavigationDrawerItem,
    MDNavigationDrawerItemLeadingIcon,
    MDNavigationDrawerItemText,
    MDNavigationDrawerMenu,
    MDNavigationLayout,
)
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.scrollview import MDScrollView

from medibill.config import APP_NAME, format_inr, get_db_path
from medibill.database import DatabaseManager
from medibill.services.android_bridge import print_pdf, share_pdf
from medibill.services.billing_service import BillingService
from medibill.services.inventory_service import InventoryService
from medibill.services.medicine_service import MedicineService
from medibill.services.party_service import PartyService
from medibill.services.pdf_service import PdfService
from medibill.services.purchase_service import PurchaseService
from medibill.services.report_service import ReportService
from medibill.services.settings_service import SettingsService
from medibill.ui.dashboard_screen import DashboardScreen
from medibill.ui.inventory_screen import InventoryScreen
from medibill.ui.medicines_screen import MedicinesScreen
from medibill.ui.parties_screen import PartiesScreen
from medibill.ui.pos_screen import POSScreen
from medibill.ui.purchases_screen import PurchasesScreen
from medibill.ui.reports_screen import ReportsScreen
from medibill.ui.settings_screen import SettingsScreen
from medibill.ui.widgets import make_button, show_confirm_dialog, show_form_dialog, show_toast

SCREEN_META = [
    ("dashboard", "Dashboard", "view-dashboard"),
    ("pos", "POS / Billing", "receipt-text-plus"),
    ("medicines", "Medicines", "pill"),
    ("inventory", "Inventory", "warehouse"),
    ("purchases", "Purchases", "truck-delivery"),
    ("parties", "Customers & Suppliers", "account-group"),
    ("reports", "Reports", "chart-bar"),
    ("settings", "Settings", "cog"),
]


class MediBillProApp(MDApp):
    title = APP_NAME

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.db = None
        self.settings = None
        self.medicines = None
        self.parties = None
        self.purchases = None
        self.billing = None
        self.inventory = None
        self.reports = None
        self.sm = None
        self.nav_drawer = None
        self.top_title = None

    def init_services(self):
        """Initialize persistent SQLite database and all business services."""
        db_path = get_db_path(self)
        self.db = DatabaseManager(db_path=db_path)
        self.settings = SettingsService(self.db)
        self.medicines = MedicineService(self.db)
        self.parties = PartyService(self.db)
        self.purchases = PurchaseService(self.db)
        self.billing = BillingService(self.db)
        self.inventory = InventoryService(self.db)
        self.reports = ReportService(self.db)

    def build(self):
        self.init_services()
        saved_settings = self.settings.get_all()
        self.theme_cls.primary_palette = saved_settings.get("primary_palette", "Teal")
        self.theme_cls.theme_style = saved_settings.get("theme_style", "Light")

        nav_layout = MDNavigationLayout()

        # Main Screen Container
        content_box = MDBoxLayout(orientation="vertical")

        self.top_title = MDTopAppBarTitle(text="MediBill Pro")
        top_bar = MDTopAppBar(
            MDTopAppBarLeadingButtonContainer(
                MDActionTopAppBarButton(icon="menu", on_release=lambda *_: self.nav_drawer.set_state("open"))
            ),
            self.top_title,
            MDTopAppBarTrailingButtonContainer(
                MDActionTopAppBarButton(icon="refresh", on_release=lambda *_: self.refresh_current())
            ),
            type="small",
        )
        content_box.add_widget(top_bar)

        self.sm = MDScreenManager()
        self.sm.add_widget(DashboardScreen(self, name="dashboard"))
        self.sm.add_widget(POSScreen(self, name="pos"))
        self.sm.add_widget(MedicinesScreen(self, name="medicines"))
        self.sm.add_widget(InventoryScreen(self, name="inventory"))
        self.sm.add_widget(PurchasesScreen(self, name="purchases"))
        self.sm.add_widget(PartiesScreen(self, name="parties"))
        self.sm.add_widget(ReportsScreen(self, name="reports"))
        self.sm.add_widget(SettingsScreen(self, name="settings"))
        content_box.add_widget(self.sm)

        # Bottom Navigation Bar for quick 1-tap switching
        bottom_bar = MDNavigationBar(on_switch_tabs=self._on_bottom_tab)
        for key, label, icon in (
            ("dashboard", "Dashboard", "view-dashboard"),
            ("pos", "Billing", "receipt-text-plus"),
            ("medicines", "Medicines", "pill"),
            ("reports", "Reports", "chart-bar"),
        ):
            item = MDNavigationItem(
                MDNavigationItemIcon(icon=icon),
                MDNavigationItemLabel(text=label),
                active=(key == "dashboard"),
            )
            item.screen_key = key
            bottom_bar.add_widget(item)
        content_box.add_widget(bottom_bar)

        # Navigation Drawer
        self.nav_drawer = MDNavigationDrawer(radius=(0, dp(16), dp(16), 0))
        drawer_menu = MDNavigationDrawerMenu()
        drawer_menu.add_widget(
            MDNavigationDrawerHeader(
                title="MediBill Pro",
                text="Offline Pharmacy & GST Billing",
                padding=(dp(16), dp(16), dp(16), dp(8)),
            )
        )
        drawer_menu.add_widget(MDNavigationDrawerDivider())

        for key, label, icon in SCREEN_META:
            d_item = MDNavigationDrawerItem(
                MDNavigationDrawerItemLeadingIcon(icon=icon),
                MDNavigationDrawerItemText(text=label),
                on_release=lambda _w, k=key: self._drawer_select(k),
            )
            drawer_menu.add_widget(d_item)

        self.nav_drawer.add_widget(drawer_menu)
        nav_layout.add_widget(content_box)
        nav_layout.add_widget(self.nav_drawer)
        return nav_layout

    def _on_bottom_tab(self, _bar, item, _icon, _text):
        key = getattr(item, "screen_key", None)
        if key:
            self.switch_screen(key)

    def _drawer_select(self, key: str):
        self.nav_drawer.set_state("close")
        self.switch_screen(key)

    def switch_screen(self, screen_name: str):
        if self.sm and screen_name in self.sm.screen_names:
            self.sm.current = screen_name
            title_map = {k: lbl for k, lbl, _ in SCREEN_META}
            if self.top_title:
                self.top_title.text = title_map.get(screen_name, APP_NAME)

    def refresh_current(self):
        if self.sm and self.sm.current_screen:
            if hasattr(self.sm.current_screen, "refresh"):
                self.sm.current_screen.refresh()
            elif hasattr(self.sm.current_screen, "on_pre_enter"):
                self.sm.current_screen.on_pre_enter()
            show_toast("Refreshed")

    def apply_theme(self, theme_style: str):
        if theme_style in ("Light", "Dark"):
            self.theme_cls.theme_style = theme_style

    def open_invoice_viewer(self, sale_id: int):
        """Show invoice details with Share PDF, Print PDF, and Cancel Bill actions."""
        data = self.billing.get_sale_details(sale_id)
        sale = data["sale"]
        items = data["items"]
        settings = self.settings.get_all()

        pdf_path = Path(sale["pdf_path"]) if sale.get("pdf_path") else None
        if not pdf_path or not pdf_path.exists():
            pdf_path = PdfService.generate_invoice_pdf(data, settings)
            self.billing.set_pdf_path(sale_id, str(pdf_path))

        scroll = MDScrollView(size_hint_y=None, height=dp(300))
        box = MDBoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(
            MDLabel(
                text=f"Invoice: {sale['invoice_number']} ({sale['status']})\n"
                     f"Customer: {sale['customer_name']} | Method: {sale['payment_method']}\n"
                     f"Date: {sale['sale_date']}",
                bold=True,
                size_hint_y=None,
                height=dp(58),
            )
        )
        for it in items:
            box.add_widget(
                MDLabel(
                    text=f"• {it['medicine_name']} ({it['batch_number']}) x{it['quantity']} = {format_inr(it['line_total_paise'])}",
                    font_style="Body",
                    role="small",
                    size_hint_y=None,
                    height=dp(24),
                )
            )
        box.add_widget(
            MDLabel(
                text=f"Subtotal: {format_inr(sale['subtotal_paise'])} | Disc: {format_inr(sale['discount_paise'])}\n"
                     f"GST: {format_inr(sale['gst_paise'])} | Total: {format_inr(sale['total_paise'])}",
                bold=True,
                size_hint_y=None,
                height=dp(44),
            )
        )

        dlg_ref = []
        act_row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(42))
        act_row.add_widget(
            make_button("Share PDF", lambda *_: show_toast(share_pdf(pdf_path)[1]), icon="share-variant")
        )
        act_row.add_widget(
            make_button("Print", lambda *_: show_toast(print_pdf(pdf_path, sale["invoice_number"])[1]), style="tonal", icon="printer")
        )
        if sale["status"] == "COMPLETED":
            def _ask_cancel(*_a):
                if dlg_ref:
                    dlg_ref[0].dismiss()
                show_confirm_dialog(
                    "Cancel Bill",
                    f"Cancel {sale['invoice_number']} and restore stock?",
                    lambda: self._do_cancel_bill(sale_id),
                    confirm_label="Cancel Bill",
                )

            act_row.add_widget(make_button("Cancel", _ask_cancel, style="outlined"))
        box.add_widget(act_row)

        scroll.add_widget(box)
        dlg = show_form_dialog(f"Invoice {sale['invoice_number']}", scroll, lambda: True, save_label="Close")
        dlg_ref.append(dlg)

    def _do_cancel_bill(self, sale_id: int):
        try:
            self.billing.cancel_bill(sale_id, "Cancelled from invoice viewer")
            show_toast("Bill cancelled and stock restored.")
            self.refresh_current()
        except Exception as exc:
            show_toast(str(exc))


if __name__ == "__main__":
    MediBillProApp().run()
