"""Run orchestration: inputs -> units -> (optional) groups -> 4x6 PDFs + manifests."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

import pymupdf as fitz  # PyMuPDF

from .catalog import DEFAULT_CATALOG, DEFAULT_NAMES, ProductResolver, safe_name
from .compose import Composer
from .console import too_long
from .grouping import Group, add_cover_sheet, plan_groups, unit_sort_key
from .learn import find_new, review_new
from .models import MARKER, PLATFORMS, Composed, Unit
from .note import NoteSpec, check, load_note
from .scan import is_own_output, split_units

SIZES_IN = {"4x6": (4.0, 6.0), "6x4": (6.0, 4.0), "a6": (4.13, 5.83), "a5": (5.83, 8.27), "a4": (8.27, 11.69)}


class RunError(Exception):
    """A problem the user must fix (bad input path, note breaking the rules, ...)."""


class ReconcileError(RunError):
    """Labels in and labels out do not add up - never silently lose a label."""


@dataclass
class Options:
    inputs: List[Path]
    output_dir: Optional[Path] = None
    group: bool = False
    note_path: Optional[Path] = None
    no_note: bool = False
    catalog: Optional[Path] = DEFAULT_CATALOG
    names: Optional[Path] = DEFAULT_NAMES
    products: List[str] = field(default_factory=list)
    cover_sheet: bool = False
    manifest: bool = False                        # also write labels_manifest_*.csv (+ labels_summary_*.csv with --group)
    size: str = "4x6"
    recursive: bool = True
    dry_run: bool = False
    verbose: bool = False
    max_title: int = 90
    doodle: bool = True
    ask: Optional[Callable[[str], str]] = None   # interactive prompt (None = never ask)
    auto_yes: bool = False                        # approve every suggested new product
    now: Optional[datetime] = None


@dataclass
class Placed:
    unit: Unit
    group: str
    file: str = ""
    result: Optional[Composed] = None


@dataclass
class RunResult:
    files: List[Path] = field(default_factory=list)
    manifest: Optional[Path] = None
    summary: Optional[Path] = None
    placed: List[Placed] = field(default_factory=list)
    groups: List[Group] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    added: List[Tuple[str, str]] = field(default_factory=list)  # (sku, product) approved this run
    skipped_outputs: int = 0
    duplicates: int = 0
    labels_in: int = 0


def parse_size(spec: str) -> Tuple[float, float]:
    """Page size in points from '4x6', 'a6', '100x150mm', ..."""
    s = spec.strip().lower()
    if s in SIZES_IN:
        w, h = SIZES_IN[s]
        return w * 72.0, h * 72.0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*(mm|in)?", s)
    if not m:
        raise RunError(f"unrecognised --size {spec!r} (use e.g. 4x6, a6, 100x150mm)")
    w, h = float(m.group(1)), float(m.group(2))
    factor = 72.0 / 25.4 if m.group(3) == "mm" else 72.0
    return w * factor, h * factor


def is_pdf_file(f: Path) -> bool:
    """A real PDF by name: any letter case (.PDF), not an editor lock file (~$) or a macOS '._' copy artefact."""
    return f.is_file() and f.suffix.lower() == ".pdf" and not f.name.startswith(("~$", "._"))


def collect_pdfs(inputs: List[Path], recursive: bool) -> Tuple[List[Path], int]:
    pdfs: List[Path] = []
    for p in inputs:
        if p.is_dir():
            pdfs += [f for f in (p.rglob("*") if recursive else p.glob("*")) if is_pdf_file(f)]
        elif p.is_file() and p.suffix.lower() == ".pdf":
            pdfs.append(p)
        else:
            raise RunError(f"not a PDF or folder: {p}")
    unique = sorted({f.resolve() for f in pdfs}, key=lambda f: (str(f.parent).lower(), f.name.lower()))
    keep = [f for f in unique if not is_own_output(f)]
    return keep, len(unique) - len(keep)


def unique_path(directory: Path, name: str) -> Path:
    base = Path(name)
    path = directory / name
    n = 2
    while path.exists():
        path = directory / f"{base.stem} ({n}){base.suffix}"
        n += 1
    if too_long(path, os.name == "nt"):
        raise RunError(f"the output path is too long for Windows ({len(str(path))} characters): {path}\n"
                       "  Use a shorter folder (for example -o C:\\Labels\\out).")
    return path


def output_name(g: Group, grouped: bool, when: str) -> str:
    """`when` is the run's date and time (2026-12-14_233746), shared by every file of one run."""
    if not grouped:
        return f"labels_{when}_{g.labels}-orders.pdf"
    return f"{safe_name(g.name, 70)} - {g.labels} label{'' if g.labels == 1 else 's'} - {when}.pdf"


def default_output_dir(inputs: List[Path]) -> Path:
    first = inputs[0].resolve()
    return first if first.is_dir() else first.parent


def run(opts: Options, log: Callable[[str], None] = print) -> RunResult:
    now = opts.now or datetime.now()
    when = now.strftime("%Y-%m-%d_%H%M%S")      # in every file name of this run: date AND time
    shown = now.strftime("%Y-%m-%d %H:%M")       # printed on cover sheets
    width, height = parse_size(opts.size)
    res = RunResult()

    # ---- the note (compliance is checked before anything is read or written)
    note: Optional[NoteSpec] = None
    if not opts.no_note:
        try:
            spec = load_note(opts.note_path)
            check(spec)
        except ValueError as exc:
            raise RunError(str(exc)) from exc
        note = replace(spec, doodle=spec.doodle and opts.doodle)

    try:
        resolver = ProductResolver(opts.catalog, opts.names, opts.products)
    except ValueError as exc:
        raise RunError(str(exc)) from exc
    if resolver.catalog_missing:
        res.warnings.append(f"product catalogue not found: {opts.catalog} - every SKU will look new. Keep the "
                            "tools\\pnl_studio folder next to tools\\ops_hub (or pass --catalog).")

    # ---- inputs
    for p in opts.inputs:
        if not p.exists():
            raise RunError(f"input not found: {p}")
    pdfs, res.skipped_outputs = collect_pdfs(opts.inputs, opts.recursive)
    if not pdfs:
        raise RunError("no label PDFs found in the input" +
                       (f" ({res.skipped_outputs} earlier output file(s) were ignored)" if res.skipped_outputs else ""))

    srcs: Dict[Path, fitz.Document] = {}
    units: List[Unit] = []
    seen: Set[Tuple[str, str]] = set()
    try:
        for path in pdfs:
            try:
                doc = fitz.open(path)
            except Exception as exc:  # a broken file must not stop the run
                res.warnings.append(f"{path.name}: cannot be opened ({exc}) - skipped")
                continue
            srcs[path] = doc
            found, warns = split_units(doc, path, seq_start=len(units))
            res.warnings += warns
            counts = {p: sum(1 for u in found if u.platform == p) for p in PLATFORMS}
            log(f"  {path.name}: {len(found)} label(s)  " +
                " ".join(f"{p} {n}" for p, n in counts.items() if n))
            for u in found:
                key = (u.platform, u.order_id)
                if u.order_id and key in seen:
                    res.duplicates += 1
                    res.warnings.append(f"{u.where}: duplicate of order {u.order_id} - skipped")
                    continue
                seen.add(key)
                u.seq = len(units)
                units.append(u)
        res.labels_in = len(units)
        if not units:
            raise RunError("no labels found in the PDFs")

        # ---- new SKUs / products: suggest, ask, and only then learn them
        new = find_new(units, resolver)
        if new and not opts.dry_run and (opts.auto_yes or opts.ask is not None):
            res.added = review_new(new, resolver, opts.ask, log, opts.auto_yes)
        remaining = [n for n in new if not resolver.in_catalogue(n.sku)]
        if remaining:
            hint = ("" if opts.ask is not None or opts.auto_yes else
                    " - run in a terminal to approve them, or use --yes / --product SKU=Name")
            res.warnings.append(f"{len(remaining)} SKU(s) not in the catalogue: "
                                + ", ".join(n.sku for n in remaining) + hint)

        # ---- plan the output
        if opts.group:
            res.groups = plan_groups(units, resolver)
        else:
            res.groups = [Group("all", "labels", "all", sorted(units, key=lambda u: u.seq))]
        for g in res.groups:
            if g.kind == "sku":
                res.warnings.append(f"'{g.name}' is not in the catalogue - given its own file")
            if g.kind == "multi":
                res.warnings.append(f"{g.labels} label(s) hold more than one product - see '{g.name}'")

        out_dir = (opts.output_dir or default_output_dir(opts.inputs)).resolve()
        if opts.dry_run:
            _print_plan(res, out_dir, opts, when, log)
            return res
        out_dir.mkdir(parents=True, exist_ok=True)

        # ---- write
        composer = Composer(width, height, note, opts.max_title)
        for g in res.groups:
            out = fitz.open()
            if opts.group and opts.cover_sheet:
                add_cover_sheet(out, g, shown, width, height)
            name = output_name(g, opts.group, when)
            path = unique_path(out_dir, name)
            for u in g.units:
                pages_before = len(out)
                try:
                    result = composer.compose(out, srcs[u.src], u)
                except Exception as exc:  # never lose a label to a rendering problem
                    result = Composed(warnings=[f"could not be processed ({exc}) - copied unchanged"])
                    while len(out) > pages_before:
                        out.delete_page(-1)
                    out.insert_pdf(srcs[u.src], from_page=u.page, to_page=u.page)
                    result.passthrough = True
                res.placed.append(Placed(u, g.name, path.name, result))
                for w in u.warnings + result.warnings:
                    res.warnings.append(f"{u.where}: {w}")
                if opts.verbose:
                    _print_unit(u, result, log)
            expected = g.labels + (1 if opts.group and opts.cover_sheet else 0)
            if len(out) != expected:
                raise ReconcileError(f"{path.name}: {len(out)} pages written, {expected} expected")
            out.set_metadata({"title": g.name, "producer": "SanskaTots Label Studio", "keywords": MARKER})
            try:
                out.save(path, garbage=3, deflate=True)
            except Exception as exc:
                raise RunError(f"could not save {path} ({exc}). If it is open in a PDF viewer close it; on Windows keep "
                               "folder paths short (limit about 260 characters).") from exc
            finally:
                out.close()
            res.files.append(path)

        written = sum(g.labels for g in res.groups)
        if written != res.labels_in:
            raise ReconcileError(f"{res.labels_in} labels read but {written} written")

        if opts.manifest:
            res.manifest = _write_manifest(out_dir, when, res)
            if opts.group:
                res.summary = _write_summary(out_dir, when, res)
        return res
    finally:
        for doc in srcs.values():
            doc.close()


# ---------------------------------------------------------------------------- reporting
def _print_unit(u: Unit, r: Composed, log) -> None:
    items = "; ".join(f"{i.qty} x {i.sku or '?'}" for i in u.items) or "no SKU"
    flags = [f for f, on in (("note", r.note_applied), ("line", r.line_applied),
                             ("scaled %d%%" % round(r.scale * 100), r.scale < 0.999),
                             ("unchanged", r.passthrough)) if on]
    log(f"    {u.where} [{u.platform}] {u.order_id or '-'}  {items}  {', '.join(flags)}")


def _print_plan(res: RunResult, out_dir: Path, opts: Options, when: str, log) -> None:
    log(f"\nDry run - nothing written. Output would go to: {out_dir}")
    for g in res.groups:
        name = output_name(g, opts.group, when)
        by = g.by_platform()
        log(f"  {name}  ({g.labels} labels, {g.units_total} units: " +
            ", ".join(f"{p} {n}" for p, n in by.items() if n) + ")")


def _unit_row(p: Placed) -> list:
    u, r = p.unit, p.result
    return [u.seq + 1, u.src.name, u.page + 1, u.platform, u.order_id, u.courier, u.pay_mode,
            "; ".join(i.sku for i in u.items), u.total_qty, p.group, p.file,
            "yes" if r and r.note_applied else "", "yes" if r and r.line_applied else "",
            "; ".join(u.warnings + (r.warnings if r else []))]


def _write_manifest(out_dir: Path, when: str, res: RunResult) -> Path:
    path = unique_path(out_dir, f"labels_manifest_{when}.csv")
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["#", "source_file", "page", "platform", "order_id", "courier", "payment", "sku",
                    "qty", "product", "output_file", "note_added", "product_line_added", "warnings"])
        for p in sorted(res.placed, key=lambda p: p.unit.seq):
            w.writerow(_unit_row(p))
    return path


def _write_summary(out_dir: Path, when: str, res: RunResult) -> Path:
    path = unique_path(out_dir, f"labels_summary_{when}.csv")
    file_of = {}
    for p in res.placed:
        file_of[p.group] = p.file
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "file", "labels", "units"] + list(PLATFORMS))
        for g in res.groups:
            by = g.by_platform()
            w.writerow([g.name, file_of.get(g.name, ""), g.labels, g.units_total] + [by[p] for p in PLATFORMS])
        w.writerow(["TOTAL", "", sum(g.labels for g in res.groups), sum(g.units_total for g in res.groups)] +
                   [sum(g.by_platform()[p] for g in res.groups) for p in PLATFORMS])
    return path
