# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""End-to-end agent operations on synthetic, local documents."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf

from paperink import core
from paperink.agent import Workspace, TOOLS
from paperink.desktop import Session
from paperink.replay import replay_grbl


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        with pymupdf.open() as doc:
            for _ in range(2):
                doc.new_page()
            doc.save(self.folder / "form.pdf")
        self.ws = Workspace(self.folder)
        with patch.object(core, "FONTS_DEFAULT", self.folder / "empty.json"):
            self.ws.catalog = core.GlyphCatalog(core.FONTS_DEFAULT)
        self.call("create_project", pdf="form.pdf", output="a.plx")
        self.rect = dict(x_mm=20, y_mm=30, width_mm=65, height_mm=16)
        self.call("add_block", project="a.plx", output="b.plx", text="一二三十", page=2, **self.rect)

    def call(self, name, **args):
        return self.ws.call(name, args)

    def test_edit_and_delete_are_non_destructive(self):
        old = (self.folder / "b.plx").read_bytes()
        self.assertFalse(self.call("list_blocks", project="a.plx", page=2)["blocks"])
        self.call("update_block", project="b.plx", block_id="fill-001", output="c.plx",
                  text="十", align="right", font_size_mm=8, random_strength=25, letter_spacing_mm=1)
        item, = self.call("open_project", project="c.plx")["blocks"]
        self.assertEqual((item["text"], item["variation_height"]), ("十", 25))
        self.call("delete_block", project="c.plx", block_id="fill-001", output="d.plx")
        self.assertFalse(self.call("list_blocks", project="d.plx", page=2)["blocks"])
        self.assertEqual(old, (self.folder / "b.plx").read_bytes())
        self.call("save_project", project="b.plx", output="saved.plx")
        self.assertEqual(self.call("get_document_info", project="saved.plx")["page_count"], 2)

    def test_invalid_layout_can_be_repaired(self):
        self.assertEqual(self.call("list_fonts")["fonts"][0]["count"], 4)
        self.assertEqual(self.call("check_glyphs", text="一甲")["missing"], ["甲"])
        for idx, change in enumerate((dict(text="甲"), dict(height_mm=1))):
            new = f"wrong{idx}.plx"
            self.call("update_block", project="b.plx", block_id="fill-001", output=new, **change)
            self.assertFalse(self.call("validate_layout", project=new, page=2)["valid"])
            with self.assertRaises(core.PaperInkError):
                self.call("export_ink_pdf", project=new, page=2, output="bad.pdf")
            fixed = self.call("update_block", project=new, block_id="fill-001",
                              text="一", height_mm=20, output=f"fixed{idx}.plx")
            self.assertTrue(fixed["valid"])

    def test_images_and_pdf(self):
        source = self.call("render_page", project="b.plx", page=2)
        ink = self.call("render_preview", project="b.plx", page=2)
        self.assertNotEqual(source["png"], ink["png"])
        self.assertEqual(source["width_px"], ink["width_px"])
        self.call("export_ink_pdf", project="b.plx", page=2, output="ink.pdf")
        with pymupdf.open(self.folder / "ink.pdf") as result:
            self.assertTrue(result[0].get_drawings())

    def test_proposed_origin_roundtrip_and_desktop_confirmation(self):
        self.call("set_origin", project="b.plx", page=2, x_mm=10, y_mm=11, output="c.plx")
        session = Session(self.ws.catalog, lambda *a: self.folder / "c.plx")
        state = session.open("open")
        state["page"] = 2
        self.assertTrue(state["anchors"][1]["suggested"])
        with self.assertRaises(core.PaperInkError):
            session.execute("review", state)
        del state["anchors"][1]["suggested"]
        self.assertEqual(session.execute("review", state)["strokes"], 8)

    def test_gcode_must_be_approved_each_time(self):
        self.call("set_origin", project="b.plx", page=2, x_mm=10, y_mm=11, output="c.plx")
        with patch("paperink.agent.confirm", side_effect=[False, True]) as prompt:
            with self.assertRaises(core.PaperInkError):
                self.call("export_gcode", project="c.plx", page=2, output="out.gcode")
            self.assertFalse((self.folder / "out.gcode").exists())
            self.call("export_gcode", project="c.plx", page=2, output="out.gcode")
            self.assertEqual(prompt.call_count, 2)
        self.assertEqual(replay_grbl((self.folder / "out.gcode").read_text())["final_z_mm"], 0)

    def test_workspace_and_output_protection(self):
        for change in (dict(output="b.plx"), dict(output="../out.plx"), dict(output="a:b.plx"),
                       dict(output="bad.pdf"), dict(project="../b.plx"), dict(page=True),
                       dict(x_mm=float("nan")), dict(confirmed=True), dict(width_mm=-1)):
            args = dict(self.rect, text="一", project="a.plx", output="new.plx")
            with self.assertRaises(core.PaperInkError):
                self.call("add_block", **{**args, **change})
        self.assertFalse((self.folder / "new.plx").exists())
        data = json.loads((self.folder / "b.plx").read_bytes())
        data["pdf_filename"] = "../form.pdf"
        (self.folder / "bad.plx").write_text(json.dumps(data), "utf8")
        with self.assertRaises(core.PaperInkError):
            self.call("open_project", project="bad.plx")

    def test_suggestion_invalidates_prior_calibration(self):
        doc, _ = self.ws.load({"project": "b.plx"})
        doc.set_calibration(2, origin_page_mm=(4, 4))
        doc.suggest_origin(2, 5, 5)
        self.assertFalse(doc.calibration(2).is_valid)
        self.assertTrue(doc.machine_plan(2)["blockers"])
        doc.set_calibration(2, origin_page_mm=(5, 5))
        self.assertNotIn(2, doc.suggested_origins)
        self.assertFalse(doc.machine_plan(2)["blockers"])

    def test_cli_json_and_no_overwrite(self):
        command = [sys.executable, "-B", "-m", "paperink.cli", "--workspace", str(self.folder),
                   "create-project", "form.pdf", "--output", "cli.plx"]
        first = subprocess.run(command, capture_output=True, check=True, timeout=30)
        self.assertEqual(json.loads(first.stdout)["result"]["output"], "cli.plx")
        repeat = subprocess.run(command, capture_output=True, timeout=30)
        self.assertNotEqual(repeat.returncode, 0)
        self.assertFalse(json.loads(repeat.stdout)["ok"])

    def test_skill_locator_respects_explicit_directory(self):
        locator = Path(__file__).resolve().parents[1] / "skills/penlocus/scripts/detect_penlocus.py"
        command = [sys.executable, "-B", str(locator), "--install-dir", str(self.folder)]
        empty = subprocess.run(command, capture_output=True, timeout=10)
        self.assertEqual(empty.returncode, 1)
        self.assertEqual(json.loads(empty.stdout), {})
        for tool in ("cli", "mcp"):
            (self.folder / f"penlocus-{tool}.exe").touch()
        located = subprocess.run(command, check=True, capture_output=True, timeout=10)
        self.assertEqual(json.loads(located.stdout),
                         {k: str((self.folder / f"penlocus-{k}.exe").resolve()) for k in ("cli", "mcp")})

    def test_stdio_discovery(self):
        messages = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-06-18"}),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/list"),
            dict(id=3, method="tools/call", params={"name": "save_project",
                                                   "arguments": {"project": "../bad.plx"}}),
        ]
        data = "".join(json.dumps(dict(jsonrpc="2.0", **msg))+"\n" for msg in messages)
        proc = subprocess.run([sys.executable, "-B", "-m", "paperink.mcp", "--workspace", str(self.folder)],
                              input=data.encode(), capture_output=True, check=True, timeout=30)
        init, tools, invalid = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual({t["name"] for t in tools["result"]["tools"]}, set(TOOLS))
        self.assertTrue(invalid["result"]["isError"])
