"""Reports screen supporting all 10 pharmacy & GST reports with PDF and CSV export."""

from typing import Any, Dict

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.list import MDListItem, MDListItemHeadlineText, MDListItemSupportingText
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from medibill.services.android_bridge import share_pdf
from medibill.services.pdf_service import PdfService
from medibill.ui.widgets import make_button, show_toast

REPORT_TYPES = [
    ("daily", "Daily Sales"),
    ("monthly", "Monthly Sales"),
    ("yearly", "Yearly Sales"),
    ("profit", "Profit"),
    ("purchase", "Purchase"),
    ("stock", "Stock"),
    ("expiry", "Expiry"),
    ("gst", "GST"),
    ("cust_out", "Customer Due"),
    ("sup_out", "Supplier Due"),
]


class ReportsScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx
        self.current_key = "daily"
        self.current_report: Dict[str, Any] = {}

        root = MDBoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        # Horizontal scroll of report chips/buttons
        chips_scroll = MDScrollView(do_scroll_y=False, size_hint_y=None, height=dp(48))
        chips_row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_x=None)
        chips_row.bind(minimum_width=chips_row.setter("width"))
        for key, label in REPORT_TYPES:
            btn = make_button(
                label,
                lambda _w, k=key: self.load_report(k),
                style="tonal",
            )
            btn.size_hint_x = None
            btn.width = dp(122)
            chips_row.add_widget(btn)
        chips_scroll.add_widget(chips_row)
        root.add_widget(chips_scroll)

        # Summary & Export Row
        self.summary_card = MDCard(
            orientation="vertical",
            padding=dp(10),
            spacing=dp(6),
            radius=[dp(12)],
            style="elevated",
            size_hint_y=None,
            height=dp(116),
        )
        self.lbl_title = MDLabel(text="Report", font_style="Title", role="medium", bold=True, size_hint_y=None, height=dp(26))
        self.lbl_summary = MDLabel(text="", theme_text_color="Secondary", size_hint_y=None, height=dp(24))
        exp_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
        exp_row.add_widget(make_button("Export PDF", self._export_pdf, icon="file-pdf-box", size_hint_x=0.5))
        exp_row.add_widget(make_button("Export CSV", self._export_csv, style="tonal", icon="file-delimited", size_hint_x=0.5))
        self.summary_card.add_widget(self.lbl_title)
        self.summary_card.add_widget(self.lbl_summary)
        self.summary_card.add_widget(exp_row)
        root.add_widget(self.summary_card)

        scroll = MDScrollView()
        self.rows_box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.rows_box.bind(minimum_height=self.rows_box.setter("height"))
        scroll.add_widget(self.rows_box)
        root.add_widget(scroll)

        self.add_widget(root)

    def on_pre_enter(self, *_args):
        self.load_report(self.current_key)

    def load_report(self, key: str):
        self.current_key = key
        rep = self.app_ctx.reports
        mapping = {
            "daily": rep.daily_sales_report,
            "monthly": rep.monthly_sales_report,
            "yearly": rep.yearly_sales_report,
            "profit": rep.profit_report,
            "purchase": rep.purchase_report,
            "stock": rep.stock_report,
            "expiry": rep.expiry_report,
            "gst": rep.gst_report,
            "cust_out": rep.customer_outstanding_report,
            "sup_out": rep.supplier_outstanding_report,
        }
        self.current_report = mapping[key]()
        self.lbl_title.text = self.current_report["title"]
        self.lbl_summary.text = self.current_report.get("summary", "")

        self.rows_box.clear_widgets()
        rows = self.current_report.get("rows", [])
        headers = self.current_report.get("headers", [])
        if not rows:
            self.rows_box.add_widget(
                MDLabel(text="No records for this report.", theme_text_color="Secondary", size_hint_y=None, height=dp(44))
            )
            return

        for row in rows:
            head = "  •  ".join(row[:2])
            sub = " | ".join(f"{h}: {v}" for h, v in zip(headers[2:], row[2:]))
            self.rows_box.add_widget(
                MDListItem(
                    MDListItemHeadlineText(text=head),
                    MDListItemSupportingText(text=sub or "-"),
                )
            )

    def _export_pdf(self, *_args):
        if not self.current_report:
            return
        path = PdfService.export_report_pdf(self.current_report, f"{self.current_key}_report.pdf")
        ok, msg = share_pdf(path)
        show_toast(f"PDF saved: {path.name}" if ok else msg)

    def _export_csv(self, *_args):
        if not self.current_report:
            return
        path = PdfService.export_report_csv(self.current_report, f"{self.current_key}_report.csv")
        show_toast(f"CSV exported: {path.name}")
