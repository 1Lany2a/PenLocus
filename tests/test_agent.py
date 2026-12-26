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
        self.ws = Workspace(self.folder, self.folder / "library")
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

    def test_blank_resize_and_origin_invalidation(self):
        created = self.call("create_blank", output="sheet.plx", preset="B5-JIS", landscape=True)
        self.assertEqual(created["size_mm"], [257, 182])
        self.assertTrue((self.folder / created["pdf"]).is_file())
        self.assertEqual(self.call("open_project", project="sheet.plx")["size_mm"], [257, 182])
        self.call("set_origin", project="b.plx", page=2, x_mm=10, y_mm=10, output="marked.plx")
        for args in [dict(preset="A5", width_mm=10), dict(width_mm=90), dict(width_mm=50, height_mm=50)]:
            with self.assertRaises(core.PaperInkError):
                self.call("set_paper_size", project="marked.plx", page=2, output="bad.plx", **args)
        updated = self.call("set_paper_size", project="marked.plx", page=2, output="small.plx",
                            width_mm=110, height_mm=140)
        self.assertIsNone(updated["origin"])
        original = self.call("get_document_info", project="marked.plx")
        info = self.call("get_document_info", project="small.plx")
        self.assertEqual(info["sizes_mm"], [original["sizes_mm"][0], [110, 140]])
        self.assertEqual(original["origins"][1]["status"], "suggested")
        self.assertEqual(self.call("open_project", project="small.plx")["blocks"][0]["x_mm"], 20)
        (self.folder / "used.pdf").write_bytes(b"keep")
        with self.assertRaises(core.PaperInkError):
            self.call("create_blank", output="used.plx")
        self.assertFalse((self.folder / "used.plx").exists())

    def test_locks_and_partial_format(self):
        self.call("add_block", project="b.plx", output="c.plx", text="一二", page=2,
                  **{**self.rect, "y_mm": 80})
        ids = ["fill-001", "fill-002"]
        self.call("set_blocks_locked", project="c.plx", output="locked.plx", block_ids=ids, locked=True)
        self.assertTrue(all(b["locked"] for b in self.call("open_project", project="locked.plx")["blocks"]))
        for tool, args in [("delete_block", {}), ("update_block", dict(random_correction=True)),
                           ("format_selection", dict(start=0, end=1, font_size_mm=6))]:
            with self.assertRaisesRegex(core.PaperInkError, "锁定"):
                self.call(tool, project="locked.plx", block_id=ids[0], output="bad.plx", **args)
        self.call("set_blocks_locked", project="locked.plx", output="open.plx", block_ids=ids, locked=False)
        self.call("update_block", project="open.plx", block_id=ids[0], text="😀一二", output="emoji.plx")
        self.call("format_selection", project="emoji.plx", output="styled.plx", block_id=ids[0],
                  start=1, end=2, font_size_mm=7, letter_spacing_mm=.5)
        block = self.call("open_project", project="styled.plx")["blocks"][0]
        self.assertEqual(block["runs"], {"2": {"size": 7, "gap": .5}})

    def test_simulation_and_export_settings(self):
        self.call("update_block", project="b.plx", block_id="fill-001", output="var.plx",
                  random_strength=23, variation_height=34, variation_seed=75, correction_seed=78,
                  random_correction=True, correction_rate=50, pair_chance=0, rewrite_gap_mm=.4)
        self.call("update_block", project="var.plx", block_id="fill-001", output="sim.plx",
                  strike_height=52, correction_strength=25)
        block, = self.call("open_project", project="sim.plx")["blocks"]
        self.assertEqual((block["variation_height"], block["variation_width"], block["variation_seed"]), (34, 23, 75))
        self.assertEqual(block["simulation"], dict(correct=True, seed=78, rate=50, strength=25,
                                                    height=52, pair=0, gap=.4))
        opts = self.call("set_export_options", project="sim.plx", output="opt.plx", serpentine=True,
                         pen_down_mm=2, return_to_start=True, dot_dwell_ms=50)
        self.assertEqual(opts["options"], self.call("get_document_info", project="opt.plx")["options"])
        self.call("set_origin", project="opt.plx", page=2, output="origin.plx", x_mm=10, y_mm=10)
        with patch("paperink.agent.confirm", return_value=False) as prompt:
            for flag in ({}, {"serpentine": False}):
                with self.assertRaisesRegex(core.PaperInkError, "未获"):
                    self.call("export_gcode", project="origin.plx", page=2, output="no.gcode", **flag)
                self.assertEqual("弓形" in prompt.call_args.args[0], not flag)
        self.assertFalse((self.folder / "no.gcode").exists())
        self.assertTrue(self.call("get_document_info", project="origin.plx")["options"]["serpentine"])

    def test_shared_font_preview_and_project(self):
        (self.folder / "type.ttf").write_bytes(pymupdf.Font("china-s").buffer)
        with self.assertRaises(core.PaperInkError):
            self.call("import_font", font_file="../type.ttf")
        key = self.call("import_font", font_file="type.ttf")["font_key"]
        font = self.call("list_fonts", project="a.plx")["fonts"][-1]
        self.assertTrue(font["outline"] and font["imported"])
        self.assertEqual(font["key"], key)
        self.assertEqual(self.call("check_glyphs", font_key=key, text="山水")["missing"], [])
        self.assertTrue(self.call("render_font", font_key=key, text="山水")["png"].startswith(b"\x89PNG"))
        self.call("update_block", project="b.plx", block_id="fill-001", output="local.plx",
                  text="山水", font_key=key)
        with patch.object(core, "FONTS_DEFAULT", self.folder / "empty.json"):
            session = Session(core.GlyphCatalog(), lambda *args: self.folder / "local.plx", self.folder / "library")
            opened = session.open("open")
        self.assertEqual(opened["pages"][1][0]["font"], 1)

    def run_stdio(self, lines):
        proc = subprocess.run([sys.executable, "-B", "-m", "paperink.mcp", "--workspace", str(self.folder)],
                              input=("\n".join(lines) + "\n").encode(), capture_output=True, check=True, timeout=30)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_invalid_ids_do_not_dispatch_or_stop_stdio(self):
        ids = ["1e999", "-1e999", "NaN", "Infinity", r'"\ud800"', r'"\udfff"',
               "true", "false", "null", "[]", "{}", "1.5"]
        bad_call = ('{"jsonrpc":"2.0","id":%s,"method":"tools/call","params":'
                    '{"name":"create_blank","arguments":{"output":"unexpected.plx"}}}')
        lines = ['{"jsonrpc":"2.0","id":1,"method":"initialize"}',
                 '{"jsonrpc":"2.0","method":"notifications/initialized"}']
        lines.extend(bad_call % value for value in ids)
        lines.extend(['{"jsonrpc":"2.0","id":3,"method":"ping"}',
                      r'{"jsonrpc":"2.0","id":"测试\ud83d\udcdd","method":"ping"}',
                      '{"jsonrpc":"2.0","id":0,"method":"tools/list"}'])
        init, *errors, ping, unicode_ping, discovery = self.run_stdio(lines)
        self.assertIn("result", init)
        self.assertEqual(len(errors), len(ids))
        for reply in errors:
            self.assertIsNone(reply["id"])
            self.assertEqual(reply["error"]["code"], -32600)
        self.assertEqual(ping, dict(jsonrpc="2.0", id=3, result={}))
        self.assertEqual(unicode_ping, dict(jsonrpc="2.0", id="测试📝", result={}))
        self.assertEqual(discovery["id"], 0)
        self.assertEqual(len(discovery["result"]["tools"]), len(TOOLS))
        self.assertFalse((self.folder / "unexpected.plx").exists())
        self.assertFalse((self.folder / "unexpected.pdf").exists())

    def test_unencodable_result_isolated_to_one_reply(self):
        import io
        from paperink.cli import serve

        lines = (b'{"jsonrpc":"2.0","id":1,"method":"initialize"}\n'
                 b'{"jsonrpc":"2.0","id":"bad","method":"tools/call","params":{"name":"list_fonts"}}\n'
                 b'{"jsonrpc":"2.0","id":3,"method":"ping"}\n')
        output = io.BytesIO()
        with patch("sys.stdin") as stdin, patch("sys.stdout") as stdout, \
                patch.object(self.ws, "call", return_value={"name": "\ud800"}):
            stdin.buffer = io.BytesIO(lines)
            stdout.buffer = output
            serve(self.ws)
        _, error, ping = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(error["id"], "bad")
        self.assertEqual(error["error"]["code"], -32603)
        self.assertEqual(ping, dict(jsonrpc="2.0", id=3, result={}))

    def test_stdio_discovery(self):
        messages = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-06-18"}),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/list"),
            dict(id=3, method="tools/call", params={"name": "save_project",
                                                   "arguments": {"project": "../bad.plx"}}),
        ]
        init, tools, invalid = self.run_stdio([json.dumps(dict(jsonrpc="2.0", **msg)) for msg in messages])
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual({t["name"] for t in tools["result"]["tools"]}, set(TOOLS))
        self.assertTrue(invalid["result"]["isError"])
