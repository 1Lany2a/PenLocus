# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""The agent can load a locked project without importing the desktop adapter."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from paperink import core
from paperink.agent import Workspace
from paperink.desktop import Session
from paperink.font_library import plan_fallbacks


class ProjectRuleTests(TestCase):
    def test_headless_legacy_and_rejection(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(core, "FONTS_DEFAULT", folder/"empty.json"):
                catalog = core.GlyphCatalog()
            doc = core.Document.blank(catalog)
            item = doc.add_fill(1, 20, 35, 150, 60, text="一二三十一二三十", locked=True,
                                simulation=dict(correct=True, rate=100, pair=100, strength=50, seed=84))
            item.layout = doc._layout(item, legacy=True)
            item.layout_state = "valid"
            item.layout_sha256 = core.digest_obj(item.layout)
            src = folder/"old.plx"
            doc.save_project(src, folder/"old.pdf")
            expected = core.digest_obj(doc.preview_paths(1))
            code = """
import sys
from pathlib import Path
from paperink import core
from paperink.agent import Workspace
root = Path(sys.argv[1])
core.FONTS_DEFAULT = root/"empty.json"
ws = Workspace(root, root/"fonts")
ws.catalog = core.GlyphCatalog()
doc, _ = ws.load(dict(project="old.plx"))
print(core.digest_obj(doc.preview_paths(1)), 'paperink.desktop' in sys.modules, 'webview' in sys.modules)
"""
            result = subprocess.run([sys.executable, "-B", "-c", code, tmp], capture_output=True,
                                    text=True, timeout=30, check=True)
            self.assertEqual(result.stdout.strip(), expected+" False False")
            desktop = Session(catalog, lambda *_: src)
            state = dict(desktop.open("open"), page=1)
            self.assertEqual(core.digest_obj(desktop.snapshot(state).preview_paths(1)), expected)
            forged = json.loads(src.read_bytes())
            saved = forged["fills_by_page"]["1"][0]
            saved["layout"]["placements"][0]["strokes_mm"][0][0][0] += 1
            saved["layout_sha256"] = core.digest_obj(saved["layout"])
            bad = folder/"bad.plx"
            bad.write_text(json.dumps(forged), encoding="utf8")
            ws = Workspace(folder, folder/"fonts")
            ws.catalog = catalog
            with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
                ws.load(dict(project=bad.name))
            with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
                Session(catalog, lambda *_: bad).open("open")

    def test_corrupt_locked_digest_cannot_be_replaced_by_a_fresh_layout(self):
        with TemporaryDirectory() as tmp, patch.object(core, "FONTS_DEFAULT", Path(tmp)/"empty.json"):
            folder = Path(tmp)
            catalog = core.GlyphCatalog()
            doc = core.Document.blank(catalog)
            item = doc.add_fill(1, 10, 10, 90, 45, text="一二三十", locked=True,
                                simulation=dict(correct=True, rate=100, pair=100, strength=50))
            src = folder/"old.plx"
            item.layout = doc._layout(item, legacy=True)
            item.layout_state = "valid"
            item.layout_sha256 = core.digest_obj(item.layout)
            doc.save_project(src, folder/"old.pdf")
            ws = Workspace(folder, folder/"fonts")
            ws.catalog = catalog
            for version in (None, 1, 3):
                with self.subTest(version=version):
                    raw = json.loads(src.read_bytes())
                    block = raw["fills_by_page"]["1"][0]
                    if version:
                        block["simulation"]["draft_version"] = version
                    if version == 3:
                        block["layout"]["placements"][0]["strokes_mm"][0][0][0] += 1
                        block["layout_sha256"] = core.digest_obj(block["layout"])
                    else:
                        block["layout_sha256"] = "0" * 64
                    bad = folder/f"broken-{version}.plx"
                    original = json.dumps(raw).encode()
                    bad.write_bytes(original)
                    with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
                        Session(catalog, lambda *_: bad).open("open")
                    with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
                        ws.load(dict(project=bad.name))
                    self.assertEqual(bad.read_bytes(), original)

    def test_uncached_locked_item_layout_runs_once(self):
        with TemporaryDirectory() as tmp, patch.object(core, "FONTS_DEFAULT", Path(tmp)/"empty.json"):
            folder = Path(tmp)
            catalog = core.GlyphCatalog()
            doc = core.Document.blank(catalog)
            doc.add_fill(1, 10, 10, 90, 45, text="一二三十", locked=True, simulation=dict(correct=True))
            src = folder/"new.plx"
            doc.save_project(src, folder/"new.pdf")
            data = json.loads(src.read_bytes())
            data["fills_by_page"]["1"][0].update(layout=None, layout_state="unplanned", layout_sha256="")
            fresh = folder/"fresh.plx"
            fresh.write_text(json.dumps(data), encoding="utf8")
            original = core.Document._layout
            with patch.object(core.Document, "_layout", autospec=True, side_effect=original) as layout:
                state = Session(catalog, lambda *_: fresh).open("open")
            self.assertEqual(layout.call_count, 1)
            self.assertEqual(state["pages"][0][0]["simulation"]["draft_version"], 3)
            self.assertIn(1, state["initialInk"])

    def test_candidates_are_keys_not_desktop_positions(self):
        with TemporaryDirectory() as tmp, patch.object(core, "FONTS_DEFAULT", Path(tmp)/"empty.json"):
            catalog = core.GlyphCatalog()
            for key in ("first", "second"):
                glyph = dict(id=key, advance_mm=4, strokes=[[[1, 1], [3, 4]]])
                catalog.fonts[key] = catalog._load_font(key, dict(name=key, variants={"A": [glyph]}))
            item = core.Document.blank(catalog).add_fill(1, 10, 10, 50, 20, text="一A")
            menus, skipped = plan_fallbacks(catalog, item, ["second"], True, 1, with_menus=True)
            self.assertEqual((menus, skipped, item.fallback_fonts), ([["first", "second"]], [], ["second"]))
