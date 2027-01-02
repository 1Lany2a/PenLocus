# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""R2 compatibility, resource references, cache boundaries and failure recovery."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from paperink import core
from paperink.agent import Workspace, edit_drawings
from paperink.desktop import Session
from paperink.document_model import page_objects, resources
from paperink.project_io import ProjectSource, encode_project, load_document, read_project
from paperink.machine import review_grbl_job


class ProjectIOTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", self.root / "demo.json"):
            self.catalog = core.GlyphCatalog()

    def make(self, **kwargs):
        doc = core.Document.blank(self.catalog)
        doc.add_fill(1, 12, 16, 87, 28, text="一二三十", **kwargs)
        return doc

    @staticmethod
    def draw(doc):
        doc.drawings[1] = [dict(id=doc.next_id, kind="line", x=12, y=90, w=10, h=20,
                                locked=False, dashed=False, paths=[[[0, 0], [10, 20]]])]
        doc.next_id += 1

    def save(self, doc, name):
        path = self.root / (name + ".plx")
        digest = doc.save_project(path, path.with_suffix(".pdf"), create_only=True)
        self.assertEqual(core.digest_bytes(path.read_bytes()), digest)
        return path

    def load(self, path):
        return core.Document.load_project(path, None, self.catalog)[0]

    def test_read_edit_save_copy_and_reopen_versions(self):
        for version in range(1, 9):
            with self.subTest(version=version):
                doc = self.make()
                if version == 5:
                    doc.update_fill("fill-001", letter_spacing_mm=.2)
                if version == 6:
                    doc.add_fill(1, 15, 70, 40, 15, text="二", locked=True)
                if version == 7:
                    doc.update_fill("fill-001", simulation=dict(correct=True, rate=45))
                if version == 8:
                    self.draw(doc)
                path = self.save(doc, "v"+str(version))
                if version < 4:
                    # Synthetic lower-bound records, not original historic binaries.
                    record = json.loads(path.read_bytes())
                    record["schema"] = "paperink.project/"+str(version)
                    record.pop("export_options")
                    block = record["fills_by_page"]["1"][0]
                    for k in list(block):
                        if k.startswith("variation_"):
                            del block[k]
                    path = self.root / f"synthetic-{version}.paperink"
                    path.write_text(json.dumps(record), encoding="utf8")
                original = path.read_bytes()
                self.assertEqual(json.loads(original)["schema"], f"paperink.project/{version}")
                loaded = self.load(path)
                loaded.update_fill("fill-001", text="三十二一")
                expected = loaded.preview_paths(1)
                copy = self.save(loaded, f"copy-{version}")
                reopened = self.load(copy)
                self.assertEqual(expected, reopened.preview_paths(1))
                self.assertEqual(loaded.to_project(), reopened.to_project())
                self.assertEqual(original, path.read_bytes())
                self.assertEqual(reopened.project_digest, core.digest_bytes(copy.read_bytes()))

    def test_cache_eviction_and_locked_authority(self):
        doc = self.make(locked=True, simulation=dict(correct=True, rate=100, seed=84))
        doc.add_fill(1, 15, 70, 40, 15, text="二")
        src = self.save(doc, "cache")
        raw = json.loads(src.read_bytes())
        editable = raw["fills_by_page"]["1"][1]
        editable["layout"]["placements"][0]["strokes_mm"][0][0][0] += 5
        editable["layout_sha256"] = core.digest_obj(editable["layout"])
        forged = self.root / "stale.plx"
        forged.write_text(json.dumps(raw), encoding="utf8")
        loaded = self.load(forged)
        original = doc.preview_paths(1)
        self.assertEqual(loaded.preview_paths(1), original)
        locked, free = loaded.fills(1)
        preserved = locked.layout
        loaded.clear_runtime_caches()
        self.assertIs(locked.layout, preserved)
        self.assertIsNone(free.layout)
        self.assertEqual(original, loaded.preview_paths(1))
        with self.assertRaises(core.PaperInkError):
            loaded.update_fill(locked.id, text="二")
        ws = Workspace(self.root, self.root / "fonts")
        ws.catalog = self.catalog
        ws.call("set_blocks_locked", dict(project=src.name, output="free.plx",
                                          block_ids=[locked.id], locked=False))
        restored = self.load(self.root / "free.plx")
        restored.update_fill(locked.id, text="二")
        self.assertNotEqual(restored.preview_paths(1), original)

    def test_plain_locked_tamper_with_recomputed_digest(self):
        path = self.save(self.make(locked=True), "locked")
        data = json.loads(path.read_bytes())
        block = data["fills_by_page"]["1"][0]
        block["layout"]["placements"][0]["strokes_mm"][0][0][0] += 1
        block["layout_sha256"] = core.digest_obj(block["layout"])
        bad = self.root / "wrong.plx"
        bad.write_text(json.dumps(data), encoding="utf8")
        with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
            self.load(bad)

    def test_shared_asset_and_cross_kind_ids(self):
        doc = self.make()
        second = doc.add_fill(1, 15, 70, 40, 15, text="二")
        self.draw(doc)
        self.assertEqual([r.references for r in resources(doc) if r.kind == "font"], [(1, 2)])
        edit_drawings(doc, 1, "copy_drawings", dict(drawing_ids=[3]))
        self.assertEqual([obj.number for obj in page_objects(doc, 1)], [1, 2, 3, 4])
        doc.remove_fill("fill-001")
        after = self.load(self.save(doc, "copied"))
        self.assertEqual(list(resources(doc)), list(resources(after)))
        self.assertEqual([r.references for r in resources(after) if r.kind == "font"], [(2,)])
        self.assertEqual(list(page_objects(doc, 1)), list(page_objects(after, 1)))
        self.assertEqual(after.next_id, 5)
        self.assertEqual(after.get_fill(second.id).text, "二")
        after.drawings[1][0]["id"] = 2
        with self.assertRaisesRegex(core.PaperInkError, "编号"):
            after.save_project(self.root / "collision.plx")
        self.assertFalse((self.root / "collision.plx").exists())

    def test_same_font_name_different_bytes(self):
        path = self.save(self.make(), "font")
        alt = self.root / "different.json"
        data = core.demo_catalog()
        data["kind"] = "different"
        alt.write_text(json.dumps(data), encoding="utf8")
        catalog = core.GlyphCatalog(alt)
        self.assertEqual(catalog.font_choices(), self.catalog.font_choices())
        with self.assertRaisesRegex(core.PaperInkError, "字体资产"):
            core.Document.load_project(path, None, catalog)

    def test_unknown_data_and_duplicate_fields(self):
        doc = self.make()
        self.draw(doc)
        doc.set_calibration(1, origin_page_mm=(6, 7))
        src = self.save(doc, "v8")
        for key in ("project", "drawing", "text", "id", "version", "anchor", "alias", "duplicate"):
            with self.subTest(case=key):
                data = json.loads(src.read_bytes())
                if key == "project":
                    data["future_objects"] = []
                elif key == "drawing":
                    data["drawings_by_page"]["1"][0]["source_svg"] = "new"
                elif key == "text":
                    data["fills_by_page"]["1"][0]["equation"] = "1"
                elif key == "id":
                    data["drawings_by_page"]["1"][0]["id"] = 1
                elif key == "version":
                    data["schema"] = core.SCHEMA
                elif key == "anchor":
                    data["calibrations"]["1"]["future_offset"] = 1
                elif key == "alias":
                    data["fills_by_page"]["01"] = []
                text = json.dumps(data)
                if key == "duplicate":
                    text = '{"current_page":1,'+text[1:]
                bad = self.root / (key+".plx")
                bad.write_text(text, encoding="utf8")
                with self.assertRaises(core.PaperInkError):
                    self.load(bad)
                self.assertEqual(text, bad.read_text("utf8"))

    def test_snapshot_and_save_conflict_use_exact_input_bytes(self):
        src = self.save(self.make(), "snapshot")
        source = read_project(src)
        checksum = core.digest_bytes(src.read_bytes())
        external = src.read_bytes()+b"\n"
        src.write_bytes(external)
        doc, _ = load_document(source, None, self.catalog)
        self.assertEqual(doc.project_digest, checksum)
        with self.assertRaisesRegex(core.PaperInkError, "外部"):
            doc.save_project(src, expected_digest=doc.project_digest)
        self.assertEqual(external, src.read_bytes())

    def test_interrupted_save_never_rebinds_a_session(self):
        src = self.save(self.make(), "original")
        session = Session(self.catalog, lambda *_: src)
        state = dict(session.open("open"), page=1)
        state["pages"][0][0]["text"] = "二"
        before = src.read_bytes()
        digest = session.project_digest
        with patch.object(core.os, "replace", side_effect=OSError("staging")):
            with self.assertRaises(OSError):
                session.execute("save", state)
        self.assertEqual(src.read_bytes(), before)
        target = self.root / "other" / "copy.plx"
        target.parent.mkdir()
        target.with_suffix(".pdf").write_bytes(b"existing")
        session.pick = lambda *_: target
        real = core._atomic_write

        def fail_project(path, data, **kw):
            if path == target:
                raise OSError("write")
            real(path, data, **kw)

        with patch.object(core, "_atomic_write", fail_project):
            with self.assertRaisesRegex(core.PaperInkError, "copy.source.pdf"):
                session.execute("save", dict(state, saveAs=True))
        self.assertFalse(target.exists())
        self.assertEqual((target.parent / "copy.source.pdf").read_bytes(), session.doc._source_bytes)
        self.assertEqual((session.project, session.project_digest), (src, digest))
        answer = session.execute("save", dict(state, saveAs=True, returnFallbacks=True))
        self.assertEqual(answer["companion"], "copy.source-2.pdf")
        self.assertEqual(target.with_suffix(".pdf").read_bytes(), b"existing")
        self.assertEqual(self.load(target).fills(1)[0].text, "二")
        self.assertEqual(src.read_bytes(), before)

    def test_real_b5_copy_reopens_with_the_same_machine_output(self):
        repo = Path(__file__).resolve().parents[1]
        font = repo / "assets" / "graphics.txt"
        if not font.is_file():
            self.skipTest("B5 needs the public graphics.txt")
        catalog = core.GlyphCatalog(font)
        sample = repo / "docs" / "samples" / "B5.plx"
        before = [core.digest_bytes(p.read_bytes()) for p in (sample, sample.with_suffix(".pdf"))]
        doc, _ = core.Document.load_project(sample, None, catalog)
        self.assertEqual(len(list(page_objects(doc, 1))), 50)
        original = doc.preview_paths(1)
        doc.clear_runtime_caches()
        self.assertEqual(doc.preview_paths(1), original)
        editable = next(i for i in doc.fills(1) if not i.locked)
        doc.update_fill(editable.id, text="一二三")
        doc.set_calibration(1, origin_page_mm=(7, 8))
        _, expected, _ = review_grbl_job(doc, 1)
        path = self.save(doc, "physical")
        reopened, _ = core.Document.load_project(path, None, catalog)
        self.assertEqual(list(resources(doc)), list(resources(reopened)))
        self.assertEqual(doc.preview_paths(1), reopened.preview_paths(1))
        self.assertEqual(review_grbl_job(reopened, 1)[1], expected)
        self.assertEqual(before, [core.digest_bytes(p.read_bytes()) for p in (sample, sample.with_suffix(".pdf"))])

    def test_desktop_preserves_high_watermark_and_reads_project_once(self):
        path = self.save(self.make(), "ids")
        session = Session(self.catalog, lambda *_: path)
        calls = []
        read_bytes = Path.read_bytes

        def count(file):
            if file == path:
                calls.append(file)
            return read_bytes(file)

        with patch.object(Path, "read_bytes", count):
            state = dict(session.open("open"), page=1)
        self.assertEqual(calls, [path])
        state["nextId"] = 50
        session.execute("save", state)
        reopened = self.load(path)
        self.assertEqual(reopened.add_fill(1, 10, 70, 50, 10).id, "fill-050")

    def test_snapshot_does_not_expose_mutable_document_internals(self):
        doc = self.make(locked=True)
        self.draw(doc)
        paths = doc.preview_paths(1)
        record = doc.to_project()
        record["fills_by_page"]["1"][0]["layout"]["placements"].clear()
        record["drawings_by_page"]["1"][0]["paths"].clear()
        self.assertEqual(doc.preview_paths(1), paths)
        doc.fills(1)[0].layout_sha256 = ""
        with self.assertRaisesRegex(core.PaperInkError, "无法验证"):
            doc.preview_paths(1)

    def test_contradictory_origins_are_not_promoted(self):
        doc = self.make()
        doc.set_calibration(1, origin_page_mm=(10, 20))
        source = self.save(doc, "marks")
        data = json.loads(source.read_bytes())
        data["suggested_origins"] = {"1": [22, 33]}
        bad = self.root / "conflict.plx"
        bad.write_text(json.dumps(data), encoding="utf8")
        with self.assertRaisesRegex(core.PaperInkError, "建议原点"):
            self.load(bad)

    def test_companion_names_separate_legacy_reads_from_new_writes(self):
        doc = self.make()
        path = self.root / "project.plx"
        for name in (None, 42, "", "test.pdfx", "../paper.pdf", "a\\b.pdf", "a:b.pdf",
                     "reference\nform.pdf", "a\0b.pdf", "c\tf.pdf", "a\x1fb.pdf"):
            with self.subTest(name=name):
                source = ProjectSource(path, {"pdf_filename": name}, "")
                with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                    _ = source.pdf_name
                with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                    encode_project(doc, 1, name)
        for name in (".pdf", ".reference.pdf"):
            with self.subTest(legacy=name):
                source = ProjectSource(path, {"pdf_filename": name}, "")
                self.assertEqual(source.pdf_name, name)
                with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                    encode_project(doc, 1, name)
        for i, name in enumerate(("纸张 01.pdf", "a.b.PDF", "a-1.PdF")):
            target = self.root / f"valid-{i}.plx"
            doc.save_project(target, self.root/name)
            self.assertEqual(read_project(target).pdf_name, name)
            self.assertEqual(self.load(target).preview_paths(1), doc.preview_paths(1))

    def test_invalid_companion_rejected_before_either_file_is_published(self):
        doc = self.make()
        target = self.save(doc, "saved")
        before = target.read_bytes()
        pdf = target.with_suffix(".pdf")
        pdf_bytes = pdf.read_bytes()
        invalid = self.root / "reference\nform.pdf"
        if core.os.name != "nt":
            invalid.write_bytes(pdf_bytes)
            doc = core.Document.open_pdf(invalid, self.catalog)
        else:
            # Exercise the implicit source name without asking Win32 to create it.
            doc.pdf_path = invalid
        new = self.root / "copy.plx"
        with patch.object(core, "_atomic_write") as writer:
            with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                doc.save_project(target, expected_digest=core.digest_bytes(before))
            with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                doc.save_project(new, self.root/"copy\nbad.pdf")
            writer.assert_not_called()
        self.assertFalse(new.exists())
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(pdf.read_bytes(), pdf_bytes)
        if core.os.name != "nt":
            self.assertEqual(invalid.read_bytes(), pdf_bytes)
