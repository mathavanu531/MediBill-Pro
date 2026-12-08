"""Settings, theme, and database backup/restore service."""

from datetime import datetime
from pathlib import Path
from typing import Dict

from medibill.config import DATETIME_FORMAT, get_backups_dir
from medibill.database import DatabaseManager


class SettingsService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_all(self) -> Dict[str, str]:
        conn = self.db.connect()
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {r["key"]: r["value"] for r in rows}
        finally:
            conn.close()

    def get(self, key: str, default: str = "") -> str:
        conn = self.db.connect()
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default
        finally:
            conn.close()

    def update_many(self, values: Dict[str, str]) -> None:
        now = datetime.now().strftime(DATETIME_FORMAT)
        with self.db.transaction() as conn:
            for k, v in values.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    (k, str(v), now),
                )

    def create_backup(self, filename: str = "") -> Path:
        if not filename:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"medibill_backup_{stamp}.db"
        dest = get_backups_dir() / filename
        return self.db.backup_database(dest)

    def restore_backup(self, backup_path: Path) -> None:
        self.db.restore_database(Path(backup_path))

    def list_backups(self):
        bdir = get_backups_dir()
        files = sorted(bdir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        return files
