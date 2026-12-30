"""Excel export of everything Inventory Hub knows (a readable copy for your own records)."""

from __future__ import annotations

import io
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import catalog, stock

STATUS_TEXT = {"ok": "OK", "low": "LOW", "out": "OUT", "negative": "NEGATIVE", "new": "No stock yet"}


def _sheet(wb: Workbook, title: str, header, rows) -> None:
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for i, h in enumerate(header, start=1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200] if i - 1 < len(r)]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
    ws.freeze_panes = "A2"


def build(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)

    items = stock.list_items(conn, include_archived=True)
    _sheet(wb, "Inventory", ["Item", "Kind", "Unit", "On hand", "Stock after last restock", "Alarm at", "Status",
                             "Supplier", "Cost", "Pack size", "Last update", "Archived"],
           [[i["name"], "Auto" if i["kind"] == "auto" else "Manual", i["unit"], i["on_hand"], i["baseline"],
             i["alarm_at"], STATUS_TEXT[i["status"]], i["supplier"], i["cost"], i["pack_size"],
             (i["last_update"] or "")[:16].replace("T", " "), "yes" if i["archived"] else ""] for i in items])

    rows = []
    for p in catalog.list_products(conn, include_archived=True):
        if not p["needs"]:
            rows.append([p["name"], "", "", "", "", "yes" if p["archived"] else ""])
        for n in p["needs"]:
            rows.append([p["name"], n["item_name"], n["qty"], "per unit" if n["per"] == "unit" else "per order",
                         ", ".join(n["platforms"]) or "all platforms", "yes" if p["archived"] else ""])
    _sheet(wb, "Products and needs", ["Product", "Inventory item", "Quantity", "Per", "Platforms", "Archived"], rows)

    ledger = conn.execute("SELECT l.id, l.ts, l.day, i.name, l.delta, l.kind, l.note, l.ref FROM ledger l "
                          "JOIN items i ON i.id = l.item_id ORDER BY l.id").fetchall()
    _sheet(wb, "Ledger", ["#", "Recorded", "Business day", "Item", "Change", "Type", "Note", "Sales line"],
           [[r["id"], r["ts"][:19].replace("T", " "), r["day"], r["name"], r["delta"], r["kind"], r["note"], r["ref"]]
            for r in ledger])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
