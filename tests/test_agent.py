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

    def test_small_scaled_metrics_in_mcp(self):
        from paperink.cli import tool_result
        doc, _ = self.ws.load(dict(project="b.plx"))
        item = doc.get_fill("fill-001")
        item.font_size_mm = 1.49999999
        item.line_height_mm = .7
        item.layout = None
        doc.save_project(self.folder / "small.plx")
        result = tool_result(self.ws, dict(name="update_block", arguments=dict(
            project="small.plx", output="edited.plx", block_id=item.id, text="一三")))
        self.assertFalse(result.get("isError"), result)
        after = self.ws.load(dict(project="edited.plx"))[0].get_fill(item.id)
        self.assertEqual((after.text, after.font_size_mm, after.line_height_mm), ("一三", 1.49999999, .7))
        for field in ("font_size_mm", "line_height_mm"):
            for value in (.0009, 2001):
                with self.assertRaises(core.PaperInkError):
                    doc.update_fill(item.id, **{field: value})
                with self.assertRaises(core.PaperInkError):
                    core.FillItem.from_dict(dict(item.to_dict(), **{field: value}))

    def test_invalid_layout_can_be_repaired(self):
        self.assertEqual(self.call("list_fonts")["fonts"][0]["count"], 4)
        self.assertEqual(self.call("check_glyphs", text="\u3000\u3000一\u00a0甲")["missing"], ["甲"])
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

    def test_font_fallback_options_and_route_preview(self):
        from tests.test_desktop import add_test_fonts
        add_test_fonts(self.ws.catalog)
        matches = self.call("check_glyphs", text="一A！1", fallback_limit=2)
        self.assertEqual(matches["fallback_fonts"], ["latin", "punct"])
        self.assertEqual(matches["missing"], ["1"])
        self.assertEqual(self.call("check_glyphs", text="A", auto_fallback=False)["missing"], ["A"])
        saved = self.call("update_block", project="b.plx", output="mixed.plx", block_id="fill-001",
                          text="一AA！1", fallback_fonts=["latin", "punct", "digits"], fallback_limit=1,
                          vertical_shift=41, variant_rate=100)
        self.assertTrue(saved["valid"])
        b, = self.call("list_blocks", project="mixed.plx", page=2)["blocks"]
        self.assertEqual(b["fallback_fonts"], ["latin", "punct", "digits"])
        self.assertEqual(b["simulation"], dict(vertical=41, variant_rate=100))
        before = self.call("get_document_info", project="mixed.plx")
        self.call("render_preview", project="mixed.plx", page=2, view="route", serpentine=True)
        self.assertEqual(before, self.call("get_document_info", project="mixed.plx"))
        for args in [dict(fallback_limit=9), dict(fallback_fonts=["bad"]), dict(fallback_fonts=["latin"]*2)]:
            with self.assertRaises(core.PaperInkError):
                self.call("check_glyphs", text="一A", **args)

    def test_batch_output(self):
        self.call("add_block", project="b.plx", page=1, text="一", output="two.plx", **self.rect)
        args = dict(project="two.plx", pages=[2, 1])
        self.call("export_pdf", output="both.pdf", **args)
        with pymupdf.open(self.folder / "both.pdf") as pdf:
            self.assertEqual(len(pdf), 2)
            self.assertLess(len(pdf[0].get_drawings()), len(pdf[1].get_drawings()))
        for tool, flags in [("export_pdf", dict(separate=True)), ("export_ink_pdf", {})]:
            result = self.call(tool, output=tool+".pdf", **flags, **args)
            self.assertEqual(result["outputs"], [tool+"-1.pdf", tool+"-2.pdf"])
        for pages in [[1, 1], [], [True], [1, 3]]:
            with self.assertRaises(core.PaperInkError):
                self.call("export_pdf", project="two.plx", pages=pages, output="invalid.pdf")
        (self.folder / "job-2.gcode").write_bytes(b"existing")
        with self.assertRaises(core.PaperInkError):
            self.call("export_gcode", output="job.gcode", **args)
        self.assertFalse((self.folder / "job-1.gcode").exists())
        for page, src, dst in [(1, "two.plx", "first.plx"), (2, "first.plx", "ready.plx")]:
            self.call("set_origin", project=src, output=dst, page=page, x_mm=10, y_mm=10)
        with patch("paperink.agent.confirm", side_effect=[True, False]) as prompt:
            with self.assertRaises(core.PaperInkError):
                self.call("export_gcode", project="ready.plx", pages=[1, 2], output="both.gcode")
            self.assertEqual(prompt.call_count, 2)
        self.assertFalse((self.folder / "both-1.gcode").exists())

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
                  random_correction=True, correction_rate=50, pair_chance=0, swap_chance=67, rewrite_gap_mm=.4)
        self.call("update_block", project="var.plx", block_id="fill-001", output="sim.plx",
                  strike_height=52, correction_strength=25)
        block, = self.call("open_project", project="sim.plx")["blocks"]
        self.assertEqual((block["variation_height"], block["variation_width"], block["variation_seed"]), (34, 23, 75))
        self.assertEqual(block["simulation"], dict(correct=True, seed=78, rate=50, strength=25, vertical=23,
                                                    height=52, pair=0, swap=67, gap=.4))
        self.call("update_block", project="sim.plx", block_id="fill-001", output="shift.plx",
                  random_strength=80, vertical_shift=17)
        changed, = self.call("open_project", project="shift.plx")["blocks"]
        self.assertEqual(changed["simulation"]["vertical"], 17)
        self.assertEqual(changed["simulation"]["rate"], 50)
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

    def test_polyline_eraser_and_search(self):
        self.assertEqual(self.call("list_fonts", query="__no_such_font__")["fonts"], [])
        ids = self.call("add_drawing", project="b.plx", page=2, output="poly.plx",
                        kind="polyline", points_mm=[[10,20],[60,20],[60,40]])["drawing_ids"]
        result = self.call("erase_drawings", project="poly.plx", page=2, output="cut.plx",
                           points_mm=[[30,5],[30,40]], radius_mm=2)
        self.assertEqual(result["changed_ids"], ids)
        item = self.ws.load({"project":"cut.plx"})[0].drawings[2][0]
        self.assertEqual(item["paths"], [[[0,0],[18,0]],[[22,0],[50,0],[50,20]]])
        self.call("set_drawings_locked", project="cut.plx", page=2, output="frozen.plx",
                  drawing_ids=ids, locked=True)
        result = self.call("erase_drawings", project="frozen.plx", page=2, output="safe.plx",
                           points_mm=[[10,20]], radius_mm=5)
        self.assertEqual(result["changed_ids"], [])

    def test_drawing_operations_and_text_order(self):
        first = self.call("add_drawing", project="b.plx", page=2, output="rect.plx", kind="rect",
                          points_mm=[[30, 60], [60, 80]])["drawing_ids"]
        second = self.call("add_drawing", project="rect.plx", page=2, output="pair.plx", kind="pen",
                           points_mm=[[70, 60], [79, 63], [90, 80]])["drawing_ids"]
        ids = first + second
        self.assertEqual(ids, [2, 3])
        def pair(name, project, output, **opts):
            return self.call(name, project=project, page=2, output=output, drawing_ids=ids, **opts)
        pair("move_drawings", "pair.plx", "move.plx", dx_mm=-2, dy_mm=5)
        original = self.ws.load({"project": "move.plx"})[0].drawings[2]
        self.assertEqual([(b["x"], b["y"]) for b in original], [(28, 65), (68, 65)])
        source = "move.plx"
        for i, effect in enumerate(("dash", "right", "flip_x", "flip_x", "left", "solid")):
            out = f"step{i}.plx"
            pair("transform_drawings", source, out, effect=effect)
            source = out
            if i == 1:
                result = self.call("list_drawings", project=source, page=2)["drawings"]
                self.assertTrue(all(b["dashed"] and b["path_count"] > 1 for b in result))
                self.assertEqual([(b["x_mm"], b["y_mm"]) for b in result], [(48, 45), (48, 85)])
        doc, _ = self.ws.load({"project": source})
        self.assertEqual(doc.drawings[2], original)
        self.assertEqual([p["fill_id"] for p in doc.preview_paths(2)], ["fill-001"]*8+["drawing-2", "drawing-3"])
        pair("set_drawings_locked", source, "locked.plx", locked=True)
        for name, opts in (("move_drawings", dict(dx_mm=0, dy_mm=1)),
                           ("transform_drawings", dict(effect="flip_y")), ("delete_drawings", {})):
            with self.assertRaisesRegex(core.PaperInkError, "锁定"):
                pair(name, "locked.plx", "blocked.plx", **opts)
        self.assertFalse((self.folder / "blocked.plx").exists())
        copied = pair("copy_drawings", "locked.plx", "copy.plx", dx_mm=10, dy_mm=25)
        self.assertEqual(copied["drawing_ids"], [4, 5])
        pair("set_drawings_locked", "copy.plx", "free.plx", locked=False)
        pair("delete_drawings", "free.plx", "remaining.plx")
        data = self.call("open_project", project="remaining.plx")
        self.assertEqual([d["id"] for d in data["drawings"]], [4, 5])
        self.assertEqual(len(data["blocks"]), 1)

    def test_drawing_import_and_limits(self):
        (self.folder/"lines.nc").write_text("G21\nG90\nG0 X-10 Y5\nG1 X20 Y10\nG0 X25\nG1 Y20\n", "ascii")
        result = self.call("import_gcode", project="a.plx", gcode_file="lines.nc", origin_x_mm=20,
                           origin_y_mm=30, output="import.plx")
        self.assertEqual(result["drawing_ids"], [1, 2])
        self.assertTrue(result["valid"])
        self.assertEqual(self.call("list_drawings", project="import.plx")["drawings"][0]["x_mm"], 10)
        self.call("export_ink_pdf", project="import.plx", output="import-ink.pdf")
        with pymupdf.open(self.folder/"import-ink.pdf") as pdf:
            self.assertEqual(len(pdf[0].get_drawings()), 2)
        for name, args in (
                ("add_drawing", dict(points_mm=[[True, 0]], kind="pen")),
                ("add_drawing", dict(points_mm=[[float("nan"), 0]], kind="pen")),
                ("add_drawing", dict(points_mm=[[0, 0], [220, 50]], kind="rect")),
                ("delete_drawings", dict(drawing_ids=[1, 1])),
                ("delete_drawings", dict(drawing_ids=[1, 2], page=2)),
                ("copy_drawings", dict(drawing_ids=[2], dx_mm=-90)),
                ("import_gcode", dict(gcode_file="../lines.nc")),
                ("set_paper_size", dict(width_mm=20, height_mm=30))):
            with self.assertRaises(core.PaperInkError):
                self.call(name, project="import.plx", output="invalid.plx", **args)
        self.assertFalse((self.folder/"invalid.plx").exists())

    def test_pattern_cli_mcp_and_route(self):
        cmd = [sys.executable, "-B", "-m", "paperink.cli", "--workspace", str(self.folder)]
        def cli(*args):
            return json.loads(subprocess.run(cmd + list(args), check=True, capture_output=True,
                                             timeout=30).stdout)["result"]
        cli("create-blank", "--output", "start.plx")
        ids = cli("add-drawing", "start.plx", "--kind", "rect", "--points-mm", "[[10,10],[30,30]]",
                  "--hatch", "--dashed", "--dash-pitch", "2.5", "--hatch-pitch", "1",
                  "--hatch-angle", "60", "--output", "shape.plx")["drawing_ids"]
        def request(i, name, **args):
            return json.dumps(dict(jsonrpc="2.0", id=i, method="tools/call",
                                   params=dict(name=name, arguments=args)))
        results = self.run_stdio([json.dumps(dict(jsonrpc="2.0", id=1, method="initialize")),
            request(2, "transform_drawings", project="shape.plx", drawing_ids=ids, effect="pattern",
                    hatch_angle=30, output="edited.plx"),
            request(3, "list_drawings", project="edited.plx"),
            request(4, "render_preview", project="edited.plx", view="route"),
            request(5, "transform_drawings", project="shape.plx", drawing_ids=ids, effect="pattern",
                    hatch_pitch=.5, output="invalid.plx")])
        item, = json.loads(results[2]["result"]["content"][0]["text"])["drawings"]
        self.assertEqual((item["hatch"], item["hatch_angle"], item["dash_pitch"]), (True, 30, 2.5))
        self.assertEqual(results[3]["result"]["content"][1]["type"], "image")
        self.assertTrue(results[4]["result"]["isError"])
        self.assertFalse((self.folder / "invalid.plx").exists())
        for view in ("ink", "route"):
            cli("render-preview", "edited.plx", "--view", view, "--output", view+".png")
        self.assertNotEqual((self.folder / "route.png").read_bytes(), (self.folder / "ink.png").read_bytes())

    def test_cli_to_mcp_drawings(self):
        def cli(*args):
            cmd = [sys.executable, "-B", "-m", "paperink.cli", "--workspace", str(self.folder), *args]
            result = subprocess.run(cmd, check=True, capture_output=True, timeout=30)
            return json.loads(result.stdout)["result"]
        cli("create-blank", "--output", "start.plx")
        ids = cli("add-drawing", "start.plx", "--kind", "arrow", "--points-mm",
                  "[[20,30],[60,50]]", "--dashed", "--output", "arrow.plx")["drawing_ids"]
        cli("move-drawings", "arrow.plx", "--drawing-ids", str(ids[0]), "--dx-mm", "3",
            "--dy-mm", "4", "--output", "moved.plx")
        requests = [dict(id=1, method="initialize")]
        for i, (name, args) in enumerate([
                ("transform_drawings", dict(project="moved.plx", drawing_ids=ids, effect="solid", output="solid.plx")),
                ("list_drawings", dict(project="solid.plx")),
                ("delete_drawings", dict(project="solid.plx", drawing_ids=[True], output="bad.plx")),
                ("render_preview", dict(project="solid.plx"))], 2):
            requests.append(dict(id=i, method="tools/call", params=dict(name=name, arguments=args)))
        _, change, listing, failure, preview = self.run_stdio([json.dumps(dict(jsonrpc="2.0", **msg)) for msg in requests])
        self.assertNotIn("isError", change["result"])
        item, = json.loads(listing["result"]["content"][0]["text"])["drawings"]
        self.assertEqual((item["x_mm"], item["y_mm"], item["path_count"], item["dashed"]), (23, 34, 2, False))
        self.assertTrue(failure["result"]["isError"])
        self.assertEqual(preview["result"]["content"][1]["type"], "image")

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
