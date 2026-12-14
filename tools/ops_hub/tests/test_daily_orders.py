"""Tests for the daily quantities report.  Run from tools/ops_hub:

    ../../.venv/bin/python -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from daily_orders.analysis import analyse
from daily_orders.cli import main as daily_main
from daily_orders.loader import clean_sku, load, parse_when
from daily_orders.render import markdown, write_outputs
from label_studio.catalog import ProductResolver
from label_studio.learn import find_new, review_new
from label_studio.models import Item, Unit

from tests import daily_fixtures as fx
from tests import fixtures as lfx

DAY = date(2026, 12, 14)
CATALOG = {"skus": {"ST-MBB-01": {"book": "Montessori Busy Book", "cost": 1},
                    "ST-AIOB-01": {"book": "All In One Busy Book", "cost": 1},
                    "AF-AMZ-1": {"book": "Montessori Busy Book", "cost": 1},
                    "ST-BGK-01": {"book": "Gita Book", "cost": 1}}}
MASTER = {"extra_books": ["3D Paper Toy Crafts"], "inactive": [], "listed_on": {}}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.orders = self.tmp / "Orders"
        self.orders.mkdir()
        self.catalog = self.tmp / "catalog.json"
        self.catalog.write_text(json.dumps(CATALOG))
        self.names = self.tmp / "names.json"

    def tearDown(self):
        self._tmp.cleanup()

    def resolver(self) -> ProductResolver:
        return ProductResolver(self.catalog, self.names)

    def report(self, day: date = DAY):
        loaded = load([self.orders])
        return analyse(loaded, self.resolver(), day, MASTER), loaded

    def standard_files(self):
        fx.meesho_csv(self.orders / "meesho.csv", [
            ("m1", "2026-12-14", "ST-MBB-01", 1, "DELIVERED"),
            ("m2", "2026-12-14", "ST-MBB-01", 2, "SHIPPED"),
            ("m3", "2026-12-14", "ST-MBB-01", 1, "CANCELLED"),
            ("m4", "2026-12-14", "HL01", 1, "READY_TO_SHIP"),
            ("m5", "2026-12-15", "ST-MBB-01", 1, "PENDING"),     # tomorrow: makes the export cover the day
            ("m0", "2026-12-13", "ST-AIOB-01", 1, "DELIVERED"),
        ])
        fx.flipkart_xlsx(self.orders / "flipkart.xlsx", [
            ("1001", "2026-12-14 10:00:00", '"SKU:ST-AIOB-01"', 3, "APPROVED"),
            ("1002", "2026-12-15 09:00:00", '"SKU:ST-MBB-01"', 1, "APPROVED"),
        ])
        fx.amazon_tsv(self.orders / "amazon.txt", [
            ("405-1", "2026-12-13T19:00:00+00:00", "AF-AMZ-1", 1, "Shipped"),    # 00:30 IST on the 14th
            ("405-2", "2026-12-14T18:00:00+00:00", "AF-AMZ-1", 1, "Shipped"),    # 23:30 IST on the 14th
            ("405-3", "2026-12-14T18:45:00+00:00", "AF-AMZ-1", 1, "Shipped"),    # 00:15 IST on the 15th
        ])


class TestLoader(Base):
    def test_helpers(self):
        self.assertEqual(clean_sku('"SKU:ST-MBB-01"'), "ST-MBB-01")
        self.assertEqual(clean_sku('="HL01"'), "HL01")
        self.assertEqual(parse_when("2026-12-13T19:00:00+00:00"), datetime(2026, 12, 14, 0, 30))
        self.assertEqual(parse_when("2026-12-14T18:45:00", utc=True), datetime(2026, 12, 15, 0, 15))
        self.assertEqual(parse_when("2026-12-14"), datetime(2026, 12, 14))
        self.assertIsNone(parse_when("not a date"))

    def test_platforms_are_recognised_by_columns_not_names(self):
        self.standard_files()
        (self.orders / "meesho.csv").rename(self.orders / "whatever.csv")
        (self.orders / "notes.csv").write_text("a,b,c,d\n1,2,3,4\n")
        loaded = load([self.orders])
        self.assertEqual({p for p, c in loaded.coverage.items() if c.files}, {"amazon", "flipkart", "meesho"})
        self.assertEqual(loaded.ignored, ["notes.csv"])
        self.assertEqual(loaded.coverage["flipkart"].rows, 2)

    def test_amazon_times_are_converted_to_ist(self):
        self.standard_files()
        loaded = load([self.orders])
        days = {ln.order_id: ln.day for ln in loaded.lines if ln.platform == "amazon"}
        self.assertEqual(days, {"405-1": DAY, "405-2": DAY, "405-3": date(2026, 12, 15)})

    def test_duplicates_across_files_keep_the_newer_status(self):
        import os
        old = fx.meesho_csv(self.orders / "old.csv", [("m1", "2026-12-14", "ST-MBB-01", 1, "READY_TO_SHIP")])
        new = fx.meesho_csv(self.orders / "new.csv", [("m1", "2026-12-14", "ST-MBB-01", 1, "CANCELLED")])
        os.utime(old, (1_700_000_000, 1_700_000_000))
        os.utime(new, (1_800_000_000, 1_800_000_000))
        loaded = load([self.orders])
        self.assertEqual(len(loaded.lines), 1)
        self.assertEqual(loaded.duplicates, 1)
        self.assertTrue(loaded.lines[0].cancelled)


class TestAnalysis(Base):
    def test_counts_cancellations_ist_days_and_flipkart_skus(self):
        self.standard_files()
        rep, _ = self.report()
        mb = next(b for b in rep.books if b.name == "Montessori Busy Book")
        self.assertEqual((mb.total.ordered, mb.total.cancelled, mb.total.net), (6, 1, 5))   # Meesho 1+2+1(cancelled), Amazon 1+1
        self.assertEqual(mb.by_platform["meesho"].net, 3)
        self.assertEqual(mb.by_platform["amazon"].net, 2)    # 00:30 and 23:30 IST on the 14th, not the 15th
        self.assertEqual(mb.by_platform["flipkart"].net, 0)
        aio = next(b for b in rep.books if b.name == "All In One Busy Book")
        self.assertEqual(aio.by_platform["flipkart"].net, 3)  # '"SKU:ST-AIOB-01"' recognised
        self.assertEqual(aio.total.mix["3"], 1)
        self.assertEqual(mb.total.mix, {"1": 3, "2": 1, "3": 0, "4+": 0})  # orders: m1=1, m2=2, two Amazon orders of 1

    def test_totals_reconcile(self):
        self.standard_files()
        rep, _ = self.report()
        self.assertEqual(rep.units_read, rep.units_counted)
        by_book = sum(b.total.net for b in rep.books) + sum(r.total.net for r in rep.unmapped)
        by_platform = sum(c.net for c in rep.platform_totals.values())
        self.assertEqual((rep.totals.net, by_book, by_platform), (9, 9, 9))   # Montessori 5 + All In One 3 + HL01 1
        self.assertEqual(sum(rep.distribution.values()), rep.totals.orders)
        for b in rep.books:                         # a product's platform columns add up to its total
            self.assertEqual(sum(c.net for c in b.by_platform.values()), b.total.net)

    def test_every_product_appears_including_zero_sold_and_extra_books(self):
        self.standard_files()
        rep, _ = self.report()
        names = {b.name for b in rep.books}
        self.assertEqual(names, {"Montessori Busy Book", "All In One Busy Book", "Gita Book", "3D Paper Toy Crafts"})
        zero = {b.name for b in rep.zero_books}
        self.assertEqual(zero, {"Gita Book", "3D Paper Toy Crafts"})
        self.assertIn("3D Paper Toy Crafts", markdown(rep, datetime(2026, 12, 14, 21, 0)))
        sku_rows = [(b.name, s.sku) for b in rep.books for s in b.skus]
        self.assertIn(("Gita Book", "ST-BGK-01"), sku_rows)              # zero SKUs are listed too

    def test_unmapped_sku_has_its_own_row_and_totals_still_match(self):
        self.standard_files()
        rep, _ = self.report()
        self.assertEqual([(r.name, r.total.net) for r in rep.unmapped], [("Unmapped: HL01", 1)])
        self.assertTrue(any("not in the product list" in w for w in rep.warnings))

    def test_no_data_is_not_zero(self):
        fx.meesho_csv(self.orders / "meesho.csv", [("m1", "2026-12-14", "ST-MBB-01", 1, "DELIVERED"),
                                                   ("m2", "2026-12-15", "ST-MBB-01", 1, "DELIVERED")])
        fx.flipkart_xlsx(self.orders / "flipkart.xlsx", [("1001", "2026-12-10 10:00:00", '"SKU:ST-MBB-01"', 1, "APPROVED")])
        rep, _ = self.report()
        self.assertEqual(rep.platforms["meesho"].state, "ok")
        self.assertEqual(rep.platforms["flipkart"].state, "no_data")      # its export ends before the day
        self.assertEqual(rep.platforms["amazon"].state, "no_data")        # no file at all
        md = markdown(rep, datetime(2026, 12, 14, 21, 0))
        self.assertIn("no data", md)
        self.assertIn("NO DATA", md)
        mb = next(b for b in rep.books if b.name == "Montessori Busy Book")
        row = [l for l in md.splitlines() if l.startswith("| Montessori Busy Book |") and "**" in l][0]
        self.assertIn("no data", row)
        self.assertTrue(any("Flipkart: NO DATA" in w for w in rep.warnings))

    def test_export_taken_before_the_day_ended_is_marked_partial(self):
        import os
        path = fx.meesho_csv(self.orders / "meesho.csv", [("m1", "2026-12-14", "ST-MBB-01", 1, "DELIVERED")])
        stamp = datetime(2026, 12, 14, 15, 0).timestamp()
        os.utime(path, (stamp, stamp))
        rep, _ = self.report()
        self.assertEqual(rep.platforms["meesho"].state, "partial")
        self.assertTrue(any("may be missing" in w for w in rep.warnings))

    def test_amazon_without_status_column_is_flagged(self):
        fx.amazon_tsv(self.orders / "a.txt", [("405-1", "2026-12-14T05:00:00+00:00", "AF-AMZ-1", 1, ""),
                                              ("405-2", "2026-12-15T05:00:00+00:00", "AF-AMZ-1", 1, "")], with_status=False)
        rep, _ = self.report()
        self.assertTrue(any("no status column" in w for w in rep.warnings))
        self.assertEqual(next(b for b in rep.books if b.name == "Montessori Busy Book").by_platform["amazon"].net, 1)

    def test_stopped_selling_alert_and_last_sold(self):
        rows = [(f"m{d}", f"2026-12-{d:02d}", "ST-BGK-01", 2, "DELIVERED") for d in range(1, 10)]   # 18 units, sold until the 9th
        rows += [(f"x{d}", f"2026-12-{d:02d}", "ST-MBB-01", 1, "DELIVERED") for d in range(1, 16)]
        fx.meesho_csv(self.orders / "m.csv", rows)
        rep, _ = self.report()
        gita = next(b for b in rep.books if b.name == "Gita Book")
        self.assertEqual(gita.last_sold, date(2026, 12, 9))
        self.assertTrue(any(a.startswith("Stopped selling: Gita Book") for a in rep.alerts))

    def test_no_money_anywhere(self):
        self.standard_files()
        rep, loaded = self.report()
        out = markdown(rep, datetime(2026, 12, 14, 21, 0)).lower()
        for word in ("₹", "rs.", "profit:", "revenue", "cogs", "commission"):
            self.assertNotIn(word, out)


class TestDailyFromLabels(Base):
    """The daily report can be built straight from the label PDFs in a Labels folder."""

    def make_labels(self):
        from label_studio.pipeline import RunError  # noqa: F401  (kept for readability of failures)

        def meesho(doc):
            lfx.meesho_page(doc, sku="ST-MBB-01", order="111111111111111111_1")
            lfx.meesho_page(doc, sku="ST-MBB-01", order="222222222222222222_1")
            lfx.meesho_page(doc, sku="HL01", order="333333333333333333_1", title="Pack of 100 pairs | Velcro Dots")
        lfx.write(self.orders / "Sub_Order_Labels_x.pdf", meesho)
        lfx.write(self.orders / "invoice_labels_1.pdf", lambda d: lfx.flipkart_page(
            d, sku="ST-AIOB-01", qty=3, order="OD100000000000000001", title="All In One Busy Book"))
        lfx.write(self.orders / "amazon order.pdf", lambda d: lfx.amazon_pair(
            d, items=[("Gita Book", "ST-BGK-01", 2)]))

    def test_labels_folder_is_counted_as_the_days_batch(self):
        self.make_labels()
        loaded = load([self.orders], day=DAY)
        rep = analyse(loaded, self.resolver(), DAY, MASTER)
        net = {b.name: b.total.net for b in rep.books}
        self.assertEqual((net["Montessori Busy Book"], net["All In One Busy Book"], net["Gita Book"]), (2, 3, 2))
        self.assertEqual([(r.name, r.total.net) for r in rep.unmapped], [("Unmapped: HL01", 1)])
        self.assertEqual(rep.totals.net, 8)
        self.assertEqual({p: s.state for p, s in rep.platforms.items()},
                         {"amazon": "ok", "flipkart": "ok", "meesho": "ok"})
        self.assertTrue(any("label batch" in n for n in rep.notes))
        self.assertFalse(any("status" in w for w in rep.warnings))           # no 'unknown status LABEL' / 'no status column'
        self.assertEqual(rep.units_read, rep.units_counted)
        # the Flipkart label shows qty 3, so its quantity mix has an order of 3
        aio = next(b for b in rep.books if b.name == "All In One Busy Book")
        self.assertEqual(aio.total.mix["3"], 1)
        self.assertEqual({b.name for b in rep.zero_books}, {"3D Paper Toy Crafts"})

    def test_order_dates_on_the_labels_are_reported_and_optionally_used(self):
        self.make_labels()
        batch = load([self.orders], day=DAY)
        self.assertEqual(batch.coverage["flipkart"].label_dates, (date(2026, 12, 13), date(2026, 12, 13)))
        self.assertTrue(any("order dates printed on the labels: 2026-12-13" in n for n in batch.notes))
        by_date = load([self.orders], day=DAY, by_order_date=True)
        days = {(ln.platform, ln.day) for ln in by_date.lines}
        self.assertIn(("flipkart", date(2026, 12, 13)), days)                 # Flipkart label was for the 13th
        self.assertIn(("meesho", DAY), days)
        rep = analyse(by_date, self.resolver(), DAY, MASTER)
        self.assertEqual(rep.platforms["flipkart"].state, "no_data")          # nothing labelled for the 14th on Flipkart
        self.assertEqual(rep.totals.net, 3 + 2)                               # Meesho 3 + Amazon 2

    def test_an_order_export_wins_over_labels_for_the_same_platform(self):
        self.make_labels()
        fx.meesho_csv(self.orders / "meesho.csv", [("m1", "2026-12-14", "ST-MBB-01", 1, "DELIVERED"),
                                                   ("m2", "2026-12-15", "ST-MBB-01", 1, "DELIVERED")])
        loaded = load([self.orders], day=DAY)
        rep = analyse(loaded, self.resolver(), DAY, MASTER)
        self.assertEqual(rep.platform_totals["meesho"].net, 1)                # from the export, not the 3 Meesho labels
        self.assertFalse(rep.platforms["meesho"].labels)
        self.assertTrue(rep.platforms["flipkart"].labels)                     # the others still come from labels
        self.assertTrue(any("ignored because an order export for Meesho" in n for n in rep.notes))

    def test_label_studios_own_output_is_not_counted_twice(self):
        from label_studio.pipeline import Options, run as run_labels
        self.make_labels()
        run_labels(Options(inputs=[self.orders], catalog=self.catalog, names=self.names,
                           now=datetime(2026, 12, 14, 21, 0)), log=lambda s: None)
        loaded = load([self.orders], day=DAY)
        self.assertEqual(len(loaded.lines), 3 + 1 + 1)
        self.assertTrue(any("earlier output file" in n for n in loaded.notes))
        self.assertEqual(loaded.ignored, [])

    def test_history_gives_month_to_date_and_last_sold_for_the_next_day(self):
        self.make_labels()
        import contextlib
        import io
        out = self.tmp / "reports"
        base = [str(self.orders), "--catalog", str(self.catalog), "--names", str(self.names),
                "--master", str(self.tmp / "none.json"), "--no-prompt", "--history", "-o", str(out)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(daily_main(base + ["--date", "2026-12-13"]), 0)
            self.assertEqual(daily_main(base + ["--date", "2026-12-14"]), 0)
        from daily_orders.history import read_history
        hist = read_history(out / "daily_history.csv", DAY)
        self.assertTrue(hist and all(h.day == date(2026, 12, 13) for h in hist))
        loaded = load([self.orders], day=DAY)
        rep = analyse(loaded, self.resolver(), DAY, MASTER, hist)
        mb = next(b for b in rep.books if b.name == "Montessori Busy Book")
        self.assertEqual((mb.total.net, mb.last_sold), (2, DAY))
        self.assertEqual(rep.month_to_date, 16)                                # 8 on the 13th + 8 today
        self.assertEqual(rep.totals.net, 8)                                    # history never leaks into the day itself
        self.assertTrue(any("daily_history.csv" in n for n in rep.notes))

    def test_label_only_run_does_not_invent_history(self):
        self.make_labels()
        loaded = load([self.orders], day=DAY)
        rep = analyse(loaded, self.resolver(), DAY, MASTER)
        self.assertFalse(rep.has_earlier)
        self.assertIsNone(rep.month_to_date)
        text = markdown(rep, datetime(2026, 12, 14, 21, 0))
        self.assertNotIn("Month to date", text)
        self.assertNotIn("never", text)                                        # unknown, not "never sold"
        self.assertNotIn("vs yesterday", text)
        self.assertNotIn("7 days", text)

    def test_cli_on_a_labels_folder_and_on_unrecognised_pdfs(self):
        import contextlib
        import io
        self.make_labels()
        args = [str(self.orders), "--date", "2026-12-14", "--catalog", str(self.catalog), "--names", str(self.names),
                "--master", str(self.tmp / "none.json"), "--no-prompt"]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(daily_main(args), 0)                              # the command that used to fail
        self.assertIn("Net units 8", buf.getvalue())
        self.assertEqual([p.name for p in self.orders.glob("daily_*")], [])    # nothing is saved unless asked
        empty = self.tmp / "other"
        empty.mkdir()
        lfx.write(empty / "blank.pdf", lambda d: d.new_page())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(daily_main([str(empty), "--no-prompt"]), 2)
        self.assertIn("nothing to report", err.getvalue())
        self.assertIn("blank.pdf", err.getvalue())


class TestLearningInDaily(Base):
    def test_new_sku_is_found_and_saved_after_approval(self):
        self.standard_files()
        loaded = load([self.orders])
        res = self.resolver()
        units = [Unit(ln.platform, Path(ln.source), 0, items=[Item(ln.sku, ln.title, ln.qty)]) for ln in loaded.lines]
        new = find_new(units, res)
        self.assertEqual([n.sku for n in new], ["HL01"])
        answers = iter(["e", "Velcro Dots"])
        added = review_new(new, res, lambda prompt: next(answers), lambda s: None, noun="order")
        self.assertEqual(added, [("HL01", "Velcro Dots")])
        rep = analyse(loaded, ProductResolver(self.catalog, self.names), DAY, MASTER)
        self.assertEqual(rep.unmapped, [])
        self.assertEqual(next(b for b in rep.books if b.name == "Velcro Dots").total.net, 1)


class TestOutputs(Base):
    def test_files_history_and_rerun(self):
        self.standard_files()
        rep, loaded = self.report()
        files = write_outputs(rep, loaded, self.orders, self.resolver(), datetime(2026, 12, 14, 21, 0, 5))
        self.assertEqual({f.name for f in files}, {"daily_orders_2026-12-14_210005.md",
                                                   "daily_quantities_2026-12-14_210005.csv",
                                                   "daily_order_lines_2026-12-14_210005.csv", "daily_history.csv"})
        with (self.orders / "daily_quantities_2026-12-14_210005.csv").open() as fh:
            rows = list(csv.DictReader(fh))
        gita = [r for r in rows if r["product"] == "Gita Book"]
        self.assertTrue(gita and all(r["net_units"] == "0" and r["data"] in ("yes", "partial") for r in gita))
        self.assertEqual({r["data"] for r in rows}, {"yes"})     # every platform's export covers the day
        # a second run the same day writes NEW time-stamped files (nothing overwritten) ...
        later = write_outputs(rep, loaded, self.orders, self.resolver(), datetime(2026, 12, 14, 22, 30, 41))
        self.assertEqual({f.name for f in later} - {"daily_history.csv"},
                         {"daily_orders_2026-12-14_223041.md", "daily_quantities_2026-12-14_223041.csv",
                          "daily_order_lines_2026-12-14_223041.csv"})
        self.assertTrue((self.orders / "daily_orders_2026-12-14_210005.md").is_file())
        # ... while the cumulative history replaces that day's rows instead of duplicating them
        with (self.orders / "daily_history.csv").open() as fh:
            hist = list(csv.DictReader(fh))
        self.assertEqual(len(hist), len(rows))
        # our own CSV/markdown outputs are never read back as order exports
        again = load([self.orders])
        self.assertEqual(again.ignored, [])
        self.assertEqual(len(again.lines), len(loaded.lines))

    def test_cli_saves_only_what_is_asked_for(self):
        self.standard_files()
        args = [str(self.orders), "--date", "2026-12-14", "--catalog", str(self.catalog), "--names", str(self.names),
                "--master", str(self.tmp / "none.json"), "--no-prompt"]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            md_dir, csv_dir, hist_dir = self.tmp / "md", self.tmp / "csv", self.tmp / "hist"
            self.assertEqual(daily_main(args + ["--md", "-o", str(md_dir)]), 0)
            self.assertEqual(daily_main(args + ["--csv", "-o", str(csv_dir)]), 0)
            self.assertEqual(daily_main(args + ["--history", "-o", str(hist_dir)]), 0)
            self.assertEqual(daily_main(args + ["--md"]), 0)                    # default folder: the orders folder
        self.assertEqual([p.name[:13] for p in md_dir.iterdir()], ["daily_orders_"])
        self.assertEqual(sorted(p.name[:16] for p in csv_dir.iterdir()), ["daily_order_line", "daily_quantities"])
        self.assertEqual([p.name for p in hist_dir.iterdir()], ["daily_history.csv"])
        self.assertEqual(len(list(self.orders.glob("daily_orders_2026-12-14_*.md"))), 1)
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            nothing = self.tmp / "none"
            self.assertEqual(daily_main(args + ["-o", str(nothing)]), 0)
        self.assertFalse(nothing.exists())                                      # -o alone creates nothing
        self.assertIn("-o has no effect", err.getvalue())

    def test_cli_default_output_dir_and_created_output_dir(self):
        self.standard_files()
        args = [str(self.orders), "--date", "2026-12-14", "--catalog", str(self.catalog), "--names", str(self.names),
                "--master", str(self.tmp / "none.json"), "--no-prompt", "--md"]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(daily_main(args), 0)
            self.assertEqual(len(list(self.orders.glob("daily_orders_2026-12-14_*.md"))), 1)
            target = self.tmp / "a" / "b"
            self.assertEqual(daily_main(args + ["-o", str(target)]), 0)
            self.assertEqual(len(list(target.glob("daily_orders_2026-12-14_*.md"))), 1)

    def test_cli_errors(self):
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(daily_main([str(self.tmp / "missing")]), 2)
            (self.orders / "x.csv").write_text("a,b,c,d\n1,2,3,4\n")
            self.assertEqual(daily_main([str(self.orders), "--no-prompt"]), 2)


if __name__ == "__main__":
    unittest.main()
