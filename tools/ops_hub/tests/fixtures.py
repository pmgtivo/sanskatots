"""Synthetic label PDFs shaped like the real ones (no customer data)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

import pymupdf as fitz

BLACK = (0, 0, 0)


def meesho_page(doc: fitz.Document, sku: str = "ST-MBB-01", qty: int = 1,
                order: str = "364005504658431865_1", title: str = "Montessori Busy Book | Quiet Book",
                courier: str = "Delhivery", content_bottom: float = 609.0,
                rule_y: Optional[float] = None, order_date: str = "14.12.2026") -> fitz.Page:
    """A4 'label + invoice' page like Meesho's: content ends at `content_bottom`, blank below.

    `rule_y` adds a footer line and a zero-height outline (a hairline, as many tables are drawn)
    lower down, which only a pixel-level check or hairline-aware measurement can see.
    """
    p = doc.new_page(width=595, height=842)
    p.draw_rect(fitz.Rect(14, 14, 582, 336), color=BLACK, width=1)
    p.insert_text((20, 30), "Customer Address", fontsize=9)
    p.insert_text((20, 45), "Test Person", fontsize=10)
    p.insert_text((300, 40), courier, fontsize=14)
    p.insert_text((300, 70), "Prepaid: Do not collect cash", fontsize=9)
    p.insert_text((20, 296), "Product Details", fontsize=9)
    for x, word in ((19, "SKU"), (203, "Size"), (298, "Qty"), (345, "Color"), (439, "Order"), (470, "No.")):
        p.insert_text((x, 316), word, fontsize=9)
    for x, word in ((19, sku), (203, "Free"), (229, "Size"), (298, str(qty)), (345, "NA"), (439, order)):
        p.insert_text((x, 331), word, fontsize=9)
    p.draw_rect(fitz.Rect(14, 337, 582, 357), color=BLACK, width=1)
    p.insert_text((266, 350), "TAX INVOICE", fontsize=9)
    p.draw_rect(fitz.Rect(14, 430, 582, content_bottom), color=BLACK, width=1)
    for x, word in ((19, "Description"), (132, "HSN"), (177, "Qty"), (199, "Gross")):
        p.insert_text((x, 445), word, fontsize=8)
    import textwrap
    y = 465
    text = " | ".join(s.strip() for s in title.split("|"))
    for line in textwrap.wrap(text, 24):  # the description column is narrow: real invoices wrap too
        p.insert_text((19, y), line, fontsize=8)
        y += 12
    p.insert_text((19, y + 20), "Other Charges", fontsize=8)
    p.insert_text((439, 372), "Order Date", fontsize=8)      # in the invoice header, as on the real sheet
    p.insert_text((439, 384), order_date, fontsize=8)
    if content_bottom > 700:
        p.insert_text((19, content_bottom - 6), "footer", fontsize=8)
    if rule_y:
        p.draw_line((14, rule_y), (582, rule_y), color=BLACK, width=1.0)   # a hairline outline: zero height
    return p


def meesho_4x6(doc: fitz.Document, sku: str = "ST-MBB-01", qty: int = 1,
               order: str = "364005504658431865_1", courier: str = "Delhivery",
               content_bottom: float = 165.0) -> fitz.Page:
    """A native 4x6 Meesho label (no invoice half): content down to `content_bottom`, blank below."""
    p = doc.new_page(width=288, height=432)
    p.draw_rect(fitz.Rect(6, 6, 282, content_bottom), color=BLACK, width=0.6)
    p.insert_text((9, 16), "Customer Address", fontsize=4.5)
    p.insert_text((9, 23), "Test Person", fontsize=5)
    p.insert_text((145, 22), courier, fontsize=7)
    p.insert_text((145, 36), "Prepaid: Do not collect cash", fontsize=4.5)
    p.insert_text((9, 144), "Product Details", fontsize=4.5)
    for x, word in ((9, "SKU"), (98, "Size"), (144, "Qty"), (167, "Color"), (212, "Order"), (227, "No.")):
        p.insert_text((x, 153), word, fontsize=4.5)
    for x, word in ((9, sku), (98, "Free"), (113, "Size"), (144, str(qty)), (167, "NA"), (212, order)):
        p.insert_text((x, 160), word, fontsize=4.5)
    return p


def flipkart_page(doc: fitz.Document, sku: str = "ST-MBB-01", qty: int = 1,
                  order: str = "OD439398258835701100", title: str = "Montessori Busy Book | Reusable",
                  order_date: str = "13-12-2026") -> fitz.Page:
    """A4 page: shipping label on top, dashed cut line, then the tax invoice."""
    p = doc.new_page(width=595, height=842)
    p.draw_rect(fitz.Rect(190, 30, 404, 381), color=BLACK, width=1)
    p.insert_text((216, 48), "E-Kart Logistics", fontsize=8)
    p.insert_text((216, 58), f"{order}  COD", fontsize=8)
    p.insert_text((193, 275), "GSTIN: 29CEMPR5502N1ZS", fontsize=6)
    p.insert_text((255, 285), "SKU ID | Description", fontsize=7)
    p.insert_text((386, 285), "QTY", fontsize=7)
    p.insert_text((192, 294), "1", fontsize=7)
    p.insert_text((200, 294), f"{sku} | {title}", fontsize=7)
    p.insert_text((382, 294), str(qty), fontsize=7)
    p.insert_text((193, 374), "Not for resale.", fontsize=7)
    p.draw_line((36, 385.5), (554, 385.5), color=BLACK, width=0.5, dashes="[4.5 4.5] 0")
    p.draw_rect(fitz.Rect(34.5, 384.8, 36, 386.2), color=BLACK, fill=BLACK)
    p.draw_rect(fitz.Rect(554.2, 384.8, 555.8, 386.2), color=BLACK, fill=BLACK)
    p.insert_text((52, 402), "Tax Invoice", fontsize=9)
    p.insert_text((52, 420), "Order Id:", fontsize=8)
    p.insert_text((114, 430), f"Order Date: {order_date}, 07:31 AM", fontsize=8)
    return p


def amazon_pair(doc: fitz.Document, items: Optional[List[Tuple[str, str, int]]] = None,
                order: str = "405-9759329-6180308", order_date: str = "14.12.2026") -> None:
    """Image-only label page followed by a text invoice page (Amazon's current download)."""
    items = items or [("SanskaTots Bhagavad Gita for Kids", "ST-BGFK-01", 2)]
    pix = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 1216, 1824), False)
    pix.clear_with(255)
    pix.set_rect(fitz.IRect(60, 60, 1150, 500), (0,))       # barcode area, top of the label
    pix.set_rect(fitz.IRect(60, 560, 1150, 900), (0,))      # QR codes
    label = doc.new_page(width=595, height=842)
    label.insert_image(fitz.Rect(0, 0, 561, 842), pixmap=pix)

    inv = doc.new_page(width=595, height=842)
    inv.insert_text((30, 40), "Tax Invoice/Bill of Supply/Cash Memo", fontsize=10)
    inv.insert_text((30, 55), "Amazon Seller Services Pvt. Ltd.", fontsize=8)
    inv.insert_text((30, 70), f"Order Number: {order}", fontsize=8)
    inv.insert_text((30, 82), f"Order Date: {order_date}", fontsize=8)
    for x, word in ((20, "Sl."), (60, "Description"), (330, "Unit"), (390, "Qty"), (440, "Net")):
        inv.insert_text((x, 150), word, fontsize=8)
    y = 175
    for n, (title, sku, qty) in enumerate(items, 1):
        inv.insert_text((22, y), str(n), fontsize=8)
        text = f"{title} | B0ABCDEFGH ( {sku} )"
        import textwrap
        for line in textwrap.wrap(text, 52, break_on_hyphens=False):     # the description column is narrow: real invoices wrap too
            inv.insert_text((60, y), line, fontsize=7)
            y += 9
        inv.insert_text((395, y - 9), str(qty), fontsize=8)
        y += 22
    inv.insert_text((20, y + 20), "TOTAL:", fontsize=8)


def write(path: Path, build) -> Path:
    doc = fitz.open()
    build(doc)
    doc.save(path)
    doc.close()
    return path
