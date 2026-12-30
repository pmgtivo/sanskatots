"""Inventory items, the stock ledger, alarm status and days of cover.

Stock on hand is never stored: it is the sum of the ledger. The alarm baseline ("stock right after the last
restock") is derived from the ledger too, so reversing an entry can never leave the two out of step.
"""

from __future__ import annotations

import math
import sqlite3
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from .db import AppError, get_setting, stamp, today_ist

RESTOCK_KINDS = {"opening", "receipt"}
SALE_KINDS = {"sale", "sale_adjust"}
REVERSIBLE_KINDS = {"opening", "receipt", "reduce", "writeoff", "sample", "count", "correction"}
DEFAULT_STALE_DAYS = 7
COVER_WINDOW_DAYS = 28
STATUS_RANK = {"negative": 0, "out": 1, "low": 2, "new": 3, "ok": 4}


def num(value: Any, label: str, *, minimum: Optional[float] = None, positive: bool = False,
        optional: bool = False) -> Optional[float]:
    if value is None or value == "":
        if optional:
            return None
        raise AppError(f"{label} is required")
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise AppError(f"{label} must be a number")
    if math.isnan(x) or math.isinf(x):
        raise AppError(f"{label} must be a number")
    if positive and x <= 0:
        raise AppError(f"{label} must be more than 0")
    if minimum is not None and x < minimum:
        raise AppError(f"{label} must be at least {minimum:g}")
    return round(x, 4)


# ----------------------------------------------------------------------------- ledger


def add_movement(conn: sqlite3.Connection, item_id: int, delta: float, kind: str, *, note: str = "", ref: str = "",
                 day: Optional[str] = None, reverses_id: Optional[int] = None) -> int:
    cur = conn.execute(
        "INSERT INTO ledger(ts, day, item_id, delta, kind, ref, note, reverses_id) VALUES (?,?,?,?,?,?,?,?)",
        (stamp(), day or today_ist().isoformat(), item_id, round(delta, 4), kind, ref, note, reverses_id))
    return int(cur.lastrowid)


def stock_map(conn: sqlite3.Connection) -> Dict[int, Dict[str, Any]]:
    """item_id -> on_hand, baseline (stock right after the last restock), last_update, movements."""
    rows = conn.execute("SELECT id, item_id, delta, kind, reverses_id, ts FROM ledger ORDER BY id").fetchall()
    reversed_ids = {r["reverses_id"] for r in rows if r["reverses_id"] is not None}
    out: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        s = out.setdefault(r["item_id"], {"on_hand": 0.0, "baseline": 0.0, "last_update": None, "movements": 0})
        s["on_hand"] += r["delta"]
        s["movements"] += 1
        if r["kind"] not in SALE_KINDS:
            s["last_update"] = r["ts"]
        if r["reverses_id"] is not None or r["id"] in reversed_ids:
            continue  # an entry and its reversal cancel out
        if r["kind"] in RESTOCK_KINDS:
            s["baseline"] = s["on_hand"]
        elif r["kind"] == "correction" and r["delta"] > 0:
            s["baseline"] = max(s["baseline"], s["on_hand"])
    for s in out.values():
        s["on_hand"] = round(s["on_hand"], 4)
        s["baseline"] = round(s["baseline"], 4)
    return out


def consumption_per_day(conn: sqlite3.Connection) -> Dict[int, float]:
    """Average units used per day over the last 28 days of posted sales (or since the first posted day)."""
    first = conn.execute("SELECT MIN(day) AS d FROM postings").fetchone()["d"]
    if not first:
        return {}
    today = today_ist()
    span = max(1, min(COVER_WINDOW_DAYS, (today - date.fromisoformat(first)).days + 1))
    start = (today - timedelta(days=COVER_WINDOW_DAYS - 1)).isoformat()
    rows = conn.execute("SELECT item_id, SUM(delta) AS s FROM ledger "
                        "WHERE kind IN ('sale','sale_adjust') AND day >= ? GROUP BY item_id", (start,)).fetchall()
    return {r["item_id"]: max(0.0, -r["s"]) / span for r in rows}


def describe(item: sqlite3.Row, st: Optional[Dict[str, Any]], rate: Optional[float], default_stale: int) -> Dict[str, Any]:
    d = dict(item)
    on_hand = st["on_hand"] if st else 0.0
    baseline = st["baseline"] if st else 0.0
    alarm_at = item["threshold_value"] if item["threshold_type"] == "number" else baseline * item["threshold_value"] / 100.0
    if not st:
        status = "new"
    elif on_hand < 0:
        status = "negative"
    elif on_hand <= 0:
        status = "out"
    elif on_hand <= alarm_at:
        status = "low"
    else:
        status = "ok"
    d.update(on_hand=on_hand, baseline=baseline, alarm_at=round(alarm_at, 4), status=status,
             percent=round(min(100.0, max(0.0, on_hand / baseline * 100)), 1) if baseline > 0 else None,
             movements=st["movements"] if st else 0, last_update=st["last_update"] if st else None)

    days_cover = None
    if item["kind"] == "auto" and rate and rate > 0 and on_hand > 0:
        days_cover = round(on_hand / rate, 1)
    d["days_cover"] = days_cover

    stale = None
    limit = item["stale_days"] if item["stale_days"] is not None else default_stale
    if item["kind"] == "manual" and limit and limit > 0:
        last = (st["last_update"] if st and st["last_update"] else item["created_at"])[:10]
        age = (today_ist() - date.fromisoformat(last)).days
        if age >= limit:
            stale = age
    d["stale_days_ago"] = stale
    return d


def default_stale_days(conn: sqlite3.Connection) -> int:
    try:
        return int(get_setting(conn, "stale_days", str(DEFAULT_STALE_DAYS)) or DEFAULT_STALE_DAYS)
    except ValueError:
        return DEFAULT_STALE_DAYS


def list_items(conn: sqlite3.Connection, include_archived: bool = False) -> List[Dict[str, Any]]:
    stocks = stock_map(conn)
    rates = consumption_per_day(conn)
    default_stale = default_stale_days(conn)
    where = "" if include_archived else "WHERE archived = 0"
    rows = conn.execute(f"SELECT * FROM items {where} ORDER BY name COLLATE NOCASE").fetchall()
    return [describe(r, stocks.get(r["id"]), rates.get(r["id"]), default_stale) for r in rows]


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        raise AppError("Inventory item not found", 404)
    return row


def on_hand(conn: sqlite3.Connection, item_id: int) -> float:
    return conn.execute("SELECT COALESCE(SUM(delta), 0) AS s FROM ledger WHERE item_id = ?",
                        (item_id,)).fetchone()["s"]


# ----------------------------------------------------------------------------- items


def clean_item(data: Dict[str, Any]) -> Dict[str, Any]:
    name = " ".join(str(data.get("name") or "").split())
    if not name:
        raise AppError("Give the inventory item a name")
    kind = data.get("kind") or "auto"
    if kind not in ("auto", "manual"):
        raise AppError("Kind must be auto or manual")
    ttype = data.get("threshold_type") or "percent"
    if ttype not in ("percent", "number"):
        raise AppError("Alert type must be percent or number")
    tvalue = num(data.get("threshold_value", 30), "Alert level", minimum=0)
    if ttype == "percent" and tvalue > 100:
        raise AppError("Alert percent cannot be more than 100")
    stale = data.get("stale_days")
    stale = None if stale in (None, "") else int(num(stale, "Reminder days", minimum=0))
    return {
        "name": name,
        "unit": " ".join(str(data.get("unit") or "pcs").split()) or "pcs",
        "kind": kind,
        "threshold_type": ttype,
        "threshold_value": tvalue,
        "supplier": " ".join(str(data.get("supplier") or "").split()),
        "cost": num(data.get("cost"), "Cost", minimum=0, optional=True),
        "pack_size": num(data.get("pack_size"), "Pack size", positive=True, optional=True),
        "stale_days": stale,
        "notes": str(data.get("notes") or "").strip(),
    }


def create_item(conn: sqlite3.Connection, data: Dict[str, Any]) -> int:
    f = clean_item(data)
    initial = num(data.get("initial_stock", 0) or 0, "Current stock", minimum=0)
    try:
        cur = conn.execute(
            "INSERT INTO items(name, unit, kind, threshold_type, threshold_value, supplier, cost, pack_size, "
            "stale_days, notes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f["name"], f["unit"], f["kind"], f["threshold_type"], f["threshold_value"], f["supplier"], f["cost"],
             f["pack_size"], f["stale_days"], f["notes"], stamp()))
    except sqlite3.IntegrityError:
        raise AppError(f"An inventory item called '{f['name']}' already exists", 409)
    item_id = int(cur.lastrowid)
    if initial and initial > 0:
        add_movement(conn, item_id, initial, "opening", note="Opening stock")
    return item_id


def used_in_products(conn: sqlite3.Connection, item_id: int) -> List[str]:
    rows = conn.execute("SELECT DISTINCT p.name FROM needs n JOIN products p ON p.id = n.product_id "
                        "WHERE n.item_id = ? ORDER BY p.name COLLATE NOCASE", (item_id,)).fetchall()
    return [r["name"] for r in rows]


def update_item(conn: sqlite3.Connection, item_id: int, data: Dict[str, Any]) -> None:
    current = get_item(conn, item_id)
    f = clean_item(data)
    if f["kind"] == "manual" and current["kind"] == "auto":
        used = used_in_products(conn, item_id)
        if used:
            raise AppError(f"'{current['name']}' is used by {', '.join(used)}. Remove it from those products "
                           "before making it a manual item.", 409, {"products": used})
    try:
        conn.execute(
            "UPDATE items SET name=?, unit=?, kind=?, threshold_type=?, threshold_value=?, supplier=?, cost=?, "
            "pack_size=?, stale_days=?, notes=? WHERE id=?",
            (f["name"], f["unit"], f["kind"], f["threshold_type"], f["threshold_value"], f["supplier"], f["cost"],
             f["pack_size"], f["stale_days"], f["notes"], item_id))
    except sqlite3.IntegrityError:
        raise AppError(f"An inventory item called '{f['name']}' already exists", 409)


def delete_item(conn: sqlite3.Connection, item_id: int, force: bool = False) -> str:
    """Hard-delete an item that has no history, otherwise archive it so the ledger stays intact."""
    item = get_item(conn, item_id)
    used = used_in_products(conn, item_id)
    if used and not force:
        raise AppError(f"'{item['name']}' is used by {', '.join(used)}.", 409, {"products": used})
    conn.execute("DELETE FROM needs WHERE item_id = ?", (item_id,))
    if conn.execute("SELECT 1 FROM ledger WHERE item_id = ? LIMIT 1", (item_id,)).fetchone():
        conn.execute("UPDATE items SET archived = 1 WHERE id = ?", (item_id,))
        return "archived"
    conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    return "deleted"


def restore_item(conn: sqlite3.Connection, item_id: int) -> None:
    get_item(conn, item_id)
    conn.execute("UPDATE items SET archived = 0 WHERE id = ?", (item_id,))


# ----------------------------------------------------------------------------- stock actions


def _count(conn: sqlite3.Connection, item: sqlite3.Row, new_count: float, reason: Optional[str], note: str) -> None:
    current = round(on_hand(conn, item["id"]), 4)
    diff = round(new_count - current, 4)
    suffix = f" ({note})" if note else ""
    if diff == 0:
        add_movement(conn, item["id"], 0, "count", note=f"Counted {new_count:g}: no change{suffix}")
    elif diff < 0:
        add_movement(conn, item["id"], diff, "count", note=f"Counted {new_count:g}, was {current:g}{suffix}")
    elif reason == "restock":
        add_movement(conn, item["id"], diff, "receipt", note=f"Counted {new_count:g}, was {current:g} - restock{suffix}")
    elif reason == "correction":
        add_movement(conn, item["id"], diff, "correction", note=f"Counted {new_count:g}, was {current:g} - correction{suffix}")
    else:
        raise AppError(f"{item['name']}: the count went up from {current:g} to {new_count:g}. "
                       "Say whether you bought more (restock) or it is a correction.")


def stock_action(conn: sqlite3.Connection, item_id: int, data: Dict[str, Any]) -> None:
    item = get_item(conn, item_id)
    action = data.get("action")
    note = str(data.get("note") or "").strip()
    if action == "add":
        qty = num(data.get("qty"), "Quantity", positive=True)
        parts = [p for p in (note, f"Supplier {data['supplier']}" if data.get("supplier") else "",
                             f"Invoice {data['invoice']}" if data.get("invoice") else "") if p]
        add_movement(conn, item_id, qty, "receipt", note="; ".join(parts) or "Stock added")
        cost = num(data.get("cost"), "Cost", minimum=0, optional=True)
        if cost is not None:
            conn.execute("UPDATE items SET cost = ? WHERE id = ?", (cost, item_id))
        if data.get("supplier") and not item["supplier"]:
            conn.execute("UPDATE items SET supplier = ? WHERE id = ?", (str(data["supplier"]).strip(), item_id))
    elif action in ("reduce", "writeoff", "sample"):
        qty = num(data.get("qty"), "Quantity", positive=True)
        label = {"reduce": "Used", "writeoff": "Damaged or lost", "sample": "Sample or gift"}[action]
        add_movement(conn, item_id, -qty, action, note=f"{label}{': ' + note if note else ''}")
    elif action == "count":
        new_count = num(data.get("new_count"), "Counted quantity", minimum=0)
        _count(conn, item, new_count, data.get("reason"), note)
    else:
        raise AppError("Unknown stock action")


def bulk_count(conn: sqlite3.Connection, entries: List[Dict[str, Any]]) -> int:
    done = 0
    for e in entries:
        if e.get("new_count") in (None, ""):
            continue
        item = get_item(conn, int(e["item_id"]))
        _count(conn, item, num(e["new_count"], f"{item['name']} count", minimum=0), e.get("reason"), "weekly check")
        done += 1
    return done


def reverse_entry(conn: sqlite3.Connection, ledger_id: int) -> None:
    row = conn.execute("SELECT * FROM ledger WHERE id = ?", (ledger_id,)).fetchone()
    if not row:
        raise AppError("Ledger entry not found", 404)
    if row["kind"] in SALE_KINDS:
        raise AppError("Sales deductions are fixed by syncing the sales file again, not by reversing them.")
    if row["kind"] not in REVERSIBLE_KINDS:
        raise AppError("This entry cannot be reversed")
    if conn.execute("SELECT 1 FROM ledger WHERE reverses_id = ?", (ledger_id,)).fetchone():
        raise AppError("This entry is already reversed")
    add_movement(conn, row["item_id"], -row["delta"], "reversal", note=f"Reversal of entry #{ledger_id}",
                 reverses_id=ledger_id)


def ledger_list(conn: sqlite3.Connection, item_id: Optional[int], kind: Optional[str], limit: int, offset: int) -> Dict[str, Any]:
    where, args = [], []  # type: List[str], List[Any]
    if item_id:
        where.append("l.item_id = ?")
        args.append(item_id)
    if kind:
        where.append("l.kind = ?")
        args.append(kind)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute(f"SELECT COUNT(*) AS c FROM ledger l {clause}", args).fetchone()["c"]
    rows = conn.execute(
        f"SELECT l.*, i.name AS item_name, i.unit AS unit, "
        f"EXISTS(SELECT 1 FROM ledger r WHERE r.reverses_id = l.id) AS reversed "
        f"FROM ledger l JOIN items i ON i.id = l.item_id {clause} ORDER BY l.id DESC LIMIT ? OFFSET ?",
        args + [limit, offset]).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["reversed"] = bool(d["reversed"])
        d["can_reverse"] = d["kind"] in REVERSIBLE_KINDS and not d["reversed"]
        out.append(d)
    return {"total": total, "rows": out}
