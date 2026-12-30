"""Sales sync: read Ops Hub's daily_history.csv, work out what each sale uses, and post it to the ledger.

Posting is idempotent. A (day, platform, product, sku) line that was posted before is only adjusted by the
difference when the file changes (late cancellations), using the needs it was originally posted with.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import catalog, stock
from .db import AppError, backup, get_setting, set_setting, stamp

UNMAPPED_PREFIX = "unmapped: "
REQUIRED_COLUMNS = ("date", "platform", "product", "orders", "net_units")
NEED_GO_LIVE_TEXT = ("Set the go-live date first: open Inventory Hub > Sales sync (or Settings), enter your opening "
                     "stock, then choose the first day whose sales should be deducted.")
REASON_TEXT = {
    "product_not_set_up": "Product is not set up here yet - nothing was deducted",
    "no_needs": "Product has no needs configured - nothing was deducted",
    "product_archived": "Product is archived - nothing was deducted",
    "no_data": "Ops Hub had no data for this platform and day - not posted",
    "unmapped_in_ops_hub": "SKU is not mapped to a product in Ops Hub - map it there first",
}


def norm(name: str) -> str:
    return " ".join(str(name).lower().split())


def read_source(conn: sqlite3.Connection, csv_text: Optional[str], use_saved_path: bool) -> str:
    if csv_text and csv_text.strip():
        return csv_text
    if not use_saved_path:
        raise AppError("Choose the Ops Hub daily_history.csv file first")
    path = get_setting(conn, "history_path")
    if not path:
        raise AppError("No file path is saved yet. Set it in Settings or choose the file.")
    p = Path(path).expanduser()
    if not p.is_file():
        raise AppError(f"File not found: {p}")
    return p.read_text(encoding="utf-8-sig")


def _collect(records, label: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Turn (position, dict) records into clean sales lines. A later duplicate of the same line wins."""
    rows: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    problems: List[str] = []
    for n, raw in records:
        if not isinstance(raw, dict):
            problems.append(f"{label} {n}: not a sales line")
            continue
        r = {str(k or "").strip().lower(): ("" if v is None else str(v)).strip() for k, v in raw.items()}
        try:
            day = date.fromisoformat(r["date"])
            units = int(float(r.get("net_units") or r.get("units") or 0))
            orders = int(float(r.get("orders") or 0))
        except (ValueError, KeyError):
            problems.append(f"{label} {n}: could not read the date or numbers")
            continue
        product = " ".join(r.get("product", "").split())
        if not product:
            problems.append(f"{label} {n}: no product name")
            continue
        platform = r.get("platform", "").lower()
        sku = r.get("sku", "")
        data = (r.get("data") or "yes").lower()
        rows[(day.isoformat(), platform, norm(product), sku)] = {
            "day": day.isoformat(), "platform": platform, "product": product, "sku": sku,
            "units": max(units, 0), "orders": max(orders, 0), "data": data}
    return list(rows.values()), problems


def parse_csv(text: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fields = [(f or "").strip().lower() for f in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in fields]
    if missing:
        raise AppError("This does not look like Ops Hub's daily_history.csv - missing column(s): "
                       + ", ".join(missing))
    return _collect(enumerate(reader, start=2), "line")


def rows_from_json(items: Any) -> Tuple[List[Dict[str, Any]], List[str]]:
    if not isinstance(items, list) or not items:
        raise AppError("No sales rows were sent")
    return _collect(enumerate(items, start=1), "row")


def amounts(needs: List[Dict[str, Any]], platform: str, units: int, orders: int) -> Dict[int, float]:
    out: Dict[int, float] = {}
    for n in needs:
        if n["platforms"] and platform not in n["platforms"]:
            continue
        base = units if n["per"] == "unit" else orders
        out[n["item_id"]] = out.get(n["item_id"], 0.0) + n["qty"] * base
    return {k: round(v, 4) for k, v in out.items()}


def _snapshot(needs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"item_id": n["item_id"], "qty": n["qty"], "per": n["per"], "platforms": n["platforms"]} for n in needs]


def build_plan(conn: sqlite3.Connection, rows: List[Dict[str, Any]], since: date) -> Dict[str, Any]:
    products = {norm(p["name"]): p for p in conn.execute("SELECT * FROM products").fetchall()}
    needs_cache: Dict[int, List[Dict[str, Any]]] = {}
    postings = {(r["day"], r["platform"], norm(r["product"]), r["sku"]): r
                for r in conn.execute("SELECT * FROM postings").fetchall()}
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM items").fetchall()}

    actions: List[Dict[str, Any]] = []
    skipped_before = 0
    for r in rows:
        if date.fromisoformat(r["day"]) < since:
            skipped_before += 1
            continue
        key = (r["day"], r["platform"], norm(r["product"]), r["sku"])
        a: Dict[str, Any] = {"row": r, "key": key, "kind": None, "reason": None, "delta": {}, "needs": None,
                             "partial": r["data"] == "partial"}
        existing = postings.get(key)
        if r["data"] == "no":
            # a platform with no data must never be read as "sold nothing": keep what was posted before
            if existing is not None:
                a.update(kind="unchanged", needs=json.loads(existing["needs_json"]))
            else:
                a.update(kind="issue", reason="no_data")
        elif norm(r["product"]).startswith(UNMAPPED_PREFIX):
            a.update(kind="issue", reason="unmapped_in_ops_hub")
        elif existing is not None:
            snap = json.loads(existing["needs_json"])
            old = amounts(snap, r["platform"], existing["units"], existing["orders"])
            new = amounts(snap, r["platform"], r["units"], r["orders"])
            delta = {i: round(new.get(i, 0.0) - old.get(i, 0.0), 4) for i in set(old) | set(new)}
            delta = {i: d for i, d in delta.items() if d != 0}
            same = existing["units"] == r["units"] and existing["orders"] == r["orders"]
            a.update(kind="unchanged" if same else "changed", delta=delta, needs=snap)
        else:
            prod = products.get(norm(r["product"]))
            nothing_sold = r["units"] == 0 and r["orders"] == 0
            if prod is None:
                a.update(kind="empty" if nothing_sold else "issue", reason="product_not_set_up")
            elif prod["archived"]:
                a.update(kind="empty" if nothing_sold else "issue", reason="product_archived")
            else:
                needs = needs_cache.get(prod["id"])
                if needs is None:
                    needs = needs_cache[prod["id"]] = catalog.needs_of(conn, prod["id"])
                if nothing_sold:
                    a.update(kind="empty")  # a zero-sold row: nothing to deduct, nothing to remember
                elif not needs:
                    a.update(kind="issue", reason="no_needs")
                else:
                    a.update(kind="new", needs=_snapshot(needs),
                             delta={i: -v for i, v in amounts(needs, r["platform"], r["units"], r["orders"]).items()})
        if a["kind"] == "changed":
            a["delta"] = {i: -d for i, d in a["delta"].items()}  # new - old used -> stock moves the other way
        actions.append(a)

    totals: Dict[int, float] = {}
    for a in actions:
        for i, d in a["delta"].items():
            totals[i] = round(totals.get(i, 0.0) + d, 4)
    stocks = stock.stock_map(conn)
    units = {r["id"]: r["unit"] for r in conn.execute("SELECT id, unit FROM items").fetchall()}
    item_changes = [{"item_id": i, "name": names.get(i, f"item {i}"), "unit": units.get(i, ""),
                     "change": d, "on_hand_now": stocks.get(i, {}).get("on_hand", 0.0),
                     "on_hand_after": round(stocks.get(i, {}).get("on_hand", 0.0) + d, 4)}
                    for i, d in sorted(totals.items(), key=lambda kv: names.get(kv[0], "")) if d != 0]
    return {"actions": actions, "skipped_before_go_live": skipped_before, "item_changes": item_changes}


def summarise(plan: Dict[str, Any], names: Dict[int, str]) -> Dict[str, Any]:
    kinds = [a["kind"] for a in plan["actions"]]
    lines = []
    for a in plan["actions"]:
        r = a["row"]
        lines.append({
            "day": r["day"], "platform": r["platform"], "product": r["product"], "sku": r["sku"],
            "units": r["units"], "orders": r["orders"], "status": a["kind"], "partial": a["partial"],
            "reason": a["reason"], "message": REASON_TEXT.get(a["reason"] or "", ""),
            "effects": [{"item": names.get(i, f"item {i}"), "change": d} for i, d in sorted(a["delta"].items())]})
    issues: List[Dict[str, Any]] = []
    no_data: Dict[Tuple[str, str], int] = {}
    for l in lines:
        if l["status"] != "issue":
            continue
        if l["reason"] == "no_data":  # one entry per day and platform instead of one per product
            no_data[(l["day"], l["platform"])] = no_data.get((l["day"], l["platform"]), 0) + 1
        else:
            issues.append(l)
    for (day, platform), n in sorted(no_data.items()):
        issues.append({"day": day, "platform": platform, "product": f"{n} product line(s)", "sku": "", "units": 0,
                       "orders": 0, "status": "issue", "partial": False, "reason": "no_data",
                       "message": REASON_TEXT["no_data"], "effects": []})
    return {
        "new": kinds.count("new"), "changed": kinds.count("changed"), "unchanged": kinds.count("unchanged"),
        "skipped_before_go_live": plan["skipped_before_go_live"],
        "days": sorted({a["row"]["day"] for a in plan["actions"]}),
        "partial": sorted({f"{l['day']} {l['platform']}" for l in lines if l["partial"]}),
        "issues": issues, "item_changes": plan["item_changes"],
        "lines": [l for l in lines if l["status"] in ("new", "changed")],
    }


def go_live(conn: sqlite3.Connection) -> Optional[date]:
    text = get_setting(conn, "go_live_date")
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def preview_rows(conn: sqlite3.Connection, rows: List[Dict[str, Any]], problems: List[str]) -> Dict[str, Any]:
    since = go_live(conn)
    if since is None:
        return {"need_go_live": True}
    plan = build_plan(conn, rows, since)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM items").fetchall()}
    out = summarise(plan, names)
    out.update(go_live_date=since.isoformat(), rows_read=len(rows), problems=problems, need_go_live=False)
    return out


def preview(conn: sqlite3.Connection, csv_text: Optional[str], use_saved_path: bool) -> Dict[str, Any]:
    if go_live(conn) is None:
        return {"need_go_live": True}
    rows, problems = parse_csv(read_source(conn, csv_text, use_saved_path))
    return preview_rows(conn, rows, problems)


def apply(conn: sqlite3.Connection, csv_text: Optional[str], use_saved_path: bool) -> Dict[str, Any]:
    if go_live(conn) is None:
        raise AppError(NEED_GO_LIVE_TEXT)
    rows, problems = parse_csv(read_source(conn, csv_text, use_saved_path))
    return apply_rows(conn, rows, problems, "Sales sync")


def apply_rows(conn: sqlite3.Connection, rows: List[Dict[str, Any]], problems: List[str], source: str) -> Dict[str, Any]:
    since = go_live(conn)
    if since is None:
        raise AppError(NEED_GO_LIVE_TEXT, 409)
    plan = build_plan(conn, rows, since)
    now = stamp()
    for a in plan["actions"]:
        r = a["row"]
        day, platform, product, sku = r["day"], r["platform"], r["product"], r["sku"]
        ref = f"{day}|{platform}|{product}|{sku}"
        key_args = (day, platform, product, sku)
        conn.execute("DELETE FROM unposted WHERE day=? AND platform=? AND product=? AND sku=?", key_args)
        if a["kind"] == "issue":
            conn.execute("INSERT INTO unposted(day, platform, product, sku, units, orders, reason) VALUES (?,?,?,?,?,?,?)",
                         key_args + (r["units"], r["orders"], a["reason"]))
        elif a["kind"] == "new":
            conn.execute("INSERT INTO postings(day, platform, product, sku, units, orders, needs_json, updated_at) "
                         "VALUES (?,?,?,?,?,?,?,?)",
                         key_args + (r["units"], r["orders"], json.dumps(a["needs"]), now))
            note = f"{r['units']} unit(s), {r['orders']} order(s) sold on {platform}: {product}"
            for item_id, delta in a["delta"].items():
                stock.add_movement(conn, item_id, delta, "sale", note=note, ref=ref, day=day)
        elif a["kind"] == "changed":
            conn.execute("UPDATE postings SET units=?, orders=?, updated_at=? WHERE day=? AND platform=? "
                         "AND product=? AND sku=?", (r["units"], r["orders"], now) + key_args)
            note = f"Sales changed to {r['units']} unit(s), {r['orders']} order(s) on {platform}: {product}"
            for item_id, delta in a["delta"].items():
                stock.add_movement(conn, item_id, delta, "sale_adjust", note=note, ref=ref, day=day)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM items").fetchall()}
    out = summarise(plan, names)
    out.update(go_live_date=since.isoformat(), rows_read=len(rows), problems=problems, need_go_live=False)
    span = [out["days"][0], out["days"][-1]] if out["days"] else []
    set_setting(conn, "last_sync", json.dumps({"at": now, "new": out["new"], "changed": out["changed"],
                                               "days": span, "source": source}))
    conn.commit()
    backup(conn)
    return out
