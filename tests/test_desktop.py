# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Regression tests for the native document adapter using only synthetic strokes."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

import pymupdf

from paperink import core
from paperink.desktop import Session, UI, page_html
from paperink.replay import replay_grbl


class DesktopTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", self.root / "lines.json"):
            self.catalog = core.GlyphCatalog()
        self.session = Session(self.catalog, lambda ext, name=None: self.root / ("output." + ext))
        self.state = self.session.execute("blank", {})
        self.state.update(page=1)
        self.block = dict(id=1, text="一二三十", x=20, y=35, w=150, h=60, size=6.85, gap=0, line=14,
                          font=0, random=False, power=50, seed=37, align="start")
        self.state["pages"][0].append(self.block)
        self.state["anchors"][0] = {"x": 10, "y": 12}

    def call(self, name):
        return self.session.execute(name, self.state)

    def layout(self):
        return self.session.execute("layout", dict(self.state, blocks=[self.block]))[0]

    def test_rich_roundtrip(self):
        initial = self.layout()
        self.block.update(runs={"0": {"gap": 2}, "2": {"size": 10, "font": 0}})
        current = self.layout()
        old = initial["lines"][0]["chars"]
        new = current["lines"][0]["chars"]
        self.assertAlmostEqual(new[1]["x"] - old[1]["x"], 2)
        self.assertAlmostEqual(new[2]["w"] / old[2]["w"], 10 / 6.85)
        self.assertNotEqual(initial["path"], current["path"])
        self.call("save")
        project = self.root / "output.plx"
        self.assertEqual(json.loads(project.read_text("utf-8"))["schema"], core.STYLED_SCHEMA)
        reopened = self.call("open")
        self.assertEqual(reopened["anchors"], self.state["anchors"])
        with self.assertRaises(core.PaperInkError):
            self.call("save")
        self.state = dict(reopened, page=1)
        self.block = reopened["pages"][0][0]
        self.assertEqual(current, self.layout())
        native, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(native.preview_paths(1), self.session.snapshot(self.state).preview_paths(1))

    def test_plain_file_pdf_and_replay(self):
        self.call("save")
        self.assertEqual(json.loads((self.root / "output.plx").read_text("utf-8"))["schema"], core.SCHEMA)
        self.session.pick = lambda ext, name=None: self.root / ("ink." + ext)
        self.call("pdf")
        with pymupdf.open(self.root / "ink.pdf") as pdf:
            self.assertTrue(pdf[0].get_drawings())
        self.assertEqual(self.call("review")["strokes"], 8)
        self.call("gcode")
        code = (self.root / "ink.gcode").read_text(encoding="ascii")
        self.assertEqual(replay_grbl(code)["final_z_mm"], 0)
        with self.assertRaises(core.PaperInkError):
            self.call("gcode")

    def test_review_invalidation(self):
        self.call("review")
        self.block["gap"] = 2
        with self.assertRaises(core.PaperInkError):
            self.call("gcode")
        self.call("review")
        self.state["options"]["return_to_start"] = True
        with self.assertRaises(core.PaperInkError):
            self.call("gcode")
        self.state["anchors"][0] = None
        with self.assertRaises(core.PaperInkError):
            self.call("review")
        self.assertFalse((self.root / "output.gcode").exists())

    def test_invalid_and_missing(self):
        self.block["text"] = "一?"
        self.assertIn("?", self.layout()["missing"])
        with self.assertRaises(core.PaperInkError):
            self.call("review")
        self.block.update(text="一", runs={"0": {"gap": -1}})
        with self.assertRaises(core.PaperInkError):
            self.layout()
        self.block.update(runs={}, x=-20)
        with self.assertRaises(core.PaperInkError):
            self.layout()

    def test_utf16_and_paragraphs(self):
        self.block.update(text="😀一\n二", runs={"2": {"size": 9}}, paras={"0": {"line": 20}, "4": {"align": "end"}})
        a, b = self.layout()["lines"]
        self.assertEqual(a["chars"][1]["i"], 2)
        self.assertAlmostEqual(a["h"], 9)
        self.assertAlmostEqual(b["top"] - a["top"], 20)
        self.assertGreater(b["x"], 140)
        self.assertEqual(b["a"], 4)

    def test_ui_is_local(self):
        html = page_html()
        self.assertIn("域笔PenLocus", html)
        self.assertNotIn("{{", html)
        self.assertNotIn("window.print(", html)
        self.assertNotIn("pdf.worker", html)
        self.assertNotIn("<script src", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("确认笔尖已对准", html)
        self.assertIn("书写原点", html)

    def test_theme_restart(self):
        from paperink.desktop import save_theme
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            for name in ("dark", "light"):
                save_theme(name)
                self.assertIn(f'data-theme="{name}"', page_html())
            with self.assertRaises(core.PaperInkError):
                save_theme("unknown")

    def test_shell_icons(self):
        from PIL import Image

        for tile in ("black", "white"):
            with Image.open(UI / f"penlocus-{tile}.ico") as image:
                self.assertTrue({(16, 16), (32, 32), (48, 48), (256, 256)} <= image.ico.sizes())
                for size in image.ico.sizes():
                    frame = image.ico.getimage(size).convert("RGBA")
                    self.assertEqual(frame.getpixel((0, 0))[3], 0)
                    # The rounded tile contrasts with the taskbar at every DPI.
                    r, g, b, alpha = frame.getpixel((size[0] // 4, size[1] // 8))
                    self.assertEqual(alpha, 255)
                    self.assertEqual(min(r, g, b) > 200, tile == "white")
