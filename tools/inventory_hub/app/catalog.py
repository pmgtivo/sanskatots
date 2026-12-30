"""Products and what each product needs (its inventory items, quantities and platform rules)."""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional

from . import stock
from .db import PLATFORMS, AppError, stamp

PER_CHOICES = ("unit", "order")


def parse_platforms(text: str) -> List[str]:
    return [p for p in (text or "").split(",") if p]


def clean_platforms(value: Any) -> str:
    """Platforms a need applies to, stored as 'meesho' / 'amazon,flipkart'; empty means every platform."""
    if isinstance(value, str):
        value = [p for p in value.split(",")]
    chosen = []
    for p in value or []:
        p = str(p).strip().lower()
        if not p:
            continue
        if p not in PLATFORMS:
            raise AppError(f"Unknown platform '{p}'. Use {', '.join(PLATFORMS)}.")
        if p not in chosen:
            chosen.append(p)
    if set(chosen) == set(PLATFORMS):
        return ""
    return ",".join(p for p in PLATFORMS if p in chosen)


def get_product(conn: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        raise AppError("Product not found", 404)
    return row


def clean_name(name: Any) -> str:
    n = " ".join(str(name or "").split())
    if not n:
        raise AppError("Give the product a name")
    return n


def needs_of(conn: sqlite3.Connection, product_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT n.id, n.product_id, n.item_id, n.qty, n.per, n.platforms, i.name AS item_name, i.unit AS unit "
        "FROM needs n JOIN items i ON i.id = n.item_id WHERE n.product_id = ? ORDER BY n.id", (product_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["platforms"] = parse_platforms(d["platforms"])
        out.append(d)
    return out


def capacity(needs: List[Dict[str, Any]], stocks: Dict[int, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Per platform: how many more units can be made from stock, and which item limits it."""
    result: Dict[str, Dict[str, Any]] = {}
    for p in PLATFORMS:
        best = None
        for n in needs:
            if n["platforms"] and p not in n["platforms"]:
                continue
            have = max(0.0, stocks.get(n["item_id"], {}).get("on_hand", 0.0))
            can = int(have // n["qty"]) if n["qty"] > 0 else 0
            if best is None or can < best["can_make"]:
                best = {"can_make": can, "limited_by": n["item_name"]}
        if best is not None:
            result[p] = best
    return result


def list_products(conn: sqlite3.Connection, include_archived: bool = False) -> List[Dict[str, Any]]:
    stocks = stock.stock_map(conn)
    where = "" if include_archived else "WHERE archived = 0"
    out = []
    for row in conn.execute(f"SELECT * FROM products {where} ORDER BY name COLLATE NOCASE").fetchall():
        d = dict(row)
        d["needs"] = needs_of(conn, row["id"])
        d["capacity"] = capacity(d["needs"], stocks)
        out.append(d)
    return out


def create_product(conn: sqlite3.Connection, data: Dict[str, Any]) -> int:
    name = clean_name(data.get("name"))
    try:
        cur = conn.execute("INSERT INTO products(name, created_at) VALUES (?, ?)", (name, stamp()))
    except sqlite3.IntegrityError:
        raise AppError(f"A product called '{name}' already exists", 409)
    pid = int(cur.lastrowid)

    if data.get("copy_from"):
        source = get_product(conn, int(data["copy_from"]))
        copy_needs(conn, pid, source["id"], replace=True)
        if data.get("create_book_item"):  # the copied book line belongs to the other product, so drop it
            conn.execute("DELETE FROM needs WHERE product_id = ? AND item_id IN (SELECT id FROM items WHERE name = ?)",
                         (pid, f"{source['name']} (book)"))
    if data.get("create_book_item"):
        item_name = " ".join(str(data.get("book_item_name") or f"{name} (book)").split())
        existing = conn.execute("SELECT id FROM items WHERE name = ?", (item_name,)).fetchone()
        if existing:
            item_id = existing["id"]
        else:
            item_id = stock.create_item(conn, {"name": item_name, "kind": "auto",
                                               "initial_stock": data.get("book_stock") or 0})
        add_need(conn, pid, {"item_id": item_id, "qty": 1, "per": "unit", "platforms": []})
    return pid


def rename_product(conn: sqlite3.Connection, product_id: int, name: Any) -> None:
    old = get_product(conn, product_id)
    new = clean_name(name)
    try:
        conn.execute("UPDATE products SET name = ? WHERE id = ?", (new, product_id))
    except sqlite3.IntegrityError:
        raise AppError(f"A product called '{new}' already exists", 409)
    # Keep already-posted sales attached to the product, so syncing the same day again cannot deduct twice.
    conn.execute("UPDATE postings SET product = ? WHERE product = ?", (new, old["name"]))
    conn.execute("UPDATE unposted SET product = ? WHERE product = ?", (new, old["name"]))


def delete_product(conn: sqlite3.Connection, product_id: int) -> str:
    """Hard-delete a product that never posted a sale, otherwise archive it."""
    p = get_product(conn, product_id)
    if conn.execute("SELECT 1 FROM postings WHERE product = ? LIMIT 1", (p["name"],)).fetchone():
        conn.execute("UPDATE products SET archived = 1 WHERE id = ?", (product_id,))
        return "archived"
    conn.execute("DELETE FROM needs WHERE product_id = ?", (product_id,))
    conn.execute("DELETE FROM unposted WHERE product = ?", (p["name"],))
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    return "deleted"


def restore_product(conn: sqlite3.Connection, product_id: int) -> None:
    get_product(conn, product_id)
    conn.execute("UPDATE products SET archived = 0 WHERE id = ?", (product_id,))


def _check_need(conn: sqlite3.Connection, data: Dict[str, Any]) -> Dict[str, Any]:
    item = stock.get_item(conn, int(data.get("item_id") or 0))
    if item["kind"] != "auto":
        raise AppError(f"'{item['name']}' is a manual item (you update its count yourself), "
                       "so it cannot be part of a product's needs.")
    if item["archived"]:
        raise AppError(f"'{item['name']}' is archived")
    per = data.get("per") or "unit"
    if per not in PER_CHOICES:
        raise AppError("'Per' must be unit or order")
    return {"item_id": item["id"], "qty": stock.num(data.get("qty", 1), "Quantity", positive=True), "per": per,
            "platforms": clean_platforms(data.get("platforms"))}


def add_need(conn: sqlite3.Connection, product_id: int, data: Dict[str, Any]) -> int:
    get_product(conn, product_id)
    n = _check_need(conn, data)
    cur = conn.execute("INSERT INTO needs(product_id, item_id, qty, per, platforms) VALUES (?,?,?,?,?)",
                       (product_id, n["item_id"], n["qty"], n["per"], n["platforms"]))
    return int(cur.lastrowid)


def update_need(conn: sqlite3.Connection, need_id: int, data: Dict[str, Any]) -> None:
    if not conn.execute("SELECT 1 FROM needs WHERE id = ?", (need_id,)).fetchone():
        raise AppError("Need not found", 404)
    n = _check_need(conn, data)
    conn.execute("UPDATE needs SET item_id=?, qty=?, per=?, platforms=? WHERE id=?",
                 (n["item_id"], n["qty"], n["per"], n["platforms"], need_id))


def delete_need(conn: sqlite3.Connection, need_id: int) -> None:
    conn.execute("DELETE FROM needs WHERE id = ?", (need_id,))


def copy_needs(conn: sqlite3.Connection, product_id: int, from_id: int, replace: bool = False) -> int:
    get_product(conn, product_id)
    get_product(conn, from_id)
    if product_id == from_id:
        raise AppError("Pick a different product to copy from")
    if replace:
        conn.execute("DELETE FROM needs WHERE product_id = ?", (product_id,))
    rows = conn.execute("SELECT item_id, qty, per, platforms FROM needs WHERE product_id = ?", (from_id,)).fetchall()
    for r in rows:
        conn.execute("INSERT INTO needs(product_id, item_id, qty, per, platforms) VALUES (?,?,?,?,?)",
                     (product_id, r["item_id"], r["qty"], r["per"], r["platforms"]))
    return len(rows)


def find_product(conn: sqlite3.Connection, name: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM products WHERE name = ?", (" ".join(name.split()),)).fetchone()
