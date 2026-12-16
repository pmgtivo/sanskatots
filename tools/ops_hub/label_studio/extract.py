"""Reading SKU, quantity, order id and courier off each platform's label."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import List, Optional, Tuple

import pymupdf as fitz  # PyMuPDF

from .geometry import tax_invoice_y
from .models import NO_SKU, Item

COURIERS = (
    ("xpress bees", "Xpress Bees"), ("xpressbees", "Xpress Bees"), ("delhivery", "Delhivery"),
    ("shadowfax", "Shadowfax"), ("valmo", "Valmo"), ("ecom express", "Ecom Express"),
    ("e-kart", "Ekart"), ("ekart", "Ekart"), ("blue dart", "Blue Dart"), ("dtdc", "DTDC"),
    ("india post", "India Post"),
)

AMZ_ORDER_RE = re.compile(r"Order\s*Number\s*:?\s*(\d{3}-\d{7}-\d{7})", re.I)
ORDER_DATE_RE = re.compile(r"Order\s*Date\s*:?\s*(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})", re.I)
AMZ_ASIN_SKU_RE = re.compile(r"\|?\s*([A-Z0-9]{10})\s*\(\s*([^)]*?)\s*\)\s*$")
AMZ_HSN_RE = re.compile(r"\s*HSN\s*:\s*\d+\s*$", re.I)
MEESHO_SUBORDER_RE = re.compile(r"\d{9,}_\d+")
FLIPKART_ORDER_RE = re.compile(r"\bOD\d{15,}\b")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def find_order_date(text: str) -> Optional[date]:
    """The 'Order Date' printed on an invoice half (Meesho 14.12.2026, Flipkart 13-12-2026, Amazon 14.12.2026)."""
    m = ORDER_DATE_RE.search(text)
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def find_courier(text: str) -> str:
    low = text.lower()
    hits = [(low.find(needle), name) for needle, name in COURIERS if needle in low]
    return min(hits)[1] if hits else ""


def _rows(words: list, tol: float = 3.0) -> List[list]:
    """Words grouped into visual rows (top-to-bottom), each row sorted left-to-right."""
    rows: List[list] = []
    for w in sorted(words, key=lambda w: (w[1], w[0])):
        if rows and abs(rows[-1][0] - w[1]) <= tol:
            rows[-1][1].append(w)
        else:
            rows.append([w[1], [w]])
    return [sorted(r[1], key=lambda w: w[0]) for r in rows]


def _pay_mode(text: str) -> str:
    if re.search(r"\bprepaid\b", text, re.I):
        return "Prepaid"
    return "COD" if re.search(r"\bCOD\b|collect\s+cash", text, re.I) else ""


# --------------------------------------------------------------------------- Meesho
def extract_meesho(page: fitz.Page) -> Tuple[str, str, str, List[Item]]:
    """(order id(s), courier, pay mode, items) from a Meesho label's *Product Details* row."""
    text = page.get_text()
    words = page.get_text("words")
    rows = _rows(words)
    items: List[Item] = []
    order_ids: List[str] = []

    header = next((r for r in rows if {"SKU", "Qty", "Color"} <= {w[4] for w in r}), None)
    if header:
        def x_of(name: str) -> Optional[float]:
            return next((w[0] for w in header if w[4] == name), None)

        size_x, qty_x, color_x, order_x = x_of("Size"), x_of("Qty"), x_of("Color"), x_of("Order")
        if None not in (size_x, qty_x, color_x, order_x):
            stop = tax_invoice_y(page) or page.rect.height
            for r in rows:
                y = r[0][1]
                if y <= header[0][1] + 2 or y >= stop:
                    continue
                oid = next((w[4] for w in r if w[0] >= order_x - 6 and MEESHO_SUBORDER_RE.fullmatch(w[4])), "")
                if not oid:
                    continue
                sku = clean(" ".join(w[4] for w in r if w[0] < size_x - 4))
                qty = next((int(w[4]) for w in r if qty_x - 8 <= w[0] < color_x - 2 and w[4].isdigit()), 1)
                items.append(Item(sku=sku, qty=qty))
                order_ids.append(oid)
    if not order_ids:
        m = MEESHO_SUBORDER_RE.search(text)
        order_ids = [m.group(0)] if m else []

    title = _meesho_title(words, rows) if len(items) == 1 else ""
    if items and title:
        items[0].title = title
    return ",".join(order_ids), find_courier(text), _pay_mode(text), items


def _meesho_title(words: list, rows: List[list]) -> str:
    """Product description from the invoice half (absent on 4x6-only labels)."""
    header = next((r for r in rows if {"Description", "HSN", "Qty"} <= {w[4] for w in r}), None)
    if not header:
        return ""
    hsn_x = next(w[0] for w in header if w[4] == "HSN")
    parts: List[str] = []
    for r in rows:
        if r[0][1] <= header[0][1] + 2:
            continue
        col = [w for w in r if w[0] < hsn_x - 3]
        if not col:
            continue
        if col[0][4] in ("Other", "Total"):
            break
        parts.append(" ".join(w[4] for w in col))
    return clean(re.sub(r"(?<=\w)- (?=[A-Za-z])", "-", " ".join(parts)))  # undo line-wrap hyphen gaps


# --------------------------------------------------------------------------- Flipkart
def extract_flipkart(page: fitz.Page) -> Tuple[str, str, str, List[Item]]:
    """(order id, courier, pay mode, items) from the SKU table on a Flipkart label."""
    text = page.get_text()
    m = FLIPKART_ORDER_RE.search(text)
    order_id = m.group(0) if m else ""
    items: List[Item] = []

    words = page.get_text("words")
    sku_hdr = next((w for w in words if w[4] == "SKU"), None)
    qty_hdr = next((w for w in words if w[4] == "QTY" and sku_hdr and abs(w[1] - sku_hdr[1]) < 4), None)
    if sku_hdr and qty_hdr:
        # Walk the table top to bottom by position. PyMuPDF's text-block numbers must not be relied on: the
        # header and the product row are sometimes split into different blocks (e.g. an 'Animals ...' title),
        # which used to make the whole label read as having no items.
        block = None   # block of the item being read: its wrapped description lines stay in it
        for r in _rows([w for w in words if w[1] > sku_hdr[3] - 1]):
            first = r[0]
            if first[4].isdigit() and first[0] < sku_hdr[0] - 10 and any(w[4] == "|" for w in r):
                body = r[1:]
                qty = 1
                if body and body[-1][4].isdigit() and body[-1][0] >= qty_hdr[0] - 15:
                    qty = int(body[-1][4])
                    body = body[:-1]
                joined = " ".join(w[4] for w in body)
                sku, _, title = joined.partition("|")
                items.append(Item(sku=clean(sku), title=clean(title), qty=qty))
                block = first[5]
            elif items and first[5] == block:  # wrapped description of the previous item
                tail = [w for w in r if not (w[4].isdigit() and w[0] >= qty_hdr[0] - 15)]
                items[-1].title = clean(items[-1].title + " " + " ".join(w[4] for w in tail))
            else:
                break  # the table has ended; what follows (invoice lines, footers) is not an item
    return order_id, find_courier(text), _pay_mode(text), items


PREPACKED_RE = re.compile(r"^QTY\s+(\d+)\s*\|\s*(.*?)\s*(?:\[([^\]]+)\])?\s*$")


def extract_prepacked_amazon(page: fitz.Page) -> List[Item]:
    """Items from an Amazon label the old packer tool already finished: an image label with one
    'QTY n  |  title  [SKU]' line per item and no invoice page (so no order number either)."""
    items: List[Item] = []
    for line in page.get_text().splitlines():
        m = PREPACKED_RE.match(clean(line))
        if m and m.group(3):
            items.append(Item(sku=clean(m.group(3)), title=clean(m.group(2)), qty=int(m.group(1))))
    return items


SELLER_QTY_RE = re.compile(r"\((\d+)\)\s*$")
AMOUNT_RE = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
ITEM_HEADER_RE = re.compile(r"^(product|products|item|items|description)$", re.I)
QTY_HEADER_RE = re.compile(r"^(qty|quantity)$", re.I)
TABLE_END_RE = re.compile(r"^(total|sub|grand|amount|payment|cod|weight|dimensions?)\b", re.I)


def platform_from_text(text: str) -> Tuple[str, str]:
    """(platform, order id) from the order number printed on a label: an Amazon number (406-9030109-2492316), a
    Flipkart 'OD...' id or a Meesho sub-order id. ('', '') when none is there, or when the label shows more than one."""
    found = {}
    for platform, pattern in (("amazon", re.compile(r"\b\d{3}-\d{7}-\d{7}\b")), ("flipkart", FLIPKART_ORDER_RE),
                              ("meesho", re.compile(r"\b\d{15,}_\d+\b"))):
        ids = sorted(set(pattern.findall(text)))
        if ids:
            found[platform] = ids
    if len(found) != 1:
        return "", ""
    (platform, ids), = found.items()
    return platform, ids[0] if len(ids) == 1 else ""


def extract_seller_label(page: fitz.Page) -> Tuple[bool, List[Item], str, str]:
    """(recognised, items, platform, order id) for a courier label (Delhivery, Shadowfax, ...) that has no SKU,
    only a product title and a quantity, and prints the marketplace order number somewhere on it.

    Two layouts are read: a 'Product(Qty) | Price | Total' table whose title ends with the quantity in brackets
    ('... Nagarathna R(1)'), and a table with an item/product column next to a Qty / Quantity column. Only a single
    product row is read; with several rows the title cannot be split safely, so the label is reported as
    unreadable instead of being guessed. Nothing here looks at the file name."""
    text = page.get_text()
    if not re.search(r"Ship\s*To", text, re.I):
        return False, [], "", ""
    platform, order_id = platform_from_text(text)
    words = page.get_text("words")
    rows = _rows(words)

    def done(item: Optional[Item]) -> Tuple[bool, List[Item], str, str]:
        return True, [item] if item else [], platform, order_id

    # layout 1: 'Product(Qty)  Price  Total'
    hdr = next((w for w in words if w[4] == "Product(Qty)"), None)
    if hdr:
        price_hdr = next((w for w in words if w[4] == "Price" and abs(w[1] - hdr[1]) < 4), None)
        total = next((r for r in rows if r[0][4] == "Total" and r[0][1] > hdr[1] + 4), None)
        if not (price_hdr and total):
            return done(None)
        body = [w for w in words if hdr[1] + 6 < w[1] < total[0][1] - 1]
        price_rows = [r for r in _rows([w for w in body if w[0] >= price_hdr[0] - 6])
                      if any(AMOUNT_RE.match(w[4]) for w in r)]
        title = clean(" ".join(w[4] for r in _rows([w for w in body if w[0] < price_hdr[0] - 6]) for w in r))
        m = SELLER_QTY_RE.search(title)
        if len(price_rows) != 1 or not m:
            return done(None)
        return done(Item(sku=NO_SKU, title=clean(title[: m.start()]), qty=int(m.group(1))))

    # layout 2: an item / product column beside a Qty column
    header = next((r for r in rows if any(ITEM_HEADER_RE.match(w[4]) for w in r)
                   and any(QTY_HEADER_RE.match(w[4]) for w in r)), None)
    if not header:
        return False, [], "", ""
    qty_x = next(w[0] for w in header if QTY_HEADER_RE.match(w[4]))
    body_rows = []
    for r in rows:
        if r[0][1] <= header[0][1] + 2:
            continue
        if TABLE_END_RE.match(r[0][4]):
            break
        body_rows.append(r)
    qty_rows = [r for r in body_rows if any(w[4].isdigit() and abs(w[0] - qty_x) <= 25 for w in r)]
    if len(qty_rows) != 1:
        return done(None)
    qty = int(next(w[4] for w in qty_rows[0] if w[4].isdigit() and abs(w[0] - qty_x) <= 25))
    title = clean(" ".join(w[4] for r in body_rows for w in r if w[0] < qty_x - 3))
    return done(Item(sku=NO_SKU, title=title, qty=qty) if title else None)


def label_fingerprint(page: fitz.Page) -> str:
    """A short hash of a label page's pictures and text, so the same label in two files is recognised as one
    order. Only the hash is kept - nothing readable from the label is stored."""
    digest = hashlib.sha1()
    try:
        for image in page.get_images(full=True):
            digest.update(page.parent.extract_image(image[0])["image"])
    except Exception:
        pass
    digest.update(page.get_text().encode("utf-8"))
    return digest.hexdigest()[:20]


# --------------------------------------------------------------------------- Amazon
def is_amazon_invoice(text: str) -> bool:
    return bool(AMZ_ORDER_RE.search(text) and re.search(r"Amazon", text, re.I)
                and "Description" in text)


def extract_amazon_invoice(page: fitz.Page) -> Tuple[str, List[Item]]:
    """(order number, items) from an Amazon tax-invoice page (ported from pack_labels.py)."""
    text = page.get_text()
    m = AMZ_ORDER_RE.search(text)
    order_no = m.group(1) if m else ""
    items: List[Item] = []

    words = page.get_text("words")
    desc = next((w for w in sorted(words, key=lambda w: (w[1], w[0])) if w[4] == "Description"), None)
    if not desc:
        return order_no, items
    header = [w for w in words if abs(w[1] - desc[1]) < 14 or abs(w[3] - desc[3]) < 14]
    unit = next((w for w in header if w[4] == "Unit"), None)
    qty_h = next((w for w in header if w[4] == "Qty"), None)
    if not (unit and qty_h):
        return order_no, items
    total = next((w for w in words if w[4].startswith("TOTAL") and w[1] > desc[3]), None)

    top = max(w[3] for w in header) + 1
    bottom = total[1] if total else page.rect.height
    desc_x0, desc_x1 = desc[0] - 3, unit[0] - 3
    qty_x0, qty_x1 = qty_h[0] - 8, qty_h[2] + 8

    serials = sorted((w for w in words if w[0] < desc_x0 and w[4].isdigit() and top <= w[1] < bottom),
                     key=lambda w: w[1])
    for i, s in enumerate(serials):
        y0 = s[1] - 4
        y1 = serials[i + 1][1] - 4 if i + 1 < len(serials) else bottom
        in_row = [w for w in words if y0 <= w[1] < y1]
        desc_words = sorted((w for w in in_row if desc_x0 <= w[0] < desc_x1),
                            key=lambda w: (w[5], w[6], w[7]))
        desc_text = AMZ_HSN_RE.sub("", clean(" ".join(w[4] for w in desc_words)))
        sku = ""
        am = AMZ_ASIN_SKU_RE.search(desc_text)
        if am:
            sku = re.sub(r"-\s+", "-", am.group(2).strip())  # a SKU wrapped at its hyphen: 'ST- BGFK-01'
            desc_text = desc_text[: am.start()].rstrip(" |")
        qty_words = [w for w in in_row if w[0] >= qty_x0 and w[2] <= qty_x1 and w[4].isdigit()]
        qty = int(min(qty_words, key=lambda w: w[1])[4]) if qty_words else 1
        items.append(Item(sku=sku, title=desc_text, qty=qty))
    return order_no, items
