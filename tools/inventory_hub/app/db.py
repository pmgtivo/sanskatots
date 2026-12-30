"""Local SQLite storage for Inventory Hub: one file, no server."""

from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("INVENTORY_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "inventory.db"
BACKUP_DIR = DATA_DIR / "backups"
KEEP_BACKUPS = 30

IST = timezone(timedelta(hours=5, minutes=30))
PLATFORMS = ("amazon", "flipkart", "meesho")

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    unit           TEXT NOT NULL DEFAULT 'pcs',
    kind           TEXT NOT NULL DEFAULT 'auto' CHECK (kind IN ('auto', 'manual')),
    threshold_type TEXT NOT NULL DEFAULT 'percent' CHECK (threshold_type IN ('percent', 'number')),
    threshold_value REAL NOT NULL DEFAULT 30,
    supplier       TEXT NOT NULL DEFAULT '',
    cost           REAL,
    pack_size      REAL,
    stale_days     INTEGER,
    notes          TEXT NOT NULL DEFAULT '',
    archived       INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    archived   INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS needs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    item_id    INTEGER NOT NULL REFERENCES items(id),
    qty        REAL NOT NULL CHECK (qty > 0),
    per        TEXT NOT NULL DEFAULT 'unit' CHECK (per IN ('unit', 'order')),
    platforms  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ledger (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    day         TEXT NOT NULL,
    item_id     INTEGER NOT NULL REFERENCES items(id),
    delta       REAL NOT NULL,
    kind        TEXT NOT NULL,
    ref         TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    reverses_id INTEGER REFERENCES ledger(id)
);
CREATE INDEX IF NOT EXISTS ledger_item ON ledger(item_id, id);

-- What has already been deducted for one (day, platform, product, sku) line of the sales file.
-- `needs_json` freezes the product's needs at posting time, so a later recipe change never rewrites history.
CREATE TABLE IF NOT EXISTS postings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL,
    platform   TEXT NOT NULL,
    product    TEXT NOT NULL COLLATE NOCASE,
    sku        TEXT NOT NULL DEFAULT '',
    units      INTEGER NOT NULL,
    orders     INTEGER NOT NULL,
    needs_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (day, platform, product, sku)
);

-- Sales lines that could not be deducted yet (product not set up, no data, ...).
CREATE TABLE IF NOT EXISTS unposted (
    day      TEXT NOT NULL,
    platform TEXT NOT NULL,
    product  TEXT NOT NULL COLLATE NOCASE,
    sku      TEXT NOT NULL DEFAULT '',
    units    INTEGER NOT NULL,
    orders   INTEGER NOT NULL,
    reason   TEXT NOT NULL,
    PRIMARY KEY (day, platform, product, sku)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class AppError(Exception):
    """An error with a message meant for the user; `status` is the HTTP status."""

    def __init__(self, message: str, status: int = 400, extra: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.extra = extra or {}


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist() -> date:
    return now_ist().date()


def stamp() -> str:
    return now_ist().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # one connection per request, but FastAPI may open and close it on different worker threads
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def get_setting(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    if value is None or value == "":
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))
    else:
        conn.execute("INSERT INTO settings(key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


def backup(conn: sqlite3.Connection) -> Path:
    """Copy the database into data/backups/ and keep only the newest few."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = BACKUP_DIR / f"inventory_{now_ist():%Y%m%d_%H%M%S}.db"
    dest = sqlite3.connect(target)
    try:
        conn.backup(dest)
        dest.execute("PRAGMA journal_mode = DELETE")  # a single self-contained file, no -wal beside it
    finally:
        dest.close()
    for extra in ("-wal", "-shm"):  # SQLite can leave an empty shared-memory file behind
        Path(str(target) + extra).unlink(missing_ok=True)
    for old in sorted(BACKUP_DIR.glob("inventory_*.db"))[:-KEEP_BACKUPS]:
        old.unlink()
    return target


def backup_if_due() -> None:
    """One backup per day, taken the first time the app starts that day."""
    if not DB_PATH.exists():
        return
    today = f"{now_ist():%Y%m%d}"
    if BACKUP_DIR.is_dir() and any(BACKUP_DIR.glob(f"inventory_{today}_*.db")):
        return
    conn = connect()
    try:
        if conn.execute("SELECT 1 FROM items LIMIT 1").fetchone():
            backup(conn)
    finally:
        conn.close()
