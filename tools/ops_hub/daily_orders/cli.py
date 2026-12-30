"""Command line: python -m daily_orders ORDERS_DIR [--date today|yesterday|YYYY-MM-DD] [-o OUT_DIR]"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional

from label_studio.catalog import DEFAULT_CATALOG, DEFAULT_NAMES, ProductResolver
from label_studio.console import friendly
from label_studio.learn import find_new, review_new
from label_studio.models import NO_SKU, Item, Unit
from label_studio.pipeline import RunError

from .analysis import DEFAULT_MASTER, analyse, load_master_config
from .history import read_history
from .loader import load
from .render import QTY_COLUMNS, console, quantity_rows, whatsapp, write_outputs
from . import inventory_push


def parse_day(text: str) -> date:
    t = text.strip().lower()
    if t == "today":
        return datetime.now().date()
    if t == "yesterday":
        return datetime.now().date() - timedelta(days=1)
    try:
        return datetime.strptime(t, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"use today, yesterday or YYYY-MM-DD, not {text!r}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="daily_orders",
        description=("Daily sales QUANTITIES - what sold, how many, in which quantities, and which products sold zero. "
                     "Reads the platforms' order exports (csv / xlsx / txt) and/or the label PDFs you download each day. "
                     "No money or profit is read or shown."))
    ap.add_argument("orders_dir", nargs="+", type=Path,
                    help="folder with order exports and/or label PDFs (e.g. your Labels folder); platforms are "
                         "recognised by their columns / layout")
    ap.add_argument("--by-order-date", action="store_true",
                    help="label PDFs: count each label on the order date printed on it instead of treating all "
                         "labels in the folder as the label batch of --date")
    ap.add_argument("--date", type=parse_day, default="today", help="IST day to report: today (default), yesterday or YYYY-MM-DD")
    ap.add_argument("-o", "--output-dir", type=Path,
                    help="where --md / --csv / --history write their files (created if missing). Default: the orders folder itself")
    ap.add_argument("--md", action="store_true", help="also save the report as daily_orders_<date>_<time>.md")
    ap.add_argument("--csv", action="store_true",
                    help="also save daily_quantities_*.csv and daily_order_lines_*.csv (for a spreadsheet)")
    ap.add_argument("--history", action="store_true",
                    help="record the day in daily_history.csv so later label-only runs can show month to date, "
                         "'last sold' and stopped-selling alerts")
    ap.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="SKU -> product catalogue")
    ap.add_argument("--names", type=Path, default=DEFAULT_NAMES, help="saved names for SKUs not in the catalogue")
    ap.add_argument("--master", type=Path, default=DEFAULT_MASTER, help="product list config (extra / inactive products)")
    ap.add_argument("--product", action="append", default=[], metavar="SKU=NAME",
                    help="name a SKU that is not in the catalogue, for this run only (repeatable)")
    ap.add_argument("--yes", action="store_true", help="approve every suggested new product without asking (saved to config)")
    ap.add_argument("--no-prompt", action="store_true", help="never ask about new SKUs")
    ap.add_argument("--no-recursive", action="store_true", help="do not look into sub-folders")
    ap.add_argument("--no-inventory", action="store_true",
                    help="do not update Inventory Hub (stock) with this day's sales")
    ap.add_argument("--inventory-url", metavar="URL",
                    help="Inventory Hub address, e.g. http://my-mac.local:8778 (default: config/inventory_hub.json)")
    ap.add_argument("--inventory-key", metavar="KEY",
                    help="Inventory Hub access key (default: config/inventory_hub.json)")
    ap.add_argument("--inventory-dry-run", action="store_true",
                    help="show what Inventory Hub would deduct without saving anything there")
    ap.add_argument("--wide", action="store_true",
                    help="print the full-width bordered tables (qty mix, orders) instead of the compact WhatsApp message")
    return ap


@friendly
def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    day: date = args.date if isinstance(args.date, date) else parse_day(args.date)
    for p in args.orders_dir:
        if not p.exists():
            print(f"ERROR: not found: {p}", file=sys.stderr)
            return 2

    loaded = load(args.orders_dir, recursive=not args.no_recursive, day=day, by_order_date=args.by_order_date)
    if not loaded.lines:
        print("ERROR: nothing to report - no Amazon / Flipkart / Meesho order export (csv / xlsx / txt) and no "
              "label PDF was recognised in the input."
              + (f"\n  Not recognised: {', '.join(loaded.ignored[:8])}" if loaded.ignored else ""), file=sys.stderr)
        return 2

    try:
        resolver = ProductResolver(args.catalog, args.names, args.product)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if resolver.catalog_missing:
        print(f"WARNING: product catalogue not found: {args.catalog} - every SKU will look new. Put catalog.json in "
              "the config folder of ops_hub (or pass --catalog).", file=sys.stderr)

    # new SKUs in the last 30 days: suggest, ask, and only then save
    recent = [Unit(ln.platform, Path(ln.source), 0, items=[Item(ln.sku, ln.title, ln.qty)])
              for ln in loaded.lines if ln.sku and ln.sku != NO_SKU and day - timedelta(days=30) <= ln.day <= day]
    new = find_new(recent, resolver)
    ask = input if (sys.stdin.isatty() and not args.no_prompt) else None
    if new and (ask or args.yes):
        review_new(new, resolver, ask, print, auto_yes=args.yes, noun="order")

    out_dir = (args.output_dir or (args.orders_dir[0] if args.orders_dir[0].is_dir() else args.orders_dir[0].parent)).resolve()
    history = read_history(out_dir / "daily_history.csv", day)
    rep = analyse(loaded, resolver, day, load_master_config(args.master), history)
    print(console(rep) if args.wide else whatsapp(rep))
    if rep.alerts or rep.warnings:     # the notes stay in the saved report (--md); the screen shows what needs action
        print("")
        if not args.wide:
            print("Needs attention (not part of the message):")
        for a in rep.alerts:
            print(f"  ALERT: {a}")
        for w in rep.warnings:
            print(f"  WARNING: {w}")

    if args.output_dir and not (args.md or args.csv or args.history):
        print("! -o has no effect unless --md, --csv or --history is given (nothing is saved by default)", file=sys.stderr)
    try:
        files = write_outputs(rep, loaded, out_dir, resolver, datetime.now(),
                              md=args.md, csvs=args.csv, history=args.history)
    except RunError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if files:
        print(f"\nWritten to {out_dir}:")
        for f in files:
            print(f"  {f.name}")

    if not args.no_inventory:   # stock follows sales: send the day to Inventory Hub and print what it deducted
        rows = [dict(zip(QTY_COLUMNS, r)) for r in quantity_rows(rep)]
        inventory_push.sync(rows, day, args.inventory_url, args.inventory_key, args.inventory_dry_run)
    return 0
