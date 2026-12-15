"""SKU -> product (book) resolution using the catalogue copy in config/catalog.json plus our own name list."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .models import Unit

PACKAGE_DIR = Path(__file__).resolve().parent
TOOL_DIR = PACKAGE_DIR.parent
OWN_CATALOG = TOOL_DIR / "config" / "catalog.json"                          # travels with this folder
PNL_CATALOG = TOOL_DIR.parent / "pnl_studio" / "config" / "catalog.json"    # the original, when the whole repo is here


def pick_catalog(own: Path = OWN_CATALOG, original: Path = PNL_CATALOG) -> Path:
    """This folder's own copy of the catalogue; the pnl_studio original only if the copy is missing."""
    return own if own.is_file() or not original.is_file() else original


DEFAULT_CATALOG = pick_catalog()
DEFAULT_NAMES = TOOL_DIR / "config" / "product_names.json"

MULTI_KEY = "multi"
UNCLASSIFIED_KEY = "unclassified"
MULTI_NAME = "Multi-product orders"
UNCLASSIFIED_NAME = "Unclassified labels"

NAMES_COMMENT = ("Names for SKUs that are not in catalog.json (next to this file). "
                 "Labels of a SKU listed here are grouped under this product name. "
                 "The tool adds entries here after you approve them. Format: SKU -> Product name.")


def _norm(sku: str) -> str:
    return re.sub(r"\s+", "", sku).upper()


def short_title(title: str, limit: int = 50) -> str:
    """First meaningful part of a marketplace title, for file names."""
    title = re.sub(r"\s+", " ", title.replace("|", " ")).strip()
    return title if len(title) <= limit else title[: limit - 1].rstrip() + "..."


WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_name(text: str, limit: int = 90) -> str:
    """A file name that is legal on Windows as well as macOS: no \\ / : * ? " < > |, no trailing dot or space,
    and not a reserved device name such as CON or NUL."""
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "-", text)
    text = re.sub(r"\s+", " ", text).strip(" .-")
    text = text[:limit].rstrip(" .-") or "Unnamed"
    return text + "_" if text.split(".")[0].upper() in WINDOWS_RESERVED else text


def _product_key(name: str) -> str:
    return "p:" + re.sub(r"\s+", " ", name).strip().lower()


_BRAND = re.compile(r"^\s*sanskatots\b[\s:,-]*", re.I)
_PACK_OF = re.compile(r"^\s*(pack|set|combo|box)\s+of\s+\d+", re.I)


def derive_name(title: str) -> str:
    """A tidy product name from a marketplace title ('A | B, 13 mm | C' -> 'B')."""
    segments = [s.strip() for s in title.split("|") if s.strip()]
    if not segments:
        return ""
    candidates = [s for s in segments[:2] if not _PACK_OF.match(s)] or segments[:1]
    name = _BRAND.sub("", candidates[0])
    name = re.split(r",| [-\u2013\u2014] ", name)[0].strip(" -")
    return re.sub(r"\s+", " ", name)[:60].rstrip()


class ProductResolver:
    """Maps a label's SKU(s) to the product it should be grouped under."""

    def __init__(self, catalog: Optional[Path] = DEFAULT_CATALOG,
                 names: Optional[Path] = DEFAULT_NAMES, overrides: Iterable[str] = ()):
        self.names_path = Path(names) if names else None
        self.sku_to_book: Dict[str, str] = {}
        self.display: Dict[str, str] = {}  # normalised SKU -> the spelling used in the catalogue
        self.catalog_missing = bool(catalog) and not Path(catalog).is_file()
        if catalog and Path(catalog).is_file():
            data = json.loads(Path(catalog).read_text(encoding="utf-8"))
            for sku, row in (data.get("skus") or {}).items():
                if isinstance(row, dict) and row.get("book"):
                    self.sku_to_book[_norm(sku)] = row["book"]
                    self.display[_norm(sku)] = sku
        # Names for SKUs that are not in the catalogue: `extra` is what we save to the config
        # file; `session` (from --product) only lasts for this run and is never written.
        self.extra: Dict[str, str] = {}
        self.session: Dict[str, str] = {}
        if self.names_path and self.names_path.is_file():
            for sku, name in json.loads(self.names_path.read_text(encoding="utf-8")).items():
                if not sku.startswith("_") and isinstance(name, str):
                    self.extra[_norm(sku)] = name
                    self.display.setdefault(_norm(sku), sku)
        for spec in overrides:
            sku, sep, name = spec.partition("=")
            if not sep or not sku.strip() or not name.strip():
                raise ValueError(f"--product expects SKU=Product name, got: {spec!r}")
            self.session[_norm(sku)] = name.strip()

    # ------------------------------------------------------------------ lookups
    def product_of(self, sku: str) -> Optional[str]:
        n = _norm(sku)
        return self.session.get(n) or self.extra.get(n) or self.sku_to_book.get(n)

    def in_catalogue(self, sku: str) -> bool:
        return bool(_norm(sku)) and self.product_of(sku) is not None

    def known_products(self) -> List[str]:
        """Every product name we know, catalogue books first, without duplicates."""
        seen, out = set(), []
        for name in list(self.sku_to_book.values()) + list(self.extra.values()) + list(self.session.values()):
            if name.lower() not in seen:
                seen.add(name.lower())
                out.append(name)
        return out

    def resolve(self, unit: Unit) -> Tuple[str, str, str]:
        """(group key, display name, kind) where kind is book | sku | multi | unclassified."""
        keys = []
        for item in unit.items:
            n = _norm(item.sku)
            if not n:
                keys.append((UNCLASSIFIED_KEY, UNCLASSIFIED_NAME, UNCLASSIFIED_KEY))
                continue
            name = self.product_of(item.sku)
            if name:
                keys.append((_product_key(name), name, "book"))
            else:
                tidy = derive_name(item.title)
                label = f"{item.sku} - {tidy}" if tidy else item.sku
                keys.append((f"sku:{n}", label, "sku"))
        if not keys:
            return UNCLASSIFIED_KEY, UNCLASSIFIED_NAME, UNCLASSIFIED_KEY
        if len({k[0] for k in keys}) > 1:
            return MULTI_KEY, MULTI_NAME, MULTI_KEY
        return keys[0]

    # ------------------------------------------------------------------ learning
    def add(self, sku: str, product: str) -> None:
        self.extra[_norm(sku)] = product.strip()
        self.display.setdefault(_norm(sku), sku.strip())

    def skus_by_product(self) -> Dict[str, List[str]]:
        """Product name -> the SKUs (catalogue spelling) that map to it, across catalogue and saved names."""
        out: Dict[str, List[str]] = {}
        for table in (self.sku_to_book, self.extra):
            for n, name in table.items():
                if n not in self.session:
                    out.setdefault(name, [])
                    if self.display.get(n, n) not in out[name]:
                        out[name].append(self.display.get(n, n))
        for n, name in self.session.items():
            out.setdefault(name, []).append(self.display.get(n, n))
        return out

    def save_names(self) -> Optional[Path]:
        """Write the learned SKU names to the config file (keeps its comment, sorted by SKU)."""
        if not self.names_path:
            return None
        original = {}
        if self.names_path.is_file():
            original = json.loads(self.names_path.read_text(encoding="utf-8"))
        # Keep each SKU spelled the way it was first written; new ones as given.
        by_norm = {_norm(k): k for k in original if not k.startswith("_")}
        out = {"_comment": original.get("_comment", NAMES_COMMENT)}
        merged = {by_norm.get(n, n): name for n, name in self.extra.items()}
        for sku in sorted(merged, key=str.lower):
            out[sku] = merged[sku]
        self.names_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.names_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.names_path)
        return self.names_path
