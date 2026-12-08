"""Dashboard screen with KPI cards, 7-day sales chart, and recent transactions."""

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.gridlayout import MDGridLayout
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

from medibill.config import format_inr
from medibill.ui.widgets import SalesBarChart, make_button, make_kpi_card


class DashboardScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx

        scroll = MDScrollView()
        self.root_box = MDBoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(12),
            size_hint_y=None,
        )
        self.root_box.bind(minimum_height=self.root_box.setter("height"))

        # Quick Action Strip
        actions = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(44))
        actions.add_widget(
            make_button("New Bill (POS)", lambda *_: self.app_ctx.switch_screen("pos"), icon="receipt-text-plus", size_hint_x=0.55)
        )
        actions.add_widget(
            make_button("Add Medicine", lambda *_: self.app_ctx.switch_screen("medicines"), style="tonal", icon="pill", size_hint_x=0.45)
        )
        self.root_box.add_widget(actions)

        # KPI Grid (2 columns responsive)
        self.kpi_grid = MDGridLayout(cols=2, spacing=dp(10), size_hint_y=None)
        self.kpi_grid.bind(minimum_height=self.kpi_grid.setter("height"))
        self.root_box.add_widget(self.kpi_grid)

        # 7-Day Sales Chart Card
        chart_card = MDCard(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(6),
            radius=[dp(14)],
            style="elevated",
            size_hint_y=None,
            height=dp(220),
        )
        chart_card.add_widget(
            MDLabel(
                text="Last 7 Days Sales (₹)",
                font_style="Title",
                role="medium",
                bold=True,
                size_hint_y=None,
                height=dp(26),
            )
        )
        self.chart = SalesBarChart()
        chart_card.add_widget(self.chart)
        self.root_box.add_widget(chart_card)

        # Recent Transactions
        self.root_box.add_widget(
            MDLabel(
                text="Recent Transactions",
                font_style="Title",
                role="medium",
                bold=True,
                size_hint_y=None,
                height=dp(28),
            )
        )
        self.recent_box = MDBoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.recent_box.bind(minimum_height=self.recent_box.setter("height"))
        self.root_box.add_widget(self.recent_box)

        scroll.add_widget(self.root_box)
        self.add_widget(scroll)

    def on_pre_enter(self, *_args):
        self.refresh()

    def refresh(self):
        summary = self.app_ctx.reports.get_dashboard_summary()
        self.kpi_grid.clear_widgets()

        kpis = [
            ("Today Sales", format_inr(summary["today_sales_paise"]), "Completed today", "cash-register", (0.0, 0.48, 0.42, 1.0)),
            ("Month Sales", format_inr(summary["month_sales_paise"]), "This month", "calendar-month", (0.07, 0.42, 0.68, 1.0)),
            ("Total Profit", format_inr(summary["total_profit_paise"]), "Gross margin", "trending-up", (0.13, 0.55, 0.25, 1.0)),
            ("Bills Generated", str(summary["total_bills"]), "Active invoices", "receipt-text", (0.35, 0.32, 0.65, 1.0)),
            ("Medicines", str(summary["total_medicines"]), "Active catalog", "pill", (0.0, 0.45, 0.50, 1.0)),
            ("Low Stock", str(summary["low_stock_count"]), "Needs reorder", "alert-circle", (0.85, 0.48, 0.0, 1.0)),
            ("Expired Batches", str(summary["expired_count"]), "Blocked from sale", "calendar-alert", (0.78, 0.16, 0.16, 1.0)),
        ]
        for title, val, sub, icon, color in kpis:
            self.kpi_grid.add_widget(make_kpi_card(title, val, sub, icon, color))

        self.chart.set_data(summary["chart_7_days"])

        self.recent_box.clear_widgets()
        txs = summary["recent_transactions"]
        if not txs:
            self.recent_box.add_widget(
                MDLabel(
                    text="No bills generated yet. Tap 'New Bill (POS)' to create your first invoice.",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height=dp(44),
                )
            )
            return

        for tx in txs:
            status_tag = " [CANCELLED]" if tx["status"] == "CANCELLED" else ""
            item = MDListItem(
                MDListItemLeadingIcon(icon="receipt-text-check" if tx["status"] == "COMPLETED" else "close-circle"),
                MDListItemHeadlineText(text=f"{tx['invoice_number']}  •  {format_inr(tx['total_paise'])}{status_tag}"),
                MDListItemSupportingText(text=f"{tx['customer_name']} ({tx['payment_method']})"),
                MDListItemTertiaryText(text=tx["sale_date"]),
                on_release=lambda _w, sid=tx["id"]: self.app_ctx.open_invoice_viewer(sid),
            )
            self.recent_box.add_widget(item)
