"""Application configuration, Android-safe persistent storage paths, and monetary helpers."""

import os
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

APP_NAME = "MediBill Pro"
DB_FILENAME = "medibill_pro.db"
CURRENCY_SYMBOL = "₹"
DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DEFAULT_LOW_STOCK_THRESHOLD = 10
EXPIRY_WARNING_DAYS = 30


def is_android() -> bool:
    """Return True when running inside python-for-android / Android OS."""
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def get_app_root_dir() -> Path:
    """Return the bundled application root directory containing assets."""
    return Path(__file__).resolve().parent.parent


def get_assets_dir() -> Path:
    """Return path to bundled assets directory."""
    return get_app_root_dir() / "assets"


def get_data_dir(app_instance: Optional[object] = None) -> Path:
    """Return persistent local storage directory for database, invoices, backups, and reports.

    On Android, Kivy's App.user_data_dir resolves to the app's persistent internal
    storage (/data/user/0/<package>/files), which survives app closes, device reboots,
    and normal APK updates.
    """
    override = os.environ.get("MEDIBILL_DATA_DIR")
    if override:
        base = Path(override)
    elif app_instance is not None and getattr(app_instance, "user_data_dir", None):
        base = Path(app_instance.user_data_dir)
    elif is_android():
        android_private = os.environ.get("ANDROID_PRIVATE")
        if android_private:
            base = Path(android_private) / "medibill_data"
        else:
            base = Path.home() / "medibill_data"
    else:
        base = Path.home() / ".medibill_pro"

    base.mkdir(parents=True, exist_ok=True)
    for sub in ("db", "invoices", "reports", "backups", "logos"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def get_db_path(app_instance: Optional[object] = None) -> Path:
    """Return the full SQLite database file path."""
    return get_data_dir(app_instance) / "db" / DB_FILENAME


def get_invoices_dir(app_instance: Optional[object] = None) -> Path:
    return get_data_dir(app_instance) / "invoices"


def get_reports_dir(app_instance: Optional[object] = None) -> Path:
    return get_data_dir(app_instance) / "reports"


def get_backups_dir(app_instance: Optional[object] = None) -> Path:
    return get_data_dir(app_instance) / "backups"


def rupees_to_paise(amount) -> int:
    """Safely convert rupees (float/str/Decimal/int) to integer paise."""
    if amount is None or str(amount).strip() == "":
        return 0
    d = Decimal(str(amount).strip())
    return int((d * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: int) -> Decimal:
    """Convert integer paise to Decimal rupees with 2 decimal places."""
    if paise is None:
        paise = 0
    return (Decimal(int(paise)) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def format_inr(paise: int, include_symbol: bool = True) -> str:
    """Format integer paise as Indian Rupees string, e.g. '₹1,250.50'."""
    if paise is None:
        paise = 0
    neg = paise < 0
    abs_paise = abs(int(paise))
    rupees = abs_paise // 100
    rem = abs_paise % 100

    # Indian numbering system grouping (last 3 digits, then pairs of 2)
    s = str(rupees)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        s = ",".join(reversed(groups)) + "," + last3

    sign = "-" if neg else ""
    sym = CURRENCY_SYMBOL if include_symbol else ""
    return f"{sign}{sym}{s}.{rem:02d}"
