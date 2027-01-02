# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Companion PDF recovery, visible-name migration and publication races."""
import errno
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from paperink import core
from paperink import project_io
from paperink.agent import Workspace
from paperink.desktop import Session


class CompanionSafetyTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", self.root / "demo.json"):
            self.catalog = core.GlyphCatalog()

    def make(self):
        doc = core.Document.blank(self.catalog)
        doc.add_fill(1, 12, 16, 87, 28, text="一二三十")
        return doc

    def legacy(self, folder, project_name="legacy.plx", companion=".reference.pdf"):
        folder.mkdir(parents=True, exist_ok=True)
        project = folder / project_name
        doc = self.make()
        self.assertEqual(doc.save_project(project, folder / "source.pdf", create_only=True),
                         core.digest_bytes(project.read_bytes()))
        (folder / "source.pdf").rename(folder / companion)
        record = json.loads(project.read_text("utf8"))
        record["pdf_filename"] = companion
        project.write_text(json.dumps(record, ensure_ascii=False), encoding="utf8")
        return project, folder / companion

    def test_core_recovers_legacy_names_by_digest_without_changing_files(self):
        for index, name in enumerate((".pdf", ".reference.pdf")):
            with self.subTest(name=name):
                folder = self.root / f"case-{index}"
                project, pdf = self.legacy(folder, companion=name)
                before = (project.read_bytes(), pdf.read_bytes())
                loaded, page = core.Document.load_project(project, None, self.catalog)
                self.assertEqual((page, loaded.pdf_path.name, loaded.fills(1)[0].text),
                                 (1, name, "一二三十"))
                explicit, _ = core.Document.load_project(project, pdf, self.catalog)
                self.assertEqual(explicit.pdf_sha256, loaded.pdf_sha256)
                self.assertEqual(before, (project.read_bytes(), pdf.read_bytes()))
                damaged = self.root / f"damaged-{index}"
                damaged.mkdir()
                shutil.copyfile(project, damaged / "bad.plx")
                shutil.copyfile(pdf, damaged / name)
                (damaged / name).write_bytes(pdf.read_bytes() + b"external")
                with self.assertRaisesRegex(core.PaperInkError, "PDF 版本/内容已变化"):
                    core.Document.load_project(damaged / "bad.plx", None, self.catalog)

    def test_desktop_migrates_legacy_names_and_keeps_original_companion(self):
        for index, name in enumerate((".pdf", ".reference.pdf")):
            with self.subTest(name=name):
                folder = self.root / f"migrate-{index}"
                project, old_pdf = self.legacy(folder, companion=name)
                old_bytes = old_pdf.read_bytes()
                session = Session(self.catalog, lambda *args, p=project: p)
                state = dict(session.open("open"), page=1)
                result = session.execute("save", dict(state, returnFallbacks=True))
                self.assertEqual(result["name"], "legacy.plx")
                self.assertEqual(result["companion"], "legacy.pdf")
                self.assertEqual(result["migratedCompanion"], name)
                self.assertEqual(old_pdf.read_bytes(), old_bytes)
                self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
                self.assertFalse(result["companion"].startswith("."))
                record = json.loads(project.read_text("utf8"))
                self.assertEqual(record["pdf_filename"], "legacy.pdf")
                reopened, _ = core.Document.load_project(project, None, self.catalog)
                self.assertEqual(reopened.pdf_path.name, "legacy.pdf")
                self.assertEqual(reopened.project_digest, core.digest_bytes(project.read_bytes()))
                self.assertEqual(session.project, project)
                self.assertEqual(session.migrated_companion, name)
                self.assertEqual(session.saved_companion, "legacy.pdf")

    def test_migration_is_exclusive_and_preserves_an_occupied_visible_name(self):
        folder = self.root / "occupied"
        project, old_pdf = self.legacy(folder, project_name="normal.plx", companion=".reference.pdf")
        occupied = folder / "normal.pdf"
        occupied.write_bytes(b"other writer")
        before = old_pdf.read_bytes()
        session = Session(self.catalog, lambda *args: project)
        state = dict(session.open("open"), page=1)
        result = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(result["companion"], "normal.source.pdf")
        self.assertEqual(result["migratedCompanion"], ".reference.pdf")
        self.assertEqual(occupied.read_bytes(), b"other writer")
        self.assertEqual((folder / "normal.source.pdf").read_bytes(), before)
        self.assertEqual(old_pdf.read_bytes(), before)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "normal.source.pdf")
        self.assertEqual(session.migrated_companion, ".reference.pdf")

    def test_core_direct_save_migrates_hidden_companion_to_exclusive_visible_copy(self):
        folder = self.root / "core-migrate"
        project, old_pdf = self.legacy(folder, companion=".reference.pdf")
        before = old_pdf.read_bytes()
        doc, _ = core.Document.load_project(project, None, self.catalog)
        doc.update_fill("fill-001", text="一二")
        expected = doc.project_digest
        digest = doc.save_project(project, expected_digest=expected)
        self.assertEqual(digest, core.digest_bytes(project.read_bytes()))
        self.assertEqual(doc.pdf_path.name, "legacy.pdf")
        self.assertEqual(old_pdf.read_bytes(), before)
        self.assertEqual((folder / "legacy.pdf").read_bytes(), before)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "legacy.pdf")
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.fills(1)[0].text, "一二")

    def test_core_never_redirects_explicit_hidden_or_cross_directory_target(self):
        folder = self.root / "explicit"
        project, old_pdf = self.legacy(folder, companion=".reference.pdf")
        before = (project.read_bytes(), old_pdf.read_bytes())
        doc, _ = core.Document.load_project(project, None, self.catalog)
        hidden_target = self.root / "explicit-hidden.plx"
        with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
            doc.save_project(hidden_target, old_pdf, create_only=True)
        self.assertFalse(hidden_target.exists())
        self.assertFalse((self.root / "explicit-hidden.pdf").exists())
        other = folder / "other"
        other.mkdir()
        foreign_pdf = other / "paper.pdf"
        foreign_pdf.write_bytes(old_pdf.read_bytes())
        cross_target = self.root / "explicit-cross.plx"
        with self.assertRaisesRegex(core.PaperInkError, "同一目录"):
            doc.save_project(cross_target, foreign_pdf, create_only=True)
        self.assertFalse(cross_target.exists())
        self.assertEqual(foreign_pdf.read_bytes(), old_pdf.read_bytes())
        self.assertEqual(before, (project.read_bytes(), old_pdf.read_bytes()))

    def test_migration_candidate_is_exclusive_even_if_identical_file_appears(self):
        folder = self.root / "preclaim"
        project, old_pdf = self.legacy(folder, companion=".reference.pdf")
        old_bytes = old_pdf.read_bytes()
        before = project.read_bytes()
        session = Session(self.catalog, lambda *args: project)
        state = dict(session.open("open"), page=1)
        real = project_io._fresh_companion
        claimed = []

        def claim(target, reserved=None):
            candidate = real(target, reserved)
            candidate.write_bytes(old_bytes)
            claimed.append(candidate)
            return candidate

        with patch.object(project_io, "_fresh_companion", side_effect=claim):
            with self.assertRaisesRegex(core.PaperInkError, "文件名已被占用"):
                session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(claimed, [folder / "legacy.pdf"])
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual(project.read_bytes(), before)
        self.assertEqual(session.project, project)
        self.assertEqual(session.doc.pdf_path, old_pdf)
        retry = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(retry["companion"], "legacy.source.pdf")
        self.assertEqual(retry["migratedCompanion"], ".reference.pdf")
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.source.pdf").read_bytes(), old_bytes)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "legacy.source.pdf")

    def test_hidden_project_names_migrate_from_stem_and_keep_old_files(self):
        cases = [
            (".legacy.plx", ".pdf", "legacy.pdf"),
            (".legacy.plx", ".reference.pdf", "legacy.pdf"),
            ("..legacy.plx", ".reference.pdf", "legacy.pdf"),
            ("...legacy.plx", ".pdf", "legacy.pdf"),
            (".a.b.plx", ".reference.pdf", "a.b.pdf"),
            ("..a.b.plx", ".pdf", "a.b.pdf"),
        ]
        for index, (project_name, companion, expected) in enumerate(cases):
            with self.subTest(project=project_name, companion=companion):
                folder = self.root / f"hidden-{index}"
                project, old_pdf = self.legacy(folder, project_name=project_name, companion=companion)
                old_bytes = old_pdf.read_bytes()
                old_digest = core.digest_bytes(old_bytes)
                doc, _ = core.Document.load_project(project, None, self.catalog)
                before_paths = doc.preview_paths(1)
                before_project = project.read_bytes()
                session = Session(self.catalog, lambda *args, p=project: p)
                state = dict(session.open("open"), page=1)
                result = session.execute("save", dict(state, returnFallbacks=True))
                self.assertEqual(result["name"], project_name)
                self.assertEqual(result["companion"], expected)
                self.assertEqual(result["migratedCompanion"], companion)
                self.assertNotEqual(project.read_bytes(), before_project)
                self.assertEqual(old_pdf.read_bytes(), old_bytes)
                self.assertTrue(old_pdf.is_file())
                self.assertEqual((folder / expected).read_bytes(), old_bytes)
                self.assertFalse(expected.startswith("."))
                record = json.loads(project.read_text("utf8"))
                self.assertEqual(record["pdf_filename"], expected)
                reopened, _ = core.Document.load_project(project, None, self.catalog)
                self.assertEqual(reopened.pdf_path.name, expected)
                self.assertEqual(reopened.pdf_sha256, old_digest)
                self.assertEqual(reopened.project_digest, core.digest_bytes(project.read_bytes()))
                self.assertEqual(reopened.preview_paths(1), before_paths)
                self.assertEqual(reopened.fills(1)[0].text, "一二三十")
                self.assertEqual(session.project, project)
                self.assertEqual(session.doc.pdf_path, folder / expected)
                workspace = Workspace(folder, folder / "library")
                with self.assertRaisesRegex(core.PaperInkError, "只接受工作目录内的普通文件名"):
                    workspace.call("open_project", {"project": project_name})

    def test_hidden_project_core_direct_save_keeps_strokes_and_digest(self):
        folder = self.root / "hidden-core"
        project, old_pdf = self.legacy(folder, project_name="..legacy.plx", companion=".pdf")
        old_bytes = old_pdf.read_bytes()
        doc, _ = core.Document.load_project(project, None, self.catalog)
        before_paths = doc.preview_paths(1)
        before_digest = doc.project_digest
        digest = doc.save_project(project, expected_digest=before_digest)
        self.assertEqual(digest, core.digest_bytes(project.read_bytes()))
        self.assertEqual(doc.pdf_path, folder / "legacy.pdf")
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "legacy.pdf")
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.project_digest, digest)
        self.assertEqual(reopened.pdf_sha256, core.digest_bytes(old_bytes))
        self.assertEqual(reopened.preview_paths(1), before_paths)
        self.assertEqual(reopened.fills(1)[0].text, "一二三十")

    def test_visible_companion_name_fallbacks_and_collision_sequence(self):
        folder = self.root / "names"
        folder.mkdir()
        cases = [
            (".legacy.plx", "legacy.pdf"),
            ("..legacy.plx", "legacy.pdf"),
            (".a.b.plx", "a.b.pdf"),
            (".plx", "companion.pdf"),
            ("...plx", "companion.pdf"),
            (".bad:name.plx", "companion.pdf"),
            (". .plx", "companion.pdf"),
        ]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(project_io._fresh_companion(folder / name), folder / expected)
        if getattr(os.path, "isreserved", lambda s: False)("CON.pdf"):
            self.assertEqual(project_io._fresh_companion(folder / ".CON.plx"), folder / "companion.pdf")
        occupied = self.root / "occupied-fallback"
        occupied.mkdir()
        (occupied / "companion.pdf").write_bytes(b"one")
        (occupied / "companion.source.pdf").write_bytes(b"two")
        self.assertEqual(project_io._fresh_companion(occupied / ".plx"), occupied / "companion.source-2.pdf")
        self.assertEqual((occupied / "companion.pdf").read_bytes(), b"one")
        self.assertEqual((occupied / "companion.source.pdf").read_bytes(), b"two")

    def test_hidden_project_migration_skips_occupied_visible_names_without_takeover(self):
        folder = self.root / "hidden-occupied"
        project, old_pdf = self.legacy(folder, project_name=".legacy.plx", companion=".reference.pdf")
        old_bytes = old_pdf.read_bytes()
        visible = folder / "legacy.pdf"
        visible_source = folder / "legacy.source.pdf"
        visible.write_bytes(b"external one")
        visible_source.write_bytes(b"external two")
        session = Session(self.catalog, lambda *args: project)
        state = dict(session.open("open"), page=1)
        result = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(result["companion"], "legacy.source-2.pdf")
        self.assertEqual(result["migratedCompanion"], ".reference.pdf")
        self.assertEqual(visible.read_bytes(), b"external one")
        self.assertEqual(visible_source.read_bytes(), b"external two")
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.source-2.pdf").read_bytes(), old_bytes)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "legacy.source-2.pdf")
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.pdf_path.name, "legacy.source-2.pdf")
        self.assertEqual(reopened.project_digest, core.digest_bytes(project.read_bytes()))
        self.assertEqual(reopened.fills(1)[0].text, "一二三十")

    def test_hidden_project_migration_race_preserves_state_and_retries_safely(self):
        folder = self.root / "hidden-race"
        project, old_pdf = self.legacy(folder, project_name=".legacy.plx", companion=".reference.pdf")
        old_bytes = old_pdf.read_bytes()
        before_project = project.read_bytes()
        before_digest = core.digest_bytes(before_project)
        session = Session(self.catalog, lambda *args: project)
        state = dict(session.open("open"), page=1)
        real = project_io._fresh_companion
        claimed = []

        def claim(target, reserved=None):
            candidate = real(target, reserved)
            candidate.write_bytes(old_bytes)
            claimed.append(candidate)
            return candidate

        with patch.object(project_io, "_fresh_companion", side_effect=claim):
            with self.assertRaisesRegex(core.PaperInkError, "文件名已被占用"):
                session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(claimed, [folder / "legacy.pdf"])
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual(project.read_bytes(), before_project)
        self.assertEqual(session.project, project)
        self.assertEqual(session.project_digest, before_digest)
        self.assertEqual(session.doc.pdf_path, old_pdf)
        retry = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(retry["companion"], "legacy.source.pdf")
        self.assertEqual(retry["migratedCompanion"], ".reference.pdf")
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.source.pdf").read_bytes(), old_bytes)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual(json.loads(project.read_text("utf8"))["pdf_filename"], "legacy.source.pdf")
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.pdf_path.name, "legacy.source.pdf")
        self.assertEqual(reopened.project_digest, core.digest_bytes(project.read_bytes()))
        self.assertEqual(reopened.fills(1)[0].text, "一二三十")

    def test_hidden_project_plx_publish_failure_keeps_state_and_old_companion(self):
        folder = self.root / "hidden-plx-fail"
        project, old_pdf = self.legacy(folder, project_name=".legacy.plx", companion=".pdf")
        old_bytes = old_pdf.read_bytes()
        before_project = project.read_bytes()
        before_digest = core.digest_bytes(before_project)
        session = Session(self.catalog, lambda *args: project)
        state = dict(session.open("open"), page=1)
        real = core._atomic_write

        def fail_project(dest, data, **kwargs):
            if Path(dest).resolve() == project.resolve():
                raise OSError(errno.EIO, "simulated project publish failure")
            return real(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", side_effect=fail_project):
            with self.assertRaisesRegex(core.PaperInkError, "工程未保存，未删除新建的底稿副本"):
                session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(project.read_bytes(), before_project)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertEqual(session.project, project)
        self.assertEqual(session.project_digest, before_digest)
        self.assertEqual(session.doc.pdf_path, old_pdf)
        self.assertEqual(list(self.root.glob("*.lock")), [])

    def test_session_same_directory_invalid_companion_is_rejected_without_rename(self):
        session, state = self.blank_session()
        session.execute("save", state)
        project = session.project
        before_project = project.read_bytes()
        before_files = sorted(path.name for path in self.root.iterdir())
        digest = session.project_digest
        doc = session.snapshot(state)
        actual = doc.pdf_path
        original = actual.read_bytes()
        invalid = actual.with_name(actual.name + "\n")
        doc.pdf_path = invalid
        real_file, real_read = Path.is_file, Path.read_bytes

        def is_file(path):
            return True if path == invalid else real_file(path)

        def read_bytes(path):
            return original if path == invalid else real_read(path)

        with patch.object(Path, "is_file", is_file), patch.object(Path, "read_bytes", read_bytes):
            with self.assertRaisesRegex(core.PaperInkError, "文件名无效"):
                session.save(doc, 1)
        self.assertEqual(project.read_bytes(), before_project)
        self.assertEqual(session.project_digest, digest)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), before_files)
        self.assertFalse(any(name.startswith("output.source") for name in before_files))

    def test_session_save_as_to_other_directory_uses_exclusive_legal_copy(self):
        session, state = self.blank_session()
        session.execute("save", state)
        old_project, old_pdf = session.project, session.doc.pdf_path
        old_bytes = old_pdf.read_bytes()
        other = self.root / "other"
        other.mkdir()
        target = other / "moved.plx"
        session.pick = lambda *args: target
        result = session.execute("save", dict(state, saveAs=True, returnFallbacks=True))
        self.assertEqual(result["companion"], "moved.pdf")
        self.assertNotIn("migratedCompanion", result)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual((other / "moved.pdf").read_bytes(), old_bytes)
        self.assertEqual(json.loads(target.read_text("utf8"))["pdf_filename"], "moved.pdf")

    def test_agent_keeps_hidden_and_dot_only_filename_ban(self):
        for index, name in enumerate((".pdf", ".reference.pdf")):
            with self.subTest(name=name):
                folder = self.root / f"agent-{index}"
                self.legacy(folder, companion=name)
                workspace = Workspace(folder, folder / "library")
                with self.assertRaisesRegex(core.PaperInkError, "只接受工作目录内的普通文件名"):
                    workspace.call("open_project", {"project": "legacy.plx"})

    def blank_session(self):
        session = Session(self.catalog, lambda *args: self.root / "output.plx")
        state = dict(session.execute("blank", {}), page=1)
        state["pages"][0].append(dict(id=1, text="一二三十", x=20, y=35, w=150, h=60, size=6.85,
                                      gap=0, line=14, font=0, random=False, power=50, seed=37, align="start"))
        state["anchors"][0] = {"x": 10, "y": 12}
        return session, state

    def test_changed_companion_at_project_staging_rejects_and_stays_recoverable(self):
        session, state = self.blank_session()
        session.execute("save", state)
        project, companion = session.project, session.doc.pdf_path
        before = project.read_bytes()
        external = companion.read_bytes() + b"external"
        state["pages"][0][0]["text"] = "一二"
        old_digest = session.project_digest
        real = core._atomic_write

        def race(dest, data, **kwargs):
            if Path(dest).resolve() == project.resolve():
                companion.write_bytes(external)
            return real(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", race):
            with self.assertRaisesRegex(core.PaperInkError, "配套 PDF 在保存完成前已发生变化"):
                session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(project.read_bytes(), before)
        self.assertEqual(companion.read_bytes(), external)
        self.assertEqual((session.project, session.project_digest), (project, old_digest))
        self.assertEqual(session.doc.pdf_path, companion)
        self.assertEqual(session.snapshot(state).fills(1)[0].text, "一二")
        self.assertEqual(list(self.root.glob("*.lock")), [])
        retry = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(retry["companion"], "output.source.pdf")
        self.assertEqual(companion.read_bytes(), external)
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.fills(1)[0].text, "一二")
        self.assertEqual(reopened.pdf_path.name, "output.source.pdf")

    def test_external_project_change_during_companion_check_rejects_and_stays_recoverable(self):
        session, state = self.blank_session()
        session.execute("save", state)
        project, companion = session.project, session.doc.pdf_path
        original = project.read_bytes()
        incoming = self.root / "incoming.plx"
        incoming.write_bytes(original + b"\n")
        external = incoming.read_bytes()
        state["pages"][0][0]["text"] = "一二"
        before = (session.project, session.project_digest, session.doc.pdf_path)
        real = project_io.digest_bytes
        calls = 0

        def digest(data):
            nonlocal calls
            calls += 1
            if calls == 2:
                os.replace(incoming, project)
            return real(data)

        with patch.object(project_io, "digest_bytes", side_effect=digest):
            with self.assertRaisesRegex(core.PaperInkError, "工程文件已在外部更改，请另存为"):
                session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(calls, 2)
        self.assertEqual(project.read_bytes(), external)
        self.assertEqual((session.project, session.project_digest, session.doc.pdf_path), before)
        self.assertEqual(session.snapshot(state).fills(1)[0].text, "一二")
        self.assertEqual(list(self.root.glob("*.lock")), [])
        copy = self.root / "recovered.plx"
        session.pick = lambda *args: copy
        result = session.execute("save", dict(state, saveAs=True, returnFallbacks=True))
        self.assertEqual(result["name"], "recovered.plx")
        self.assertEqual(project.read_bytes(), external)
        reopened, _ = core.Document.load_project(copy, None, self.catalog)
        self.assertEqual(reopened.fills(1)[0].text, "一二")

    def test_deleted_companion_before_publish_rejects(self):
        session, state = self.blank_session()
        session.execute("save", state)
        project, companion = session.project, session.doc.pdf_path
        before = project.read_bytes()
        real = core._atomic_write

        def remove(dest, data, **kwargs):
            if Path(dest).resolve() == project.resolve():
                companion.unlink()
            return real(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", remove):
            with self.assertRaisesRegex(core.PaperInkError, "配套 PDF 在保存完成前已失效"):
                session.execute("save", state)
        self.assertEqual(project.read_bytes(), before)
        self.assertFalse(companion.exists())
        self.assertEqual(session.project, project)
        self.assertEqual(list(self.root.glob("*.lock")), [])

    def test_new_companion_changed_before_plx_publish_leaves_no_project(self):
        session, state = self.blank_session()
        project = self.root / "fresh.plx"
        session.pick = lambda *args: project
        companion = self.root / "fresh.pdf"
        real = core._atomic_write

        def race(dest, data, **kwargs):
            if Path(dest).resolve() == project.resolve():
                companion.write_bytes(b"external replacement")
            return real(dest, data, **kwargs)

        with patch.object(core, "_atomic_write", race):
            with self.assertRaisesRegex(core.PaperInkError, "配套 PDF 在保存完成前已发生变化"):
                session.execute("save", state)
        self.assertFalse(project.exists())
        self.assertEqual(companion.read_bytes(), b"external replacement")
        self.assertIsNone(session.project)
        self.assertIsNone(session.project_digest)
        self.assertEqual(session.snapshot(state).fills(1)[0].text, "一二三十")
        self.assertEqual(list(self.root.glob("*.lock")), [])


if __name__ == "__main__":
    unittest.main()
