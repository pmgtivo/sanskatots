"""Reading the platforms' order exports into one list of order lines.

Files are recognised by their *columns*, not by name or folder. Only the fields needed for
quantities are kept - no customer names or addresses are read into memory.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

IST = timezone(timedelta(hours=5, minutes=30))
PLATFORMS = ("amazon", "flipkart", "meesho")
SUFFIXES = {".csv", ".tsv", ".txt", ".xlsx", ".xlsm"}

# Column sets that identify the CSV reports this tool and Label Studio write (daily quantities / history, order
# lines, label manifest, label summary). They are recognised by their columns - never by their file name.
OWN_REPORT_COLUMNS = (
    frozenset({"ordered_units", "net_units", "cancelled_units"}),
    frozenset({"order_id", "placed_at", "cancelled", "product", "qty"}),
    frozenset({"source_file", "output_file", "note_added", "product_line_added"}),
    frozenset({"product", "file", "labels", "units"}),
)


def is_own_report(header: List[str]) -> bool:
    columns = set(header)
    return any(required <= columns for required in OWN_REPORT_COLUMNS)

# Statuses we know. Anything else is reported so a new platform status never goes unnoticed.
KNOWN_STATUS = {
    "meesho": {"DELIVERED", "SHIPPED", "CANCELLED", "READY_TO_SHIP", "PENDING", "RTO_COMPLETE",
               "RTO_LOCKED", "RTO_OFD", "RTO_INITIATED", "HOLD", "EXCHANGE", "RETURNED"},
    "flipkart": {"DELIVERED", "READY_TO_SHIP", "RETURNED", "RETURN_REQUESTED", "CANCELLED", "APPROVED",
                 "PACKED", "SHIPPED", "DISPATCHED", "PICKUP_COMPLETE", "RETURN_CANCELLED", "OUT_FOR_DELIVERY",
                 "RTO_INITIATED", "RTO_COMPLETE", "FAILED", "NOT_SERVICEABLE"},
    "amazon": {"PENDING", "UNSHIPPED", "SHIPPED", "SHIPPING", "DELIVERED", "CANCELLED", "CANCELED",
               "UNFULFILLABLE", "PENDINGAVAILABILITY", "PARTIALLYSHIPPED", "INVOICEUNCONFIRMED"},
}
for _known in KNOWN_STATUS.values():
    _known.update({"LABEL", "HISTORY"})  # pseudo-statuses of lines that come from label PDFs / daily_history.csv


@dataclass
class OrderLine:
    platform: str
    order_id: str
    line_id: str
    day: date
    placed: Optional[datetime]
    sku: str
    title: str
    qty: int
    status: str
    cancelled: bool
    source: str
    as_of: datetime
    book: str = ""  # set for lines rebuilt from daily_history.csv, where the product is already known


@dataclass
class Coverage:
    """What a platform's loaded files can and cannot tell us."""

    files: List[str] = field(default_factory=list)
    rows: int = 0
    first_day: Optional[date] = None
    last_day: Optional[date] = None
    as_of: Optional[datetime] = None
    has_status: bool = True
    labels: bool = False   # the platform was read from label PDFs, not from an order export
    batch: bool = False    # label batch: every label in the folder counts as the report day
    label_dates: Optional[Tuple[date, date]] = None  # order dates printed on the labels, when they show one

    def covers(self, day: date) -> bool:
        if self.batch:
            return bool(self.files)
        return bool(self.files) and self.first_day is not None and self.first_day <= day <= self.last_day

    def reliable(self, day: date) -> bool:
        """False when the export may stop before the day is over (nothing newer, taken the same day)."""
        if self.batch:
            return bool(self.files)
        if not self.covers(day):
            return False
        return self.last_day > day or (self.as_of is not None and self.as_of.date() > day)


@dataclass
class LoadResult:
    lines: List[OrderLine] = field(default_factory=list)
    coverage: Dict[str, Coverage] = field(default_factory=lambda: {p: Coverage() for p in PLATFORMS})
    ignored: List[str] = field(default_factory=list)
    duplicates: int = 0
    failed: int = 0   # labels / files that could not be counted (each has a 'NOT COUNTED' warning)
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- parsing helpers
def parse_when(value, utc: bool = False) -> Optional[datetime]:
    """A naive IST datetime. Timestamps with a zone are converted; `utc` marks naive ones as UTC (Amazon)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    else:
        s = str(value).strip().replace("Z", "+00:00")
        dt = None
        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M",
                    "%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            try:
                dt = datetime.fromisoformat(s)
            except ValueError:
                return None
    if dt.tzinfo is None and utc:
        dt = dt.replace(tzinfo=timezone.utc)
    if dt.tzinfo is not None:
        dt = dt.astimezone(IST).replace(tzinfo=None)
    return dt


def to_int(value, default: int = 1) -> int:
    try:
        return max(int(float(str(value).strip())), 0)
    except (TypeError, ValueError):
        return default


def _s(value) -> str:
    return "" if value is None else str(value).strip()


def clean_sku(value) -> str:
    """Flipkart writes SKUs as "SKU:ST-MBB-01" (with the quotes); Excel adds a leading '=' or apostrophe."""
    s = _s(value).strip("=\"'` ")
    if s.upper().startswith("SKU:"):
        s = s[4:]
    return s.strip("\"'` ")


# --------------------------------------------------------------------------- file access
def discover(inputs: List[Path], recursive: bool = True) -> List[Path]:
    files: List[Path] = []
    for p in inputs:
        if p.is_dir():
            found = p.rglob("*") if recursive else p.glob("*")
            files += [f for f in found if f.is_file()]
        elif p.is_file():
            files.append(p)
    keep = [f for f in files if f.suffix.lower() in SUFFIXES and not f.name.startswith(("~$", "._"))]   # ~$ / ._ : Excel and macOS junk stubs
    return sorted({f.resolve() for f in keep}, key=lambda f: (str(f.parent).lower(), f.name.lower()))


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def sheets(path: Path) -> Iterator[Tuple[str, List[str], Iterator[list]]]:
    """(sheet name, header, rows) for each table in the file."""
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        import warnings

        from openpyxl import load_workbook
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            wb = load_workbook(path, read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                try:
                    ws.reset_dimensions()  # some exports (Flipkart) declare a wrong sheet size
                except Exception:
                    pass
                rows = ws.iter_rows(values_only=True)
                header_row = None
                for i, row in enumerate(rows):
                    if i > 15:
                        break
                    cells = [_s(c) for c in row]
                    if sum(1 for c in cells if c) >= 4:
                        header_row = cells
                        break
                if header_row:
                    yield ws.title, header_row, rows
        finally:
            wb.close()
        return
    text = _read_text(path)
    first = text.split("\n", 1)[0]
    delimiter = "\t" if first.count("\t") >= first.count(",") and "\t" in first else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = next(reader, None)
    if header:
        yield path.name, [h.strip() for h in header], reader


def detect(header: List[str]) -> Optional[str]:
    h = {c.strip().lower() for c in header if c}
    if {"sub order no", "sku", "order date", "quantity"} <= h:
        return "meesho"
    if {"order_item_id", "order_date", "sku", "quantity", "order_item_status"} <= h:
        return "flipkart"
    if ({"order-id"} <= h or {"amazon-order-id"} <= h) and "sku" in h and "purchase-date" in h \
            and ("quantity-purchased" in h or "quantity" in h):
        return "amazon"
    return None


# --------------------------------------------------------------------------- per-platform rows
def _index(header: List[str]) -> Dict[str, int]:
    return {c.strip().lower(): i for i, c in enumerate(header) if c}


def parse_rows(platform: str, header: List[str], rows, source: str, as_of: datetime
               ) -> Tuple[List[OrderLine], bool]:
    """(lines, has_status) for one table of a known platform."""
    ix = _index(header)

    def get(row, *names):
        for n in names:
            i = ix.get(n)
            if i is not None and i < len(row):
                return row[i]
        return None

    has_status = True
    out: List[OrderLine] = []
    if platform == "amazon":
        has_status = any(n in ix for n in ("order-status", "item-status"))
    for row in rows:
        if not row or all(c in (None, "") for c in row):
            continue
        if platform == "meesho":
            order_id, sku = _s(get(row, "sub order no")), clean_sku(get(row, "sku"))
            if not order_id:
                continue
            placed = parse_when(get(row, "order date"))
            line_id, status = f"{order_id}|{sku}", _s(get(row, "reason for credit entry")).upper()
            title, qty = _s(get(row, "product name")), to_int(get(row, "quantity"))
            cancelled = status == "CANCELLED"
        elif platform == "flipkart":
            order_id, sku = _s(get(row, "order_id")), clean_sku(get(row, "sku"))
            line_id = _s(get(row, "order_item_id")) or f"{order_id}|{sku}"
            if not line_id.strip("|"):
                continue
            placed = parse_when(get(row, "order_date"))
            status = _s(get(row, "order_item_status")).upper()
            title, qty = _s(get(row, "product_title")), to_int(get(row, "quantity"))
            cancelled = status == "CANCELLED"
        else:  # amazon
            order_id = _s(get(row, "order-id", "amazon-order-id"))
            sku = clean_sku(get(row, "sku", "seller-sku"))
            if not order_id:
                continue
            line_id = _s(get(row, "order-item-id")) or f"{order_id}|{sku}"
            placed = parse_when(get(row, "purchase-date"), utc=True)
            status = _s(get(row, "order-status", "item-status")).upper().replace(" ", "")
            title, qty = _s(get(row, "product-name")), to_int(get(row, "quantity-purchased", "quantity"))
            cancelled = status.startswith("CANCEL")
        if placed is None:
            continue
        out.append(OrderLine(platform, order_id, line_id, placed.date(), placed, sku, title, qty,
                             status, cancelled, source, as_of))
    return out, has_status


def load(inputs: List[Path], recursive: bool = True, day: Optional[date] = None,
         by_order_date: bool = False) -> LoadResult:
    """Order exports (csv / xlsx / txt) and label PDFs from the given folders.

    Label PDFs are only used for a platform that has no order export in the same folders, and are
    counted either as one batch on `day` (default) or on the order date printed on each label.
    """
    res = LoadResult()
    latest: Dict[Tuple[str, str], OrderLine] = {}
    _load_exports(res, latest, inputs, recursive)
    exported = {p for p in PLATFORMS if res.coverage[p].files}
    _load_labels(res, latest, inputs, recursive, day or datetime.now().date(), by_order_date, exported)
    res.lines = sorted(latest.values(), key=lambda l: (l.day, l.platform, l.order_id, l.line_id))
    for line in res.lines:
        cov = res.coverage[line.platform]
        cov.rows += 1
        cov.first_day = line.day if cov.first_day is None else min(cov.first_day, line.day)
        cov.last_day = line.day if cov.last_day is None else max(cov.last_day, line.day)
    return res


def _load_exports(res: LoadResult, latest: Dict[Tuple[str, str], OrderLine], inputs: List[Path],
                  recursive: bool) -> None:
    for path in discover(inputs, recursive):
        as_of = datetime.fromtimestamp(path.stat().st_mtime)
        recognised = own_report = False
        try:
            for _, header, rows in sheets(path):
                platform = detect(header)
                if not platform:
                    own_report = own_report or is_own_report(header)
                    continue
                lines, has_status = parse_rows(platform, header, rows, path.name, as_of)
                recognised = True
                cov = res.coverage[platform]
                if path.name not in cov.files:
                    cov.files.append(path.name)
                cov.has_status = cov.has_status and has_status
                cov.as_of = as_of if cov.as_of is None else max(cov.as_of, as_of)
                for line in lines:
                    key = (platform, line.line_id)
                    old = latest.get(key)
                    if old is not None:
                        res.duplicates += 1
                        if old.as_of > line.as_of:
                            continue  # keep the newer export's status
                    latest[key] = line
        except Exception as exc:  # one unreadable file must not stop the run
            _not_counted(res, f"{path.name} - could not be read ({exc})")
            continue
        if not recognised and not own_report:   # one of our own CSV reports is known by its columns, not by its name
            res.ignored.append(path.name)
            _not_counted(res, f"{path.name} - not recognised as an Amazon, Flipkart or Meesho order export")


def discover_pdfs(inputs: List[Path], recursive: bool = True) -> List[Path]:
    files: List[Path] = []
    for p in inputs:
        if p.is_dir():
            files += [f for f in (p.rglob("*") if recursive else p.glob("*")) if f.is_file() and f.suffix.lower() == ".pdf"]
        elif p.is_file() and p.suffix.lower() == ".pdf":
            files.append(p)
    keep = [f for f in files if not f.name.startswith(("~$", "._"))]
    return sorted({f.resolve() for f in keep}, key=lambda f: (str(f.parent).lower(), f.name.lower()))


NOT_A_LABEL = "not recognised as an Amazon, Flipkart or Meesho label"


def _pages(pages: List[int]) -> str:
    return ("page " if len(pages) == 1 else "pages ") + ", ".join(str(p) for p in pages)


def _not_counted(res: LoadResult, text: str, labels: int = 1) -> None:
    """A file or label that is NOT in the summary: said loudly, and counted so the report can flag it."""
    res.warnings.append(f"NOT COUNTED: {text}")
    res.failed += labels


def _read_other_label(page, prepacked, seller_label, fingerprint) -> tuple:
    """(platform, items, order key, reason it cannot be counted) for a page Label Studio could not classify:
    a label the old Amazon packer finished, or a courier label (Delhivery, Shadowfax, ...) with no SKU. The
    platform and the order number come from what is printed on the label - never from the file name."""
    items = prepacked(page)
    if items:
        return "amazon", items, "packed-" + fingerprint(page), ""
    recognised, items, platform, order_id = seller_label(page)
    if not recognised:
        return "", [], "", NOT_A_LABEL
    if not platform:
        return "", [], "", ("a courier label with no Amazon, Flipkart or Meesho order number on it, so its platform "
                            "cannot be told")
    if not items:
        return platform, [], "", (f"a {platform.capitalize()} courier label, but its product / quantity could not be "
                                  "read (several products on one label?)")
    return platform, items, order_id or "seller-" + fingerprint(page), ""


def _load_labels(res: LoadResult, latest: Dict[Tuple[str, str], OrderLine], inputs: List[Path],
                 recursive: bool, day: date, by_order_date: bool, skip: set) -> None:
    """Label PDFs -> order lines: every item on a label is one line (SKU, quantity); cancelled orders
    never get a label, so none is marked cancelled."""
    pdfs = discover_pdfs(inputs, recursive)
    if not pdfs:
        return
    failed_before = res.failed    # so the summary line counts only the label PDFs, not failed order exports
    import pymupdf as fitz

    from label_studio.extract import extract_prepacked_amazon, extract_seller_label, label_fingerprint
    from label_studio.models import NO_SKU
    from label_studio.scan import is_own_output, split_units

    labels = {p: 0 for p in PLATFORMS}
    packed = seller = 0   # Amazon labels read from the old packer's finished labels / from a SKU-less seller label
    ignored_for_export = {p: 0 for p in PLATFORMS}
    export_files: Dict[str, set] = {p: set() for p in PLATFORMS}
    duplicates = units_seen = own_duplicates = own_amazon = raw_amazon = 0
    files = {p: set() for p in PLATFORMS}
    dates = {p: [] for p in PLATFORMS}
    as_of_by = {p: None for p in PLATFORMS}
    own = 0
    is_own = {path: is_own_output(path) for path in pdfs}   # written by Label Studio: its labels count too
    pdfs = sorted(pdfs, key=lambda path: is_own[path])   # ... but last, so the source label is the one that is counted
    for path in pdfs:
        own_file = is_own[path]
        own += own_file
        try:
            doc = fitz.open(path)
        except Exception as exc:
            _not_counted(res, f"{path.name} - the file could not be opened ({exc})")
            continue
        other: Dict[int, tuple] = {}
        try:
            units, split_warnings = split_units(doc, path)
            for unit in units:
                if unit.platform == "other":
                    other[unit.page] = _read_other_label(doc[unit.page], extract_prepacked_amazon,
                                                         extract_seller_label, label_fingerprint)
        finally:
            doc.close()
        for warning in split_warnings:   # e.g. an invoice page whose label is missing
            _not_counted(res, warning)
        as_of = datetime.fromtimestamp(path.stat().st_mtime)
        problems: Dict[str, List[int]] = {}   # reason -> pages that could not be counted
        duplicate_pages: List[int] = []
        duplicate_of: set = set()   # the files an already-counted order came from
        read_ok = False
        for unit in units:
            units_seen += 1
            from_other = unit.platform == "other"
            platform, items, order_id, why = unit.platform, unit.items, unit.order_id, ""
            if from_other:
                platform, items, order_id, why = other[unit.page]
            elif not items:
                why = f"recognised as a {platform.capitalize()} label but no SKU / quantity could be read"
            if why:
                if own_file and why == NOT_A_LABEL:
                    continue   # a cover sheet or other page Label Studio added itself - not an order, not a failure
                problems.setdefault(why, []).append(unit.page + 1)
                continue
            read_ok = True
            p = platform
            if p in skip:
                ignored_for_export[p] += 1
                export_files[p].add(path.name)
                continue
            order_id = order_id or f"{path.name}|p{unit.page + 1}"
            if unit.order_date:
                dates[p].append(unit.order_date)
            d = unit.order_date if (by_order_date and unit.order_date) else day
            new = False
            for item in items:
                line_id = f"{order_id}|{item.sku}"
                if (p, line_id) in latest:
                    res.duplicates += 1
                    duplicate_of.add(latest[(p, line_id)].source)
                    continue
                latest[(p, line_id)] = OrderLine(p, order_id, line_id, d, datetime.combine(d, time()),
                                                 item.sku, item.title, item.qty, "LABEL", False, path.name, as_of)
                new = True
            if new:
                labels[p] += 1
                files[p].add(path.name)
                as_of_by[p] = as_of if as_of_by[p] is None else max(as_of_by[p], as_of)
                packed += from_other and order_id.startswith("packed-")
                seller += from_other and any(i.sku == NO_SKU for i in items)
                if p == "amazon":
                    own_amazon += own_file
                    raw_amazon += not from_other   # a raw label + invoice, which does have an order number
            else:
                duplicates += 1
                if own_file:   # expected: the output holds labels that were already counted from their source files
                    own_duplicates += 1
                else:
                    duplicate_pages.append(unit.page + 1)
        for why, pages in problems.items():
            _not_counted(res, f"{path.name} ({_pages(pages)}) - {why}", len(pages))
        if duplicate_pages:
            res.warnings.append(f"NOT COUNTED (duplicate): {path.name} ({_pages(duplicate_pages)}) - the same order "
                                f"was already counted from {', '.join(sorted(duplicate_of))}")
        if not read_ok:
            res.ignored.append(path.name)

    for p in PLATFORMS:
        name = p.capitalize()
        if ignored_for_export[p]:
            res.warnings.append(f"NOT COUNTED: {ignored_for_export[p]} {name} label(s) ({', '.join(sorted(export_files[p]))})"
                                f" - an order export for {name} is loaded, so the export is used instead of its labels")
        if not labels[p]:
            continue
        cov = res.coverage[p]
        cov.files = sorted(files[p])
        cov.labels, cov.batch, cov.has_status = True, not by_order_date, False
        cov.as_of = as_of_by[p]
        if dates[p]:
            cov.label_dates = (min(dates[p]), max(dates[p]))
        text = f"{name}: read {labels[p]} label(s) from {len(files[p])} PDF(s); cancelled orders have no label, so none shows as cancelled."
        if by_order_date:
            text += " Each label is counted on the order date printed on it (labels without one on " + f"{day})."
        else:
            text += f" All of them are counted as the label batch of {day}"
            if cov.label_dates:
                a, b = cov.label_dates
                text += f" (order dates printed on the labels: {a}" + (f" to {b}" if a != b else "") + ")"
            text += "."
        res.notes.append(text)
    if packed:
        res.notes.append(f"Amazon: {packed} label(s) were read from labels the old Amazon packer tool already finished "
                         "(a 'QTY n | title [SKU]' line, no invoice). The same label in two files is counted once; but "
                         "if the same order is also in the folder as a raw label + invoice it would be counted twice.")
    if seller:
        res.notes.append(f"{seller} courier label(s) have no SKU; the product was found from its title on the label, the "
                         "platform from the order number printed on it, and the quantity from the label.")
    counted = sum(labels.values())
    res.notes.append(f"Label PDFs: {units_seen} label(s) read - {counted} counted, {duplicates} duplicate(s), "
                     f"{sum(ignored_for_export.values())} replaced by an order export, "
                     f"{res.failed - failed_before} NOT counted.")
    if own:
        res.notes.append(f"{own} file(s) written by Label Studio are in the folder; their labels are counted, and an "
                         f"order already counted from its source label is not counted twice ({own_duplicates} such).")
    if own_amazon and raw_amazon:
        res.warnings.append(f"Amazon: Label Studio output ({own_amazon} Amazon label(s)) and raw Amazon labels with "
                            f"invoices ({raw_amazon}) are both in the folder; an Amazon order present in both is counted "
                            "twice, because the finished label carries no order number")
