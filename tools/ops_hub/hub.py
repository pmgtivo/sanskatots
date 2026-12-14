"""One entry point for Windows, macOS and Linux.

    python hub.py setup                 create the private .venv and install the dependencies (first time only)
    python hub.py check                 verify that this computer can run the tools
    python hub.py tests                 run the automated tests
    python hub.py labels <folder> ...   Label Studio  (print-ready 4x6 labels)
    python hub.py daily  <folder> ...   Daily Orders  (what sold today)

On Windows the .bat files (labels.bat, daily.bat, hub.bat) call this. It builds and uses a private Python
environment in the .venv folder next to this file, so nothing is installed system-wide.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
MIN_PYTHON = (3, 9)
COMMANDS = ("labels", "daily", "setup", "check", "tests")
USAGE = __doc__


class SetupError(Exception):
    pass


def venv_python(venv: Path = VENV, windows: Optional[bool] = None) -> Path:
    windows = (os.name == "nt") if windows is None else windows
    return venv / ("Scripts/python.exe" if windows else "bin/python")


def in_private_env() -> bool:
    return os.environ.get("OPS_HUB_CHILD") == "1" or Path(sys.prefix).resolve() == VENV.resolve()


def has_dependencies(py: Path) -> bool:
    try:
        done = subprocess.run([str(py), "-c", "import pymupdf, openpyxl"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return done.returncode == 0


def ensure_env(force: bool = False) -> Path:
    py = venv_python()
    if not py.exists():
        import venv
        print(f"Creating the private Python environment in {VENV} ...", flush=True)
        try:
            venv.EnvBuilder(with_pip=True).create(VENV)
        except Exception as exc:
            raise SetupError(f"could not create the environment ({exc}). Delete the folder {VENV} and try again.")
    if force or not has_dependencies(py):
        print("Installing PyMuPDF and openpyxl (needs an internet connection, first time only) ...", flush=True)
        code = subprocess.call([str(py), "-m", "pip", "install", "--disable-pip-version-check",
                                "-r", str(REQUIREMENTS)])
        if code != 0:
            raise SetupError("the installation failed (see the messages above). Check the internet connection or "
                             f"proxy, delete the folder {VENV} if it looks broken, and run setup again.")
    return py


def quote_problem(args: List[str], windows: bool) -> Optional[str]:
    """`labels "C:\\My Labels\\"` reaches Python as `C:\\My Labels" ...` because a backslash before a quote escapes it."""
    if windows and any('"' in a for a in args):
        return ('a quote character ended up inside an argument. In Windows a quoted folder must not end with a '
                'backslash: write "C:\\My Labels" and not "C:\\My Labels\\".')
    return None


def check() -> int:
    import platform
    import tempfile

    problems = 0

    def show(ok: bool, text: str) -> None:
        nonlocal problems
        problems += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FAIL'}] {text}")

    print(f"Ops Hub self-check - {platform.system()} {platform.release()}, Python {platform.python_version()}")
    show(sys.version_info >= MIN_PYTHON, f"Python {platform.python_version()} (3.9 or newer is needed)")
    try:
        import pymupdf as fitz
        show(True, f"PyMuPDF {getattr(fitz, 'version', ('?',))[0]}")
    except Exception as exc:
        show(False, f"PyMuPDF is missing ({exc}) - run setup again")
        return 1
    try:
        import openpyxl
        show(True, f"openpyxl {openpyxl.__version__}")
    except Exception as exc:
        show(False, f"openpyxl is missing ({exc}) - run setup again")

    from label_studio.catalog import DEFAULT_CATALOG, ProductResolver
    resolver = ProductResolver()
    show(not resolver.catalog_missing,
         f"product catalogue {DEFAULT_CATALOG}" if not resolver.catalog_missing else
         f"product catalogue NOT FOUND at {DEFAULT_CATALOG} - keep tools\\pnl_studio next to tools\\ops_hub")
    try:
        from label_studio.note import check as lint_note, load_note
        lint_note(load_note(None))
        show(True, "Meesho note config is readable and follows the review-request rules")
    except Exception as exc:
        show(False, f"Meesho note config: {exc}")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "selfcheck.pdf"
            doc = fitz.open()
            doc.new_page(width=288, height=432).insert_text((20, 50), "Self check - Qty 2", fontname="helv", fontsize=12)
            doc.save(path)
            doc.close()
            back = fitz.open(path)
            ok = "Self check" in back[0].get_text() and back[0].get_pixmap(dpi=50).width > 0
            back.close()
        show(ok, "can write, read and render a PDF")
    except Exception as exc:
        show(False, f"could not write, read and render a PDF: {exc}")

    print("All good." if not problems else f"{problems} problem(s) found - see the FAIL lines above.")
    return 0 if not problems else 1


def run_tests() -> int:
    import unittest
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


def run_in_env(cmd: str, rest: List[str]) -> int:
    from label_studio.console import make_safe
    make_safe()
    if cmd in ("check", "setup"):
        code = check()
        if cmd == "setup" and code == 0:
            print("\nSetup finished. Next:  labels.bat <your Labels folder>   or   daily.bat <your Labels folder>")
        return code
    if cmd == "tests":
        return run_tests()
    if cmd == "labels":
        from label_studio.cli import main as tool
    else:
        from daily_orders.cli import main as tool
    return tool(rest)


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if sys.version_info < MIN_PYTHON:
        print(f"ERROR: Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed; this is "
              f"{sys.version_info[0]}.{sys.version_info[1]}.", file=sys.stderr)
        return 2
    if not argv or argv[0] not in COMMANDS:
        print(USAGE)
        return 2
    cmd, rest = argv[0], argv[1:]
    problem = quote_problem(rest, os.name == "nt")
    if problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2

    if in_private_env():
        return run_in_env(cmd, rest)
    try:
        py = ensure_env(force=(cmd == "setup"))
    except SetupError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    env = dict(os.environ, OPS_HUB_CHILD="1", PYTHONUTF8="1")
    return subprocess.call([str(py), str(Path(__file__).resolve()), *argv], env=env)


if __name__ == "__main__":
    sys.exit(main())
