"""Earlier days, read back from daily_history.csv.

Label PDFs only describe one batch, so month to date, "last sold" and the stopped-selling alert
are built from the days this tool has already reported.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, time
from pathlib import Path
from typing import List

from .loader import OrderLine


def read_history(path: Path, before: date) -> List[OrderLine]:
    """One pseudo order line per day / platform / product / SKU that sold, for days before `before`."""
    lines: List[OrderLine] = []
    if not Path(path).is_file():
        return lines
    with Path(path).open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                day = date.fromisoformat(row["date"])
                net = int(row["net_units"])
            except (KeyError, ValueError):
                continue
            if day >= before or net <= 0:
                continue
            ident = f"history|{day}|{row['platform']}|{row['product']}|{row['sku']}"
            lines.append(OrderLine(row["platform"], ident, ident, day, datetime.combine(day, time()), row["sku"],
                                   "", net, "HISTORY", False, Path(path).name, datetime.min, book=row["product"]))
    return lines
