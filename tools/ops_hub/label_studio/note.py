"""The static thank-you / review-request note for Meesho labels (English only).

Text rules (requirements TY-2, TY-3, TY-6):
  * one text, identical on every label, kept in a small key/value file;
  * a thank-you line, a review request (the main block), optional how-to and sign-off;
  * a compliance lint that allows a neutral invitation to rate and review but blocks
    incentives, rating dictation, review gating, anything that routes the buyer off
    Meesho, and any text that is not English.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import pymupdf as fitz  # PyMuPDF

from .doodle import doodle_width, draw_namaste
from .draw import FONT, FONT_BOLD, draw_centered, wrap

DEFAULT_NOTE_FILE = Path(__file__).resolve().parent.parent / "config" / "meesho_note.txt"

ROLES = ("thanks", "review", "howto", "signoff")

BUILTIN = {
    "thanks": "Thank you for your purchase!",
    "review": ("Please take a moment to rate and review your order in the Meesho app. "
               "Your honest feedback helps other families choose and helps us improve."),
    "howto": "",
    "signoff": "- Team SanskaTots",
}


@dataclass
class NoteSpec:
    thanks: str = ""
    review: str = ""
    howto: str = ""
    signoff: str = ""
    doodle: bool = True  # the folded-hands (namaskara) doodle beside the text

    def text(self) -> str:
        return " ".join(getattr(self, r) for r in ROLES if getattr(self, r))


class NoteError(ValueError):
    """The note file is unreadable or breaks the compliance rules."""


# --------------------------------------------------------------------------- text
_SMART = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                        "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " "})


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_SMART)).strip()


def load_note(path: Optional[Path] = None) -> NoteSpec:
    """Read `key: text` lines (thanks / review / howto / signoff); '#' starts a comment."""
    if path is None:
        path = DEFAULT_NOTE_FILE if DEFAULT_NOTE_FILE.is_file() else None
    if path is None:
        return NoteSpec(**BUILTIN)
    path = Path(path)
    if not path.is_file():
        raise NoteError(f"note file not found: {path}")
    values = {}
    doodle = True
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if sep and key == "doodle":
            if value.strip().lower() not in ("on", "off", "yes", "no", "true", "false"):
                raise NoteError(f"{path.name} line {n}: doodle must be 'on' or 'off'")
            doodle = value.strip().lower() in ("on", "yes", "true")
            continue
        if not sep or key not in ROLES:
            raise NoteError(f"{path.name} line {n}: expected one of {', '.join(ROLES)}, doodle followed by ':'")
        values[key] = normalise(value)
    spec = NoteSpec(**values, doodle=doodle)
    if not spec.review:
        raise NoteError(f"{path.name}: the 'review' line (the main block) is required")
    return spec


# --------------------------------------------------------------------------- lint
@dataclass
class Violation:
    rule: str
    match: str
    reason: str


_RULES = (
    ("Incentive", r"\b(gifts?|discounts?|coupons?|cash\s*back|refunds?|free|rewards?|offers?|vouchers?|"
                  r"freebies?|bonus|lucky\s+draw|next\s+order|win)\b",
     "rewards or offers in return for a review are prohibited"),
    ("Dictating the rating", r"(\b[1-5]\s*-?\s*stars?\b|\b(one|two|three|four|five)\s*-?\s*stars?\b|"
                             r"\b[1-5]\s*\u2605|[\u2605\u2606\u2b50\u272a\u272b\u272c\u272d\u272e\u272f\u2730]|"
                             r"\b(positive|good|best|excellent|great|honest\s+and\s+positive)\s+(reviews?|ratings?|feedback)\b|"
                             r"\brate\s+us\s+[1-5]\b)",
     "asking for a particular rating or sentiment is prohibited"),
    ("Gating / steering", r"(\bnot\s+(happy|satisfied)\b|\bunhappy\b|\bdissatisfied\b|\bany\s+(problem|issue)s?\b|"
                          r"\bproblem\?|\bissue\?|\bcontact\s+us\s+(first|before)\b|"
                          r"\bbefore\s+(you\s+)?(review|rating|rate|leaving)\b|\binstead\s+of\s+(a\s+)?(review|rating)\b)",
     "steering unhappy buyers away from reviewing is prohibited"),
    ("Routing off Meesho", r"(https?://|\bwww\.|\.(com|in|co|net|org)\b|@\w+|\+?\d[\d\s-]{7,}\d|whats\s*app|"
                           r"insta(gram)?\b|facebook|youtube|telegram|\bqr\b|scan\s+(the\s+)?(code|qr)|"
                           r"\b(call|message|text|mail|e-?mail)\s+us\b|\bwebsite\b|\bour\s+(store|shop|page)\b)",
     "phone numbers, links, QR codes and social handles that take the buyer off Meesho are prohibited"),
    ("Conditional / other", r"(\bonly\s+if\b|\bin\s+return\b|\b(remove|change|update|delete)\s+(your|the)\s+"
                            r"(old\s+|previous\s+)?(review|rating)\b)",
     "conditional requests and asking to change a review are prohibited"),
)


def lint(spec: NoteSpec) -> List[Violation]:
    """Every compliance problem in the note (empty list = fine)."""
    text = normalise(spec.text())
    out: List[Violation] = []
    if any(ch.isalpha() and ord(ch) > 127 for ch in text):
        out.append(Violation("English only", "".join(sorted({c for c in text if c.isalpha() and ord(c) > 127}))[:12],
                             "the Meesho note must be written in English"))
    checked = re.sub(r"\bfeel\s+free\b", "", text, flags=re.I)  # 'feel free to share' is not an offer
    for rule, pattern, reason in _RULES:
        for m in re.finditer(pattern, checked, flags=re.I):
            out.append(Violation(rule, m.group(0).strip(), reason))
    return out


def check(spec: NoteSpec) -> None:
    problems = lint(spec)
    if problems:
        lines = [f"  - {v.rule}: '{v.match}' - {v.reason}" for v in problems]
        raise NoteError("the Meesho note breaks the compliance rules:\n" + "\n".join(lines))


# --------------------------------------------------------------------------- layout
SIZES = (9.0, 8.5, 8.0, 7.5, 7.0)   # a compact card: it must never compete with the label itself
MIN_TEXT = 7.0
PAD = 5.0
PARA_GAP = 2.5
LINE = 1.2


@dataclass
class Layout:
    rows: List[tuple]  # (text, size, font, role)
    height: float      # whole box
    text_height: float
    roles: tuple
    size: float
    doodle_h: float    # 0 = no doodle


DOODLE_GAP = 5.0
DOODLE_PER_PT = 5.0  # doodle height = base font size x 5 (45 pt at 9 pt text, 35 pt at 7 pt)


class NoteRenderer:
    """Fits the static note into whatever height is left below the label."""

    def __init__(self, spec: NoteSpec, width: float, doodle: bool = True, scale: float = 1.0):
        self.spec = NoteSpec(**{r: normalise(getattr(spec, r)) for r in ROLES}, doodle=spec.doodle and doodle)
        self.width = width
        self.sizes = tuple(s * scale for s in SIZES)  # bigger page -> proportionally bigger text
        present = tuple(r for r in ROLES if getattr(self.spec, r))
        levels = [present]
        # When space is short drop sign-off first, then the how-to line, then the thank-you.
        for drop in ("signoff", "howto", "thanks"):
            present = tuple(r for r in present if r != drop)
            if present and present not in levels:
                levels.append(present)
        self.levels = levels

    def _layout(self, roles: tuple, base: float) -> Layout:
        doodle_h = base * DOODLE_PER_PT if self.spec.doodle else 0.0
        inner = self.width - 2 * PAD
        text_w = inner - (doodle_width(doodle_h) + DOODLE_GAP if doodle_h else 0.0)
        rows, text_h = [], 0.0
        for k, role in enumerate(roles):
            if role == "review":
                size, font = base, FONT_BOLD
            else:
                size, font = max(MIN_TEXT, round(base * 0.8, 1)), FONT
            for row in wrap(getattr(self.spec, role), text_w, size, font):
                rows.append((row, size, font, role))
                text_h += size * LINE
            if k < len(roles) - 1:
                text_h += PARA_GAP
        height = max(text_h, doodle_h) + 2 * PAD
        return Layout(rows, height, text_h, roles, base, doodle_h)

    def best(self, max_height: float) -> Optional[Layout]:
        for roles in self.levels:
            for base in self.sizes:
                lay = self._layout(roles, base)
                if lay.height <= max_height:
                    return lay
        return None

    def min_height(self) -> float:
        return self._layout(self.levels[-1], self.sizes[-1]).height

    def draw(self, page: fitz.Page, x0: float, y0: float, lay: Layout) -> fitz.Rect:
        box = fitz.Rect(x0, y0, x0 + self.width, y0 + lay.height)
        page.draw_rect(box, color=(0, 0, 0), width=0.8, radius=0.04)
        left = box.x0 + PAD
        if lay.doodle_h:
            dw = doodle_width(lay.doodle_h)
            draw_namaste(page, fitz.Rect(left, y0 + (lay.height - lay.doodle_h) / 2,
                                         left + dw, y0 + (lay.height + lay.doodle_h) / 2))
            left += dw + DOODLE_GAP
        right = box.x1 - PAD
        y, previous = y0 + (lay.height - lay.text_height) / 2, None
        for text, size, font, role in lay.rows:
            if previous is not None and role != previous:
                y += PARA_GAP
            y += size * LINE
            draw_centered(page, left, right, y - size * 0.25, text, size, font)
            previous = role
        return box
