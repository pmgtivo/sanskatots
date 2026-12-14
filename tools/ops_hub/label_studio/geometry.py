"""Locating the label on a page and finding blank space inside it.

Detection logic is ported from tools/shipping_label_cropper and
tools/amazon_label_packer, with one fix: the "Sold By" block that Flipkart
prints *inside* the label is no longer treated as the start of the invoice.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

import pymupdf as fitz  # PyMuPDF


def tax_invoice_y(page: fitz.Page) -> Optional[float]:
    """Top Y of the 'Tax Invoice' heading that starts the invoice half of an A4 sheet."""
    best: Optional[float] = None
    for block in page.get_text("blocks"):
        if block[4].strip().lower().startswith("tax invoice") and block[1] > 0.12 * page.rect.height:
            best = block[1] if best is None else min(best, block[1])
    return best


def _is_cut_line(drawing: dict, page_width: float) -> bool:
    """A long dashed 'cut here' separator - decoration between label and invoice, not label content."""
    dashes = drawing.get("dashes")
    r = drawing["rect"]
    return bool(dashes) and dashes not in ("[] 0", "[]0") and r.height <= 3 and r.width >= 0.5 * page_width


def content_bbox(page: fitz.Page, limit_y: float) -> Optional[fitz.Rect]:
    """Union of every drawing, text block and image that lies fully above ``limit_y``.

    Hairlines (table rules, outlines) have zero height or width; they are real content and are
    counted, widened by half a stroke.
    """
    box: Optional[fitz.Rect] = None

    def add(r: Sequence[float], stroke: float = 0.0) -> None:
        nonlocal box
        rect = fitz.Rect(r)
        if rect.is_infinite:
            return
        if rect.is_empty:  # a hairline: give it the thickness of its stroke
            half = max(stroke, 0.5) / 2.0
            rect = fitz.Rect(rect.x0 - half, rect.y0 - half, rect.x1 + half, rect.y1 + half)
        if rect.y1 > limit_y + 0.01 or rect.y0 < -1:
            return
        box = rect if box is None else (box | rect)

    for drawing in page.get_drawings():
        if not _is_cut_line(drawing, page.rect.width):
            add(drawing["rect"], drawing.get("width") or 0.0)
    for block in page.get_text("blocks"):
        if block[4].strip():
            add(block[:4])
    for image in page.get_image_info():
        add(image["bbox"])
    return box


def ink_bottom(page: fitz.Page, zoom: float = 2.0, white: int = 250) -> Optional[float]:
    """Lowest point (in points) where the *rendered* page has any visible ink; None for a blank page.

    Looks at pixels, not at the page's objects, so nothing visible can be missed.
    """
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY, alpha=False)
    w, samples = pix.width, pix.samples
    for y in range(pix.height - 1, -1, -1):
        if min(samples[y * w:(y + 1) * w]) < white:
            return (y + 1) / zoom
    return None


def _long_dashed_cut_lines(page: fitz.Page) -> List[float]:
    ys: List[float] = []
    for drawing in page.get_drawings():
        dashes = drawing.get("dashes")
        if not dashes or dashes in ("[] 0", "[]0"):
            continue
        r = drawing["rect"]
        if r.height <= 3 and r.width >= 0.5 * page.rect.width:
            ys.append((r.y0 + r.y1) / 2.0)
    return sorted(ys)


def _label_frame(page: fitz.Page, limit_y: Optional[float]) -> Optional[fitz.Rect]:
    """Largest bordered 'label card' rectangle on the page (Delhivery style)."""
    pw, ph = page.rect.width, page.rect.height
    best: Optional[fitz.Rect] = None
    for drawing in page.get_drawings():
        r = drawing["rect"]
        if not (0.20 * pw <= r.width <= 0.98 * pw and 0.20 * ph <= r.height <= 0.98 * ph):
            continue
        if r.width * r.height < 0.10 * pw * ph or r.height < 0.6 * r.width:
            continue
        if limit_y is not None and r.y1 > limit_y + 4:
            continue
        if best is None or r.width * r.height > best.width * best.height:
            best = r
    if best is None:
        return None
    inside = [b for b in page.get_text("blocks") if b[4].strip() and fitz.Rect(b[:4]).intersects(best)]
    return best if len(inside) >= 3 else None


def detect_courier_rect(page: fitz.Page) -> Optional[fitz.Rect]:
    """Label rectangle on a courier sheet we have no dedicated parser for, or None."""
    rect = page.rect
    if rect.width <= 380 and rect.height <= 700:
        return None  # already label sized
    limit_y: Optional[float] = None
    cuts = [y for y in _long_dashed_cut_lines(page) if y > 0.15 * rect.height]
    if cuts:
        limit_y = cuts[0]
    else:
        marker = tax_invoice_y(page)
        if marker:
            limit_y = marker - 2
    frame = _label_frame(page, limit_y)
    if frame is not None:
        return frame & rect
    if limit_y is None:
        return None
    box = content_bbox(page, limit_y)
    if box is None or box.width < 50 or box.height < 50:
        return None
    return box & rect


def label_clip(page: fitz.Page, platform: str) -> Optional[fitz.Rect]:
    """The part of the source page that is the label, or None when it cannot be told."""
    rect = page.rect
    if platform == "amazon":
        images = [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
        big = [r for r in images if r.height >= 0.6 * rect.height]
        if big:
            return max(big, key=lambda r: r.width * r.height) & rect
        return content_bbox(page, rect.height)
    if platform == "flipkart":
        # The label ends where the invoice half starts: at the dashed "cut here" line if there
        # is one, otherwise at the 'Tax Invoice' heading.
        limit = rect.height
        marker = tax_invoice_y(page)
        if marker:
            limit = marker - 1.0
        cuts = [y for y in _long_dashed_cut_lines(page) if y > 0.15 * rect.height]
        if cuts:
            limit = min(limit, cuts[0] - 1.5)
        box = content_bbox(page, limit)
        if box is None:
            return None
        pad = 1.5
        return fitz.Rect(box.x0 - pad, box.y0 - pad, box.x1 + pad, box.y1 + pad) & rect
    return detect_courier_rect(page)


def find_blank_bands(page: fitz.Page, clip: fitz.Rect, zoom: float = 1.5,
                     min_height: float = 14.0, start_frac: float = 0.35
                     ) -> List[Tuple[float, float, float, float]]:
    """White horizontal bands (y0, y1, x0, x1) in source points, tallest first.

    Only the lower part of the label is searched (blank space near the top is
    usually padding around the address block).
    """
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip,
                          colorspace=fitz.csGRAY, alpha=False)
    w, h, samples = pix.width, pix.height, pix.samples
    ink = [x for x in range(w) if min(samples[x::w]) < 200]
    if not ink:
        return []
    x0, x1 = ink[0], ink[-1]

    bands, start = [], None
    for y in range(int(h * start_frac), h):
        blank = min(samples[y * w + x0: y * w + x1 + 1]) >= 215
        if blank and start is None:
            start = y
        elif not blank and start is not None:
            bands.append((start, y))
            start = None
    if start is not None:
        bands.append((start, h))

    out = [(clip.y0 + a / zoom, clip.y0 + b / zoom, clip.x0 + x0 / zoom, clip.x0 + x1 / zoom)
           for a, b in bands if (b - a) / zoom >= min_height]
    return sorted(out, key=lambda b: b[1] - b[0], reverse=True)
