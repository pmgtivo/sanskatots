"""Windows-related behaviour: file names, path rules, console safety, launcher logic.

These run on every platform, so the Windows rules are checked here on a Mac too.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import hub
from label_studio.catalog import ProductResolver, safe_name
from label_studio.console import friendly, make_safe, too_long
from label_studio.pipeline import Options, collect_pdfs, run, unique_path, RunError
from daily_orders.loader import discover, discover_pdfs

from tests import fixtures as fx
from tests.test_label_studio import CATALOG, NOW, silent


class TestFileNames(unittest.TestCase):
    def test_names_are_legal_on_windows(self):
        for bad in ('A/B', 'A\\B', 'What: is?', 'a*b"c<d>e|f'):
            name = safe_name(bad)
            self.assertFalse(set(name) & set('\\/:*?"<>|'), name)
        self.assertEqual(safe_name("Montessori Busy Book. "), "Montessori Busy Book")   # trailing dot/space illegal
        for reserved in ("CON", "nul", "Com1", "LPT9", "aux"):
            self.assertNotEqual(safe_name(reserved).upper(), reserved.upper())          # not a device name
        self.assertEqual(safe_name("Shlokas & Mantras Birthday Gift Pack (10)"), "Shlokas & Mantras Birthday Gift Pack (10)")

    def test_long_paths_are_refused_only_where_windows_needs_it(self):
        long_path = "C:\\" + "x" * 300
        self.assertTrue(too_long(long_path, windows=True))
        self.assertFalse(too_long(long_path, windows=False))
        self.assertFalse(too_long("C:\\Labels\\a.pdf", windows=True))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("label_studio.pipeline.os", types.SimpleNamespace(name="nt")):
            self.assertRaises(RunError, unique_path, Path(tmp) / ("d" * 240), "x" * 30 + ".pdf")
        with tempfile.TemporaryDirectory() as tmp:       # same path on macOS / Linux: no limit applied
            self.assertTrue(unique_path(Path(tmp) / ("d" * 240), "x" * 30 + ".pdf").name.endswith(".pdf"))


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pdf_discovery_ignores_letter_case_and_junk_files(self):
        for name in ("a.pdf", "B.PDF", "c.Pdf", "._a.pdf", "~$d.pdf", "notes.txt"):
            (self.dir / name).write_bytes(b"x")
        wanted = {"a.pdf", "B.PDF", "c.Pdf"}
        self.assertEqual({p.name for p in discover_pdfs([self.dir])}, wanted)
        self.assertEqual({p.name for p in collect_pdfs([self.dir], True)[0]}, wanted)

    def test_order_export_discovery_skips_mac_copy_artefacts(self):
        for name in ("orders.CSV", "._orders.csv", "~$x.xlsx"):
            (self.dir / name).write_bytes(b"x")
        self.assertEqual([p.name for p in discover([self.dir])], ["orders.CSV"])


class TestConsoleAndErrors(unittest.TestCase):
    def test_a_cp1252_console_does_not_crash_on_arrows(self):
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        with self.assertRaises(UnicodeEncodeError):
            console.write("a \u2192 b")
            console.flush()
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        with mock.patch("sys.stdout", console):
            make_safe()
            print("a \u2192 b \u00b7 c")
            console.flush()
        self.assertIn(b"a ? b \xb7 c", raw.getvalue())

    def test_locked_file_gives_one_readable_line_not_a_traceback(self):
        @friendly
        def locked() -> int:
            raise PermissionError(13, "Permission denied", "C:\\Labels\\daily_history.csv")

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(locked(), 2)
        self.assertIn("daily_history.csv", err.getvalue())
        self.assertIn("close it", err.getvalue())

        @friendly
        def piped() -> int:
            raise BrokenPipeError()
        self.assertRaises(BrokenPipeError, piped)


class TestCatalogueMissing(unittest.TestCase):
    def test_a_missing_catalogue_is_reported_instead_of_silently_treating_every_sku_as_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inp = tmp / "Labels"
            inp.mkdir()
            fx.write(inp / "m.pdf", lambda d: fx.meesho_page(d, sku="ST-MBB-01", order="111111111111111111_1"))
            missing = tmp / "nope" / "catalog.json"
            self.assertTrue(ProductResolver(missing, None).catalog_missing)
            res = run(Options(inputs=[inp], catalog=missing, names=tmp / "names.json", now=NOW), log=silent)
            self.assertTrue(any("product catalogue not found" in w for w in res.warnings), res.warnings)
            catalog = tmp / "catalog.json"
            catalog.write_text(json.dumps(CATALOG))
            self.assertFalse(ProductResolver(catalog, None).catalog_missing)


class TestLauncher(unittest.TestCase):
    def test_private_environment_python_path_per_platform(self):
        root = Path("C:/ops/.venv")
        self.assertEqual(hub.venv_python(root, windows=True).parts[-2:], ("Scripts", "python.exe"))
        self.assertEqual(hub.venv_python(root, windows=False).parts[-2:], ("bin", "python"))

    def test_trailing_backslash_inside_quotes_is_explained(self):
        # `labels "C:\My Labels\" --group product` reaches Python as one argument containing a quote
        broken = ['C:\\My Labels" --group product']
        self.assertIn("backslash", hub.quote_problem(broken, windows=True))
        self.assertIsNone(hub.quote_problem(["C:\\My Labels", "--group", "product"], windows=True))
        self.assertIsNone(hub.quote_problem(broken, windows=False))

    def test_the_launcher_runs_both_tools_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inp = tmp / "Labels"
            inp.mkdir()
            fx.write(inp / "Sub_Order_Labels_x.PDF", lambda d: fx.meesho_page(d, sku="ST-MBB-01", order="111111111111111111_1"))
            catalog = tmp / "catalog.json"
            catalog.write_text(json.dumps(CATALOG))
            out = tmp / "out folder"                       # a space in the path, as is common on Windows
            env = {"OPS_HUB_CHILD": "1"}
            with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                code = hub.main(["labels", str(inp), "-o", str(out), "--catalog", str(catalog), "--no-prompt"])
                daily = hub.main(["daily", str(inp), "--catalog", str(catalog), "--names", str(tmp / "n.json"),
                                  "--master", str(tmp / "none.json"), "--no-prompt"])
            self.assertEqual((code, daily), (0, 0))
            self.assertEqual(len(list(out.glob("labels_*_1-orders.pdf"))), 1)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hub.main(["bogus"]), 2)


if __name__ == "__main__":
    unittest.main()
