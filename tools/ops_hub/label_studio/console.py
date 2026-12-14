"""Small helpers that keep the command line tools from crashing on Windows consoles and locked files."""

from __future__ import annotations

import functools
import sys
from typing import Callable

PATH_LIMIT = 250   # Windows stops accepting paths at about 260 characters


def make_safe() -> None:
    """Never crash on a character the console cannot show (a cp1252 console has no arrows, ticks, ...)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def os_error_text(exc: OSError) -> str:
    where = f" {exc.filename}" if getattr(exc, "filename", None) else ""
    return (f"ERROR: could not read or write{where} ({exc.strerror or exc}). If that file is open in Excel or a PDF "
            "viewer, close it and run again. On Windows also keep folder paths short (the limit is about 260 characters).")


def friendly(main: Callable[..., int]) -> Callable[..., int]:
    """Turn a file-access failure into one readable line and exit code 2 instead of a traceback."""
    @functools.wraps(main)
    def wrapper(*args, **kwargs) -> int:
        try:
            return main(*args, **kwargs)
        except BrokenPipeError:
            raise
        except OSError as exc:
            print(os_error_text(exc), file=sys.stderr)
            return 2
    return wrapper


def too_long(path: object, windows: bool) -> bool:
    return windows and len(str(path)) > PATH_LIMIT
