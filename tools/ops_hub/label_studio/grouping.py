"""Group-by-product planning and the optional per-product cover sheet."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import pymupdf as fitz  # PyMuPDF

from .catalog import MULTI_KEY, UNCLASSIFIED_KEY, ProductResolver
from .draw import FONT, FONT_BOLD, latin, wrap
from .models import PLATFORM_ORDER, PLATFORMS, Unit


@dataclass
class Group:
    key: str
    name: str
    kind: str  # book | sku | multi | unclassified | all
    units: List[Unit] = field(default_factory=list)

    @property
    def labels(self) -> int:
        return len(self.units)

    @property
    def units_total(self) -> int:
        return sum(u.total_qty or 1 for u in self.units)

    def by_platform(self) -> Dict[str, int]:
        counts = {p: 0 for p in PLATFORMS}
        for u in self.units:
            counts[u.platform] += 1
        return counts


def unit_sort_key(u: Unit):
    """Amazon -> Flipkart -> Meesho, then courier, then the order the labels came in."""
    return (PLATFORM_ORDER[u.platform], u.courier.lower(), u.seq)


def plan_groups(units: List[Unit], resolver: ProductResolver) -> List[Group]:
    groups: Dict[str, Group] = {}
    for u in units:
        key, name, kind = resolver.resolve(u)
        group = groups.setdefault(key, Group(key, name, kind))
        group.units.append(u)
    for g in groups.values():
        g.units.sort(key=unit_sort_key)
    special = {MULTI_KEY: 1, UNCLASSIFIED_KEY: 2}
    return sorted(groups.values(), key=lambda g: (special.get(g.key, 0), -g.labels, g.name.lower()))


def add_cover_sheet(doc: fitz.Document, group: Group, date: str, width: float, height: float) -> None:
    """First page of a product file: what is in it, so the packer can check the pile."""
    page = doc.new_page(width=width, height=height, pno=0)
    m = 14.0
    y = m + 16
    for row in wrap(latin(group.name), width - 2 * m, 16, FONT_BOLD):
        page.insert_text((m, y), row, fontname=FONT_BOLD, fontsize=16)
        y += 20
    y += 6
    page.insert_text((m, y), f"{group.labels} labels  |  {group.units_total} units", fontname=FONT_BOLD, fontsize=13)
    y += 24
    counts = group.by_platform()
    for platform in PLATFORMS:
        if counts[platform]:
            page.insert_text((m, y), f"{platform.capitalize():<10} {counts[platform]}", fontname=FONT, fontsize=12)
            y += 17
    multi_qty = sum(1 for u in group.units if u.total_qty > 1)
    if multi_qty:
        y += 6
        page.insert_text((m, y), f"Labels with qty 2 or more: {multi_qty}", fontname=FONT_BOLD, fontsize=11)
        y += 17
    page.insert_text((m, height - m), date, fontname=FONT, fontsize=9)
