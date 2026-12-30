"""Pushes the day's quantities to Inventory Hub (tools/inventory_hub) so stock follows sales without any manual step.

Standard library only. The only link between the two tools is the JSON sent to POST /api/ingest/daily; Ops Hub
never imports Inventory Hub code, and Inventory Hub being off or unreachable never stops the daily report.

Where to push (first match wins): --inventory-url / --inventory-key, the INVENTORY_HUB_URL / INVENTORY_HUB_KEY
environment variables, then config/inventory_hub.json:  {"url": "http://my-mac.local:8778"}
The "key" entry is only needed if Inventory Hub was started with INVENTORY_AUTH=1 (Inventory Hub > Settings shows
the exact file). A day that could not be delivered is kept in .inventory_pending/ and sent again at the start of
the next run.
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "inventory_hub.json"
PENDING = ROOT / ".inventory_pending"
TIMEOUT = 15


class Unreachable(Exception):
    """The server did not answer (asleep, off, wrong address, different Wi-Fi). Worth retrying later."""


class Refused(Exception):
    """The server answered with an error. `status` is the HTTP status."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass
class Target:
    url: str
    key: str


def load_target(url: Optional[str] = None, key: Optional[str] = None) -> Optional[Target]:
    cfg: Dict[str, Any] = {}
    if CONFIG.is_file():
        try:
            cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ValueError(f"{CONFIG} is not valid JSON ({exc})")
    url = url or os.environ.get("INVENTORY_HUB_URL") or cfg.get("url")
    if not url:
        return None
    key = key or os.environ.get("INVENTORY_HUB_KEY") or cfg.get("key") or ""
    url = str(url).strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return Target(url, str(key).strip())


def _post(target: Target, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
    request = urllib.request.Request(
        target.url + path, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "X-API-Key": target.key})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a home network address is never behind a proxy
    try:
        with opener.open(request, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except (ValueError, AttributeError):
            detail = None
        raise Refused(exc.code, detail or f"HTTP {exc.code}")
    except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as exc:
        raise Unreachable(str(getattr(exc, "reason", exc)))


def _refused_text(exc: Refused) -> str:
    if exc.status == 401:
        return ("the access key was refused. Copy the key from Inventory Hub > Settings into "
                f"{CONFIG} (or set INVENTORY_HUB_KEY).")
    if exc.status == 429:
        return "too many wrong keys were sent; it will accept requests again in a few minutes."
    return str(exc)


def _save_pending(day: date, rows: List[Dict[str, Any]]) -> Path:
    PENDING.mkdir(exist_ok=True)
    path = PENDING / f"{day.isoformat()}.json"  # a newer run of the same day replaces the older one
    path.write_text(json.dumps({"day": day.isoformat(), "rows": rows, "saved_at": datetime.now().isoformat(timespec="seconds")}),
                    encoding="utf-8")
    return path


def _retry_pending(target: Target, today: date, say: Callable[[str], None]) -> None:
    for path in sorted(PENDING.glob("*.json")) if PENDING.is_dir() else []:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if saved.get("day") == today.isoformat():
            path.unlink(missing_ok=True)  # this run is sending a fresher copy of that day
            continue
        try:
            _post(target, "/api/ingest/daily", {"rows": saved["rows"], "source": "Ops Hub daily (re-sent)"})
        except Unreachable:
            return
        except Refused as exc:
            say(f"  Could not re-send {saved.get('day')}: {_refused_text(exc)}")
            return
        path.unlink(missing_ok=True)
        say(f"  Re-sent the earlier day {saved.get('day')} that could not be delivered before.")


def sync(rows: List[Dict[str, Any]], day: date, url: Optional[str] = None, key: Optional[str] = None,
         dry_run: bool = False, say: Callable[[str], None] = print) -> bool:
    """Send the day's rows and print what Inventory Hub did. Returns False when stock could not be updated."""
    try:
        target = load_target(url, key)
    except ValueError as exc:
        say(f"\nInventory Hub: NOT updated - {exc}")
        return False
    if target is None:
        say("\nInventory Hub: not connected, stock was not updated "
            f"(put the address from Inventory Hub > Settings in {CONFIG}).")
        return False

    say("")
    if not dry_run:
        _retry_pending(target, day, say)
    try:
        result = _post(target, "/api/ingest/daily", {"rows": rows, "dry_run": dry_run, "source": "Ops Hub daily"})
    except Unreachable as exc:
        if dry_run:
            say(f"Inventory Hub: could not reach {target.url} ({exc}).")
        else:
            _save_pending(day, rows)
            say(f"Inventory Hub: NOT updated - could not reach {target.url} ({exc}).\n"
                "  Is that computer awake and on the same Wi-Fi? Today's numbers are saved and will be sent "
                "automatically the next time you run this.")
        return False
    except Refused as exc:
        say(f"Inventory Hub: NOT updated - {_refused_text(exc)}")
        return False
    say(result.get("report_text", "").rstrip("\n") or "Inventory Hub: updated.")
    return True
