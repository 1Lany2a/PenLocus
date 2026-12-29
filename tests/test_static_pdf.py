"""Regression tests for static annotation export."""

from unittest import TestCase
from types import SimpleNamespace

import pymupdf

from paperink.core import PaperInkError
from paperink.preview import composite_pdf_files, _same_appearance


class StaticPdfTests(TestCase):
    def source(self, sticky=False):
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=350, height=490)
            page.insert_text((30, 70), "Highlight text here", fontsize=22)
            if sticky:
                page.add_text_annot((100, 100), "Test")
                page.set_rotation(90)
            else:
                page.add_highlight_annot(page.search_for("Highlight text here"))
            return SimpleNamespace(_source_bytes=pdf.tobytes(), page_sizes_mm=[tuple(
                x * 25.4 / 72 for x in (page.rect.width, page.rect.height))],
                _check_page=lambda n: None, preview_paths=lambda n: [], fills=lambda n: [])

    def test_highlight(self):
        doc = self.source()
        for merge in (True, False):
            result = composite_pdf_files(doc, [1], merge=merge)
            with pymupdf.open(stream=next(iter(result.values())), filetype="pdf") as out, \
                    pymupdf.open(stream=doc._source_bytes, filetype="pdf") as original:
                self.assertFalse(out[0].annot_xrefs())
                self.assertIn("Highlight", out[0].get_text())
                # Importing the baked page into a new form adds a second rounding step.
                from PIL import Image, ImageChops
                def render(pdf):
                    pix = pdf[0].get_pixmap()
                    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                diff = ImageChops.difference(render(original), render(out))
                self.assertTrue(all(high <= 2 for _, high in diff.getextrema()))

    def test_rotated_sticky(self):
        with self.assertRaisesRegex(PaperInkError, "静态 PDF"):
            composite_pdf_files(self.source(True), [1], merge=True)

    def test_local_and_area_bounds(self):
        def pix(data):
            return pymupdf.Pixmap(pymupdf.csRGB, 10, 10, bytes(data), False)
        base = pix([0] * 300)
        self.assertTrue(_same_appearance(base, pix([1]*3 + [0]*297)))
        self.assertFalse(_same_appearance(base, pix([2] + [0]*299)))
        self.assertFalse(_same_appearance(base, pix([1]*4 + [0]*296)))
