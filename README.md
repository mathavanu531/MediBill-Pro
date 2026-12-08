# MediBill Pro — Offline Medical Billing & Pharmacy Management App

MediBill Pro is a 100% offline Android & Desktop pharmacy management and GST billing application built with Python, Kivy, KivyMD (Material Design 3), SQLite, and ReportLab.

## Key Features
- **Dashboard**: Today/Month sales, Gross Profit, Bills count, Medicines count, Low-stock & Expired alerts, 7-day sales bar chart, and Recent Transactions.
- **Medicine Management**: Add, edit, delete medicines with generic/brand names, category, barcode, HSN, GST%, rack location, and batch tracking.
- **POS / Medical Billing**: Search by name or barcode, multi-item cart, automatic discount & CGST/SGST calculation, Cash/UPI/Card/Credit payments, unique daily invoice numbers (`INV-YYYYMMDD-XXXX`), automatic stock deduction, expired & insufficient stock blocking, and bill cancellation with stock restoration.
- **PDF Invoices**: A4 and Thermal 80mm tax invoices with pharmacy logo, GSTIN, batch/expiry details, CGST/SGST breakdown, Android PDF share & print support.
- **Customers & Suppliers**: Purchase/sale history, credit billing, outstanding balances, and payment settlements.
- **Purchases**: Record supplier invoices with batch, expiry, purchase/selling/MRP prices, and automatic stock increase.
- **Inventory**: Batch-wise stock, low-stock alerts, expiry warnings, manual stock adjustments, and full stock movement audit log.
- **10 Reports + Export**: Daily, Monthly, Yearly Sales, Profit, Purchase, Stock Valuation, Expiry, GST Summary, Customer Outstanding, and Supplier Outstanding—exportable to PDF and CSV.
- **Settings & Backup**: Pharmacy profile, GSTIN, invoice format, Light/Dark theme, and atomic SQLite backup & restore.

## Persistent Local Storage
- **Android**: Stored in `App.user_data_dir` (`/data/user/0/org.medibill.medibillpro/files/`), surviving app closes, device reboots, and normal APK updates.
- **Desktop**: Stored in `~/.medibill_pro/` (or `MEDIBILL_DATA_DIR` environment variable).

## Running on Desktop (Linux / Windows / macOS)
```bash
pip install -r requirements.txt
python3 main.py
```

## Running Automated Tests
```bash
PYTHONPATH=. pytest -v tests/
```

## Building the Android APK (Ubuntu / WSL Ubuntu)
1. Install system dependencies:
   ```bash
   sudo apt update
   sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev ccache
   pip install --user buildozer cython==0.29.37
   ```
2. Compile the debug APK:
   ```bash
   buildozer -v android debug
   ```
   The generated APK will be in `bin/medibillpro-1.0.0-arm64-v8a_armeabi-v7a-debug.apk`.
