"""Command line: python -m label_studio LABELS_DIR [-o OUT_DIR] [--group product] ..."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .console import friendly
from .pipeline import Options, ReconcileError, RunError, run


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="label_studio",
        description=(
            "Turn raw Amazon, Flipkart and Meesho label PDFs into print-ready 4x6 labels. "
            "Amazon labels get the product name and qty written on them, Flipkart 'label + invoice' "
            "pages are cropped to 4x6, Meesho labels get a static thank-you / review note. "
            "Optionally write one PDF per product."))
    ap.add_argument("labels_dir", nargs="+", type=Path,
                    help="folder with the raw label PDFs (or PDF files); passed on every run")
    ap.add_argument("-o", "--output-dir", type=Path,
                    help="where to write the results (created if missing). Default: the labels folder itself")
    ap.add_argument("--group", "--sort", dest="group", choices=["product"],
                    help="'product': write one PDF per product that has labels, instead of one merged PDF")
    ap.add_argument("--note-file", type=Path,
                    help="Meesho note text file (default: config/meesho_note.txt)")
    ap.add_argument("--no-note", action="store_true", help="do not add the note to Meesho labels")
    ap.add_argument("--no-doodle", action="store_true", help="leave the folded-hands doodle out of the Meesho note")
    ap.add_argument("--cover-sheet", action="store_true",
                    help="with --group: add a summary page (labels, units, platform split) to each product file")
    ap.add_argument("--manifest", action="store_true",
                    help="also write labels_manifest_*.csv (one row per label) and, with --group, labels_summary_*.csv "
                         "(one row per file); off by default - only the PDFs are written")
    ap.add_argument("--catalog", type=Path, help="SKU -> product catalogue (default: config/catalog.json in ops_hub)")
    ap.add_argument("--product", action="append", default=[], metavar="SKU=NAME",
                    help="name a SKU that is not in the catalogue, for this run only (repeatable)")
    ap.add_argument("--yes", action="store_true",
                    help="approve every suggested new product without asking (they are saved to config/product_names.json)")
    ap.add_argument("--no-prompt", action="store_true",
                    help="never ask about new SKUs (default: ask when run in a terminal)")
    ap.add_argument("--size", default="4x6", help="output page size: 4x6 (default), a6, a5, 100x150mm, ...")
    ap.add_argument("--max-title", type=int, default=90, help="max characters of the Amazon product name (default 90, as in amazon_label_packer)")
    ap.add_argument("--no-recursive", action="store_true", help="do not look into sub-folders")
    ap.add_argument("--dry-run", action="store_true", help="show what would be produced, write nothing")
    ap.add_argument("-v", "--verbose", action="store_true", help="print one line per label")
    return ap


@friendly
def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    opts = Options(
        inputs=args.labels_dir, output_dir=args.output_dir, group=args.group == "product",
        note_path=args.note_file, no_note=args.no_note, cover_sheet=args.cover_sheet, manifest=args.manifest,
        products=args.product, size=args.size, recursive=not args.no_recursive,
        dry_run=args.dry_run, verbose=args.verbose, max_title=args.max_title,
        doodle=not args.no_doodle, auto_yes=args.yes,
        ask=input if (sys.stdin.isatty() and not args.no_prompt) else None)
    if args.catalog:
        opts.catalog = args.catalog
    if args.cover_sheet and not opts.group:
        print("! --cover-sheet only applies together with --group product", file=sys.stderr)

    print("Scanning ...")
    try:
        res = run(opts)
    except ReconcileError as exc:
        print(f"\nERROR (labels do not add up): {exc}", file=sys.stderr)
        return 3
    except RunError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 2

    by_platform = {}
    for p in res.placed or []:
        by_platform[p.unit.platform] = by_platform.get(p.unit.platform, 0) + 1
    print(f"\n{res.labels_in} label(s) read"
          + (f", {res.duplicates} duplicate(s) skipped" if res.duplicates else "")
          + (f", {res.skipped_outputs} earlier output file(s) ignored" if res.skipped_outputs else ""))
    if res.files:
        folder = res.files[0].parent
        print(f"\nWritten to {folder}:")
        for path in res.files:
            g = next(g for g in res.groups if any(p.file == path.name and p.group == g.name for p in res.placed))
            by = g.by_platform()
            detail = ", ".join(f"{k} {v}" for k, v in by.items() if v)
            print(f"  {path.name}   [{g.labels} label{'' if g.labels == 1 else 's'}, {g.units_total} units: {detail}]")
        for extra in (res.manifest, res.summary):
            if extra:
                print(f"  {extra.name}")
    if res.warnings:
        print(f"\n{len(res.warnings)} warning(s):")
        for w in res.warnings:
            print(f"  ! {w}")
    return 0
