"""Markdown report, console summary and CSV outputs for the daily quantities report."""

from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from label_studio.catalog import _norm
from label_studio.pipeline import unique_path

from .analysis import BUCKETS, UNMAPPED, BookRow, Cell, DayReport
from .loader import PLATFORMS, LoadResult

NO_DATA, NOT_LISTED = "no data", "–"
STATE_TEXT = {"ok": "ok", "partial": "partial", "no_data": "NO DATA"}


# --------------------------------------------------------------------------- small helpers
def mix_text(cell: Cell) -> str:
    parts = [f"{cell.mix[b]}×{b}" for b in BUCKETS if cell.mix[b]]
    return ", ".join(parts) if parts else "—"


def plat_text(rep: DayReport, book: BookRow, p: str) -> str:
    if rep.platforms[p].state == "no_data":
        return NO_DATA
    if p not in book.listed and book.by_platform[p].net == 0:
        return NOT_LISTED
    return str(book.by_platform[p].net)


def md_table(headers: List[str], rows: List[List[str]], right: int = 1) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "| " + " | ".join(["---"] + ["---:" if i + 1 >= right else "---" for i in range(len(headers) - 1)]) + " |"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def pct(part: int, whole: int) -> str:
    return f"{100.0 * part / whole:.0f}%" if whole else "—"


def stopped_names(rep: DayReport) -> set:
    return {a.split(":", 1)[1].split(" - ")[0].strip() for a in rep.alerts if a.startswith("Stopped selling")}


def headline_lines(rep: DayReport) -> List[str]:
    t = rep.totals
    sold, zero = len(rep.sold_books), len(rep.zero_books)
    cancelled_units = t.cancelled
    lines = [
        f"Orders {t.orders} · Net units {t.net} · Cancelled {rep.orders_cancelled} order(s) / {cancelled_units} unit(s)"
        f" · Units per order {t.net / t.orders:.1f}" if t.orders else
        f"Orders 0 · Net units 0 · Cancelled {rep.orders_cancelled} order(s) / {cancelled_units} unit(s)",
        f"{sold} of {sold + zero} products sold, {zero} sold zero"
        + (f" (+ {len(rep.unmapped)} unmapped SKU(s))" if rep.unmapped else ""),
    ]
    if rep.not_counted:
        lines.append(f"!! {rep.not_counted} label(s)/file(s) NOT counted - the numbers are incomplete (see Needs attention)")
    per = []
    for p in PLATFORMS:
        st = rep.platforms[p]
        if st.state == "no_data":
            per.append(f"{p.capitalize()} NO DATA")
        else:
            c = rep.platform_totals[p]
            per.append(f"{p.capitalize()} {c.orders} orders / {c.net} units" + (" (partial)" if st.state == "partial" else ""))
    lines.append(" · ".join(per))
    if rep.month_to_date is not None:
        lines.append(f"Month to date: {rep.month_to_date} net units")
    return lines


def last_sold_text(rep: DayReport, book: BookRow) -> str:
    if book.last_sold:
        return str(book.last_sold)
    return "never" if rep.has_earlier else "n/a"


# --------------------------------------------------------------------------- markdown
def markdown(rep: DayReport, generated: datetime) -> str:
    out: List[str] = [f"# SanskaTots - Daily Sales Quantities - {rep.day:%a %d %b %Y}", "",
                      f"_Generated {generated:%d %b %Y %H:%M} · counts are **ordered** units placed on the day "
                      "(IST), net of cancellations; returns that happen later are not deducted. "
                      "No money, cost or profit is shown._", ""]
    out += ["## 1. Headline", ""] + [f"- {line}" for line in headline_lines(rep)] + [""]

    if rep.warnings or rep.alerts or rep.notes:
        out += ["## 2. Needs attention", ""]
        out += [f"- WARNING: {w}" for w in rep.warnings] + [f"- ALERT: {a}" for a in rep.alerts]
        out += [f"- NOTE: {n}" for n in rep.notes] + [""]

    stopped = stopped_names(rep)
    sold_rows = [[b.name, b.total.orders, b.total.ordered, b.total.cancelled, f"**{b.total.net}**", mix_text(b.total)]
                 + [plat_text(rep, b, p) for p in PLATFORMS]
                 + [pct(b.total.net, rep.totals.net)]
                 for b in rep.sold_books]
    head = ["Product", "Orders", "Units", "Cancelled", "Net", "Qty mix"] + [p.capitalize() for p in PLATFORMS] \
        + ["Share"]
    out += ["## 3. Products sold", ""]
    out += [md_table(head, sold_rows) if sold_rows else "_Nothing sold on this day._", ""]

    zero_rows = [[b.name, last_sold_text(rep, b),
                  (rep.day - b.last_sold).days if b.last_sold else "—",
                  "stopped selling" if b.name in stopped else ""] for b in rep.zero_books]
    out += ["## 4. Sold nothing today", ""]
    out += [md_table(["Product", "Last sold", "Days ago", "Flag"], zero_rows)
            if zero_rows else "_Every product sold._", ""]

    if rep.unmapped:
        um = [[r.name[len("Unmapped: "):], r.total.orders, r.total.net, mix_text(r.total)]
              + [str(r.by_platform[p].net) if rep.platforms[p].state != "no_data" else NO_DATA for p in PLATFORMS]
              for r in rep.unmapped]
        out += ["## 5. SKUs not in the product list", "",
                md_table(["SKU", "Orders", "Net", "Qty mix"] + [p.capitalize() for p in PLATFORMS], um),
                "", "_Run the tool in a terminal to approve and save them, or use --yes._", ""]

    sku_rows = []
    for b in rep.books:
        for s in b.skus:
            sku_rows.append([b.name, s.sku, s.total.orders, s.total.net]
                            + [(NO_DATA if rep.platforms[p].state == "no_data" else
                                (NOT_LISTED if p not in s.seen_on and not s.by_platform.get(p, Cell()).net
                                 else s.by_platform.get(p, Cell()).net)) for p in PLATFORMS])
    out += ["## 6. SKU drill-down (every SKU, zero included)", ""]
    out += [md_table(["Product", "SKU", "Orders", "Net"] + [p.capitalize() for p in PLATFORMS], sku_rows, right=3)
            if sku_rows else "_No SKUs._", ""]

    out += ["## 7. Platforms", ""]
    plat_rows = []
    for p in PLATFORMS:
        st, c = rep.platforms[p], rep.platform_totals[p]
        listed = [b for b in rep.books if p in b.listed]
        sold_p = sum(1 for b in rep.books if b.by_platform[p].net > 0)
        zero_p = sum(1 for b in listed if b.by_platform[p].net == 0)
        if st.state == "no_data":
            plat_rows.append([p.capitalize(), STATE_TEXT[st.state], NO_DATA, NO_DATA, NO_DATA, NO_DATA, NO_DATA])
        else:
            plat_rows.append([p.capitalize(), STATE_TEXT[st.state], c.orders, c.net, c.cancelled, sold_p, zero_p])
    out += [md_table(["Platform", "Data", "Orders", "Net units", "Cancelled units", "Products sold", "Products at zero"],
                     plat_rows, right=2), ""]

    d = rep.distribution
    out += ["## 8. Units per order", "",
            md_table(["1 unit", "2 units", "3 units", "4+ units", "Orders with several products"],
                     [[d["1"], d["2"], d["3"], d["4+"], rep.multi_line_orders]], right=0), ""]

    out += ["## 9. Order status (as exported)", ""]
    for p in PLATFORMS:
        counts = rep.status_counts[p]
        if rep.platforms[p].state == "no_data":
            out.append(f"- {p.capitalize()}: {NO_DATA}")
        else:
            out.append(f"- {p.capitalize()}: " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "no orders"))
    out += [""]

    out += ["## 10. Data quality", ""]
    for p in PLATFORMS:
        st = rep.platforms[p]
        if st.files and st.labels:
            how = "label batch" if st.batch else "counted by the order date on each label"
            out.append(f"- {p.capitalize()}: label PDFs {', '.join(st.files)} - {how} - {STATE_TEXT[st.state]}")
        elif st.files:
            out.append(f"- {p.capitalize()}: {', '.join(st.files)} - orders from {st.first_day} to {st.last_day} - {STATE_TEXT[st.state]}")
        else:
            out.append(f"- {p.capitalize()}: no file loaded")
    out += [f"- Order lines for the day: {rep.lines_read}; units read {rep.units_read}, units in this report {rep.units_counted}"
            + (" (match)" if rep.units_read == rep.units_counted else " (MISMATCH)"), ""]
    return "\n".join(out)


# --------------------------------------------------------------------------- console
def ascii_table(headers: List[str], rows: List[list], left: frozenset = frozenset({0}),
                footer: Optional[list] = None) -> List[str]:
    """A bordered table in plain ASCII (+ - |), which also prints correctly in a Windows console.
    Columns listed in `left` are left-aligned, the rest right-aligned; `footer` is a closing totals row."""
    body = [[str(c) for c in r] for r in rows]
    foot = [str(c) for c in footer] if footer else None
    every = [list(headers)] + body + ([foot] if foot else [])
    widths = [max(len(r[i]) for r in every) for i in range(len(headers))]
    rule = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(cells: List[str]) -> str:
        return "|" + "|".join(" " + (c.ljust(w) if i in left else c.rjust(w)) + " " for i, (c, w) in enumerate(zip(cells, widths))) + "|"

    out = [rule, line(list(headers)), rule]
    if body:
        out += [line(r) for r in body] + [rule]
    if foot:
        out += [line(foot), rule]
    return out


WA_NAME_WIDTH = 18   # product-name column; keeps every table line near 31 characters, which fits a phone screen


def short_name(name: str, width: int = WA_NAME_WIDTH) -> str:
    """A product name that fits `width`: drop a trailing 'Book', then keep whole words ('Montessori Busy Book'
    -> 'Montessori Busy', 'Self-Adhesive Hook and Loop Velcro Dots' -> 'Self-Adhesive Hook')."""
    if len(name) <= width:
        return name
    trimmed = re.sub(r"\s+Book$", "", name)
    if len(trimmed) <= width:
        return trimmed
    out = ""
    for word in trimmed.split():
        candidate = f"{out} {word}".strip()
        if len(candidate) > width:
            break
        out = candidate
    return out or trimmed[:width]


def short_names(names: List[str], width: int = WA_NAME_WIDTH) -> Dict[str, str]:
    """Short names for a whole table; products that would look alike get a ' #2', ' #3' suffix so rows stay apart."""
    seen: Dict[str, int] = {}
    out: Dict[str, str] = {}
    for name in names:
        short = short_name(name, width)
        seen[short] = seen.get(short, 0) + 1
        out[name] = short if seen[short] == 1 else f"{short[:width - 3].rstrip()} #{seen[short]}"
    return out


def whatsapp(rep: DayReport) -> str:
    """The day as a WhatsApp message: *bold* title, then the table inside a ``` monospace block.

    WhatsApp shows normal text in a proportional font, so a table only stays aligned inside the monospace block,
    and a phone shows about 32 characters per line there - hence the single-letter platform columns and the
    shortened product names (the full names are listed outside the block)."""
    t = rep.totals
    sold, zero = rep.sold_books, rep.zero_books
    lines = ["*SanskaTots - Daily Sales*", f"{rep.day:%a %d %b %Y}", ""]
    lines.append(f"*{t.orders} orders | {t.net} units*")
    per = []
    for p in PLATFORMS:
        st = rep.platforms[p]
        per.append(f"{p.capitalize()} no data" if st.state == "no_data" else
                   f"{p.capitalize()} {rep.platform_totals[p].net}" + (" (partial)" if st.state == "partial" else ""))
    lines.append(" | ".join(per))
    lines.append(f"{len(sold)} of {len(sold) + len(zero)} products sold"
                 + (f", {len(rep.unmapped)} new SKU(s)" if rep.unmapped else ""))
    if t.cancelled:
        lines.append(f"Cancelled {rep.orders_cancelled} order(s) / {t.cancelled} unit(s)")
    if rep.not_counted:
        lines.append(f"!! {rep.not_counted} label(s)/file(s) NOT counted - the numbers above are incomplete")
    lines.append("")

    def cell(book: BookRow, p: str) -> str:
        text = plat_text(rep, book, p)
        return "n/d" if text == NO_DATA else ("-" if text == NOT_LISTED else text)

    names = short_names([b.name for b in sold])
    rows = [[names[b.name]] + [cell(b, p) for p in PLATFORMS] + [str(b.total.net)] for b in sold]
    rows += [[(r.name[len(UNMAPPED):][:WA_NAME_WIDTH - 6] + " (new)").strip()] + [cell(r, p) for p in PLATFORMS]
             + [str(r.total.net)] for r in rep.unmapped]
    total = ["TOTAL"] + ["n/d" if rep.platforms[p].state == "no_data" else str(rep.platform_totals[p].net)
                         for p in PLATFORMS] + [str(t.net)]
    head = ["Product"] + [p[0].upper() for p in PLATFORMS] + ["Tot"]
    if rows:
        everything = [head] + rows + [total]
        widths = [max(len(r[i]) for r in everything) for i in range(len(head))]
        widths[1:-1] = [max(w, 2) for w in widths[1:-1]]      # even platform columns
        widths[-1] = max(widths[-1], 3)

        def line(r: List[str]) -> str:
            return " ".join(r[0].ljust(widths[0]) if i == 0 else r[i].rjust(widths[i]) for i in range(len(r)))

        rule = "-" * len(line(head))
        lines += ["```", line(head), rule] + [line(r) for r in rows] + [rule, line(total), "```"]
        legend = ", ".join(f"{p[0].upper()} = {p.capitalize()}" for p in PLATFORMS)
        lines.append(legend + (", n/d = no data" if any(rep.platforms[p].state == "no_data" for p in PLATFORMS) else ""))
        if rep.unmapped:
            lines.append("(new) = SKU not in the product list yet")
    else:
        lines.append("Nothing sold today.")

    if zero:
        stopped = stopped_names(rep)
        lines += ["", f"*Sold nothing today ({len(zero)})*"]
        lines += [f"- {b.name}" + (" (stopped selling)" if b.name in stopped else "") for b in zero]
    return "\n".join(lines)


def console(rep: DayReport) -> str:
    out = ["", f"Daily sales quantities - {rep.day:%a %d %b %Y}", "=" * 60] + headline_lines(rep) + [""]
    head = ["Product", "Orders", "Net", "Qty mix"] + [p.capitalize() for p in PLATFORMS]
    rows = [[b.name, b.total.orders, b.total.net, mix_text(b.total)] + [plat_text(rep, b, p) for p in PLATFORMS]
            for b in rep.sold_books]
    rows += [[f"{r.name[len(UNMAPPED):]} (not in product list)", r.total.orders, r.total.net, mix_text(r.total)]
             + [plat_text(rep, r, p) for p in PLATFORMS] for r in rep.unmapped]
    footer = ["TOTAL", rep.totals.orders, rep.totals.net, mix_text(rep.totals)] \
        + [NO_DATA if rep.platforms[p].state == "no_data" else rep.platform_totals[p].net for p in PLATFORMS]
    out += ascii_table(head, rows, left=frozenset({0, 3}), footer=footer)

    if rep.zero_books:
        stopped = stopped_names(rep)
        flagged = any(b.name in stopped for b in rep.zero_books)
        head = ["Sold nothing today"] + (["Last sold"] if rep.has_earlier else []) + (["Flag"] if flagged else [])
        zero_rows = []
        for b in rep.zero_books:
            row = [b.name]
            if rep.has_earlier:
                row.append(str(b.last_sold) if b.last_sold else "never")
            if flagged:
                row.append("STOPPED SELLING" if b.name in stopped else "")
            zero_rows.append(row)
        out += [""] + ascii_table(head, zero_rows, left=frozenset(range(len(head))))
    return "\n".join(out)


# --------------------------------------------------------------------------- csv
QTY_COLUMNS = ["date", "platform", "product", "sku", "orders", "ordered_units", "cancelled_units",
               "net_units", "qty1", "qty2", "qty3", "qty4plus", "data"]


def quantity_rows(rep: DayReport) -> List[list]:
    rows: List[list] = []
    for b in list(rep.books) + list(rep.unmapped):
        skus = b.skus or []
        entries = [(s.sku, s.by_platform, s.seen_on) for s in skus] or [("", b.by_platform, b.listed)]
        for sku, by_p, seen in entries:
            for p in PLATFORMS:
                st = rep.platforms[p]
                cell = by_p.get(p, Cell())
                if st.state != "no_data" and p not in b.listed and p not in seen and cell.ordered == 0:
                    continue  # not sold there: no row
                data = {"ok": "yes", "partial": "partial", "no_data": "no"}[st.state]
                rows.append([rep.day.isoformat(), p, b.name, sku, cell.orders, cell.ordered, cell.cancelled,
                             cell.net, cell.mix["1"], cell.mix["2"], cell.mix["3"], cell.mix["4+"], data])
    return rows


def write_outputs(rep: DayReport, load: LoadResult, out_dir: Path, resolver, generated: datetime,
                  md: bool = True, csvs: bool = True, history: bool = True) -> List[Path]:
    """Writes only what was asked for. The report and the two CSVs are named `<kind>_<report day>_<HHMMSS of this
    run>` so no run ever overwrites another; `daily_history.csv` is the one cumulative file (one block per day)."""
    written: List[Path] = []
    if not (md or csvs or history):
        return written
    out_dir.mkdir(parents=True, exist_ok=True)
    day = rep.day.isoformat()
    when = f"{day}_{generated:%H%M%S}"
    rows = quantity_rows(rep)

    if md:
        path = unique_path(out_dir, f"daily_orders_{when}.md")
        path.write_text(markdown(rep, generated), encoding="utf-8")
        written.append(path)

    if csvs:
        qty = unique_path(out_dir, f"daily_quantities_{when}.csv")
        with qty.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(QTY_COLUMNS)
            w.writerows(rows)
        written.append(qty)

        lines_csv = unique_path(out_dir, f"daily_order_lines_{when}.csv")
        with lines_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["date", "platform", "order_id", "sku", "product", "qty", "status", "cancelled", "placed_at"])
            for ln in load.lines:
                if ln.day == rep.day:
                    w.writerow([day, ln.platform, ln.order_id, ln.sku, resolver.product_of(ln.sku) or "",
                                ln.qty, ln.status, "yes" if ln.cancelled else "", ln.placed.isoformat(timespec="minutes")])
        written.append(lines_csv)

    if history:  # one block of rows per day; re-running a day replaces that day's rows
        hist = out_dir / "daily_history.csv"
        kept: List[list] = []
        if hist.is_file():
            with hist.open(newline="", encoding="utf-8") as fh:
                reader = csv.reader(fh)
                next(reader, None)
                kept = [r for r in reader if r and r[0] != day]
        with hist.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(QTY_COLUMNS)
            w.writerows(sorted(kept + rows, key=lambda r: (r[0], r[1], r[2], r[3])))
        written.append(hist)
    return written
