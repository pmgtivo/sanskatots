"""Writing one label unit to the output. Every output page is 4x6 unless --size says otherwise.

  * Meesho   - nothing is trimmed: a 4x6 label is kept exactly as it is, an A4 "label + invoice"
               sheet is scaled whole onto a 4x6 page (invoice and product name kept). A small
               thank-you card is added only where the rendered page is blank, and is skipped
               (the label stays untouched) if there is not enough room.
  * Flipkart - the label is cropped out of the "label + invoice" sheet onto a 4x6 page.
  * Amazon   - the label is placed on a 4x6 page and the product line is written on it, using
               the same font logic as tools/amazon_label_packer (scaled with the label).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import pymupdf as fitz  # PyMuPDF

from .draw import LINE, amazon_title, draw_banner, draw_box, fit_font_size, latin, row_count
from .geometry import content_bbox, find_blank_bands, ink_bottom, label_clip
from .models import Composed, Unit
from .note import NoteRenderer, NoteSpec

MARGIN = 6.0
GAP = 8.0
BANNER_H = 16.0
FLOOR = 0.85          # an Amazon label may be scaled down to 85% to make room for its product line
MAX_SCALE = 3.0

# amazon_label_packer's values, which were tuned on the A4-sized Amazon label. They are scaled by the
# same factor as the label itself, so the text keeps the proportions you are used to.
ORIG_MAX, ORIG_MIN, ORIG_PAD, ORIG_BORDER = 13.0, 7.5, 4.0, 1.5
ABS_MIN = 4.0         # never smaller than this on the 4x6 page (still readable on a thermal label)

NOTE_GAP = 10.0       # clear space between the lowest ink of the Meesho label and the note
NOTE_EDGE = 8.0       # kept free at the bottom of the page
NOTE_SIDE = 4.0
NOTE_MAX_WIDTH = 480.0
NOTE_BASE_WIDTH = 276.0  # width the base font sizes were designed for (a 4x6 page)
CHECK_ZOOM = 2.0


def amazon_lines(unit: Unit, max_title: int) -> List[str]:
    lines = []
    for it in unit.items:
        sku = f"  [{it.sku}]" if it.sku else ""
        lines.append(latin(f"QTY {it.qty}  |  {amazon_title(it.title, max_title)}{sku}"))
    if len(unit.items) > 1:
        lines.insert(0, f"MULTI-ITEM ORDER: {len(unit.items)} items, {unit.total_qty} units")
    return lines


def banner_text(unit: Unit) -> str:
    if len(unit.items) > 1:
        return f"MULTI-ITEM: {len(unit.items)} items, {unit.total_qty} units"
    return f"QTY {unit.total_qty}" if unit.total_qty > 1 else ""


class Composer:
    def __init__(self, page_w: float, page_h: float, note: Optional[NoteSpec] = None,
                 max_title: int = 90):
        self.W, self.H = page_w, page_h
        self.note = note
        self.max_title = max_title
        self._renderers: Dict[Tuple[int, float], NoteRenderer] = {}

    # ------------------------------------------------------------------ entry point
    def compose(self, out: fitz.Document, src: fitz.Document, unit: Unit) -> Composed:
        if unit.platform == "meesho":
            return self._meesho(out, src, unit)
        clip = label_clip(src[unit.page], unit.platform)
        if clip is None or clip.is_empty or clip.width < 40 or clip.height < 40:
            return self._passthrough(out, src, unit, "layout not recognised - page kept unchanged")
        if unit.platform == "amazon":
            return self._amazon(out, src, unit, clip)
        return self._standard(out, src, unit, clip)

    # ------------------------------------------------------------------ helpers
    def _passthrough(self, out, src, unit, why: str) -> Composed:
        out.insert_pdf(src, from_page=unit.page, to_page=unit.page)
        return Composed(passthrough=True, warnings=[why])

    def _natural_scale(self, clip: fitz.Rect) -> float:
        return min((self.W - 2 * MARGIN) / clip.width, (self.H - 2 * MARGIN) / clip.height, MAX_SCALE)

    def _place(self, page: fitz.Page, src: fitz.Document, unit: Unit, clip: fitz.Rect,
               scale: float) -> fitz.Rect:
        w, h = clip.width * scale, clip.height * scale
        x0 = (self.W - w) / 2
        dest = fitz.Rect(x0, MARGIN, x0 + w, MARGIN + h)
        page.show_pdf_page(dest, src, unit.page, clip=clip)
        return dest

    def _scale_for(self, clip: fitz.Rect, s0: float, need: float) -> Optional[float]:
        """Largest label scale (<= s0) that leaves `need` points below it; None if > FLOOR shrink."""
        if self.H - 2 * MARGIN - clip.height * s0 >= need:
            return s0
        s = (self.H - 2 * MARGIN - need) / clip.height
        return s if s >= FLOOR * s0 else None

    # ------------------------------------------------------------------ Meesho: whole label + small card below
    def _renderer(self, width: float) -> NoteRenderer:
        scale = max(1.0, min(width / NOTE_BASE_WIDTH, 1.6))
        key = (round(width), round(scale, 2))
        if key not in self._renderers:
            self._renderers[key] = NoteRenderer(self.note, width, scale=scale)
        return self._renderers[key]

    def _meesho_page(self, out, src, unit) -> Optional[Tuple[fitz.Page, Optional[fitz.Rect]]]:
        """The Meesho label on its output page, nothing added yet: (page, rectangle of its content)."""
        spage = src[unit.page]
        r = spage.rect
        if r.width <= 380 and r.height <= 700:  # already label sized (4x6): keep it exactly as it is
            out.insert_pdf(src, from_page=unit.page, to_page=unit.page)
            page = out[-1]
            return page, content_bbox(page, page.rect.height)
        clip = content_bbox(spage, r.height)
        if clip is None or clip.width < 40 or clip.height < 40:
            return None
        clip = fitz.Rect(clip.x0 - 1.5, clip.y0 - 1.5, clip.x1 + 1.5, clip.y1 + 1.5) & r
        page = out.new_page(width=self.W, height=self.H)
        return page, self._place(page, src, unit, clip, self._natural_scale(clip))

    def _meesho(self, out, src, unit) -> Composed:
        """Nothing on the Meesho label is changed. A small card is added only into space that is blank
        in the *rendered* page (every pixel is checked, so outlines and hairlines count), and it is
        skipped when there is not enough room. After drawing, the area above the card is compared
        with what it was before: any difference undoes the card."""
        res = Composed()
        base = self._meesho_page(out, src, unit)
        if base is None:
            return self._passthrough(out, src, unit, "layout not recognised - page kept unchanged")
        page, content = base
        if self.note is None:
            return res

        rect = page.rect
        lowest = max(content.y1 if content else 0.0, ink_bottom(page, CHECK_ZOOM) or 0.0)
        if lowest <= 0:
            res.warnings.append("thank-you note skipped: could not find the label content")
            return res
        width = min(content.width if content else rect.width, NOTE_MAX_WIDTH, rect.width - 2 * NOTE_SIDE)
        x0 = min(max(content.x0 if content else NOTE_SIDE, NOTE_SIDE), rect.width - NOTE_SIDE - width)
        top = lowest + NOTE_GAP
        free = rect.y1 - NOTE_EDGE - top
        renderer = self._renderer(width)
        layout = renderer.best(free)
        if layout is None:
            res.warnings.append(f"thank-you note skipped: only {max(free, 0):.0f} pt of blank space below the "
                                f"label (needs {renderer.min_height():.0f} pt) - label left untouched")
            return res

        matrix = fitz.Matrix(CHECK_ZOOM, CHECK_ZOOM)
        before = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY, alpha=False)
        renderer.draw(page, x0, top, layout)
        after = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY, alpha=False)
        keep = int((top - 1.0) * CHECK_ZOOM) * before.width
        if before.samples[:keep] != after.samples[:keep]:
            out.delete_page(-1)  # never disturb the label: redo it without the card
            self._meesho_page(out, src, unit)
            res.warnings.append("thank-you note skipped: it would have touched existing content")
            return res
        res.note_applied = True
        return res

    # ------------------------------------------------------------------ Flipkart / courier
    def _standard(self, out, src, unit, clip) -> Composed:
        res = Composed()
        s0 = self._natural_scale(clip)
        banner = banner_text(unit) if unit.platform == "flipkart" else ""
        scale = self._scale_for(clip, s0, (BANNER_H + GAP) if banner else 0.0)
        if scale is None:
            banner = ""
            res.warnings.append("quantity banner skipped: not enough room on the label page")
            scale = s0

        page = out.new_page(width=self.W, height=self.H)
        dest = self._place(page, src, unit, clip, scale)
        res.scale = scale / s0
        if banner:
            y = dest.y1 + GAP
            draw_banner(page, fitz.Rect(MARGIN, y, self.W - MARGIN, y + BANNER_H), banner)
        return res

    # ------------------------------------------------------------------ Amazon
    def _amazon(self, out, src, unit, clip) -> Composed:
        """Product line in a blank band of the label, like amazon_label_packer: the largest font that fits
        (13 pt down to 7.5 pt on the original A4 label, scaled with the label), so several items fit."""
        res = Composed()
        lines = amazon_lines(unit, self.max_title)
        s0 = self._natural_scale(clip)
        k = s0
        lmax, lmin, pad = ORIG_MAX * k, max(ORIG_MIN * k, ABS_MIN), ORIG_PAD * k
        border = max(0.5, ORIG_BORDER * k)
        page = out.new_page(width=self.W, height=self.H)
        if not lines:
            self._place(page, src, unit, clip, s0)
            res.warnings.append("no product line written (no items on the invoice)")
            return res

        x0 = (self.W - clip.width * s0) / 2

        # 1. a blank band inside the label itself
        for y0, y1, bx0, bx1 in find_blank_bands(src[unit.page], clip):
            box = fitz.Rect(x0 + (bx0 - clip.x0) * s0 + 6 * k, MARGIN + (y0 - clip.y0) * s0 + 4 * k,
                            x0 + (bx1 - clip.x0) * s0 - 6 * k, MARGIN + (y1 - clip.y0) * s0 - 4 * k)
            size = fit_font_size(lines, box.width - 2 * pad, box.height - 2 * pad, lmax, lmin)
            if size:
                rows = row_count(lines, box.width - 2 * pad, size)
                box.y1 = box.y0 + rows * size * LINE + 2 * pad + 2 * k  # hug the text, keep the rest white
                self._place(page, src, unit, clip, s0)
                draw_box(page, box, lines, size, pad, border)
                res.line_applied = True
                return res

        # 2. no blank band: scale the label slightly and use a reserved band below it, again with the
        #    largest font that fits
        width = self.W - 2 * MARGIN
        size, scale, need = lmax, None, 0.0
        while size >= lmin - 1e-6 and scale is None:
            need = row_count(lines, width - 2 * pad, size) * size * LINE + 2 * pad + 2 * k
            scale = self._scale_for(clip, s0, need + GAP)
            if scale is None:
                size -= 0.25
        if scale is None:
            self._place(page, src, unit, clip, s0)
            res.warnings.append("product line could not be written: no room on the label")
            return res
        dest = self._place(page, src, unit, clip, scale)
        res.scale = scale / s0
        top = dest.y1 + GAP
        draw_box(page, fitz.Rect(MARGIN, top, self.W - MARGIN, top + need), lines, size, pad, border)
        res.line_applied = True
        return res
