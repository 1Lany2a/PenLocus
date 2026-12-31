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


def add_test_fonts(catalog):
    for key, chars in (("latin", "A一"), ("punct", "！"), ("other", "A"), ("digits", "1")):
        variants = {}
        for char in chars:
            count = 2 if key == "latin" and char == "A" else 1
            variants[char] = [dict(id=f"{key}-{char}-{i}", advance_mm=4+i,
                                   strokes=[[[1, 1+i], [3, 4]]]) for i in range(count)]
        catalog.fonts[key] = catalog._load_font(key, dict(name=key, variants=variants))


class DesktopTests(TestCase):
    def test_current_save_and_save_as(self):
        self.call("save")
        initial = self.root / "output.plx"
        self.session.pick = lambda *args: self.fail("Unexpected picker")
        self.block["text"] = "一"
        self.call("save")
        before = initial.read_bytes()
        self.assertEqual(json.loads(before)["fills_by_page"]["1"][0]["text"], "一")
        self.session.pick = lambda *args: None
        self.assertIsNone(self.session.execute("save", dict(self.state, saveAs=True)))
        self.assertEqual(self.session.project, initial)
        other = self.root / "copy.plx"
        self.session.pick = lambda *args: other
        self.session.execute("save", dict(self.state, saveAs=True))
        self.session.pick = lambda *args: self.fail("Unexpected picker")
        self.block["text"] = "二"
        self.call("save")
        self.assertEqual(initial.read_bytes(), before)
        self.assertEqual(core.Document.load_project(other, None, self.catalog)[0].fills(1)[0].text, "二")
        other.write_bytes(before)
        with self.assertRaises(core.PaperInkError):
            self.call("save")
        self.assertEqual(other.read_bytes(), before)

    def test_blank_pdf_collision_and_reopen(self):
        originals = {}
        for name in ("output.pdf", "output.source.pdf", "output.source-2.pdf"):
            file = self.root / name
            originals[file] = name.encode()
            file.write_bytes(originals[file])
        self.call("save")
        project = self.root / "output.plx"
        pdf = self.root / "output.source-3.pdf"
        self.assertEqual(json.loads(project.read_bytes())["pdf_filename"], pdf.name)
        self.assertEqual(pdf.read_bytes(), self.session.doc._source_bytes)
        originals[pdf] = pdf.read_bytes()
        self.block["text"] = "一三"
        self.call("save")
        self.assertEqual(self.call("open")["pages"][0][0]["text"], "一三")
        for file, data in originals.items():
            self.assertEqual(file.read_bytes(), data)

    def test_save_as_protects_existing_files(self):
        target = self.root / "output.plx"
        target.write_bytes(b"untouched")
        with self.assertRaisesRegex(core.PaperInkError, "工程文件已存在"):
            self.call("save")
        self.assertIsNone(self.session.project)
        self.assertFalse(target.with_suffix(".pdf").exists())
        original = self.root / "first.plx"
        self.session.pick = lambda *args: original
        self.call("save")
        before = original.read_bytes()
        self.session.pick = lambda *args: target
        with self.assertRaisesRegex(core.PaperInkError, "工程文件已存在"):
            self.session.execute("save", dict(self.state, saveAs=True))
        self.assertEqual(self.session.project, original)
        self.assertEqual(target.read_bytes(), b"untouched")
        other = self.root / "other"
        other.mkdir()
        (other / "copy.pdf").write_bytes(b"existing")
        self.session.pick = lambda *args: other / "copy.plx"
        self.session.execute("save", dict(self.state, saveAs=True))
        self.assertEqual((other / "copy.pdf").read_bytes(), b"existing")
        self.assertEqual(original.read_bytes(), before)
        self.assertEqual(self.call("open")["pages"][0][0]["text"], self.block["text"])

    def test_create_only_rejects_late_collision(self):
        path = self.root / "output.pdf"
        write = core._atomic_write

        def race(dest, data, **kwargs):
            if dest == path:
                with path.open("xb") as stream:
                    stream.write(b"claimed")
            return write(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", race):
            with self.assertRaisesRegex(core.PaperInkError, "文件名已被占用"):
                self.call("save")
        self.assertEqual(path.read_bytes(), b"claimed")
        self.assertFalse((self.root / "output.plx").exists())
        self.call("save")
        self.assertEqual(path.read_bytes(), b"claimed")

    def test_late_project_collision_reports_retained_pdf(self):
        target = self.root / "output.plx"
        write = core._atomic_write

        def claim(path, data, **kwargs):
            if path == target:
                path.write_bytes(b"claimed")
            return write(path, data, **kwargs)

        with patch.object(core, "_atomic_write", claim):
            with self.assertRaisesRegex(core.PaperInkError, "未保存.*output.pdf"):
                self.call("save")
        self.assertEqual(target.read_bytes(), b"claimed")
        self.assertEqual(target.with_suffix(".pdf").read_bytes(), self.session.doc._source_bytes)
        self.assertIsNone(self.session.project)

    def test_external_change_during_staging(self):
        self.call("save")
        path = self.session.project
        write = core._atomic_write

        def race(dest, data, **kwargs):
            if dest == path:
                dest.write_bytes(b"external")
            return write(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", race):
            with self.assertRaisesRegex(core.PaperInkError, "外部更改"):
                self.call("save")
        self.assertEqual(path.read_bytes(), b"external")

    def test_concurrent_sessions_only_one_wins(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        self.call("save")
        other = Session(self.catalog, self.session.pick)
        state = dict(other.open("open"), page=1)
        state["pages"][0][0]["text"] = "一"
        self.block["text"] = "二"
        documents = [(self.session, self.session.snapshot(self.state)), (other, other.snapshot(state))]
        barrier = Barrier(2, timeout=10)
        write = core._atomic_write

        def race(path, data, **kwargs):
            barrier.wait()
            return write(path, data, **kwargs)

        def save(pair):
            session, doc = pair
            try:
                session.save(doc, 1)
            except core.PaperInkError:
                return None
            return doc.fills(1)[0].text

        with patch.object(core, "_atomic_write", race), ThreadPoolExecutor(2) as pool:
            winners = list(filter(None, pool.map(save, documents)))
        self.assertEqual(winners, [self.call("open")["pages"][0][0]["text"]])
        self.assertFalse(list(self.root.glob("*.lock")))

    def test_serpentine_small_lines_after_fit(self):
        self.block.update(text="一二\n三十", size=1.4, line=1.9, w=50, h=24)
        for target in ([105, 148.5], [210, 297]):
            result = self.session.execute("fitPage", dict(self.state, target=target))
            self.state.update(sizes=[target], pages=[result["blocks"]], frames={"1": result["frame"]})
            doc = self.session.snapshot(self.state)
            strokes = doc.machine_plan(1, serpentine=True)["pen_down_strokes"]
            self.assertEqual("".join(s["char"] for s in strokes), "一二二十十三三三")

    def test_fit_round_trip_and_cache(self):
        self.block.update(runs={"0": {"gap": .6, "size": 6}}, paras={"0": {"line": 12}})
        self.state["pages"][0].append(dict(id=2, kind="line", x=11, y=21, w=18, h=12,
                                          paths=[[[0, 0], [18, 12]]]))
        self.layout()
        with patch.object(core.Document, "_layout", side_effect=AssertionError("unexpected layout")):
            original = self.call("pathPreview")
        self.block["text"] = "一二三"
        self.assertNotEqual(self.call("pathPreview"), original)
        self.block["text"] = "一二三十"
        size = self.state["sizes"][0]
        for target in ([210, 148], size):
            result = self.session.execute("fitPage", dict(self.state, target=target))
            self.state.update(sizes=[target], anchors=[None], pages=[result["blocks"]], frames={"1": result["frame"]})
            if target != size:
                self.call("save")
                self.state = dict(self.call("open"), page=1)
                self.assertEqual(self.state["frames"], {"1": size})
                self.assertTrue(self.state["initialInk"])
                self.assertIsNone(self.state["anchors"][0])
                self.assertAlmostEqual(self.state["pages"][0][0]["runs"]["0"]["size"], 6*148/size[1])
        for a, b in zip(original, self.call("pathPreview"), strict=True):
            for (x, y), (u, v) in zip(a, b, strict=True):
                self.assertAlmostEqual(x, u, delta=.003)
                self.assertAlmostEqual(y, v, delta=.003)

    def test_zero_width_tracking(self):
        self.block.update(text="一二", gap=1.5, w=18)
        original = self.layout()
        self.block.update(text="\ufeff一\u200b\ufeff二\u200b", runs={"2": {"gap": 5, "size": 12}})
        result = self.layout()
        self.assertEqual(result["path"], original["path"])
        self.assertEqual(len(result["lines"]), 1)
        self.assertEqual(result["lines"][0]["w"], original["lines"][0]["w"])
        self.assertEqual(result["lines"][0]["z"], 6)

    def legacy_project(self):
        self.block.update(text="一二三十一二三十", locked=True,
                          simulation=dict(correct=True, rate=100, pair=100, strength=50, seed=84))
        doc = self.session.snapshot(self.state)
        item = doc.fills(1)[0]
        item.layout = doc._layout(item, legacy=True)
        item.layout_state = "valid"
        item.layout_sha256 = core.digest_obj(item.layout)
        expected = doc.preview_paths(1)
        self.assertEqual(core.digest_obj(expected)[:12], "d4f15b7b003f")
        doc.save_project(self.root / "output.plx", self.root / "output.pdf")
        return item, expected

    def test_agent_locked_v120_corrections(self):
        from paperink.agent import Workspace
        from paperink.cli import tool_result
        item, expected = self.legacy_project()
        ws = Workspace(self.root, self.root / "library")
        ws.catalog = self.catalog
        src = self.root / "output.plx"
        original = src.read_bytes()
        result = tool_result(ws, dict(name="save_project", arguments=dict(project=src.name, output="copy.plx")))
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(src.read_bytes(), original)
        self.assertEqual(core.Document.load_project(self.root / "copy.plx", None, self.catalog)[0].preview_paths(1), expected)
        ws.call("set_blocks_locked", dict(project=src.name, block_ids=[item.id], locked=False, output="free.plx"))
        ws.call("update_block", dict(project="free.plx", block_id=item.id, correction_strength=80, output="edit.plx"))
        edited = ws.load(dict(project="edit.plx"))[0].preview_paths(1)
        self.assertNotEqual(edited, expected)
        ws.call("set_blocks_locked", dict(project="edit.plx", block_ids=[item.id], locked=True, output="locked.plx"))
        self.assertEqual(ws.load(dict(project="locked.plx"))[0].preview_paths(1), edited)

        forged = json.loads(original)
        block = forged["fills_by_page"]["1"][0]
        block["layout"]["placements"][0]["strokes_mm"][0][0][0] += 1
        block["layout_sha256"] = core.digest_obj(block["layout"])
        (self.root / "forged.plx").write_text(json.dumps(forged), encoding="utf8")
        with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
            ws.call("save_project", dict(project="forged.plx", output="bad.plx"))
        self.assertFalse((self.root / "bad.plx").exists())

    def test_locked_v120_corrections(self):
        item, expected = self.legacy_project()
        from paperink.desktop import ink_data
        for _ in range(2):
            self.state = dict(self.call("open"), page=1)
            self.block = self.state["pages"][0][0]
            self.assertEqual(self.layout()["path"], ink_data(item.layout)["path"])
            self.assertEqual(self.session.snapshot(self.state).preview_paths(1), expected)
            self.call("save")
        original = self.state["sizes"][0]
        for size in ([148, 210], [297, 420], [215.9, 279.4], [297, 210], original):
            self.fit_sheet(size)
            before = self.session.snapshot(self.state).preview_paths(1)
            self.assertEqual(len(before), 36)
            self.call("save")
            self.state = dict(self.call("open"), page=1)
            self.assertEqual(self.session.snapshot(self.state).preview_paths(1), before)
        self.assertEqual(before, expected)
        self.state["pages"][0][0]["locked"] = False
        self.assertNotEqual(self.session.snapshot(self.state).preview_paths(1), expected)

    def fit_sheet(self, size):
        result = self.session.execute("fitPage", dict(self.state, target=size))
        self.state.update(pages=[result["blocks"]], frames={"1": result["frame"]},
                          sizes=[size], anchors=[None])

    def test_fitted_run_metrics(self):
        self.block.update(text="一二", size=12, line=20, runs={"0": {"size": 12, "gap": 7}},
                          paras={"0": {"line": 22}})
        for size in ([420, 594], [105, 148], [90, 120], [210, 297]):
            self.fit_sheet(size)
            b = self.state["pages"][0][0]
            self.assertAlmostEqual(b["size"], b["runs"]["0"]["size"])
            self.assertAlmostEqual(b["size"]/12, b["paras"]["0"]["line"]/22)
            self.assertAlmostEqual(b["size"]/12, b["runs"]["0"]["gap"]/7)

    def test_dense_fit_rejected_before_apply(self):
        self.state["pages"] = [[dict(kind="pen", id=1, x=20, y=20, w=1, h=1,
                                     paths=[[[0, 0], [.001, 0], [.002, 0], [1, 1]]])]]
        before = json.dumps(self.state)
        with self.assertRaisesRegex(core.PaperInkError, "0.001 mm"):
            self.fit_sheet([105, 148.5])
        self.assertEqual(before, json.dumps(self.state))

    def test_letter_background_tracks_ink(self):
        from paperink.preview import composite_pdf_files
        mm = 72 / 25.4
        source = self.root / "form.pdf"
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=210*mm, height=297*mm)
            for x in (30, 180):
                page.draw_line((x*mm, 30*mm), (x*mm, 40*mm), color=(1, 0, 0))
            pdf.save(source)
        self.session.pick = lambda *args: source
        self.state = dict(self.session.open("import"), page=1)
        self.state["pages"] = [[dict(id=i, kind="line", x=x, y=30, w=0, h=10,
                                     paths=[[[0, 0], [0, 10]]]) for i, x in enumerate((30, 180), 1)]]
        self.fit_sheet([215.9, 279.4])
        doc = self.session.snapshot(self.state)
        output = composite_pdf_files(doc, [1], merge=True)["PenLocus.pdf"]
        with pymupdf.open(stream=output, filetype="pdf") as pdf:
            marks = pdf[0].get_drawings()
            printed = sorted(m["rect"].x0/mm for m in marks if m["color"] == (1, 0, 0))
            self.assertEqual(len(printed), 2)
            for x, stroke in zip(printed, doc.preview_paths(1), strict=True):
                self.assertAlmostEqual(x, stroke["points_mm"][0][0], delta=.002)
            self.assertAlmostEqual(printed[1]-printed[0], 150*279.4/297, delta=.002)

    def test_fullwidth_indents_and_missing_positions(self):
        self.block["text"] = "一\n\u3000\u3000二\u00a0三\u200b十"
        result = self.layout()
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["fallbacks"], [])
        self.assertEqual(result["menus"], [])
        row = result["lines"][1]
        self.assertAlmostEqual(row["chars"][2]["x"], 13.7)
        self.assertEqual(row["chars"][2]["i"], 4)
        self.assertEqual(row["chars"][5]["w"], 0)
        self.block["text"] += "雪"
        result = self.layout()
        self.assertEqual(result["missing"], ["雪"])
        self.assertEqual([c["i"] for c in result["lines"][1]["chars"] if c.get("missing")], [9])

    def test_missing_cells_respect_local_fonts_and_utf16_offsets(self):
        add_test_fonts(self.catalog)
        self.state.update(self.session.execute("blank", {}))
        self.state["fontPolicy"] = dict(auto=False, limit=3)
        self.block.update(text="A😀AA", runs={"3": {"font": 1}})
        result = self.layout()
        self.assertEqual([c["i"] for c in result["lines"][0]["chars"] if c.get("missing")], [0, 1, 4])
        self.block["fallbacks"] = [1]
        result = self.layout()
        self.assertEqual([c["i"] for c in result["lines"][0]["chars"] if c.get("missing")], [1])

    def test_font_fallback_order_limit_and_persistence(self):
        add_test_fonts(self.catalog)
        self.state = dict(self.session.execute("blank", {}), page=1)
        self.block.update(text="一A！1", simulation={"variant_rate": 100})
        self.state["pages"][0].append(self.block)
        self.state["anchors"][0] = {"x": 10, "y": 12}
        result = self.layout()
        self.assertEqual(result["fallbacks"], [1, 2, 4])
        self.assertTrue(result["multi"])
        self.assertFalse(result["missing"])
        self.state["fontPolicy"] = dict(auto=False, limit=3)
        self.assertEqual(self.layout()["fallbacks"], [])
        self.assertEqual(set(self.layout()["missing"]), set("A！1"))
        self.block["fallbacks"] = [3, 2, 4]
        self.assertEqual(self.layout()["fallbacks"], [3, 2, 4])
        self.assertFalse(self.layout()["multi"])
        self.state["fontPolicy"].update(auto=True, limit=1)
        self.assertEqual(self.layout()["fallbacks"], [3, 2, 4])
        self.block["fallbacks"] = [3]
        self.assertEqual(set(self.layout()["missing"]), set("！1"))
        with self.assertRaises(core.PaperInkError):
            self.call("review")
        self.state["fontPolicy"]["limit"] = 3
        self.block.update(text="一AA！1", runs={"1": {"font": 1}})
        doc = self.session.snapshot(self.state)
        layout = doc._layout(doc.fills(1)[0])
        self.assertEqual([g["font_key"] for g in layout["placements"]],
                         ["line-demo", "latin", "other", "punct", "digits"])
        self.call("review")
        self.call("gcode")
        self.call("save")
        reopened = self.call("open")["pages"][0][0]
        self.assertEqual(reopened["fallbacks"], [3, 2, 4])
        self.assertEqual(reopened["simulation"]["variant_rate"], 100)
        self.assertEqual(self.session.execute("layout", dict(self.state, version=self.session.version,
                                                             blocks=[reopened]))[0]["missing"], [])

    def test_saved_fallbacks_survive_lower_limit(self):
        add_test_fonts(self.catalog)
        for char in "BC":
            self.catalog.fonts[char] = self.catalog._load_font(char, dict(name=char, variants={
                char: [dict(id=char, advance_mm=4, strokes=[[[1, 1], [2, 3]]])]}))
        self.state = dict(self.session.execute("blank", {}), page=1, fontPolicy=dict(auto=True, limit=5))
        self.block.update(text="一A！1BC", locked=True)
        self.state["pages"][0].append(self.block)
        self.state["anchors"][0] = {"x": 10, "y": 12}
        before = self.layout()
        self.assertEqual(before["fallbacks"], [1, 2, 4, 5, 6])
        self.state["returnFallbacks"] = True
        self.assertEqual(self.call("save")["fallbacks"][1], before["fallbacks"])
        self.session = Session(self.catalog, lambda *args: self.root / "output.plx")
        self.state = dict(self.call("open"), page=1, numbers=[1])
        self.block = self.state["pages"][0][0]
        self.assertTrue(self.block["locked"])
        for auto in (True, False):
            self.state["fontPolicy"] = dict(auto=auto, limit=3)
            self.assertEqual(self.layout(), before)
            self.assertEqual(self.call("batchReview")[0]["page"], 1)
        self.block.update(locked=False, fallbacks=[1, 2])
        self.state["fontPolicy"]["auto"] = True
        self.assertEqual(self.layout()["fallbacks"], [1, 2, 4])
        self.assertEqual(set(self.layout()["missing"]), {"B", "C"})

    def test_unavailable_collection_candidate(self):
        import gzip
        members = []
        for i, char in enumerate("一AZ"):
            key = f"cx_font_id_{i}"
            face = dict(key=key, name=key, variants={
                char: [dict(id=char, advance_mm=4, strokes=[[[1, 1], [2, 3]]])]})
            data = gzip.compress(json.dumps(dict(schema=core.FONT_MEMBER_SCHEMA, font=face)).encode())
            path = self.root / f"{i}.gz"
            if i != 2:
                path.write_bytes(data)
            members.append(dict(key=key, name=key, declared_count=1, file=path.name,
                                file_bytes=len(data), file_sha256=core.digest_bytes(data)))
        manifest = self.root / "collection.json"
        manifest.write_text(json.dumps(dict(schema=core.FONT_COLLECTION_SCHEMA, fonts=members)))
        self.session = Session(core.GlyphCatalog(manifest), None)
        self.state = dict(self.session.execute("blank", {}), page=1, fontPolicy=dict(auto=False, limit=1))
        self.block.update(text="一A", fallbacks=[1])
        self.state["pages"][0].append(self.block)
        self.assertFalse(self.layout()["missing"])
        self.assertEqual(self.layout()["menus"], [[1]])
        self.assertEqual(self.layout()["skippedFonts"], [2])
        self.session.snapshot(self.state)
        self.state["fontPolicy"]["auto"] = True
        self.block["fallbacks"] = []
        self.assertEqual(self.layout()["fallbacks"], [1])
        self.block["fallbacks"] = [2]
        with self.assertRaisesRegex(core.PaperInkError, "字库文件缺失"):
            self.layout()
        self.block.update(font=2, fallbacks=[])
        with self.assertRaisesRegex(core.PaperInkError, "字库文件缺失"):
            self.layout()

    def test_glyph_variant_frequency(self):
        add_test_fonts(self.catalog)
        self.state = dict(self.session.execute("blank", {}), page=1)
        self.state["pages"][0].append(self.block)
        self.block.update(text="AAAA", simulation={"variant_rate": 100})
        def glyphs():
            doc = self.session.snapshot(self.state)
            return [g["glyph_id"] for g in doc._layout(doc.fills(1)[0])["placements"]]
        ids = glyphs()
        self.assertEqual(ids, glyphs())
        self.assertEqual(ids[:2], ids[2:])
        self.assertNotEqual(ids[0], ids[1])
        self.block["simulation"]["variant_rate"] = 0
        self.assertEqual(glyphs(), [ids[0]]*4)
        self.block["simulation"]["variant_rate"] = 101
        with self.assertRaises(core.PaperInkError):
            self.layout()
        self.block.update(simulation={}, text="一")
        self.assertEqual(self.layout()["fallbacks"], [])
        self.assertFalse(self.layout()["multi"])

    def test_composite_visual_alignment(self):
        path = self.root / "source.pdf"
        with pymupdf.open() as pdf:
            for i, angle in enumerate((0, 90, 180, 270, 0, 0, 90)):
                page = pdf.new_page(width=400, height=600)
                if i != 5:
                    page.draw_rect((50, 80, 110, 140), color=None, fill=(1, 0, 0))
                    page.draw_rect((300, 430, 320, 450), color=None, fill=(0, 0, 1))
                    page.insert_text((60, 60), "FORM")
                if i in (4, 6):
                    field = pymupdf.Widget()
                    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
                    field.field_name = f"name{i}"
                    field.field_value = "VISIBLE FORM VALUE"
                    field.rect = pymupdf.Rect(60, 200, 330, 240)
                    page.add_widget(field)
                if i >= 4:
                    page.add_freetext_annot((60, 300, 340, 350), "VISIBLE ANNOTATION")
                page.set_cropbox((25, 40, 375, 560))
                page.set_rotation(angle)
            pdf.save(path)
        raw = path.read_bytes()
        self.session.pick = lambda ext, name=None: path
        state = self.session.execute("import", {})
        state.update(page=1, numbers=list(range(1, 8)))
        state["sizes"][6][0] *= 2
        self.session.pick = lambda ext, name=None: self.root / name if name else self.root
        self.session.execute("mergedPdf", state)
        self.session.execute("fullPages", state)
        with pymupdf.open(path) as src, pymupdf.open(self.root / "PenLocus.pdf") as merged:
            for i, page in enumerate(src):
                matrix = pymupdf.Matrix(2 if i == 6 else 1, 1)
                expected = page.get_pixmap(matrix=matrix)
                with pymupdf.open(self.root / f"PenLocus-{i+1}.pdf") as single:
                    for result in (single[0], merged[i]):
                        self.assertEqual(result.rect, page.rect * matrix)
                        self.assertEqual(result.get_pixmap().digest, expected.digest, i)
                        self.assertFalse(result.get_images())
                        if i >= 4:
                            self.assertIn("VISIBLE ANNOTATION", result.get_text())
                        if i in (4, 6):
                            self.assertIn("VISIBLE FORM VALUE", result.get_text())
        # The 90 degree page's visible red square occupies (420,25)-(480,85).
        state.update(numbers=[2])
        state["pages"][1].append(dict(id=1, kind="line", x=155, y=20, paths=[[[0, 0], [8, 0]]]))
        self.session.pick = lambda *args: self.root / "marked.pdf"
        self.session.execute("mergedPdf", state)
        with pymupdf.open(self.root / "marked.pdf") as marked:
            pixels = marked[0].get_pixmap(matrix=pymupdf.Matrix(2, 2))
            self.assertEqual(pixels.pixel(900, 100), (255, 0, 0))
            self.assertLess(pixels.pixel(900, 113)[0], 80)
        self.assertEqual(path.read_bytes(), raw)

    def test_dynamic_form_stops_before_writing(self):
        path = self.root / "dynamic.pdf"
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.xref_set_key(pdf.pdf_catalog(), "AcroForm", "<< /XFA [] >>")
            pdf.save(path)
        self.session.pick = lambda *args: path
        state = self.session.execute("import", {})
        state.update(page=1, numbers=[1])
        self.session.pick = lambda *args: self.fail("Unexpected output dialog")
        for action in ("mergedPdf", "fullPages"):
            with self.assertRaisesRegex(core.PaperInkError, "XFA"):
                self.session.execute(action, state)

    def test_export_selection(self):
        with pymupdf.open() as source:
            for width in (400, 420, 450):
                source.new_page(width=width, height=600).insert_text((25, 25), str(width))
            source.save(self.root / "input.pdf")
        self.session.pick = lambda ext, name=None: self.root / "input.pdf"
        state = self.session.execute("import", {})
        state.update(page=2, numbers=[1, 3])
        for n in state["numbers"]:
            state["pages"][n-1].append(dict(self.block, id=n, w=100))
            state["anchors"][n-1] = dict(x=10, y=12)
        self.session.pick = lambda ext, name=None: self.root / name if name else self.root
        run = lambda op: self.session.execute(op, state)
        with pymupdf.open(self.root / run("mergedPdf")) as result:
            self.assertEqual([p.get_text().strip() for p in result], ["400", "450"])
            self.assertTrue(all(p.get_drawings() for p in result))
        run("inkPages")
        with pymupdf.open(self.root / "PenLocus-1.pdf") as ink:
            self.assertFalse(ink[0].get_text())
        with self.assertRaises(core.PaperInkError):
            run("fullPages")
        self.assertFalse((self.root / "PenLocus-2.pdf").exists())
        state["anchors"][0]["suggested"] = True
        with self.assertRaises(core.PaperInkError):
            run("batchReview")
        del state["anchors"][0]["suggested"]
        self.assertEqual([r["page"] for r in run("batchReview")], [1, 3])
        state["numbers"] = [3]
        with self.assertRaises(core.PaperInkError):
            run("batchGcode")
        state["numbers"] = [1, 3]
        run("batchGcode")
        self.assertEqual(len(list(self.root.glob("*.gcode"))), 2)

    def test_vertical_shift(self):
        self.block.update(random=True)
        doc = self.session.snapshot(self.state)
        before = doc._layout(doc.fills(1)[0])
        self.block["simulation"] = {"vertical": 80}
        doc = self.session.snapshot(self.state)
        after = doc._layout(doc.fills(1)[0])
        offsets = []
        for a, b in zip(before["placements"], after["placements"]):
            delta = {round(q[1] - p[1], 4) for s, t in zip(a["strokes_mm"], b["strokes_mm"])
                     for p, q in zip(s, t)}
            self.assertEqual(len(delta), 1)
            offsets.append(delta.pop())
        self.assertGreater(len(set(offsets)), 1)
        self.call("save")
        self.assertEqual(self.call("open")["pages"][0][0]["simulation"]["vertical"], 80)

    def test_native_filters(self):
        from types import SimpleNamespace
        import sys
        from importlib.util import find_spec
        if sys.platform != "win32" and find_spec("webview") is None:
            self.skipTest("Native filter parsing requires optional pywebview on this platform")
        from webview.util import parse_file_type
        from paperink.desktop import choose
        def dialog(kind, save_filename, file_types):
            filters.append(parse_file_type(file_types[0])[1])
        window = SimpleNamespace(native=SimpleNamespace(Invoke=lambda f: f()), create_file_dialog=dialog)
        filters = []
        with patch.dict("sys.modules", System=SimpleNamespace(Action=lambda f: f)):
            for ext in ("gcode", "plx", "pdf", "font"):
                self.assertIsNone(choose(window, ext))
        self.assertEqual(filters[:2], ["*.gcode;*.nc;*.tap;*.ngc", "*.plx;*.paperink"])

    def test_modal_precision(self):
        from paperink.drawing import read_strokes
        path = self.root / "relative.gcode"
        for step in ("0.1234", "0.0006", "0.1235", "-0.1234"):
            path.write_text("G21 G90 G0 X0 Y0\nG91 G1\n" + f"X{step} Y{step}\n"*1000)
            line, = read_strokes(path)
            self.assertAlmostEqual(line[-1][0], float(step)*1000)
            self.assertTrue(all(a != b for a, b in zip(line, line[1:])))
            for x, y in line:
                self.assertEqual(x, y)
        path.write_text("G90 G0 X1.0004\nG1 Z0.0001\nG91 X0.0001\nX0.0002\nZ-0.0001\nG90 G0 X2\n")
        self.assertEqual(read_strokes(path), [[[1., 0.], [1.001, 0.]]])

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

    def local_session(self, face):
        with patch.object(core, "FONTS_DEFAULT", self.root / "demo.json"):
            catalog = core.GlyphCatalog()
        return Session(catalog, lambda ext, name=None: face if ext == "font" else self.root / ("local." + ext),
                       self.root / "fonts")

    def test_font_import_preview_export_and_reopen(self):
        face = self.root / "sample.ttf"
        face.write_bytes(pymupdf.Font("china-s").buffer)
        self.session = self.local_session(face)
        self.session.open("blank")
        before = self.layout()
        names = self.call("importFont")
        self.assertEqual(len(names), 2)
        self.assertIn("轮廓", names[-1])
        self.assertEqual(before, self.layout())
        self.block.update(text="一A，春")
        fallback = self.layout()
        self.assertEqual(fallback["fallbacks"], [1])
        self.assertFalse(fallback["missing"])
        self.assertFalse(fallback["multi"])
        sample = self.session.execute("fontSample", dict(self.state, font=1, text="春风"))
        self.assertTrue(sample["path"])
        self.assertFalse(sample["missing"])
        self.block.update(text="春风一二", font=1, runs={"2": {"font": 0}})
        expected = self.layout()
        self.assertFalse(expected["missing"])
        self.assertFalse(expected["overflow"])
        self.call("save")
        self.call("review")
        self.call("gcode")
        self.assertTrue((self.root / "local.gcode").is_file())
        with self.assertRaisesRegex(core.PaperInkError, "缺少本地字体"):
            core.Document.load_project(self.root / "local.plx", None, self.catalog)
        self.session = self.local_session(None)
        self.state = dict(self.call("open"), page=1)
        self.block = self.state["pages"][0][0]
        self.assertEqual(expected, self.layout())
        self.assertEqual(self.state["fonts"], names)

    def test_stroke_font_and_rejected_imports(self):
        import gzip
        from paperink.open_strokes import demo_catalog
        face = self.root / "sample.json.gz"
        raw = demo_catalog()
        raw["fonts"][0]["name"] = "测试笔画"
        face.write_bytes(gzip.compress(json.dumps(raw).encode()))
        self.session = self.local_session(face)
        self.session.open("blank")
        self.assertEqual(self.call("importFont")[-1], "测试笔画")
        sample = self.session.execute("fontSample", dict(self.state, font=1, text="一风"))
        self.assertEqual(sample["missing"], "风")
        self.assertTrue(sample["path"])
        with self.assertRaisesRegex(core.PaperInkError, "已在"):
            self.call("importFont")
        bad = self.root / "broken.ttf"
        bad.write_bytes(b"not a font")
        self.session.pick = lambda ext: bad
        with self.assertRaises(core.PaperInkError):
            self.call("importFont")
        self.assertEqual(len(list((self.root / "fonts").iterdir())), 1)
        self.assertEqual(len(self.session.keys), 2)
        self.session.pick = lambda ext: None
        self.assertIsNone(self.call("importFont"))
        self.assertEqual(self.local_session(None).open("blank")["fonts"][-1], "测试笔画")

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

    def test_lock_survives_save_and_protects_content(self):
        initial = self.layout()
        self.block["locked"] = True
        self.assertEqual(initial, self.layout())
        self.call("save")
        reopened = self.call("open")
        self.assertTrue(reopened["pages"][0][0]["locked"])
        doc = self.session.doc
        item = doc.fills(1)[0]
        with self.assertRaises(core.PaperInkError):
            doc.update_fill(item.id, text="三")
        with self.assertRaises(core.PaperInkError):
            doc.remove_fill(item.id)
        self.assertEqual(item.text, self.block["text"])
        with self.assertRaises(core.PaperInkError):
            self.session.item(1, dict(self.block, locked=1))

    def test_real_paper_roundtrip_and_export(self):
        original = self.session.doc.page_sizes_mm[0][:]
        self.call("review")
        self.state["sizes"][0] = [300, 180]
        with self.assertRaises(core.PaperInkError):
            self.call("gcode")
        self.block["x"] = 130
        self.state["anchors"][0]["x"] = 225
        self.assertFalse(self.layout()["overflow"])
        self.call("save")
        self.assertEqual(self.session.doc.page_sizes_mm[0], original)
        project = self.root / "output.plx"
        meta = json.loads(project.read_text("utf-8"))
        self.assertEqual(meta["schema"], core.PAPER_SCHEMA)
        self.assertEqual(meta["pdf_page_sizes_mm"], [original])
        self.state = dict(self.call("open"), page=1)
        self.assertEqual(self.state["sizes"], [[300, 180]])
        self.assertEqual(self.state["anchors"][0]["x"], 225)
        self.session.pick = lambda ext, name=None: self.root / ("resized." + ext)
        self.call("pdf")
        with pymupdf.open(self.root / "resized.pdf") as pdf:
            self.assertAlmostEqual(pdf[0].rect.width * 25.4 / 72, 300, places=3)
            self.assertAlmostEqual(pdf[0].rect.height * 25.4 / 72, 180, places=3)
        self.assertEqual(self.call("review")["strokes"], 8)
        self.call("gcode")
        self.assertTrue((self.root / "resized.gcode").is_file())
        meta["pdf_page_sizes_mm"] = [[300, 180]]
        invalid = self.root / "invalid.plx"
        invalid.write_text(json.dumps(meta), encoding="utf-8")
        with self.assertRaises(core.PaperInkError):
            core.Document.load_project(invalid, None, self.catalog)

    def test_paper_limits_and_custom_blank(self):
        for size in ([0, 30], [6, 2001], [True, 90], [100], [float("nan"), 180]):
            with self.assertRaises(core.PaperInkError):
                self.session.execute("blank", dict(size=size))
        self.state["sizes"] = [[100, 130]]
        with self.assertRaises(core.PaperInkError):
            self.call("save")
        self.assertFalse((self.root / "output.plx").exists())
        data = self.session.execute("blank", dict(size=[176.5, 250]))
        self.assertAlmostEqual(data["sizes"][0][0], 176.5, places=3)
        self.assertAlmostEqual(data["sizes"][0][1], 250, places=3)

    def test_crossout_is_centered_on_visible_ink(self):
        from paperink.variation import corrected_strokes

        def glyph(x, top, bottom):
            return dict(scale=1, origin_mm=[x, 0], bounds_mm=[x, top, x+5, bottom],
                        strokes_mm=[[[x, top], [x+5, bottom]]])

        for top, bottom in [(4, 6), (1, 5), (3, 3)]:
            for force in (20, 55, 100):
                for seed in range(12):
                    draft, line = corrected_strokes([glyph(9, top, bottom)], 8, seed, dict(strength=force), [None])
                    center = (draft[0][1] + draft[-1][1]) / 2
                    self.assertAlmostEqual(line[0][1], center, places=5)
                    self.assertLess(min(y for x, y in line), center)
                    self.assertGreater(max(y for x, y in line), center)
                    self.assertAlmostEqual(sum(y for x, y in line) / len(line), center, delta=.08)
        group = [glyph(18, 4, 6), glyph(26, 1, 5)]
        for level in (25, 50, 75):
            line = corrected_strokes(group, 16, 5, dict(height=level, strength=70), [None, None])[-1]
            self.assertAlmostEqual(line[0][1], 5 + (level-50) / 100 * 2.055, places=5)
            self.assertLess(max(y for x, y in line if x >= 12.5), 4.5)

    def test_half_written_and_wrong_glyph_drafts(self):
        from paperink.variation import half_written, wrong_glyph
        self.assertEqual(half_written([[(0, 0), (2, 0), (8, 0)]]), [[(0, 0), (2, 0), [4, 0]]])
        forms = self.catalog.fonts[self.session.keys[0]]["variants"]
        self.assertIn(wrong_glyph(forms["一"][0], forms, 5).char, "二三")
        from dataclasses import replace
        head = replace(forms["三"][0], char="头")
        unrelated = replace(head, char="踞", strokes=head.strokes[::-1])
        choices = {"头": [head], "踞": [unrelated]}
        self.assertIsNone(wrong_glyph(head, choices, 5))
        choices["买"] = [replace(forms["二"][0], char="买")]
        self.assertEqual(wrong_glyph(head, choices, 5).char, "买")
        self.assertIsNone(wrong_glyph(forms["一"][0], {"一": forms["一"]}, 5))
        self.block.update(text="一", simulation=dict(correct=True, rate=100, pair=0))
        counts, stops = set(), set()
        for seed in range(12):
            self.block["simulation"]["seed"] = seed
            doc = self.session.snapshot(self.state)
            glyph, = doc._layout(doc.fills(1)[0])["placements"]
            self.assertEqual(glyph["char"], "一")
            paths = glyph["strokes_mm"]
            counts.add(len(paths) - 2)
            self.assertAlmostEqual(paths[-1][-1][0] - paths[-1][0][0], 4.85)
            if len(paths) == 3:
                fraction = (paths[0][-1][0] - paths[0][0][0]) / (4.85 * .975)
                self.assertTrue(.4 <= fraction <= .6)
                stops.add(round(fraction, 3))
        self.assertGreater(len(stops), 1)
        self.assertIn(1, counts)
        self.assertTrue(counts & {2, 3})

    def test_sparse_corrections_are_spaced_and_repeatable(self):
        from paperink.variation import correction_choices
        from types import SimpleNamespace
        item = SimpleNamespace(id="box", text="一，😀二" * 50, simulation=dict(correct=True, rate=10))
        offsets = [5 * i + d for i in range(50) for d in (0, 4)]
        for seed in range(20):
            item.simulation["seed"] = seed
            choices = correction_choices(item)
            self.assertEqual(choices, correction_choices(item))
            indices = sorted(offsets.index(pos) for pos in choices)
            self.assertEqual(len(indices), 10)
            self.assertTrue(all(b - a >= 3 for a, b in zip(indices, indices[1:])))
        item.simulation["rate"] = 100
        self.assertEqual(set(correction_choices(item)), set(offsets))

    def test_substitutions_follow_rewrite_height(self):
        from paperink.variation import corrected_strokes
        other = self.catalog._font(self.session.keys[0])["variants"]["二"][0]
        glyph = dict(origin_mm=[20, 10], scale=1, bounds_mm=[20, 14, 25, 18],
                     strokes_mm=[[[20, 14], [25, 18]]])
        for power in (1, 38, 39, 76, 77, 100):
            draft = corrected_strokes([glyph], 6, 84, {"strength": power}, [(other, 5)])
            ys = [y for line in draft[:-1] for _, y in line]
            self.assertAlmostEqual((min(ys) + max(ys)) / 2, 16, places=5)
            self.assertAlmostEqual(draft[-1][0][1], 16, places=5)

    def test_locked_em_center_project(self):
        self.block.update(text="一二", locked=True, simulation=dict(correct=True, rate=100, pair=100, swap=100))
        doc = self.session.snapshot(self.state)
        item = doc.fills(1)[0]
        item.layout = doc._layout(item, em_center=True)
        item.layout_state = "valid"
        item.layout_sha256 = core.digest_obj(item.layout)
        self.assertNotEqual(item.layout, doc._layout(item))
        doc.save_project(self.root / "output.plx", self.root / "output.pdf")
        self.state = dict(self.call("open"), page=1)
        self.assertEqual(self.session.snapshot(self.state).preview_paths(1), doc.preview_paths(1))

    def test_transpose_draft_only(self):
        self.block.update(text="一二三十", simulation=dict(correct=True, rate=100, pair=100, swap=100))
        with patch.object(core, "corrected_strokes", wraps=core.corrected_strokes) as render:
            layout = self.layout()
            self.assertFalse(layout["overflow"])
            self.assertEqual(["".join(m[0].char for m in call.args[-1]) for call in render.call_args_list],
                             ["二一", "十三"])
            self.assertEqual(["".join(g["char"] for g in call.args[0]) for call in render.call_args_list],
                             ["一二", "三十"])
            self.assertEqual(layout, self.layout())
            render.reset_mock()
            self.block["text"] = "一一"
            self.layout()
            self.assertEqual(sum(bool(m) for m in render.call_args.args[-1]), 1)

    def test_pair_has_exactly_one_error(self):
        self.block.update(text="一二", simulation=dict(correct=True, rate=100, pair=100, swap=0))
        slots = []
        with patch.object(core, "corrected_strokes", wraps=core.corrected_strokes) as render:
            for seed in range(16):
                self.block["simulation"]["seed"] = seed
                self.layout()
                mistakes = render.call_args.args[-1]
                self.assertEqual(len(mistakes), 2)
                slot, = [i for i, value in enumerate(mistakes) if value]
                self.assertNotEqual(mistakes[slot][0].char, self.block["text"][slot])
                slots.append(slot)
            self.assertEqual(set(slots), {0, 1})
            self.assertGreater(slots.count(0), slots.count(1))
            # The four-character test font has no lookalike for 十.
            for text, slot in [("十一", 1), ("一十", 0)]:
                self.block["text"] = text
                self.layout()
                mistakes = render.call_args.args[-1]
                self.assertIsNotNone(mistakes[slot])
                self.assertIsNone(mistakes[1 - slot])
            self.block["text"] = "十十"
            render.reset_mock()
            self.layout()
            self.assertEqual(render.call_count, 2)
            self.assertTrue(all(call.args[-1] == [None] for call in render.call_args_list))

    def test_handwritten_correction_roundtrip(self):
        self.block.update(random=True, text="一二三十\n三十", simulation={})
        doc = self.session.snapshot(self.state)
        plain = doc._layout(doc.fills(1)[0])
        self.assertTrue(all("variation" in g for g in plain["placements"]))
        self.block["simulation"].update(correct=True, rate=100, pair=100, height=51, gap=1,
                                        strength=60, seed=84)
        self.state["options"]["serpentine"] = True
        initial = self.layout()
        self.assertFalse(initial["overflow"])
        self.assertEqual([len(line["chars"]) for line in initial["lines"]], [4, 2])
        doc = self.session.snapshot(self.state)
        glyphs = doc._layout(doc.fills(1)[0])["placements"]
        self.assertEqual([g.get("correction_count") for g in glyphs], [2, None, 2, None, 2, None])
        self.assertEqual("".join(g["char"] for g in glyphs), "一二三十三十")
        self.assertGreater(len(glyphs[0]["strokes_mm"]), len(plain["placements"][0]["strokes_mm"]))
        # The draft, cross-out gesture and rewrite stay together even in reverse rows.
        self.assertLess(glyphs[0]["strokes_mm"][0][0][0], glyphs[0]["strokes_mm"][-1][0][0])
        self.assertEqual(len(doc.preview_paths(1)), sum(len(g["strokes_mm"]) for g in glyphs))
        for index in (0, 2, 4):
            original = plain["placements"][index:index+2]
            original_count = sum(len(g["strokes_mm"]) for g in original)
            draft_count = sum(len(g["strokes_mm"]) for g in glyphs[index:index+2]) - original_count - 1
            self.assertGreaterEqual(draft_count, 2)
        strike = glyphs[0]["strokes_mm"][-2]  # One stroke follows for the rewritten 一.
        self.assertGreater(len(strike), 12)
        self.assertGreater(len({round(y, 2) for _, y in strike}), 8)
        self.assertTrue(any(a[0] > b[0] for a, b in zip(strike, strike[1:])))
        self.assertTrue(any(a[0] < b[0] for a, b in zip(strike, strike[1:])))
        self.assertEqual(doc.machine_plan(1)["pen_down_strokes"], doc.machine_plan(1, serpentine=True)["pen_down_strokes"])
        self.call("save")
        state = self.call("open")
        self.assertEqual(state["pages"][0][0]["simulation"], self.block["simulation"])
        self.assertTrue(state["options"]["serpentine"])
        self.state = dict(state, page=1)
        self.block = self.state["pages"][0][0]
        self.assertEqual(initial, self.layout())
        self.session.pick = lambda ext, name=None: self.root / ("simulation." + ext)
        self.call("pdf")
        with pymupdf.open(self.root / "simulation.pdf") as pdf:
            self.assertEqual(len(pdf[0].get_drawings()), len(doc.preview_paths(1)))
        self.assertEqual(self.call("review")["strokes"], len(doc.preview_paths(1)))
        self.call("gcode")
        self.block["simulation"]["seed"] += 1
        self.assertNotEqual(initial["path"], self.layout()["path"])

    def test_serpentine_preserves_stroke_direction_and_automatic_rows(self):
        self.block.update(text="一二三十一二", w=17)
        lines = self.layout()["lines"]
        self.assertEqual([len(row["chars"]) for row in lines], [2, 2, 2])
        doc = self.session.snapshot(self.state)
        normal = doc.machine_plan(1)["pen_down_strokes"]
        snake = doc.machine_plan(1, serpentine=True)["pen_down_strokes"]
        self.assertEqual(snake, normal[:3] + normal[6:8] + normal[3:6] + normal[8:])
        self.call("review")
        self.state["options"]["serpentine"] = True
        with self.assertRaises(core.PaperInkError):
            self.call("gcode")
        self.assertEqual(self.call("review")["strokes"], len(normal))
        self.call("gcode")
        code = (self.root / "output.gcode").read_text("ascii")
        points = replay_grbl(code)["pen_down_points"]
        expected = [point for stroke in snake for point in stroke["work_points_mm"]]
        self.assertEqual(len(points), len(expected))
        for actual, target in zip(points, expected):
            for a, b in zip(actual, target):
                self.assertAlmostEqual(a, b, delta=.00051)

    def test_serpentine_across_boxes_and_mixed_sizes(self):
        self.block.update(text="一\n三", runs={"2": {"size": 9}}, w=50)
        self.state["pages"][0].insert(0, dict(self.block, id=2, x=105, text="二\n十"))
        doc = self.session.snapshot(self.state)
        strokes = doc.machine_plan(1, serpentine=True)["pen_down_strokes"]
        self.assertEqual("".join(s["char"] for s in strokes), "一二二十十三三三")
        self.block["runs"] = {}
        doc = self.session.snapshot(self.state)
        strokes = doc.machine_plan(1, serpentine=True)["pen_down_strokes"]
        self.assertEqual("".join(s["char"] for s in strokes), "一二二十十三三三")

    def test_correction_limits_and_invalid_options(self):
        self.block.update(text="十", w=10, h=12)
        plain = self.layout()
        self.block["simulation"] = dict(correct=True, rate=0)
        self.assertEqual(self.layout(), plain)
        self.block["simulation"].update(rate=100, strength=0)
        self.assertEqual(self.layout(), plain)
        self.block["simulation"]["strength"] = 55
        self.assertTrue(self.layout()["overflow"])
        with self.assertRaises(core.PaperInkError):
            self.call("review")
        for bad in ({"rate": -1}, {"correct": 1}, {"seed": True}, {"height": 80},
                    {"gap": 6}, {"pair": 101}, {"swap": 101}, {"strength": float("nan")}, {"other": 1}):
            self.block["simulation"] = bad
            with self.assertRaises(core.PaperInkError):
                self.layout()
        self.block["simulation"] = {}
        self.state["options"]["serpentine"] = 1
        with self.assertRaises(core.PaperInkError):
            self.call("review")

    def test_utf16_and_paragraphs(self):
        self.block.update(text="😀一\n二", runs={"2": {"size": 9}}, paras={"0": {"line": 20}, "4": {"align": "end"}})
        a, b = self.layout()["lines"]
        self.assertEqual(a["chars"][1]["i"], 2)
        self.assertAlmostEqual(a["h"], 9)
        self.assertAlmostEqual(b["top"] - a["top"], 20)
        self.assertGreater(b["x"], 140)
        self.assertEqual(b["a"], 4)

    def test_drawing_text_order_and_reimport(self):
        line = dict(id=2, kind="line", x=2, y=8, locked=True, dashed=True,
                    paths=[[[0, 0], [3, 0]], [[5, 0], [8, 0]]])
        self.state["pages"][0].insert(0, line)
        self.state["options"].update(serpentine=True, return_to_start=True)
        doc = self.session.snapshot(self.state)
        self.assertEqual([p["fill_id"] for p in doc.preview_paths(1)], ["fill-001"]*8 + ["drawing-2"]*2)
        self.call("save")
        self.session.pick = lambda ext, name=None: self.root / ("ink.pdf" if ext == "pdf" else "output." + ext)
        self.call("pdf")
        with pymupdf.open(self.root / "ink.pdf") as pdf:
            self.assertEqual(len(pdf[0].get_drawings()), 10)
        self.assertEqual(self.call("review")["strokes"], 10)
        self.call("gcode")
        code = (self.root / "output.gcode").read_text("ascii")
        paths = self.call("importGcode")
        self.assertEqual(paths, replay_grbl(code)["strokes"])
        self.assertEqual(paths[-2:], [[[-8, -4], [-5, -4]], [[-3, -4], [0, -4]]])
        reopened = self.session.execute("open", {})
        self.assertTrue(reopened["pages"][0][-1]["locked"])
        self.assertEqual(reopened["nextId"], 3)
        self.assertEqual(self.session.doc.preview_paths(1), doc.preview_paths(1))

    def test_hatched_dashes_roundtrip(self):
        def transform(item, effect, **parameters):
            return self.session.execute("drawingEffect", dict(
                self.state, size=[210, 297], items=[item], effect=effect, parameters=parameters))[0]

        rect = dict(id=2, kind="rect", x=40, y=120,
                    paths=[[[0, 0], [40, 0], [40, 30], [0, 30], [0, 0]]])
        filled = transform(rect, "hatch", hatch_pitch=3, hatch_angle=0)
        self.assertEqual(len(filled["paths"]), 11)
        self.assertEqual(filled["paths"][1:3], [[[0, 1.5], [40, 1.5]], [[40, 4.5], [0, 4.5]]])
        both = transform(filled, "dash", dash_pitch=4)
        self.assertEqual(both["paths"][0][-1], [2.4, 0])
        self.assertEqual(transform(both, "solid"), filled)
        self.assertEqual(transform(both, "clear_hatch"), transform(rect, "dash", dash_pitch=4))
        self.assertEqual(transform(both, "right")["hatch_angle"], 90)
        both = transform(both, "pattern", hatch_angle=35, dash_pitch=7)
        self.assertEqual(transform(both, "flip_x")["hatch_angle"], 145)
        self.assertTrue(all(0 <= x <= 40 and 0 <= y <= 30 for path in both["paths"] for x, y in path))
        self.state["pages"][0].append(both)
        self.state["options"].update(serpentine=True, return_to_start=True)
        planned = self.call("pathPreview")
        self.assertEqual(self.call("review")["strokes"], len(planned))
        self.call("gcode")
        actual = self.call("importGcode")
        self.assertEqual(len(actual), len(planned))
        for path, trace in zip(planned, actual):
            self.assertEqual(len(path), len(trace))
            for (x, y), (u, v) in zip(path, trace):
                self.assertAlmostEqual(x-10, u, delta=.001)
                self.assertAlmostEqual(y-12, v, delta=.001)
        self.call("save")
        restored = self.session.execute("open", {})["pages"][0][-1]
        self.assertEqual(restored, both)

    def test_pattern_limits_and_clipping(self):
        from paperink.drawing import checked_drawings, transform_drawings
        size = (210, 297)
        triangle = dict(id=2, kind="triangle", x=20, y=100, paths=[[[0, 0], [40, 0], [0, 40], [0, 0]]])
        items = checked_drawings([triangle], size, set())
        old = dict(items[0], dashed=True, dash_pitch=1, solid_paths=triangle["paths"])
        self.assertEqual(checked_drawings([old], size, set())[0]["dash_pitch"], 1)
        filled = transform_drawings(items, size, "hatch", {"hatch_pitch": 1})
        dashed = transform_drawings(filled, size, "dash", {"dash_pitch": 2.5})
        self.assertEqual(dashed[0]["paths"][:2], [[[0, 0], [1.5, 0]], [[2.5, 0], [4, 0]]])
        for angle in (0, 35, 90, 135, 180):
            shape = transform_drawings(items, size, "hatch", {"hatch_angle": angle})[0]
            self.assertTrue(all(x+y <= 40.001 for path in shape["paths"] for x, y in path))
        for options in ({"dash_pitch": 2}, {"hatch_pitch": .5}, {"hatch_angle": 181}, {"hatch_angle": True}):
            with self.assertRaises(core.PaperInkError):
                transform_drawings(items, size, "hatch", options)
        with self.assertRaises(core.PaperInkError):
            transform_drawings([dict(items[0], locked=True)], size, "hatch")

    def test_draw_only_bounds_and_dot(self):
        stroke = dict(id=1, kind="pen", x=20, y=25, paths=[[[0, 0]]])
        self.state["pages"] = [[stroke]]
        self.state["options"]["dot_dwell_ms"] = 100
        self.assertEqual(self.call("review")["dots"], 1)
        self.call("gcode")
        self.assertEqual(self.call("importGcode"), [[[10, 13]]])
        for paths in ([], [[]], [[[201, 0]]], [[[0, 0], [0, 0]]], [[[float("nan"), 1]]], [[[True, 1]]]):
            stroke["paths"] = paths
            with self.assertRaises(core.PaperInkError):
                self.call("review")
        stroke["paths"] = [[[0, 0], [9, 6]]]
        self.state["pages"][0].append(self.block)
        with self.assertRaises(core.PaperInkError):
            self.session.snapshot(self.state)

    def test_high_precision_import_export(self):
        from paperink.drawing import drawing_item, read_strokes
        path = self.root / "curve.gcode"
        path.write_text("G90 G0 X10 Y12\nG91 G1\n" + "X0.1234 Y0.0006\n"*1000)
        self.state["pages"][0] = [drawing_item(2, "polyline", read_strokes(path))]
        self.assertEqual(self.call("review")["strokes"], 1)
        self.call("gcode")
        line, = self.call("importGcode")
        self.assertEqual(len(line), 1001)
        for i, (x, y) in enumerate(line):
            self.assertAlmostEqual(x, i*.1234, delta=.00051)
            self.assertAlmostEqual(y, i*.0006, delta=.00051)

    def test_language_preference(self):
        from paperink.desktop import quit_prompt, read_preferences, write_preferences
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            self.assertIn("退出", quit_prompt({}))
            write_preferences("settings", {"language": "en"})
            saved = read_preferences("settings")
            self.assertEqual(saved["language"], "en")
            self.assertIn("quit", quit_prompt(saved))
            self.assertIn("const localeUI=", page_html())

    def test_import_linear_only(self):
        path = self.root / "output.gcode"
        path.write_text("g21 g90\nG0X10Y20\nG1X12 ; draw\nG91\nY-1\nG0 X8\nG1 Y2\nM30\n", "ascii")
        self.assertEqual(self.call("importGcode"), [[[10, 20], [12, 20], [12, 19]], [[20, 19], [20, 21]]])
        for bad in ("G20", "G92 X4", "G2 X2 I1", "M3 S10", "G1 Z-1", "G1 Z2 X1", "G1 X1 X2"):
            path.write_text("G21\nG1 X1\n"+bad+"\n", "ascii")
            with self.assertRaises(core.PaperInkError):
                self.call("importGcode")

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
