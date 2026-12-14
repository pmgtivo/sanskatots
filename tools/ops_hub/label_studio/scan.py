"""Turning raw PDFs into label units: classify each page, pair Amazon labels with invoices."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

import pymupdf as fitz  # PyMuPDF

from .extract import (extract_amazon_invoice, extract_flipkart, extract_meesho, find_courier,
                      find_order_date, is_amazon_invoice)
from .models import MARKER, Unit


def classify_page(page: fitz.Page) -> str:
    """amazon_invoice | meesho | flipkart | amazon | image | other"""
    text = page.get_text()
    if is_amazon_invoice(text):
        return "amazon_invoice"
    if "Customer Address" in text and "Product Details" in text:
        return "meesho"
    if "SKU ID" in text and re.search(r"\bQTY\b", text):
        return "flipkart"
    if re.search(r"Sold\s+on:\s*www\.amazon\.in", text, re.I) or (
            re.search(r"Ship\s*To", text) and re.search(r"Order\s*Id:\s*\d{3}", text)):
        return "amazon"
    if not text.strip() and page.get_images():
        return "image"  # raster-only label (Amazon's current download) - identified by its invoice
    return "other"


def is_own_output(path: Path) -> bool:
    """True for PDFs written by this tool (they carry our marker) or the old Amazon tool."""
    if path.name.startswith("amazon_merged_"):
        return True
    try:
        with fitz.open(path) as doc:
            return MARKER in (doc.metadata or {}).get("keywords", "")
    except Exception:
        return False


def split_units(doc: fitz.Document, path: Path, seq_start: int = 0) -> Tuple[List[Unit], List[str]]:
    """Label units found in one PDF plus warnings about pages that could not be used."""
    kinds = [classify_page(doc[i]) for i in range(len(doc))]
    units: List[Unit] = []
    warnings: List[str] = []
    i = 0
    while i < len(doc):
        kind = kinds[i]
        if kind == "amazon_invoice":
            warnings.append(f"{path.name} p{i + 1}: invoice page without a label before it - skipped")
            i += 1
            continue

        j = i + 1
        invoices: List[int] = []
        while j < len(doc) and kinds[j] == "amazon_invoice":
            invoices.append(j)
            j += 1

        unit = Unit(platform="other", src=path, page=i, seq=seq_start + len(units))
        page = doc[i]
        if kind in ("meesho", "flipkart"):
            unit.platform = kind
            extractor = extract_meesho if kind == "meesho" else extract_flipkart
            unit.order_id, unit.courier, unit.pay_mode, unit.items = extractor(page)
            unit.order_date = find_order_date(page.get_text())
            if not unit.items:
                unit.warnings.append("SKU/qty not found on label")
            if invoices:  # stray Amazon invoices after a non-Amazon label
                warnings.append(f"{path.name} p{invoices[0] + 1}: invoice page without a label before it - skipped")
            i += 1
        elif invoices:  # Amazon: label page followed by its invoice page(s)
            unit.platform = "amazon"
            unit.invoice_pages = invoices
            unit.courier = find_courier(page.get_text())
            unit.pay_mode = "Prepaid" if re.search(r"\bprepaid\b", page.get_text(), re.I) else ""
            for pno in invoices:
                order_no, items = extract_amazon_invoice(doc[pno])
                unit.order_id = unit.order_id or order_no
                unit.order_date = unit.order_date or find_order_date(doc[pno].get_text())
                unit.items.extend(items)
            if not unit.items:
                unit.warnings.append("no items found on the invoice - label kept without a product line")
            i = j
        else:
            if kind == "amazon":
                unit.platform = "amazon"
                unit.warnings.append("no invoice found - product line cannot be written")
            elif kind == "image":
                unit.warnings.append("image-only page with no invoice after it - kept as is")
            i += 1
        units.append(unit)
    return units, warnings
