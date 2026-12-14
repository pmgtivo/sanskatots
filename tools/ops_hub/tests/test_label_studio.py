"""Tests for Label Studio.  Run from tools/ops_hub:

    ../../.venv/bin/python -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import List

import pymupdf as fitz

from label_studio.catalog import ProductResolver
from label_studio.geometry import label_clip
from label_studio.learn import derive_name, find_new, match_existing, review_new
from label_studio.models import MARKER
from label_studio.note import NoteError, NoteRenderer, NoteSpec, BUILTIN, check, lint, load_note
from label_studio.pipeline import Options, RunError, run
from label_studio.scan import classify_page, split_units

from tests import fixtures as fx

NOW = datetime(2026, 12, 14, 21, 0, 0)
CATALOG = {"skus": {"ST-MBB-01": {"book": "Montessori Busy Book", "cost": 1},
                    "ST-BGFK-01": {"book": "BhagavadGita Busy Book", "cost": 1},
                    "ST-AIOB-01": {"book": "All In One Busy Book", "cost": 1}}}


def silent(_msg: str) -> None:
    pass


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.inp = self.tmp / "Labels"
        self.inp.mkdir()
        self.catalog = self.tmp / "catalog.json"
        self.catalog.write_text(json.dumps(CATALOG))
        self.names = self.tmp / "product_names.json"
        self.note_file = self.tmp / "note.txt"

    def tearDown(self):
        self._tmp.cleanup()

    def opts(self, **kw) -> Options:
        base = dict(inputs=[self.inp], catalog=self.catalog, names=self.names, now=NOW)
        base.update(kw)
        return Options(**base)

    def mixed_inputs(self):
        """4 Meesho (2 Montessori, 1 unknown HL01, 1 duplicate), 2 Flipkart, 1 Amazon (qty 2)."""
        def meesho(doc):
            fx.meesho_page(doc, sku="ST-MBB-01", order="111111111111111111_1")
            fx.meesho_page(doc, sku="ST-MBB-01", order="222222222222222222_1")
            fx.meesho_page(doc, sku="HL01", order="333333333333333333_1", title="Pack of 100 pairs | Self-Adhesive Hook and Loop Velcro Dots, 13 mm")
            fx.meesho_page(doc, sku="ST-MBB-01", order="111111111111111111_1")  # duplicate
        fx.write(self.inp / "Sub_Order_Labels_x.pdf", meesho)

        def flipkart(doc):
            fx.flipkart_page(doc, sku="ST-MBB-01", order="OD100000000000000001")
            fx.flipkart_page(doc, sku="ST-AIOB-01", order="OD100000000000000002", qty=3, title="All In One Busy Book")
        fx.write(self.inp / "invoice_labels_1.pdf", flipkart)
        fx.write(self.inp / "amazon order.pdf", lambda d: fx.amazon_pair(d))


class TestScan(Base):
    def test_classification_and_extraction(self):
        self.mixed_inputs()
        doc = fitz.open(self.inp / "Sub_Order_Labels_x.pdf")
        self.assertEqual(classify_page(doc[0]), "meesho")
        units, warns = split_units(doc, self.inp / "Sub_Order_Labels_x.pdf")
        self.assertEqual(warns, [])
        self.assertEqual([u.items[0].sku for u in units], ["ST-MBB-01", "ST-MBB-01", "HL01", "ST-MBB-01"])
        self.assertEqual(units[0].order_id, "111111111111111111_1")
        self.assertEqual(units[0].courier, "Delhivery")
        self.assertEqual(units[0].pay_mode, "Prepaid")

        fk, _ = split_units(fitz.open(self.inp / "invoice_labels_1.pdf"), self.inp / "invoice_labels_1.pdf")
        self.assertEqual([(u.platform, u.items[0].sku, u.items[0].qty) for u in fk],
                         [("flipkart", "ST-MBB-01", 1), ("flipkart", "ST-AIOB-01", 3)])
        self.assertEqual(fk[0].order_id, "OD100000000000000001")

        am, _ = split_units(fitz.open(self.inp / "amazon order.pdf"), self.inp / "amazon order.pdf")
        self.assertEqual(len(am), 1)
        self.assertEqual((am[0].platform, am[0].items[0].sku, am[0].items[0].qty), ("amazon", "ST-BGFK-01", 2))
        self.assertEqual(am[0].order_id, "405-9759329-6180308")

    def test_orphan_invoice_page_is_reported(self):
        fx.write(self.inp / "a.pdf", lambda d: (fx.amazon_pair(d), d.delete_page(0)))
        units, warns = split_units(fitz.open(self.inp / "a.pdf"), self.inp / "a.pdf")
        self.assertEqual(units, [])
        self.assertTrue(any("without a label" in w for w in warns))


class TestMeesho(Base):
    A4_BOTTOM = 609.0  # lowest content on the A4 fixture

    def test_a4_sheet_is_scaled_whole_to_4x6_with_note_below(self):
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_page(d))
        res = run(self.opts(), log=silent)
        out = fitz.open(res.files[0])
        self.assertEqual(len(out), 1)
        page = out[0]
        self.assertEqual((round(page.rect.width), round(page.rect.height)), (288, 432))
        text = page.get_text()
        self.assertIn("Montessori Busy Book", text)        # nothing trimmed: the invoice and product name are kept
        self.assertIn("TAX INVOICE", text)
        self.assertIn("Thank you for your purchase!", text)
        blocks = page.get_text("blocks")
        note_top = min(b[1] for b in blocks if "Thank you" in b[4])
        original_bottom = max(b[3] for b in blocks if b[1] < note_top - 1)
        self.assertGreater(note_top, original_bottom)        # the note sits strictly below the original content
        self.assertTrue(res.placed[0].result.note_applied)
        self.assertEqual(res.warnings, [])

    def test_native_4x6_label_is_kept_exactly_and_note_added_below(self):
        src_path = fx.write(self.inp / "m.pdf", lambda d: fx.meesho_4x6(d))
        res = run(self.opts(), log=silent)
        page, src = fitz.open(res.files[0])[0], fitz.open(src_path)[0]
        self.assertEqual((round(page.rect.width), round(page.rect.height)), (288, 432))
        clip = fitz.Rect(0, 0, 288, 170)                     # the original content area
        self.assertEqual(src.get_pixmap(clip=clip, dpi=144).samples, page.get_pixmap(clip=clip, dpi=144).samples)
        self.assertIn("Thank you for your purchase!", page.get_text())
        note_top = min(b[1] for b in page.get_text("blocks") if "Thank you" in b[4])
        self.assertGreater(note_top, 165)
        self.assertTrue(res.placed[0].result.note_applied)

    def test_no_empty_space_leaves_label_untouched_and_warns(self):
        src_path = fx.write(self.inp / "m.pdf", lambda d: fx.meesho_4x6(d, content_bottom=426))
        res = run(self.opts(), log=silent)
        page, src = fitz.open(res.files[0])[0], fitz.open(src_path)[0]
        self.assertNotIn("Thank you", page.get_text())
        self.assertEqual(src.get_pixmap(dpi=144).samples, page.get_pixmap(dpi=144).samples)
        self.assertFalse(res.placed[0].result.note_applied)
        self.assertTrue(any("blank space" in w for w in res.warnings))

    def test_a4_sheet_without_room_is_still_converted_but_gets_no_note(self):
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_page(d, content_bottom=835))
        res = run(self.opts(), log=silent)
        page = fitz.open(res.files[0])[0]
        self.assertEqual((round(page.rect.width), round(page.rect.height)), (288, 432))
        self.assertNotIn("Thank you", page.get_text())
        self.assertTrue(any("blank space" in w for w in res.warnings))

    def test_extraction_works_on_native_4x6(self):
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_4x6(d, sku="HL01", qty=2))
        units, _ = split_units(fitz.open(self.inp / "m.pdf"), self.inp / "m.pdf")
        self.assertEqual((units[0].platform, units[0].items[0].sku, units[0].items[0].qty),
                         ("meesho", "HL01", 2))
        self.assertEqual(units[0].order_id, "364005504658431865_1")

    def test_no_note_flag(self):
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_page(d))
        res = run(self.opts(no_note=True), log=silent)
        self.assertNotIn("Thank you", fitz.open(res.files[0])[0].get_text())

    # --- the card must never disturb a single line of the existing label --------------------------
    def assert_card_touches_nothing(self, build, expect_card: bool = True):
        """Render the label with and without the card: every row above the card must be identical and no
        original ink may be at or below the card's first row (outlines and hairlines included)."""
        fx.write(self.inp / "m.pdf", build)
        with_card = run(self.opts(output_dir=self.tmp / "with"), log=silent)
        without = run(self.opts(output_dir=self.tmp / "without", no_note=True), log=silent)
        a, b = fitz.open(with_card.files[0])[0], fitz.open(without.files[0])[0]
        self.assertEqual(with_card.placed[0].result.note_applied, expect_card)
        z = 3
        pa = a.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY)
        pb = b.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY)
        w, h = pa.width, pa.height
        changed = [y for y in range(h) if pa.samples[y * w:(y + 1) * w] != pb.samples[y * w:(y + 1) * w]]
        if not expect_card:
            self.assertEqual(changed, [])                    # the label is byte-for-byte what it would have been
            return
        top = min(changed)
        ink = [y for y in range(h) if min(pb.samples[y * w:(y + 1) * w]) < 250]
        self.assertTrue(all(y < top for y in ink), "original ink at or below the card")
        self.assertGreaterEqual((top - max(ink)) / z, 6)     # clear space between the label and the card

    def test_card_clears_a_hairline_outline_below_the_text(self):
        self.assert_card_touches_nothing(lambda d: fx.meesho_page(d, rule_y=690))

    def test_card_clears_a_taller_multi_quantity_label(self):
        self.assert_card_touches_nothing(lambda d: fx.meesho_page(d, qty=3, content_bottom=700, rule_y=706))

    def test_card_is_skipped_when_there_is_no_room_and_the_label_is_unchanged(self):
        self.assert_card_touches_nothing(lambda d: fx.meesho_page(d, content_bottom=790, rule_y=800), expect_card=False)
        self.assertTrue(any("blank space" in w for w in run(self.opts(output_dir=self.tmp / "x"), log=silent).warnings))

    def test_card_that_would_touch_the_label_is_undone(self):
        from label_studio import note as note_module
        original = note_module.NoteRenderer.draw

        def bad_draw(renderer, page, x0, y0, lay):
            page.draw_rect(fitz.Rect(20, y0 - 40, 200, y0 - 20), color=(0, 0, 0), fill=(0, 0, 0))   # strays onto the label
            return original(renderer, page, x0, y0, lay)
        note_module.NoteRenderer.draw = bad_draw
        try:
            fx.write(self.inp / "m.pdf", lambda d: fx.meesho_page(d))
            res = run(self.opts(output_dir=self.tmp / "o1"), log=silent)
        finally:
            note_module.NoteRenderer.draw = original
        without = run(self.opts(output_dir=self.tmp / "o2", no_note=True), log=silent)
        self.assertFalse(res.placed[0].result.note_applied)
        self.assertTrue(any("touched existing content" in w for w in res.warnings))
        self.assertEqual(fitz.open(res.files[0])[0].get_pixmap(dpi=144).samples,
                         fitz.open(without.files[0])[0].get_pixmap(dpi=144).samples)

    def test_card_is_compact(self):
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_4x6(d))
        res = run(self.opts(), log=silent)
        page = fitz.open(res.files[0])[0]
        sizes = {round(sp["size"], 1) for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                 for sp in l["spans"] if "rate and review" in sp["text"] or "Thank you" in sp["text"]}
        self.assertTrue(sizes and max(sizes) <= 9.0)          # small card, not a headline

    def test_note_only_on_meesho_and_every_page_is_4x6_in_mixed_run(self):
        self.mixed_inputs()
        res = run(self.opts(), log=silent)
        out = fitz.open(res.files[0])
        flagged = {p.unit.platform for p in res.placed if p.result.note_applied}
        self.assertEqual(flagged, {"meesho"})
        for page, placed in zip(out, sorted(res.placed, key=lambda p: p.unit.seq)):
            self.assertEqual((round(page.rect.width), round(page.rect.height)), (288, 432))
            has = "Thank you for your purchase" in page.get_text()
            self.assertEqual(has, placed.unit.platform == "meesho")


class TestFlipkartAndAmazon(Base):
    def test_flipkart_cropped_to_4x6_without_cut_line(self):
        fx.write(self.inp / "f.pdf", lambda d: fx.flipkart_page(d, qty=1))
        page = fitz.open(self.inp / "f.pdf")[0]
        clip = label_clip(page, "flipkart")
        self.assertLess(clip.x1, 410)           # the full-width dashed line and its end dots are not label content
        self.assertLess(clip.y1, 386)
        res = run(self.opts(), log=silent)
        out = fitz.open(res.files[0])[0]
        self.assertEqual((round(out.rect.width), round(out.rect.height)), (288, 432))
        self.assertNotIn("Tax Invoice", out.get_text())
        self.assertNotIn("Thank you", out.get_text())

    def test_flipkart_quantity_banner(self):
        fx.write(self.inp / "f.pdf", lambda d: fx.flipkart_page(d, qty=3))
        res = run(self.opts(), log=silent)
        self.assertIn("QTY 3", fitz.open(res.files[0])[0].get_text())

    def test_amazon_font_follows_the_original_tool_scaled_with_the_label(self):
        fx.write(self.inp / "a.pdf", lambda d: fx.amazon_pair(d))
        page = fitz.open(run(self.opts(), log=silent).files[0])[0]
        sizes = {round(sp["size"], 2) for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                 for sp in l["spans"] if "QTY" in sp["text"] or "Gita" in sp["text"]}
        scale = (288 - 12) / 561                                # the label is 561 pt wide, placed 276 pt wide
        self.assertEqual(len(sizes), 1)
        self.assertAlmostEqual(sizes.pop(), 13 * scale, delta=0.3)   # amazon_label_packer's 13 pt, scaled

    def assert_line_touches_nothing(self, items):
        """The product line must only use white space: compare against the same label without a line."""
        fx.write(self.inp / "a.pdf", lambda d: fx.amazon_pair(d, items=items))
        res = run(self.opts(), log=silent)
        self.assertTrue(res.placed[0].result.line_applied, res.warnings)
        after = fitz.open(res.files[0])[0]
        src = fitz.open(self.inp / "a.pdf")
        bare = fitz.open()
        from label_studio.compose import Composer
        from label_studio.models import Unit
        unit = Unit("amazon", self.inp / "a.pdf", 0, invoice_pages=[1])           # no items -> label only
        Composer(288, 432, None).compose(bare, src, unit)
        z = 2
        pa = after.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY)
        pb = bare[0].get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY)
        # pixels the line changed must all have been white in the bare label
        covered = sum(1 for a, b in zip(pa.samples, pb.samples) if a != b and b < 200)
        self.assertEqual(covered, 0, "the product line was drawn over existing label content")
        return after

    def test_amazon_line_never_covers_the_label(self):
        self.assert_line_touches_nothing([("SanskaTots Bhagavad Gita for Kids", "ST-BGFK-01", 1)])

    def test_amazon_multiple_items_all_fit_with_smaller_text(self):
        items = [("SanskaTots Bhagavad Gita for Kids", "ST-BGFK-01", 2),
                 ("Montessori Busy Book Quiet Book Velcro Activity Book", "ST-MBB-01", 1),
                 ("All In One Busy Book for Kids 24 Learning Themes", "ST-AIOB-01", 3)]
        page = self.assert_line_touches_nothing(items)
        text = page.get_text()
        for needle in ("MULTI-ITEM ORDER: 3 items, 6 units", "[ST-BGFK-01]", "[ST-MBB-01]", "[ST-AIOB-01]", "QTY 3"):
            self.assertIn(needle, text)
        sizes = [sp["size"] for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                 for sp in l["spans"] if "QTY" in sp["text"] or "MULTI" in sp["text"]]
        self.assertTrue(sizes and all(4.0 <= s <= 6.5 for s in sizes), sizes)     # smaller than the single-item size

    def test_amazon_product_line_is_a_single_line_for_one_item(self):
        fx.write(self.inp / "a.pdf", lambda d: fx.amazon_pair(d))
        page = fitz.open(run(self.opts(), log=silent).files[0])[0]
        rows = [l for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                if any("QTY" in sp["text"] or "Gita" in sp["text"] or "BGFK" in sp["text"] for sp in l["spans"])]
        self.assertEqual(len(rows), 1)

    def test_amazon_gets_product_line_on_4x6(self):
        fx.write(self.inp / "a.pdf", lambda d: fx.amazon_pair(d))
        res = run(self.opts(), log=silent)
        out = fitz.open(res.files[0])
        self.assertEqual(len(out), 1)                      # the invoice page is dropped
        self.assertEqual((round(out[0].rect.width), round(out[0].rect.height)), (288, 432))
        text = out[0].get_text()
        self.assertIn("QTY 2", text)
        self.assertIn("SanskaTots Bhagavad Gita for Kids", text)
        self.assertIn("[ST-BGFK-01]", text)
        self.assertTrue(res.placed[0].result.line_applied)


class TestOutputAndGrouping(Base):
    def test_default_output_goes_into_the_labels_dir_and_rerun_ignores_it(self):
        self.mixed_inputs()
        res = run(self.opts(), log=silent)
        self.assertEqual(res.files[0].parent, self.inp.resolve())
        self.assertEqual(res.files[0].name, "labels_2026-12-14_210000_6-orders.pdf")  # 7 read, 1 duplicate dropped
        self.assertEqual(res.duplicates, 1)
        meta = fitz.open(res.files[0]).metadata
        self.assertIn(MARKER, meta["keywords"])
        again = run(self.opts(), log=silent)
        self.assertEqual(again.skipped_outputs, 1)
        self.assertEqual(again.labels_in, 6)
        self.assertEqual(len([f for f in self.inp.glob("labels_2026*.pdf")]), 2)  # new file, nothing overwritten

    def test_output_dir_is_created(self):
        self.mixed_inputs()
        target = self.tmp / "deep" / "er" / "out"
        res = run(self.opts(output_dir=target), log=silent)
        self.assertTrue(target.is_dir())
        self.assertTrue(all(f.parent == target.resolve() for f in res.files))
        self.assertEqual(list(self.inp.glob("labels_*")), [])

    def test_dry_run_writes_nothing(self):
        self.mixed_inputs()
        target = self.tmp / "nothing"
        run(self.opts(output_dir=target, group=True, dry_run=True), log=silent)
        self.assertFalse(target.exists())

    def test_group_by_product(self):
        self.mixed_inputs()
        res = run(self.opts(group=True, manifest=True), log=silent)
        by_name = {f.name: len(fitz.open(f)) for f in res.files}
        self.assertEqual(by_name["Montessori Busy Book - 3 labels - 2026-12-14_210000.pdf"], 3)   # 2 Meesho + 1 Flipkart
        self.assertEqual(by_name["All In One Busy Book - 1 label - 2026-12-14_210000.pdf"], 1)
        self.assertEqual(by_name["BhagavadGita Busy Book - 1 label - 2026-12-14_210000.pdf"], 1)
        self.assertEqual(sum(by_name.values()), res.labels_in)
        self.assertEqual(len(res.files), 4)  # + the not-yet-known HL01
        self.assertTrue(any(n.startswith("HL01 - ") for n in by_name))
        # platform order inside a product file: Flipkart before Meesho
        montessori = next(f for f in res.files if f.name.startswith("Montessori"))
        pages = fitz.open(montessori)
        self.assertEqual([round(p.rect.width) for p in pages], [288, 288, 288])   # every page is 4x6
        summary = res.summary.read_text()
        self.assertIn("Montessori Busy Book", summary)
        self.assertIn("TOTAL,,6,", summary)

    def test_products_without_labels_get_no_file(self):
        fx.write(self.inp / "f.pdf", lambda d: fx.flipkart_page(d))
        res = run(self.opts(group=True), log=silent)
        self.assertEqual(len(res.files), 1)

    def test_multi_product_label_gets_its_own_file(self):
        fx.write(self.inp / "a.pdf", lambda d: fx.amazon_pair(
            d, items=[("Gita Book | x", "ST-BGFK-01", 1), ("Montessori | y", "ST-MBB-01", 1)]))
        res = run(self.opts(group=True), log=silent)
        self.assertEqual([f.name for f in res.files], ["Multi-product orders - 1 label - 2026-12-14_210000.pdf"])

    def test_name_with_parentheses_is_safe_and_never_overwritten(self):
        cat = json.loads(self.catalog.read_text())
        cat["skus"]["PACK"] = {"book": "Shlokas & Mantras Birthday Gift Pack (10)", "cost": 1}
        self.catalog.write_text(json.dumps(cat))
        fx.write(self.inp / "f.pdf", lambda d: fx.flipkart_page(d, sku="PACK"))
        first = run(self.opts(group=True), log=silent)
        second = run(self.opts(group=True), log=silent)
        self.assertEqual(first.files[0].name, "Shlokas & Mantras Birthday Gift Pack (10) - 1 label - 2026-12-14_210000.pdf")
        self.assertEqual(second.files[0].name, "Shlokas & Mantras Birthday Gift Pack (10) - 1 label - 2026-12-14_210000 (2).pdf")

    def test_every_file_of_a_run_carries_date_and_time_and_runs_never_collide(self):
        self.mixed_inputs()
        first = run(self.opts(group=True, manifest=True, now=datetime(2026, 12, 14, 21, 0, 5)), log=silent)
        later = run(self.opts(group=True, now=datetime(2026, 12, 14, 21, 7, 42)), log=silent)
        names = [f.name for f in first.files] + [first.manifest.name, first.summary.name]
        self.assertTrue(all("2026-12-14_210005" in n for n in names), names)        # one stamp per run, everywhere
        self.assertTrue(all("2026-12-14_210742" in f.name for f in later.files))
        self.assertTrue({f.name for f in first.files}.isdisjoint({f.name for f in later.files}))   # no "(2)" needed
        self.assertFalse(any("(2)" in f.name for f in later.files))
        merged = run(self.opts(manifest=True, now=datetime(2026, 12, 14, 21, 9, 3)), log=silent)
        self.assertEqual(merged.files[0].name, "labels_2026-12-14_210903_6-orders.pdf")
        self.assertEqual(merged.manifest.name, "labels_manifest_2026-12-14_210903.csv")

    def test_only_pdfs_are_written_unless_a_manifest_is_asked_for(self):
        self.mixed_inputs()
        out = self.tmp / "out"
        res = run(self.opts(output_dir=out, group=True), log=silent)
        self.assertIsNone(res.manifest)
        self.assertIsNone(res.summary)
        self.assertEqual({p.suffix for p in out.iterdir()}, {".pdf"})

    def test_cover_sheet(self):
        self.mixed_inputs()
        res = run(self.opts(group=True, cover_sheet=True), log=silent)
        montessori = fitz.open(next(f for f in res.files if f.name.startswith("Montessori")))
        self.assertEqual(len(montessori), 4)
        text = montessori[0].get_text()
        self.assertIn("3 labels", text)
        self.assertIn("Flipkart", text)
        self.assertIn("Meesho", text)

    def test_bad_input_errors(self):
        with self.assertRaises(RunError):
            run(self.opts(inputs=[self.tmp / "missing"]), log=silent)
        with self.assertRaises(RunError):
            run(self.opts(), log=silent)  # empty folder


class TestNote(Base):
    def test_default_note_passes_the_lint(self):
        self.assertEqual(lint(load_note()), [])
        self.assertEqual(lint(NoteSpec(**BUILTIN)), [])

    def test_blocked_texts(self):
        cases = {
            "Incentive": "Review us and get a free gift",
            "Dictating the rating": "Please give us 5 star ratings",
            "Dictating the rating ": "We love good reviews",
            "Gating / steering": "If you are not happy contact us first",
            "Routing off Meesho": "Visit www.sanskatots.com or call 9876543210",
            "Routing off Meesho ": "Follow us on Instagram @sanskatots",
            "Conditional / other": "Only if you rate us we will smile",
            "English only": "\u0ca7\u0ca8\u0ccd\u0caf\u0cb5\u0cbe\u0ca6\u0a97\u0cb3\u0cc1 Please rate and review",
        }
        for rule, text in cases.items():
            with self.subTest(text=text):
                rules = {v.rule for v in lint(NoteSpec(review=text))}
                self.assertIn(rule.strip(), rules)
        self.assertTrue(lint(NoteSpec(review="Rate us \u2605\u2605\u2605\u2605\u2605")))

    def test_neutral_requests_pass(self):
        ok = NoteSpec(thanks="Thank you!", review="Feel free to rate and review your order in the Meesho app. "
                                                  "Your honest feedback helps other families.")
        self.assertEqual(lint(ok), [])

    def test_blocked_note_stops_the_run_before_anything_is_written(self):
        self.note_file.write_text("review: Leave a 5 star review and get a discount coupon\n")
        fx.write(self.inp / "m.pdf", lambda d: fx.meesho_page(d))
        with self.assertRaises(RunError) as ctx:
            run(self.opts(note_path=self.note_file, output_dir=self.tmp / "out"), log=silent)
        self.assertIn("compliance", str(ctx.exception))
        self.assertFalse((self.tmp / "out").exists())

    def test_note_file_parsing(self):
        self.note_file.write_text("# c\nthanks: Hi\nreview: Please rate and review.\ndoodle: off\n")
        spec = load_note(self.note_file)
        self.assertEqual((spec.thanks, spec.review, spec.doodle), ("Hi", "Please rate and review.", False))
        self.note_file.write_text("thanks: Hi\n")
        with self.assertRaises(NoteError):
            load_note(self.note_file)
        self.note_file.write_text("bogus: x\nreview: y\n")
        with self.assertRaises(NoteError):
            load_note(self.note_file)

    def test_layout_priorities(self):
        spec = load_note()
        r = NoteRenderer(spec, 400, scale=1.4)
        full = r.best(400)
        self.assertEqual(full.roles, ("thanks", "review", "signoff"))
        self.assertGreater(full.doodle_h, 0)
        review_rows = [row for row in full.rows if row[3] == "review"]
        self.assertGreaterEqual(len(review_rows) * review_rows[0][1],
                                0.5 * sum(row[1] for row in full.rows))      # review block >= half the text
        self.assertTrue(all(row[1] >= 7 for row in full.rows))
        self.assertIsNone(r.best(r.min_height() - 5))                        # too little room -> no card at all
        self.assertEqual(NoteRenderer(spec, 400, doodle=False).best(400).doodle_h, 0)

    def test_short_space_drops_signoff_then_thanks_but_never_the_review(self):
        r = NoteRenderer(load_note(), 276, doodle=False)                     # no doodle: text alone sets the height
        roles = [r.best(h).roles if r.best(h) else None for h in range(200, 20, -4)]
        self.assertEqual(roles[0], ("thanks", "review", "signoff"))
        seen = [x for i, x in enumerate(roles) if x and (i == 0 or x != roles[i - 1])]
        self.assertIn(("thanks", "review"), seen)
        self.assertEqual(seen[-1], ("review",))                              # the last thing left is the review request
        self.assertTrue(all(x is None or "review" in x for x in roles))
        self.assertIsNone(r.best(r.min_height() - 1))

    def test_card_is_small(self):
        card = NoteRenderer(load_note(), 276).best(400)
        self.assertLessEqual(card.size, 9.0)
        self.assertLess(card.height, 100)


class TestLearn(Base):
    def resolver(self) -> ProductResolver:
        return ProductResolver(self.catalog, self.names)

    def test_derive_and_match(self):
        title = "Pack of 100 pairs | Self-Adhesive Hook and Loop Velcro Dots, 13 mm - White | Sticky Dots"
        self.assertEqual(derive_name(title), "Self-Adhesive Hook and Loop Velcro Dots")
        self.assertEqual(derive_name("SanskaTots Bhagavad Gita for Kids | 22 Life Lessons"), "Bhagavad Gita for Kids")
        known = ["Montessori Busy Book", "All In One Busy Book"]
        self.assertEqual(match_existing("Montessori Busy Book | Quiet Book | Velcro", known), "Montessori Busy Book")
        self.assertIsNone(match_existing("Self-Adhesive Hook and Loop Velcro Dots", known))

    def test_find_new_ignores_known_and_blank_skus(self):
        self.mixed_inputs()
        units = []
        for f in sorted(self.inp.glob("*.pdf")):
            units += split_units(fitz.open(f), f)[0]
        new = find_new(units, self.resolver())
        self.assertEqual([n.sku for n in new], ["HL01"])
        self.assertEqual(new[0].labels, 1)

    def run_review(self, answers: List[str]):
        self.mixed_inputs()
        it = iter(answers)
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return next(it)
        res = run(self.opts(group=True, ask=ask), log=silent)
        return res, asked

    def test_approval_saves_to_config_and_names_the_file(self):
        res, asked = self.run_review(["y"])
        self.assertEqual(len(asked), 1)
        self.assertEqual(res.added, [("HL01", "Self-Adhesive Hook and Loop Velcro Dots")])
        saved = json.loads(self.names.read_text())
        self.assertEqual(saved["HL01"], "Self-Adhesive Hook and Loop Velcro Dots")
        self.assertTrue(any(f.name.startswith("Self-Adhesive Hook and Loop Velcro Dots - 1 label") for f in res.files))
        # next run: nothing new, nothing asked
        again = run(self.opts(group=True, ask=lambda p: self.fail("asked again")), log=silent)
        self.assertEqual(again.added, [])

    def test_decline_saves_nothing_and_asks_again_next_time(self):
        res, _ = self.run_review(["n"])
        self.assertEqual(res.added, [])
        self.assertFalse(self.names.exists())
        self.assertTrue(any("not in the catalogue" in w for w in res.warnings))

    def test_edit_and_map_answers(self):
        res, _ = self.run_review(["e", "Velcro Dots"])
        self.assertEqual(json.loads(self.names.read_text())["HL01"], "Velcro Dots")
        self.names.unlink()
        res, _ = self.run_review(["m", "1"])  # 1 = first known product (Montessori Busy Book)
        self.assertEqual(res.added, [("HL01", "Montessori Busy Book")])
        # mapped to an existing product -> same file as the Montessori labels
        self.assertTrue(any(f.name.startswith("Montessori Busy Book - 4 labels") for f in res.files))

    def test_quit_stops_asking(self):
        res, asked = self.run_review(["q"])
        self.assertEqual(res.added, [])

    def test_yes_flag_and_non_interactive(self):
        self.mixed_inputs()
        res = run(self.opts(group=True, auto_yes=True), log=silent)
        self.assertEqual(len(res.added), 1)
        self.names.unlink()
        res2 = run(self.opts(group=True), log=silent)       # no prompt available: warn only, save nothing
        self.assertFalse(self.names.exists())
        self.assertTrue(any("run in a terminal" in w for w in res2.warnings))

    def test_product_flag_is_for_this_run_only(self):
        self.mixed_inputs()
        res = run(self.opts(group=True, products=["HL01=Velcro Dots"]), log=silent)
        self.assertTrue(any(f.name.startswith("Velcro Dots - 1 label") for f in res.files))
        self.assertFalse(self.names.exists())


if __name__ == "__main__":
    unittest.main()
