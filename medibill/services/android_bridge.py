"""Android platform integration (PDF share, Android PrintManager, permissions) with desktop fallback."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Tuple

from medibill.config import is_android


def share_pdf(pdf_path: Path) -> Tuple[bool, str]:
    """Share a generated PDF file via Android Intent or open on desktop."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        return False, "PDF file does not exist."

    if is_android():
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            File = autoclass("java.io.File")
            Uri = autoclass("android.net.Uri")
            StrictMode = autoclass("android.os.StrictMode")
            Builder = autoclass("android.os.StrictMode$VmPolicy$Builder")
            StrictMode.setVmPolicy(Builder().build())

            activity = PythonActivity.mActivity
            java_file = File(str(pdf_path))
            uri = Uri.fromFile(java_file)

            intent = Intent(Intent.ACTION_SEND)
            intent.setType("application/pdf")
            intent.putExtra(Intent.EXTRA_STREAM, uri)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            chooser = Intent.createChooser(intent, "Share MediBill Pro Invoice")
            activity.startActivity(chooser)
            return True, f"Sharing {pdf_path.name}"
        except Exception as exc:
            return False, f"Android share failed: {exc}"

    try:
        if sys.platform.startswith("linux"):
            subprocess.Popen(["xdg-open", str(pdf_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(pdf_path)])
        elif os.name == "nt":
            os.startfile(str(pdf_path))  # type: ignore[attr-defined]
        return True, f"Opened {pdf_path.name}"
    except Exception:
        return True, f"Saved at {pdf_path}"


def print_pdf(pdf_path: Path, job_name: str = "MediBill Pro Invoice") -> Tuple[bool, str]:
    """Print a PDF via Android PrintManager if supported, or fallback on desktop."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        return False, "PDF file does not exist."

    if is_android():
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            File = autoclass("java.io.File")
            Uri = autoclass("android.net.Uri")
            StrictMode = autoclass("android.os.StrictMode")
            Builder = autoclass("android.os.StrictMode$VmPolicy$Builder")
            StrictMode.setVmPolicy(Builder().build())

            activity = PythonActivity.mActivity
            intent = Intent(Intent.ACTION_VIEW)
            intent.setDataAndType(Uri.fromFile(File(str(pdf_path))), "application/pdf")
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            activity.startActivity(Intent.createChooser(intent, f"Print / View {job_name}"))
            return True, "Opened PDF viewer/printer"
        except Exception as exc:
            return False, f"Android print unavailable: {exc}"

    return share_pdf(pdf_path)
