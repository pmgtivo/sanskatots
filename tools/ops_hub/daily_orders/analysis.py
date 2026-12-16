"""Daily quantities: what sold, how many, in which quantities - including products that sold zero.

The report starts from the *product list* and joins the day's orders onto it, so a product
with no orders still gets a row. No money, cost or profit is read or shown.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from label_studio.catalog import ProductResolver, _norm, derive_name
from label_studio.learn import match_existing
from label_studio.models import NO_SKU

from .loader import KNOWN_STATUS, PLATFORMS, LoadResult, OrderLine

DEFAULT_MASTER = Path(__file__).resolve().parent.parent / "config" / "product_master.json"
BUCKETS = ("1", "2", "3", "4+")
UNMAPPED = "Unmapped: "

STOPPED_MIN_AVG = 0.5   # units/day over the previous 30 days
STOPPED_DAYS = 3        # ... and nothing sold in the last N days


def bucket(qty: int) -> str:
    return "4+" if qty >= 4 else str(max(qty, 1))


@dataclass
class Cell:
    orders: int = 0      # orders with at least one net unit
    ordered: int = 0
    cancelled: int = 0
    net: int = 0
    mix: Dict[str, int] = field(default_factory=lambda: {b: 0 for b in BUCKETS})

    def add(self, ordered: int, cancelled: int) -> None:
        self.ordered += ordered
        self.cancelled += cancelled
        net = ordered - cancelled
        self.net += net
        if net > 0:
            self.orders += 1
            self.mix[bucket(net)] += 1


@dataclass
class SkuRow:
    sku: str
    total: Cell = field(default_factory=Cell)
    by_platform: Dict[str, Cell] = field(default_factory=dict)
    seen_on: Set[str] = field(default_factory=set)


@dataclass
class BookRow:
    name: str
    unmapped: bool = False
    total: Cell = field(default_factory=Cell)
    by_platform: Dict[str, Cell] = field(default_factory=lambda: {p: Cell() for p in PLATFORMS})
    skus: List[SkuRow] = field(default_factory=list)
    listed: Set[str] = field(default_factory=set)
    last_sold: Optional[date] = None

    @property
    def sold(self) -> bool:
        return self.total.net > 0


@dataclass
class PlatformState:
    state: str = "no_data"   # ok | partial | no_data
    note: str = ""
    files: List[str] = field(default_factory=list)
    first_day: Optional[date] = None
    last_day: Optional[date] = None
    cancellations: bool = True
    labels: bool = False     # read from label PDFs rather than an order export
    batch: bool = False


@dataclass
class DayReport:
    day: date
    platforms: Dict[str, PlatformState]
    books: List[BookRow]
    unmapped: List[BookRow]
    totals: Cell
    platform_totals: Dict[str, Cell]
    orders_cancelled: int
    month_to_date: Optional[int]     # None when nothing earlier than the report day was loaded
    has_earlier: bool
    distribution: Dict[str, int]
    multi_line_orders: int
    status_counts: Dict[str, Counter]
    alerts: List[str]
    warnings: List[str]
    notes: List[str]
    lines_read: int
    units_read: int
    units_counted: int
    not_counted: int = 0   # labels / files that could not be counted (see the 'NOT COUNTED' warnings)

    @property
    def sold_books(self) -> List[BookRow]:
        return [b for b in self.books if b.sold]

    @property
    def zero_books(self) -> List[BookRow]:
        return [b for b in self.books if not b.sold]


# --------------------------------------------------------------------------- product list
def load_master_config(path: Optional[Path]) -> dict:
    if path and Path(path).is_file():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return {}


def product_list(resolver: ProductResolver, config: dict) -> Dict[str, List[str]]:
    """Product name -> its SKUs: catalogue books, approved names and the extra books in the config."""
    books = dict(resolver.skus_by_product())
    for name in config.get("extra_books", []):
        books.setdefault(name, [])
    inactive = {n.lower() for n in config.get("inactive", [])}
    return {n: s for n, s in books.items() if n.lower() not in inactive}


# --------------------------------------------------------------------------- analysis
def platform_states(load: LoadResult, day: date) -> Dict[str, PlatformState]:
    out: Dict[str, PlatformState] = {}
    for p in PLATFORMS:
        cov = load.coverage[p]
        st = PlatformState(files=list(cov.files), first_day=cov.first_day, last_day=cov.last_day,
                           cancellations=cov.has_status, labels=cov.labels, batch=cov.batch)
        if not cov.files:
            st.note = "no order file or label PDF loaded"
        elif not cov.covers(day):
            st.note = (f"export covers {cov.first_day} to {cov.last_day}" if cov.first_day else "export has no orders")
        elif not cov.reliable(day):
            st.state = "partial"
            st.note = (f"latest order {cov.last_day}, export taken {cov.as_of:%d %b %H:%M} - "
                       "orders placed later may be missing")
        else:
            st.state = "ok"
        out[p] = st
    return out


def analyse(load: LoadResult, resolver: ProductResolver, day: date,
            master: Optional[dict] = None, history: Optional[List[OrderLine]] = None) -> DayReport:
    master = master or {}
    products = product_list(resolver, master)
    states = platform_states(load, day)
    # earlier days come from daily_history.csv, except where the loaded files already describe that day
    have = {(ln.platform, ln.day) for ln in load.lines}
    past = [h for h in (history or []) if h.day < day and (h.platform, h.day) not in have]
    lines = list(load.lines) + past

    # book each line belongs to (None -> unmapped, keyed by SKU, or by its title when the label has no SKU)
    def key_of(line: OrderLine) -> Tuple[str, bool]:
        if line.book:
            return line.book, line.book.startswith(UNMAPPED)
        if line.sku == NO_SKU:
            known = resolver.known_products()
            name = match_existing(line.title, known) or match_existing(line.title, known, whole=True)
            return (name, False) if name else (f"{UNMAPPED}{derive_name(line.title) or NO_SKU}", True)
        name = resolver.product_of(line.sku) if line.sku else None
        return (name, False) if name else (f"{UNMAPPED}{line.sku or NO_SKU}", True)

    # per day / book net units, for month to date, "last sold" and the stopped-selling alert
    net_day: Dict[Tuple[str, date], int] = defaultdict(int)
    seen_book: Dict[str, Set[str]] = defaultdict(set)
    seen_sku: Dict[str, Set[str]] = defaultdict(set)
    for ln in lines:
        key, _ = key_of(ln)
        seen_book[key].add(ln.platform)
        seen_sku[_norm(ln.sku)].add(ln.platform)
        if not ln.cancelled:
            net_day[(key, ln.day)] += ln.qty

    def window(key: str, start: date, end: date) -> int:
        d, total = start, 0
        while d <= end:
            total += net_day.get((key, d), 0)
            d += timedelta(days=1)
        return total

    # today's lines grouped per (platform, order, book)
    per_order: Dict[Tuple[str, str, str], List[int]] = defaultdict(lambda: [0, 0])  # [ordered, cancelled]
    sku_order: Dict[Tuple[str, str, str, str], List[int]] = defaultdict(lambda: [0, 0])
    order_net: Dict[Tuple[str, str], int] = defaultdict(int)
    order_cancel: Dict[Tuple[str, str], int] = defaultdict(int)
    order_skus: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    status_counts: Dict[str, Counter] = {p: Counter() for p in PLATFORMS}
    unknown_status: Dict[str, Set[str]] = defaultdict(set)
    day_lines = [ln for ln in lines if ln.day == day]
    for ln in day_lines:
        key, _ = key_of(ln)
        slot = per_order[(ln.platform, ln.order_id, key)]
        slot[0] += ln.qty
        sk = sku_order[(ln.platform, ln.order_id, key, ln.sku)]
        sk[0] += ln.qty
        if ln.cancelled:
            slot[1] += ln.qty
            sk[1] += ln.qty
            order_cancel[(ln.platform, ln.order_id)] += ln.qty
        else:
            order_net[(ln.platform, ln.order_id)] += ln.qty
            order_skus[(ln.platform, ln.order_id)].add(_norm(ln.sku))
        status_counts[ln.platform][ln.status or "(blank)"] += 1
        if ln.status and ln.status.replace(" ", "") not in KNOWN_STATUS[ln.platform]:
            unknown_status[ln.platform].add(ln.status)

    rows: Dict[str, BookRow] = {}
    for name, skus in products.items():
        row = BookRow(name=name)
        row.skus = [SkuRow(s) for s in sorted(skus, key=str.lower)]
        rows[name] = row
    for (_p, _o, key), (ordered, cancelled) in per_order.items():
        if key not in rows:
            rows[key] = BookRow(name=key, unmapped=True, skus=[SkuRow(key[len(UNMAPPED):])])
    sku_index = {(r.name, _norm(s.sku)): s for r in rows.values() for s in r.skus}
    for (p, oid, key), (ordered, cancelled) in per_order.items():
        row = rows[key]
        row.total.add(ordered, cancelled)
        row.by_platform[p].add(ordered, cancelled)
    for (p, oid, key, sku), (ordered, cancelled) in sku_order.items():
        srow = sku_index.get((key, _norm(sku)))
        if srow is None:  # a SKU mapped to this book that the list did not know yet
            srow = SkuRow(sku)
            rows[key].skus.append(srow)
            sku_index[(key, _norm(sku))] = srow
        srow.total.add(ordered, cancelled)
        srow.by_platform.setdefault(p, Cell()).add(ordered, cancelled)

    # listing, windows, last sold
    listed_cfg = {k.lower(): set(v) for k, v in (master.get("listed_on") or {}).items()}
    with_data = {p for p in PLATFORMS if load.coverage[p].files}
    for key, row in rows.items():
        row.listed = listed_cfg.get(key.lower()) or set(seen_book.get(key, set())) or set(with_data)
        for s in row.skus:
            s.seen_on = set(seen_sku.get(_norm(s.sku), set()))
        sold_days = [d for (k, d), n in net_day.items() if k == key and d <= day and n > 0]
        row.last_sold = max(sold_days) if sold_days else None

    books = sorted((r for r in rows.values() if not r.unmapped), key=lambda r: (-r.total.net, r.name.lower()))
    unmapped = sorted((r for r in rows.values() if r.unmapped), key=lambda r: (-r.total.net, r.name.lower()))

    # headline numbers
    totals, plat_totals = Cell(), {p: Cell() for p in PLATFORMS}
    for (p, oid), net in order_net.items():
        ordered_total = net + order_cancel.get((p, oid), 0)
        totals.add(ordered_total, order_cancel.get((p, oid), 0))
        plat_totals[p].add(ordered_total, order_cancel.get((p, oid), 0))
    orders_cancelled = sum(1 for k, c in order_cancel.items() if c and order_net.get(k, 0) == 0)
    for (p, oid), c in order_cancel.items():
        if order_net.get((p, oid), 0) == 0:  # fully cancelled orders still count their units
            totals.add(c, c)
            plat_totals[p].add(c, c)
    # distribution of units per order, over orders with at least one net unit
    dist = {b: 0 for b in BUCKETS}
    for net in order_net.values():
        dist[bucket(net)] += 1
    multi = sum(1 for s in order_skus.values() if len(s) > 1)

    month_start = date(day.year, day.month, 1)
    has_earlier = any(ln.day < day for ln in lines)
    month_to_date = sum(net_day.get((r.name, month_start + timedelta(days=i)), 0)
                        for r in rows.values() for i in range((day - month_start).days + 1)) if has_earlier else None

    # alerts and warnings (no day-over-day comparisons: the report is just the day's quantities)
    alerts: List[str] = []
    if any(states[p].state != "no_data" for p in PLATFORMS):
        for r in books:
            avg30 = window(r.name, day - timedelta(days=30), day - timedelta(days=1)) / 30.0
            recent = window(r.name, day - timedelta(days=STOPPED_DAYS - 1), day)
            if avg30 >= STOPPED_MIN_AVG and recent == 0:
                alerts.append(f"Stopped selling: {r.name} - nothing in the last {STOPPED_DAYS} days "
                              f"(last sold {r.last_sold}, {avg30:.1f}/day before) - listing, stock or buy box?")
    warnings: List[str] = []
    for p in PLATFORMS:
        st = states[p]
        if st.state == "no_data":
            warnings.append(f"{p.capitalize()}: NO DATA for {day} ({st.note}) - shown as 'no data', not as zero")
        elif st.state == "partial":
            warnings.append(f"{p.capitalize()}: {st.note}")
        if st.files and not st.cancellations and not st.labels:
            warnings.append(f"{p.capitalize()}: the export has no status column, so cancellations cannot be "
                            f"told apart - use the All Orders report")
    unmapped_units = sum(r.total.net for r in unmapped)
    if unmapped:
        warnings.append(f"{len(unmapped)} SKU(s) not in the product list ({unmapped_units} net units): "
                        + ", ".join(r.name[len(UNMAPPED):] for r in unmapped))
    for p, bad in unknown_status.items():
        warnings.append(f"{p.capitalize()}: unknown order status {', '.join(sorted(bad))} - counted as not cancelled")
    warnings += load.warnings
    warnings.sort(key=lambda w: not w.startswith("NOT COUNTED"))   # what is missing from the summary comes first

    counted = sum(r.total.ordered for r in rows.values())
    read = sum(ln.qty for ln in day_lines)
    if read != counted:
        warnings.append(f"MISMATCH: {read} units read from the files but {counted} units in the report")
    notes = list(load.notes)
    if past:
        days = sorted({h.day for h in past})
        notes.append(f"Month to date, 'last sold' and the stopped-selling alert also use {len(days)} earlier day(s) "
                     f"from daily_history.csv ({days[0]} to {days[-1]}).")
    return DayReport(day=day, platforms=states, books=books, unmapped=unmapped, totals=totals,
                     platform_totals=plat_totals, orders_cancelled=orders_cancelled, month_to_date=month_to_date,
                     has_earlier=has_earlier,
                     distribution=dist, multi_line_orders=multi, status_counts=status_counts,
                     alerts=alerts, warnings=warnings, notes=notes, lines_read=len(day_lines), units_read=read,
                     units_counted=counted, not_counted=load.failed)
