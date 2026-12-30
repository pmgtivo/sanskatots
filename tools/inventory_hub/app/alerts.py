"""Notification panel, dashboard summary and the reorder list."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import date
from typing import Any, Dict, List

from . import catalog, stock
from .db import get_setting, now_ist
from .sync import REASON_TEXT, go_live

ALARM_STATUSES = ("negative", "out", "low")
PLATFORM_LABEL = {"amazon": "Amazon", "flipkart": "Flipkart", "meesho": "Meesho"}


def fmt(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".") if abs(x - round(x)) > 1e-9 else f"{int(round(x)):,}"


def notifications(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    items = stock.list_items(conn)

    for it in items:
        if it["status"] == "negative":
            out.append({"severity": "high", "type": "negative", "tab": "inventory", "ref": it["id"],
                        "title": f"{it['name']}: stock is below zero ({fmt(it['on_hand'])} {it['unit']})",
                        "detail": "More was sold than the stock you recorded. Add a missing receipt or do a count."})
        elif it["status"] == "out":
            out.append({"severity": "high", "type": "out", "tab": "inventory", "ref": it["id"],
                        "title": f"{it['name']}: out of stock",
                        "detail": "Restock now."})
        elif it["status"] == "low":
            out.append({"severity": "medium", "type": "low", "tab": "inventory", "ref": it["id"],
                        "title": f"{it['name']} is low: {fmt(it['on_hand'])} {it['unit']} left",
                        "detail": f"Alarm level is {fmt(it['alarm_at'])} {it['unit']}"
                                  + (f" ({fmt(it['threshold_value'])}% of {fmt(it['baseline'])})"
                                     if it["threshold_type"] == "percent" else "") + "."})

    for it in items:
        if it["stale_days_ago"]:
            out.append({"severity": "info", "type": "stale", "tab": "inventory", "ref": it["id"],
                        "title": f"{it['name']}: count not updated for {it['stale_days_ago']} days",
                        "detail": "Use Weekly check to update your manual items."})

    unposted = conn.execute("SELECT day, platform, product, reason, SUM(units) AS units, COUNT(*) AS n "
                            "FROM unposted GROUP BY day, platform, product, reason ORDER BY day DESC").fetchall()
    seen_products = set()
    for r in unposted:
        if r["reason"] == "no_data":
            continue
        if r["reason"] in ("product_not_set_up", "no_needs", "product_archived") and r["product"].lower() in seen_products:
            continue
        seen_products.add(r["product"].lower())
        out.append({"severity": "high", "type": r["reason"], "tab": "products", "ref": r["product"],
                    "title": f"{r['product']}: sales not deducted ({r['units']} unit(s) on {r['day']})",
                    "detail": REASON_TEXT.get(r["reason"], r["reason"])})
    no_data = conn.execute("SELECT day, platform, COUNT(*) AS n FROM unposted WHERE reason = 'no_data' "
                           "GROUP BY day, platform ORDER BY day DESC").fetchall()
    for r in no_data:
        out.append({"severity": "medium", "type": "no_data", "tab": "sync", "ref": None,
                    "title": f"{r['platform'].capitalize()}: no data for {r['day']}",
                    "detail": "Sales for that platform and day were not deducted. Load the order export in Ops Hub, "
                              "then sync again."})

    for p in conn.execute("SELECT p.id, p.name FROM products p WHERE p.archived = 0 AND NOT EXISTS "
                          "(SELECT 1 FROM needs n WHERE n.product_id = p.id)").fetchall():
        out.append({"severity": "medium", "type": "no_needs", "tab": "products", "ref": p["id"],
                    "title": f"{p['name']} has no needs configured",
                    "detail": "Sales of this product will not deduct any stock until you add its inventory items."})

    last = conn.execute("SELECT MAX(day) AS d FROM postings").fetchone()["d"]
    if last and (now_ist().date() - date.fromisoformat(last)).days > 2:
        out.append({"severity": "info", "type": "sync_old", "tab": "sync", "ref": None,
                    "title": f"Sales were last synced up to {last}",
                    "detail": "Run Ops Hub's daily report with --history and sync again."})
    elif go_live(conn) is None and conn.execute("SELECT 1 FROM items LIMIT 1").fetchone():
        out.append({"severity": "info", "type": "go_live", "tab": "sync", "ref": None,
                    "title": "Set the go-live date before syncing sales",
                    "detail": "Enter your opening stock, then choose the first day whose sales should be deducted."})

    rank = {"high": 0, "medium": 1, "info": 2}
    out.sort(key=lambda n: rank[n["severity"]])
    for i, n in enumerate(out):
        n["id"] = i
    return out


def dashboard(conn: sqlite3.Connection) -> Dict[str, Any]:
    items = stock.list_items(conn)
    products = catalog.list_products(conn)
    alarms = [i for i in items if i["status"] in ALARM_STATUSES]
    alarms.sort(key=lambda i: (stock.STATUS_RANK[i["status"]], i["name"].lower()))
    notes = notifications(conn)
    last_sync = get_setting(conn, "last_sync")
    return {
        "items": items,
        "products": products,
        "alarm_count": len(alarms),
        "alarms": alarms,
        "notification_count": len(notes),
        "last_sync": json.loads(last_sync) if last_sync else None,
    }


def ingest_report(conn: sqlite3.Connection, out: Dict[str, Any], dry_run: bool = False) -> Dict[str, Any]:
    """Plain text for the daily script's console: what the sales used, the stock after, and what needs attention."""
    days = out.get("days", [])
    span = "-" if not days else days[0] if len(days) == 1 else f"{days[0]} to {days[-1]}"
    L: List[str] = [f"INVENTORY HUB{' (preview, nothing was saved)' if dry_run else ''} - sales for {span}",
                    f"  {out['new']} new line(s), {out['changed']} changed, {out['unchanged']} already posted"]

    by_product: Dict[Any, Dict[str, Any]] = {}
    for ln in out["lines"]:
        p = by_product.setdefault((ln["day"], ln["product"]), {"units": 0, "orders": 0, "effects": {}, "updated": False})
        p["units"] += ln["units"]
        p["orders"] += ln["orders"]
        p["updated"] = p["updated"] or ln["status"] == "changed"
        for e in ln["effects"]:
            p["effects"][e["item"]] = round(p["effects"].get(e["item"], 0.0) + e["change"], 4)
    if by_product:
        L += ["", "What the sales used"]
        for (day, product), p in sorted(by_product.items(), key=lambda kv: (kv[0][0], kv[0][1].lower())):
            L.append(f"  {product} - {p['units']} unit(s), {p['orders']} order(s)"
                     + (f" on {day}" if len(days) > 1 else "") + (" (updated)" if p["updated"] else ""))
            width = max((len(k) for k in p["effects"]), default=0)
            for item, d in sorted(p["effects"].items()):
                if d:
                    L.append(f"      {item.ljust(width)}  {'+' if d > 0 else '-'}{fmt(abs(d))}")

    if out["item_changes"]:
        L += ["", "Stock after posting" if not dry_run else "Stock if posted"]
        w = max(len(c["name"]) for c in out["item_changes"])
        for c in out["item_changes"]:
            change = ("+" if c["change"] > 0 else "-") + fmt(abs(c["change"]))
            L.append(f"  {c['name'].ljust(w)}  {change.rjust(8)}  "
                     f"{fmt(c['on_hand_now'])} -> {fmt(c['on_hand_after'])} {c['unit']}")
    elif not by_product:
        L += ["", "No stock changes: everything in this file was already posted."]

    items = stock.list_items(conn)
    alarms = [i for i in items if i["status"] in ALARM_STATUSES]
    if alarms:
        L += ["", "Needs restock" if not dry_run else "Needs restock (before this preview)"]
        for i in sorted(alarms, key=lambda i: (stock.STATUS_RANK[i["status"]], i["name"].lower())):
            what = {"negative": "below zero", "out": "out of stock"}.get(i["status"], "low")
            L.append(f"  ! {i['name']}: {fmt(i['on_hand'])} {i['unit']} left ({what}, alarm at {fmt(i['alarm_at'])})")
    overdue = [i for i in items if i["stale_days_ago"]]
    if overdue:
        L += ["", "Manual counts overdue"]
        L += [f"  - {i['name']}: not counted for {i['stale_days_ago']} days" for i in overdue]

    if out["issues"]:
        L += ["", "Not posted (needs your attention)"]
        grouped: Dict[Any, Dict[str, Any]] = {}
        for i in out["issues"]:  # one line per product (or per platform when a whole platform has no data)
            key = (i["reason"], i["day"], i["platform"] if i["reason"] == "no_data" else i["product"])
            g = grouped.setdefault(key, {"issue": i, "units": 0, "platforms": {}})
            g["units"] += i["units"]
            g["platforms"][i["platform"]] = g["platforms"].get(i["platform"], 0) + i["units"]
        for g in grouped.values():
            i = g["issue"]
            if i["reason"] == "no_data":
                L.append(f"  - {PLATFORM_LABEL.get(i['platform'], i['platform'])} on {i['day']}: {i['message']}")
            else:
                split = ", ".join(f"{PLATFORM_LABEL.get(p, p)} {n}" for p, n in g["platforms"].items())
                L.append(f"  - {i['product']} - {g['units']} unit(s) ({split}) on {i['day']}: {i['message']}")
    if out["partial"]:
        L += ["", "Partial data (sync again later): " + ", ".join(out["partial"])]
    if out["problems"]:
        L += ["", "Rows that could not be read: " + "; ".join(out["problems"][:3])]
    return {"text": "\n".join(L) + "\n", "alarms": [
        {"name": i["name"], "status": i["status"], "on_hand": i["on_hand"], "unit": i["unit"], "alarm_at": i["alarm_at"]}
        for i in alarms]}


def reorder(conn: sqlite3.Connection) -> Dict[str, Any]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for it in stock.list_items(conn):
        if it["status"] not in ALARM_STATUSES:
            continue
        want = None
        if it["baseline"] > 0:
            want = max(0.0, it["baseline"] - max(it["on_hand"], 0.0))
            if it["pack_size"]:
                want = math.ceil(want / it["pack_size"]) * it["pack_size"]
            want = round(want, 4) or None
        groups.setdefault(it["supplier"] or "", []).append({**it, "suggest": want})

    order = sorted(groups, key=lambda s: (s == "", s.lower()))
    result = [{"supplier": s, "items": sorted(groups[s], key=lambda i: i["name"].lower())} for s in order]

    lines = ["*SanskaTots - Reorder list*", f"{now_ist():%a %d %b %Y}", ""]
    if not result:
        lines.append("Nothing is below its alarm level.")
    for g in result:
        lines.append(f"*{g['supplier'] or 'Supplier not set'}*")
        for i in g["items"]:
            left = f"{fmt(i['on_hand'])} {i['unit']} left"
            pct = f" ({fmt(i['percent'])}% of {fmt(i['baseline'])})" if i["percent"] is not None else ""
            buy = f" - order about {fmt(i['suggest'])} {i['unit']}" if i["suggest"] else ""
            lines.append(f"- {i['name']}: {left}{pct}{buy}")
        lines.append("")
    return {"groups": result, "text": "\n".join(lines).rstrip() + "\n"}
