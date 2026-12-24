# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Offline checks using temporary blank pages and generated straight lines."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf

from paperink import core, open_strokes
from paperink.core import Document, GlyphCatalog, PaperInkError, preferred_font_asset
from paperink.machine import build_grbl_job
from paperink.preview import export_ink_pdf
from paperink.replay import compare_grbl_job, replay_grbl


class PublicReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        default = patch.object(core, "FONTS_DEFAULT", self.assets / "original_glyphs.json")
        default.start()
        self.addCleanup(default.stop)
        self.source = self.root / "blank.pdf"
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.save(self.source)
        self.catalog = GlyphCatalog(preferred_font_asset(self.root))
        self.doc = Document.open_pdf(self.source, self.catalog)

    def test_clean_checkout_and_roundtrip(self):
        self.assertEqual(self.catalog.kind, "line-demo")
        self.doc.add_fill(1, 20, 20, 70, 20, text="一二三十")
        paths = self.doc.preview_paths(1)
        self.assertEqual(len(paths), 8)
        project = self.root / "sample.paperink"
        self.doc.save_project(project)
        self.assertNotIn(str(self.root), project.read_text(encoding="utf-8"))
        reopened, page = Document.load_project(project, None, GlyphCatalog())
        self.assertEqual(reopened.preview_paths(page), paths)

    def test_export_and_replay(self):
        original = self.source.read_bytes()
        self.doc.add_fill(1, 20, 20, 70, 20, text="十")
        self.assertEqual(self.doc.export_paths(1, review_only=True)["status"], "blocked")
        self.doc.set_calibration(1, origin_page_mm=(10, 10))
        job = build_grbl_job(self.doc, 1)
        self.assertFalse(job["dispatch_allowed"])
        self.assertTrue(compare_grbl_job(job, replay_grbl(job["gcode"]))["passed"])
        out = self.root / "ink.pdf"
        export_ink_pdf(self.doc, 1, out)
        with pymupdf.open(out) as pdf:
            self.assertTrue(pdf[0].get_drawings())
        self.assertEqual(original, self.source.read_bytes())

    def test_missing_glyph_blocks_output(self):
        item = self.doc.add_fill(1, 20, 20, 70, 20, text="一?")
        self.doc.set_calibration(1, origin_page_mm=(10, 10))
        self.assertEqual(self.doc.export_paths(1, review_only=True)["status"], "blocked")
        self.assertEqual(item.layout_state, "missing")

    def test_median_axis_and_order(self):
        line = '{"character":"十","medians":[[[0,388],[1024,388]],[[512,900],[512,-124]]]}'
        char, paths = next(open_strokes._strokes([line]))
        self.assertEqual(char, "十")
        self.assertEqual(paths, [[(0, 3.425), (6.85, 3.425)], [(3.425, 0), (3.425, 6.85)]])

    def test_damaged_file_never_overwritten_or_silently_used(self):
        source = self.assets / open_strokes.OPEN_DATA
        source.write_bytes(b"unknown")
        self.assertEqual(preferred_font_asset(self.root), source)
        with self.assertRaises(PaperInkError):
            GlyphCatalog(source)
        with self.assertRaises(ValueError):
            open_strokes.install(self.assets)
        self.assertEqual(source.read_bytes(), b"unknown")

    def test_download_checked_before_writing(self):
        with patch("urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = b"bad data"
            with self.assertRaises(ValueError):
                open_strokes.install(self.assets)
        self.assertFalse((self.assets / open_strokes.OPEN_DATA).exists())
