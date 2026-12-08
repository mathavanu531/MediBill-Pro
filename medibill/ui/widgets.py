"""Reusable Material 3 UI components, dialogs, snackbars, KPI cards, and Canvas bar chart."""

from typing import Callable, Dict, List, Optional

from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import (
    MDDialog,
    MDDialogButtonContainer,
    MDDialogContentContainer,
    MDDialogHeadlineText,
    MDDialogSupportingText,
)
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.snackbar import MDSnackbar, MDSnackbarText
from kivymd.uix.textfield import MDTextField, MDTextFieldHintText


def show_toast(message: str) -> None:
    """Display a non-blocking Material 3 snackbar message."""
    sb = MDSnackbar(
        MDSnackbarText(text=str(message)),
        y=dp(72),
        pos_hint={"center_x": 0.5},
        size_hint_x=0.92,
        duration=2.5,
    )
    sb.open()


def show_confirm_dialog(
    title: str,
    text: str,
    on_confirm: Callable[[], None],
    confirm_label: str = "Confirm",
) -> MDDialog:
    """Show a Material 3 confirmation dialog."""
    dlg: Optional[MDDialog] = None

    def _cancel(*_args):
        if dlg:
            dlg.dismiss()

    def _ok(*_args):
        if dlg:
            dlg.dismiss()
        on_confirm()

    dlg = MDDialog(
        MDDialogHeadlineText(text=title),
        MDDialogSupportingText(text=text),
        MDDialogButtonContainer(
            Widget(),
            MDButton(MDButtonText(text="Cancel"), style="text", on_release=_cancel),
            MDButton(MDButtonText(text=confirm_label), style="filled", on_release=_ok),
            spacing=dp(8),
        ),
    )
    dlg.open()
    return dlg


def show_form_dialog(
    title: str,
    content_widget: Widget,
    on_save: Callable[[], bool],
    save_label: str = "Save",
) -> MDDialog:
    """Show a modal dialog with a custom form widget; dismisses when on_save() returns True."""
    dlg: Optional[MDDialog] = None

    def _cancel(*_args):
        if dlg:
            dlg.dismiss()

    def _save(*_args):
        if on_save() and dlg:
            dlg.dismiss()

    dlg = MDDialog(
        MDDialogHeadlineText(text=title),
        MDDialogContentContainer(content_widget, orientation="vertical"),
        MDDialogButtonContainer(
            Widget(),
            MDButton(MDButtonText(text="Cancel"), style="text", on_release=_cancel),
            MDButton(MDButtonText(text=save_label), style="filled", on_release=_save),
            spacing=dp(8),
        ),
        size_hint_x=0.94,
    )
    dlg.open()
    return dlg


def make_text_field(
    hint: str,
    text: str = "",
    input_filter: Optional[str] = None,
    multiline: bool = False,
) -> MDTextField:
    """Create a styled Material 3 outlined text field."""
    kwargs = {
        "mode": "outlined",
        "text": str(text) if text is not None else "",
        "multiline": multiline,
        "size_hint_y": None,
        "height": dp(72) if multiline else dp(52),
    }
    if input_filter:
        kwargs["input_filter"] = input_filter
    tf = MDTextField(MDTextFieldHintText(text=hint), **kwargs)
    return tf


def make_button(
    text: str,
    on_release: Callable,
    style: str = "filled",
    icon: Optional[str] = None,
    size_hint_x: Optional[float] = None,
) -> MDButton:
    """Create a Material 3 button with optional leading icon."""
    children = []
    if icon:
        children.append(MDButtonIcon(icon=icon))
    children.append(MDButtonText(text=text))
    kwargs = {"style": style, "on_release": on_release}
    if size_hint_x is not None:
        kwargs["size_hint_x"] = size_hint_x
    return MDButton(*children, **kwargs)


def make_kpi_card(
    title: str,
    value: str,
    subtitle: str = "",
    icon_name: str = "chart-line",
    accent_rgba=(0.0, 0.41, 0.36, 1.0),
) -> MDCard:
    """Create a clean, compact dashboard KPI card."""
    card = MDCard(
        orientation="vertical",
        padding=dp(12),
        spacing=dp(4),
        radius=[dp(14)],
        style="elevated",
        size_hint_y=None,
        height=dp(106),
    )
    top = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(26))
    top.add_widget(MDIcon(icon=icon_name, theme_icon_color="Custom", icon_color=accent_rgba))
    top.add_widget(
        MDLabel(
            text=title,
            font_style="Label",
            role="medium",
            bold=True,
            shorten=True,
        )
    )
    card.add_widget(top)
    card.add_widget(
        MDLabel(
            text=value,
            font_style="Title",
            role="large",
            bold=True,
            theme_text_color="Custom",
            text_color=accent_rgba,
            shorten=True,
        )
    )
    if subtitle:
        card.add_widget(
            MDLabel(
                text=subtitle,
                font_style="Body",
                role="small",
                theme_text_color="Secondary",
                shorten=True,
            )
        )
    return card


class SalesBarChart(MDBoxLayout):
    """Lightweight offline 7-day sales bar chart drawn on Kivy Canvas."""

    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(170), padding=dp(8), **kwargs)
        self._data: List[Dict] = []
        self._canvas_area = Widget(size_hint_y=1)
        self._labels_row = MDBoxLayout(orientation="horizontal", size_hint_y=None, height=dp(22))
        self.add_widget(self._canvas_area)
        self.add_widget(self._labels_row)
        self._canvas_area.bind(pos=self._redraw, size=self._redraw)

    def set_data(self, chart_days: List[Dict]) -> None:
        self._data = chart_days or []
        self._labels_row.clear_widgets()
        for item in self._data:
            self._labels_row.add_widget(
                MDLabel(
                    text=item.get("label", ""),
                    halign="center",
                    font_style="Label",
                    role="small",
                )
            )
        self._redraw()

    def _redraw(self, *_args) -> None:
        self._canvas_area.canvas.clear()
        if not self._data:
            return
        w, h = self._canvas_area.size
        x0, y0 = self._canvas_area.pos
        if w <= 10 or h <= 10:
            return
        max_val = max((d.get("total_paise", 0) for d in self._data), default=0)
        max_val = max(max_val, 100)
        n = len(self._data)
        slot_w = w / n
        bar_w = min(dp(26), slot_w * 0.55)

        with self._canvas_area.canvas:
            for idx, d in enumerate(self._data):
                val = d.get("total_paise", 0)
                ratio = val / max_val
                bar_h = max(dp(4), (h - dp(12)) * ratio)
                bx = x0 + idx * slot_w + (slot_w - bar_w) / 2
                by = y0 + dp(4)
                Color(0.0, 0.54, 0.48, 0.20)
                RoundedRectangle(pos=(bx, by), size=(bar_w, h - dp(12)), radius=[dp(6)])
                Color(0.0, 0.54, 0.48, 0.95)
                RoundedRectangle(pos=(bx, by), size=(bar_w, bar_h), radius=[dp(6)])
