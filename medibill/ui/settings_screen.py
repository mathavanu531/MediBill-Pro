"""Settings screen: Pharmacy profile, GSTIN, invoice format, theme, DB backup & restore."""

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.list import MDListItem, MDListItemHeadlineText, MDListItemLeadingIcon
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.segmentedbutton import (
    MDSegmentedButton,
    MDSegmentedButtonItem,
    MDSegmentButtonLabel,
)

from medibill.ui.widgets import (
    make_button,
    make_text_field,
    show_confirm_dialog,
    show_form_dialog,
    show_toast,
)


class SettingsScreen(MDScreen):
    def __init__(self, app_ctx, **kwargs):
        super().__init__(**kwargs)
        self.app_ctx = app_ctx
        self.inv_format = "A4"
        self.theme_style = "Light"

        scroll = MDScrollView()
        form = MDBoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        form.add_widget(MDLabel(text="Pharmacy Profile", font_style="Title", role="medium", bold=True, size_hint_y=None, height=dp(28)))

        self.f_name = make_text_field("Pharmacy Name")
        self.f_addr = make_text_field("Pharmacy Address", multiline=True)
        self.f_phone = make_text_field("Phone Number")
        self.f_gstin = make_text_field("GSTIN")
        self.f_gst = make_text_field("Default GST %", input_filter="float")
        self.f_logo = make_text_field("Logo Image Path (PNG/JPG)")

        for w in (self.f_name, self.f_addr, self.f_phone, self.f_gstin, self.f_gst, self.f_logo):
            form.add_widget(w)

        form.add_widget(MDLabel(text="Invoice Format", font_style="Label", role="large", bold=True, size_hint_y=None, height=dp(22)))
        self.fmt_seg = MDSegmentedButton(size_hint_y=None, height=dp(42))
        self.btn_a4 = MDSegmentedButtonItem(MDSegmentButtonLabel(text="A4"), on_release=lambda *_: self._set_fmt("A4"))
        self.btn_th = MDSegmentedButtonItem(MDSegmentButtonLabel(text="Thermal 80mm"), on_release=lambda *_: self._set_fmt("Thermal 80mm"))
        self.fmt_seg.add_widget(self.btn_a4)
        self.fmt_seg.add_widget(self.btn_th)
        form.add_widget(self.fmt_seg)

        form.add_widget(MDLabel(text="Application Theme", font_style="Label", role="large", bold=True, size_hint_y=None, height=dp(22)))
        self.thm_seg = MDSegmentedButton(size_hint_y=None, height=dp(42))
        self.btn_light = MDSegmentedButtonItem(MDSegmentButtonLabel(text="Light"), on_release=lambda *_: self._set_theme("Light"))
        self.btn_dark = MDSegmentedButtonItem(MDSegmentButtonLabel(text="Dark"), on_release=lambda *_: self._set_theme("Dark"))
        self.thm_seg.add_widget(self.btn_light)
        self.thm_seg.add_widget(self.btn_dark)
        form.add_widget(self.thm_seg)

        form.add_widget(make_button("Save Settings", self._save_settings, icon="content-save", size_hint_x=1.0))

        form.add_widget(MDLabel(text="Database Backup & Restore (Offline)", font_style="Title", role="medium", bold=True, size_hint_y=None, height=dp(32)))
        db_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(46))
        db_row.add_widget(make_button("Backup Database", self._backup_db, style="tonal", icon="database-export", size_hint_x=0.5))
        db_row.add_widget(make_button("Restore Database", self._open_restore_picker, style="outlined", icon="database-import", size_hint_x=0.5))
        form.add_widget(db_row)

        self.db_path_lbl = MDLabel(text="", font_style="Body", role="small", theme_text_color="Secondary", size_hint_y=None, height=dp(38))
        form.add_widget(self.db_path_lbl)

        scroll.add_widget(form)
        self.add_widget(scroll)

    def on_pre_enter(self, *_args):
        s = self.app_ctx.settings.get_all()
        self.f_name.text = s.get("pharmacy_name", "")
        self.f_addr.text = s.get("pharmacy_address", "")
        self.f_phone.text = s.get("pharmacy_phone", "")
        self.f_gstin.text = s.get("pharmacy_gstin", "")
        self.f_gst.text = s.get("default_gst_percent", "12")
        self.f_logo.text = s.get("logo_path", "")
        self.inv_format = s.get("invoice_format", "A4")
        self.theme_style = s.get("theme_style", "Light")
        self.btn_a4.active = self.inv_format == "A4"
        self.btn_th.active = self.inv_format != "A4"
        self.btn_light.active = self.theme_style == "Light"
        self.btn_dark.active = self.theme_style == "Dark"
        self.db_path_lbl.text = f"Local DB: {self.app_ctx.db.db_path}"

    def _set_fmt(self, fmt: str):
        self.inv_format = fmt

    def _set_theme(self, theme: str):
        self.theme_style = theme
        self.app_ctx.apply_theme(theme)

    def _save_settings(self, *_args):
        self.app_ctx.settings.update_many(
            {
                "pharmacy_name": self.f_name.text.strip(),
                "pharmacy_address": self.f_addr.text.strip(),
                "pharmacy_phone": self.f_phone.text.strip(),
                "pharmacy_gstin": self.f_gstin.text.strip().upper(),
                "default_gst_percent": self.f_gst.text.strip() or "12",
                "logo_path": self.f_logo.text.strip(),
                "invoice_format": self.inv_format,
                "theme_style": self.theme_style,
            }
        )
        self.app_ctx.apply_theme(self.theme_style)
        show_toast("Settings saved successfully.")

    def _backup_db(self, *_args):
        try:
            dest = self.app_ctx.settings.create_backup()
            show_toast(f"Backup created: {dest.name}")
        except Exception as exc:
            show_toast(f"Backup failed: {exc}")

    def _open_restore_picker(self, *_args):
        backups = self.app_ctx.settings.list_backups()
        if not backups:
            show_toast("No backup files found yet. Create a backup first.")
            return
        scroll = MDScrollView(size_hint_y=None, height=dp(240))
        lst = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        lst.bind(minimum_height=lst.setter("height"))
        dlg_ref = []

        def _confirm_restore(bpath):
            if dlg_ref:
                dlg_ref[0].dismiss()
            show_confirm_dialog(
                "Restore Database",
                f"Restore from '{bpath.name}'? Current data will be replaced by this backup.",
                lambda: self._do_restore(bpath),
                confirm_label="Restore",
            )

        for b in backups:
            lst.add_widget(
                MDListItem(
                    MDListItemLeadingIcon(icon="database"),
                    MDListItemHeadlineText(text=b.name),
                    on_release=lambda _w, bp=b: _confirm_restore(bp),
                )
            )
        scroll.add_widget(lst)
        dlg = show_form_dialog("Select Backup to Restore", scroll, lambda: True, save_label="Close")
        dlg_ref.append(dlg)

    def _do_restore(self, bpath):
        try:
            self.app_ctx.settings.restore_backup(bpath)
            show_toast("Database restored successfully!")
            self.on_pre_enter()
        except Exception as exc:
            show_toast(f"Restore failed: {exc}")
