"""Small text-drawing helpers built on PDF base-14 fonts (Helvetica)."""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional

import pymupdf as fitz  # PyMuPDF

FONT = "helv"
FONT_BOLD = "hebo"
PAD = 4.0
LINE = 1.2  # line height as a multiple of the font size


def latin(text: str) -> str:
    """Base-14 fonts only cover Latin-1: transliterate what we can, drop the rest."""
    text = text.replace("₹", "Rs.")
    return unicodedata.normalize("NFKD", text).encode("latin-1", "ignore").decode("latin-1")


def text_width(text: str, size: float, font: str = FONT_BOLD) -> float:
    return fitz.get_text_length(text, fontname=font, fontsize=size)


def wrap(text: str, width: float, size: float, font: str = FONT_BOLD) -> List[str]:
    rows, cur = [], ""
    for word in text.split(" "):
        trial = f"{cur} {word}" if cur else word
        if not cur or text_width(trial, size, font) <= width:
            cur = trial
        else:
            rows.append(cur)
            cur = word
    if cur:
        rows.append(cur)
    return rows


def fit_font_size(lines: List[str], width: float, height: float, max_size: float,
                  min_size: float, pad: float = PAD, step: float = 0.25) -> Optional[float]:
    """Largest size at which the wrapped lines fit the box, or None if even min_size does not.

    `width` and `height` are the usable text area (the caller has already removed the padding).
    """
    size = max_size
    while size >= min_size - 1e-6:
        rows = sum(len(wrap(line, width, size)) for line in lines)
        if rows * size * LINE <= height:
            return size
        size -= step
    return None


def row_count(lines: List[str], width: float, size: float) -> int:
    return sum(len(wrap(line, width, size)) for line in lines)


def draw_box(page: fitz.Page, box: fitz.Rect, lines: List[str], size: float, pad: float = PAD,
             border: float = 1.2) -> None:
    """Bordered, left-aligned text box (used for the Amazon product line)."""
    page.draw_rect(box, color=(0, 0, 0), width=border)
    y = box.y0 + pad + size
    for line in lines:
        for row in wrap(line, box.width - 2 * pad, size):
            page.insert_text((box.x0 + pad, y), row, fontname=FONT_BOLD, fontsize=size, color=(0, 0, 0))
            y += size * LINE


def draw_centered(page: fitz.Page, x0: float, x1: float, baseline: float, text: str, size: float,
                  font: str = FONT, color=(0, 0, 0)) -> None:
    width = text_width(text, size, font)
    page.insert_text((x0 + (x1 - x0 - width) / 2, baseline), text, fontname=font, fontsize=size, color=color)


def draw_banner(page: fitz.Page, rect: fitz.Rect, text: str) -> None:
    """White-on-black strip, used to make quantity > 1 and multi-item labels impossible to miss."""
    page.draw_rect(rect, color=(0, 0, 0), fill=(0, 0, 0))
    size = 10.0
    while size > 6 and text_width(text, size) > rect.width - 8:
        size -= 0.5
    draw_centered(page, rect.x0, rect.x1, rect.y0 + (rect.height + size * 0.72) / 2, text, size,
                  FONT_BOLD, color=(1, 1, 1))


def amazon_title(title: str, max_chars: int) -> str:
    """Product name for the Amazon line: the part before the first '|' (the rest is keyword stuffing)."""
    title = re.sub(r"\s+", " ", title.split("|")[0]).strip()
    if max_chars and len(title) > max_chars:
        title = title[: max_chars - 3].rstrip() + "..."
    return title
