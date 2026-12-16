"""Plain data classes shared by every stage of the label pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import List, Optional

PLATFORMS = ("amazon", "flipkart", "meesho", "other")
PLATFORM_ORDER = {name: i for i, name in enumerate(PLATFORMS)}

# Written into the PDF metadata of every file we produce, so a later run that
# scans the same folder can recognise (and skip) its own output.
MARKER = "sanskatots-label-studio"

# Placeholder SKU for a label that shows only a product title (no SKU); the product is found from the title.
NO_SKU = "(no SKU)"


@dataclass
class Item:
    sku: str
    title: str = ""
    qty: int = 1


@dataclass
class Unit:
    """One physical label: a label page plus (Amazon) the invoice pages that follow it."""

    platform: str
    src: Path
    page: int
    invoice_pages: List[int] = field(default_factory=list)
    order_id: str = ""
    courier: str = ""
    pay_mode: str = ""
    items: List[Item] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    seq: int = 0  # position in the input, keeps output order stable
    order_date: Optional[date] = None  # when the order was placed, if the sheet shows it (invoice half)

    @property
    def total_qty(self) -> int:
        return sum(i.qty for i in self.items)

    @property
    def where(self) -> str:
        return f"{self.src.name} p{self.page + 1}"


@dataclass
class Composed:
    """What happened when a unit was written to the output."""

    note_applied: bool = False
    line_applied: bool = False
    scale: float = 1.0
    passthrough: bool = False
    warnings: List[str] = field(default_factory=list)
