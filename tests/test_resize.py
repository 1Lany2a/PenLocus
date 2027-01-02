# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Paper placement and calibration agree across the desktop and non-UI entry points."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pymupdf

from paperink import core
from paperink.agent import change_size
from paperink.desktop import Session
from paperink.paper import paper_box, resize_page


class ResizeTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", base/"empty.json"):
            self.catalog = core.GlyphCatalog()
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.new_page()
            pdf.save(base/"a.pdf")
        self.session = Session(self.catalog, lambda *_: base/"a.pdf")
        self.state = dict(self.session.open("import"), page=1)
        self.state.update(sizes=[[210, 297], [210, 297]], frames={"2": [210, 297]},
                          anchors=[dict(x=5, y=6), dict(x=9, y=10)])
        self.state["pages"][0] = [
            dict(id=1, x=15, y=25, w=45, h=30, text="一二", size=6, line=11, font=0,
                 random=False, power=50, seed=37, align="start"),
            dict(id=2, x=12, y=28, w=4, h=6, kind="line", paths=[[[0, 0], [4, 6]]])]
        self.doc = self.session.snapshot(self.state)

    def test_placement_and_nonfit_match(self):
        initial = self.doc.preview_paths(1)
        original_mark = self.doc.calibration(2)
        resize_page(self.doc, 1, [210, 297], fit=True)
        self.assertTrue(self.doc.calibration(1).is_valid)
        result = self.session.execute("fitPage", dict(self.state, target=[210, 297]))
        self.assertEqual(result["frame"], [210, 297])
        self.doc.suggest_origin(1, 2, 3)
        target = [215.9, 279.4]
        resize_page(self.doc, 1, target, fit=True)
        self.assertNotIn(1, self.doc.calibrations)
        self.assertNotIn(1, self.doc.suggested_origins)
        self.assertIs(original_mark, self.doc.calibration(2))
        fitted = self.session.execute("fitPage", dict(self.state, target=target))
        self.assertEqual(fitted["box"], paper_box(self.doc, 1))
        self.assertAlmostEqual(fitted["box"][0], (215.9-210*279.4/297)/2)
        self.assertNotEqual(initial, self.doc.preview_paths(1))
        self.state["pages"][0] = fitted["blocks"]
        self.state["sizes"][0] = target
        self.state["frames"]["1"] = fitted["frame"]
        self.state["anchors"][0] = None
        self.assertEqual(self.doc.preview_paths(1), self.session.snapshot(self.state).preview_paths(1))
        before = self.doc.preview_paths(1)
        change_size(self.doc, 1, [297, 210])
        unfitted = self.session.execute("fitPage", dict(self.state, fit=False, target=[297, 210]))
        self.assertEqual(unfitted["blocks"], self.state["pages"][0])
        self.assertIsNone(unfitted["frame"])
        self.assertEqual(unfitted["box"], [0, 0, 297, 210])
        self.assertEqual(self.doc.fit_frames, {"2": [210, 297]})
        self.assertEqual(before, self.doc.preview_paths(1))
        self.assertIs(original_mark, self.doc.calibration(2))

    def test_failure_preserves_origin_layout_and_frames(self):
        self.doc.drawings[1][0]["paths"][0].insert(1, [.001, 0])
        original = copy.deepcopy(self.doc.to_project(1))
        for fit in (True, False):
            with self.assertRaises(core.PaperInkError):
                resize_page(self.doc, 1, [40, 50], fit=fit)
            self.assertEqual(original, self.doc.to_project(1))
