"""Network access: the optional access key, and the addresses other devices can use.

The key is OFF by default: anyone who can reach the server (this computer, and your Wi-Fi when it listens on the
network) can use it. Set INVENTORY_AUTH=1 to require the key, either as the password of the browser's sign-in box
or in an `X-API-Key` header. The key itself is always created, so switching this on later needs nothing else.
"""

from __future__ import annotations

import base64
import hmac
import os
import secrets
import socket
import subprocess
import sys
import time
from typing import Dict, List, Mapping, Optional

from .db import DATA_DIR, AppError

HOST = os.environ.get("INVENTORY_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("INVENTORY_PORT", "8778") or 8778)
KEY_FILE = DATA_DIR / "access_key"
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alike characters, easy to type
MIN_KEY_LENGTH = 8
MAX_FAILURES, FAILURE_WINDOW = 8, 300  # wrong keys per client address before it is paused for 5 minutes

_failures: Dict[str, List[float]] = {}


def listens_on_network() -> bool:
    return HOST not in ("127.0.0.1", "localhost", "::1")


def auth_enabled() -> bool:
    return os.environ.get("INVENTORY_AUTH", "0").strip() == "1"


def get_key() -> str:
    """The access key, created on first use and kept in data/access_key (readable only by you)."""
    if KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
        if key:
            return key
    return _write_key("-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3)))


def _write_key(key: str) -> str:
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(key + "\n", encoding="utf-8")
    try:
        KEY_FILE.chmod(0o600)
    except OSError:
        pass
    return key


def set_key(new_key: Optional[str]) -> str:
    """Use `new_key`, or generate a fresh one when it is empty."""
    if not new_key:
        KEY_FILE.unlink(missing_ok=True)
        return get_key()
    key = new_key.strip()
    if len(key) < MIN_KEY_LENGTH or any(c.isspace() for c in key):
        raise AppError(f"The access key needs at least {MIN_KEY_LENGTH} characters and no spaces")
    return _write_key(key)


def _supplied(headers: Mapping[str, str]) -> Optional[str]:
    key = headers.get("x-api-key")
    if key:
        return key.strip()
    auth = headers.get("authorization", "")
    if auth.lower().startswith("basic "):
        try:
            return base64.b64decode(auth[6:]).decode("utf-8").partition(":")[2]
        except (ValueError, UnicodeDecodeError):
            return ""
    return None


def check(headers: Mapping[str, str], client: str) -> str:
    """'ok', 'missing' (ask the browser to sign in), 'wrong' or 'blocked'."""
    now = time.time()
    recent = [t for t in _failures.get(client, []) if now - t < FAILURE_WINDOW]
    if len(recent) >= MAX_FAILURES:
        _failures[client] = recent
        return "blocked"
    supplied = _supplied(headers)
    if supplied is None:
        return "missing"
    if hmac.compare_digest(supplied.encode("utf-8"), get_key().encode("utf-8")):
        _failures.pop(client, None)
        return "ok"
    _failures[client] = recent + [now]
    return "wrong"


def lan_ip() -> Optional[str]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # nothing is sent; this only asks the OS which address it would use
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def bonjour_name() -> Optional[str]:
    """The name other computers on the same Wi-Fi can use, e.g. prashanths-macbook.local (macOS)."""
    name = None
    if sys.platform == "darwin":
        try:
            name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True,
                                  timeout=3).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            name = None
    if not name:
        name = socket.gethostname().split(".")[0] or None
    return f"{name}.local" if name else None


def network_info() -> Dict[str, object]:
    if not listens_on_network():
        return {"lan": False, "auth": auth_enabled(), "port": PORT, "urls": [f"http://127.0.0.1:{PORT}"]}
    urls = []
    for host in (bonjour_name(), lan_ip()):
        if host:
            urls.append(f"http://{host}:{PORT}")
    return {"lan": True, "auth": auth_enabled(), "port": PORT, "urls": urls or [f"http://127.0.0.1:{PORT}"]}
