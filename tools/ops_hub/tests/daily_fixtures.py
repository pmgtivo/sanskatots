"""Synthetic order exports shaped like the real Amazon / Flipkart / Meesho downloads."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List, Optional, Sequence

from openpyxl import Workbook


def meesho_csv(path: Path, rows: Sequence[tuple]) -> Path:
    """rows: (sub_order_no, 'YYYY-MM-DD', sku, qty, status)"""
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Reason for Credit Entry", "Sub Order No", "Catalog ID", "Order Date", "Order source",
                    "Customer State", "Product Name", "SKU", "Size", "Quantity"])
        for sub, day, sku, qty, status in rows:
            w.writerow([status, sub, "1", day, "app", "KA", f"Product {sku}", sku, "Free Size", qty])
    return path


def flipkart_xlsx(path: Path, rows: Sequence[tuple]) -> Path:
    """rows: (order_item_id, 'YYYY-MM-DD HH:MM:SS', sku_as_flipkart_writes_it, qty, status)"""
    wb = Workbook()
    wb.active.title = "Help"
    wb.active.append(["Orders report help"])
    ws = wb.create_sheet("Orders")
    ws.append(["order_item_id", "order_id", "order_date", "order_item_status", "sku", "product_title", "quantity",
               "dispatch_by_date"])
    for item, when, sku, qty, status in rows:
        ws.append([item, "OD" + item, when, status, sku, "Some title", qty, ""])
    wb.save(path)
    return path


def amazon_tsv(path: Path, rows: Sequence[tuple], with_status: bool = True) -> Path:
    """rows: (order_id, 'ISO timestamp (UTC)', sku, qty, status)"""
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t")
        if with_status:
            w.writerow(["amazon-order-id", "order-status", "purchase-date", "sku", "product-name", "quantity"])
            for oid, ts, sku, qty, status in rows:
                w.writerow([oid, status, ts, sku, "Some product", qty])
        else:
            w.writerow(["order-id", "order-item-id", "purchase-date", "sku", "product-name", "quantity-purchased"])
            for n, (oid, ts, sku, qty, _status) in enumerate(rows):
                w.writerow([oid, str(9000 + n), ts, sku, "Some product", qty])
    return path
