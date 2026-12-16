"""Noticing SKUs / products the catalogue has never seen, and asking before learning them.

For every new SKU the tool suggests either an existing product (when the label title
clearly names one) or a new product name derived from the title, then asks the user.
Only after approval is the SKU written to config/product_names.json.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Set, Tuple

from .catalog import ProductResolver, _norm, derive_name
from .models import Unit

STOP = {"a", "an", "and", "the", "of", "for", "with", "in", "book", "books", "kids", "kid", "pack", "set"}


@dataclass
class NewSku:
    sku: str
    title: str = ""
    labels: int = 0
    platforms: Set[str] = field(default_factory=set)


def _tokens(text: str) -> Set[str]:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)  # BhagavadGita -> Bhagavad Gita
    return {t.lower() for t in re.findall(r"[A-Za-z]+|\d+", spaced)} - STOP


def find_new(units: List[Unit], resolver: ProductResolver) -> List[NewSku]:
    """SKUs that appear on labels but are in neither the catalogue nor the saved names."""
    found = {}
    for u in units:
        for item in u.items:
            n = _norm(item.sku)
            if not n or resolver.in_catalogue(item.sku):
                continue
            entry = found.setdefault(n, NewSku(sku=item.sku.strip()))
            entry.labels += 1
            entry.platforms.add(u.platform)
            if len(item.title) > len(entry.title):
                entry.title = item.title
    return list(found.values())


def match_existing(title: str, known: List[str], whole: bool = False) -> Optional[str]:
    """An existing product whose name is (nearly) fully contained in the label title. By default only the first two
    '|' parts of the title are looked at; `whole` searches the entire title but then needs every word of the name."""
    head = title if whole else " ".join(s for s in title.split("|")[:2])
    head_tokens = _tokens(head)
    best: Tuple[float, int, Optional[str]] = (0.0, 0, None)
    for name in known:
        toks = _tokens(name)
        if len(toks) < 2:
            continue
        score = len(toks & head_tokens) / len(toks)
        if score >= 0.99 or (not whole and score >= 0.75 and len(toks) >= 4):
            best = max(best, (score, len(toks), name), key=lambda b: (b[0], b[1]))
    return best[2]


def _canonical(name: str, known: List[str]) -> str:
    """Use the spelling of an existing product if the typed name matches one."""
    for k in known:
        if k.lower() == name.strip().lower():
            return k
    return name.strip()


def review_new(new: List[NewSku], resolver: ProductResolver,
               ask: Optional[Callable[[str], str]], log: Callable[[str], None],
               auto_yes: bool = False, noun: str = "label") -> List[Tuple[str, str]]:
    """Walk through the new SKUs; returns [(sku, product)] that were approved and saved."""
    added: List[Tuple[str, str]] = []
    where = _display(resolver.names_path)
    for pos, n in enumerate(new, 1):
        known = resolver.known_products()
        existing = match_existing(n.title, known)
        suggestion = existing or derive_name(n.title) or n.sku
        plat = ", ".join(sorted(n.platforms))
        log(f"\nNew SKU {n.sku!r}  ({pos} of {len(new)}) - {n.labels} {noun}(s) on {plat}")
        if n.title:
            log(f"  Label title : {re.sub(chr(10), ' ', n.title)[:110]}")
        log("  Suggestion  : " + (f"same product as {existing!r}" if existing else f"new product {suggestion!r}"))

        name: Optional[str] = None
        if auto_yes:
            name = suggestion
        else:
            while name is None and ask is not None:
                try:
                    answer = ask(f"Add {n.sku!r} to {where}?  [y] yes  [e] edit name  "
                                 f"[m] map to an existing product  [n] not now  [q] stop asking > ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    answer = "q"
                if answer in ("", "y", "yes"):
                    name = suggestion
                elif answer in ("n", "no"):
                    break
                elif answer in ("q", "quit"):
                    return _finish(resolver, added, log)
                elif answer in ("e", "edit"):
                    typed = ask("  Product name > ").strip()
                    if typed:
                        name = _canonical(typed, known)
                elif answer in ("m", "map"):
                    for i, k in enumerate(known, 1):
                        log(f"    {i:>2}. {k}")
                    pick = ask("  Number of the product (blank to cancel) > ").strip()
                    if pick.isdigit() and 1 <= int(pick) <= len(known):
                        name = known[int(pick) - 1]
                else:
                    log("  Please answer y, e, m, n or q.")
        if name:
            resolver.add(n.sku, name)
            added.append((n.sku, name))
            log(f"  -> {n.sku} = {name!r}")
    return _finish(resolver, added, log)


def _finish(resolver: ProductResolver, added: List[Tuple[str, str]], log) -> List[Tuple[str, str]]:
    if added:
        path = resolver.save_names()
        log(f"\nSaved {len(added)} product name(s) to {_display(path)}")
    return added


def _display(path: Optional[Path]) -> str:
    if path is None:
        return "the config"
    try:
        return str(Path(path).resolve().relative_to(Path.cwd()))
    except ValueError:
        return str(path)
