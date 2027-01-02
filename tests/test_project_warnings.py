# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Project save cleanup warnings: new, save-as, migration and true failure."""
from contextlib import contextmanager
import errno
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from paperink import core
from paperink.agent import Workspace
from paperink.desktop import Session


class ProjectWarningTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", self.root / "demo.json"):
            self.catalog = core.GlyphCatalog()

    def blank(self, project_name="new.plx"):
        session = Session(self.catalog, lambda *_: self.root / project_name)
        state = dict(session.execute("blank", {}), page=1)
        state["pages"][0].append(dict(id=1, text="一二三十", x=20, y=35, w=150, h=60, size=6.85,
                                      gap=0, line=14, font=0, random=False, power=50, seed=37, align="start"))
        state["anchors"][0] = {"x": 10, "y": 12}
        return session, state

    @contextmanager
    def cleanup_fault(self, suffixes=(".pdf",), fail_publish=None):
        real_link = core.os.link
        real_unlink = Path.unlink
        linked = {}
        failed = set()

        def link(src, dst):
            dst = Path(dst)
            if fail_publish is not None and dst.suffix == fail_publish:
                raise OSError(errno.EIO, "simulated PLX publish failure")
            result = real_link(src, dst)
            if dst.suffix in suffixes:
                linked[dst.suffix] = Path(src)
            return result

        def unlink(path, *args, **kwargs):
            path = Path(path)
            if path not in failed and any(path == value for value in linked.values()):
                failed.add(path)
                raise OSError(errno.EIO, "simulated project cleanup failure")
            return real_unlink(path, *args, **kwargs)

        with patch.object(core, "_CREATE_ONLY_RENAME", False), \
                patch.object(core.os, "link", side_effect=link), \
                patch.object(Path, "unlink", unlink):
            yield linked, failed

    def assert_sanitized(self, warnings):
        for warning in warnings:
            for value in warning.values():
                self.assertNotIn(str(self.root), str(value))
            self.assertEqual(Path(warning["staging"]).name, warning["staging"])
            self.assertEqual(Path(warning["target"]).name, warning["target"])
            self.assertNotIn("/", warning["staging"])
            self.assertNotIn("\\", warning["staging"])

    def test_core_save_project_collects_pdf_and_keeps_return_digest(self):
        project, pdf = self.root / "core.plx", self.root / "core.pdf"
        doc = core.Document.blank(self.catalog)
        collected = []
        with self.cleanup_fault((".pdf",)):
            digest = doc.save_project(project, pdf, create_only=True, warnings=collected)
        self.assertEqual(digest, core.digest_bytes(project.read_bytes()))
        self.assertEqual(len(collected), 1)
        warning = collected[0]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "core.pdf"))
        self.assertIn("simulated project cleanup failure", warning["reason"])
        self.assert_sanitized(collected)
        reopened, _ = core.Document.load_project(project, None, self.catalog)
        self.assertEqual(reopened.pdf_path, pdf)

    def test_session_new_save_returns_pdf_warning_without_changing_contract(self):
        session, state = self.blank()
        with self.cleanup_fault((".pdf",)) as (linked, failed):
            result = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(set(result), {"name", "fallbacks", "companion", "warnings"})
        self.assertEqual((result["name"], result["companion"], result["fallbacks"]),
                         ("new.plx", "new.pdf", {1: []}))
        self.assertEqual(len(result["warnings"]), 1)
        warning = result["warnings"][0]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "new.pdf"))
        self.assertIn("simulated project cleanup failure", warning["reason"])
        self.assert_sanitized(result["warnings"])
        self.assertEqual(session.last_save_warnings, result["warnings"])
        self.assertEqual(len(failed), 1)
        self.assertTrue(Path(list(failed)[0]).is_file())
        self.assertEqual(core.Document.load_project(self.root / "new.plx", None, self.catalog)[0].pdf_path.name,
                         "new.pdf")
        retry = dict(session.open("open"), page=1)
        again = session.execute("save", dict(retry, returnFallbacks=True))
        self.assertNotIn("warnings", again)
        self.assertEqual(session.last_save_warnings, [])

    def test_session_new_plx_warning_and_plain_string_contract(self):
        session, state = self.blank("only.plx")
        with self.cleanup_fault((".plx",)):
            result = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(result["companion"], "only.pdf")
        warning, = result["warnings"]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "plx", "only.plx"))
        self.assertEqual(session.last_save_warnings, result["warnings"])

        other = self.root / "plain.plx"
        plain_session = Session(self.catalog, lambda *_: other)
        plain_state = dict(plain_session.execute("blank", {}), page=1)
        with self.cleanup_fault((".plx",)):
            name = plain_session.execute("save", plain_state)
        self.assertEqual(name, "plain.plx")
        self.assertEqual(len(plain_session.last_save_warnings), 1)
        self.assertEqual(plain_session.last_save_warnings[0]["file_type"], "plx")

    def test_session_save_as_collects_new_pdf_warning(self):
        session, state = self.blank("source.plx")
        session.execute("save", state)
        old_project, old_pdf = session.project, session.doc.pdf_path
        old_bytes = old_pdf.read_bytes()
        old_project_bytes = old_project.read_bytes()
        other = self.root / "other"
        other.mkdir()
        target = other / "moved.plx"
        session.pick = lambda *args: target
        with self.cleanup_fault((".pdf",)) as (linked, failed):
            result = session.execute("save", dict(state, saveAs=True, returnFallbacks=True))
        self.assertEqual((result["name"], result["companion"]), ("moved.plx", "moved.pdf"))
        warning, = result["warnings"]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "moved.pdf"))
        self.assert_sanitized(result["warnings"])
        self.assertEqual((other / "moved.pdf").read_bytes(), old_bytes)
        self.assertEqual(old_project.read_bytes(), old_project_bytes)
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertTrue(Path(list(failed)[0]).is_file())

    def test_session_migration_keeps_old_pdf_and_reports_new_pdf_warning(self):
        folder = self.root / "migration"
        folder.mkdir()
        project = folder / "legacy.plx"
        doc = core.Document.blank(self.catalog)
        doc.add_fill(1, 12, 16, 87, 28, text="一二三十")
        doc.save_project(project, folder / "source.pdf", create_only=True)
        old_pdf = folder / ".reference.pdf"
        (folder / "source.pdf").rename(old_pdf)
        record = json.loads(project.read_text("utf8"))
        record["pdf_filename"] = old_pdf.name
        project.write_text(json.dumps(record, ensure_ascii=False), encoding="utf8")
        old_bytes = old_pdf.read_bytes()
        session = Session(self.catalog, lambda *_: project)
        state = dict(session.open("open"), page=1)
        with self.cleanup_fault((".pdf",)) as (linked, failed):
            result = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(result["companion"], "legacy.pdf")
        self.assertEqual(result["migratedCompanion"], ".reference.pdf")
        warning, = result["warnings"]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "legacy.pdf"))
        self.assert_sanitized(result["warnings"])
        self.assertEqual(old_pdf.read_bytes(), old_bytes)
        self.assertEqual((folder / "legacy.pdf").read_bytes(), old_bytes)
        self.assertTrue(Path(list(failed)[0]).is_file())
        self.assertEqual(session.doc.pdf_path.name, "legacy.pdf")

    def test_pdf_warning_and_true_plx_failure_keep_error_and_unsaved_state(self):
        target = self.root / "failing.plx"
        session = Session(self.catalog, lambda *_: target)
        state = dict(session.execute("blank", {}), page=1)
        with self.cleanup_fault((".pdf",), fail_publish=".plx") as (linked, failed):
            with self.assertRaises(core.PaperInkError) as caught:
                session.execute("save", dict(state, returnFallbacks=True))
        error = caught.exception
        self.assertIn("工程未保存，未删除新建的底稿副本：failing.pdf", str(error))
        self.assertIn("simulated PLX publish failure", str(error))
        self.assertIn("EIO", str(error))
        self.assertIn("另有 1 条暂存清理警告", str(error))
        self.assertEqual(len(error.cleanup_warnings), 1)
        warning, = error.cleanup_warnings
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "failing.pdf"))
        self.assertEqual(session.last_save_warnings, error.cleanup_warnings)
        self.assert_sanitized(error.cleanup_warnings)
        self.assertFalse(target.exists())
        self.assertTrue((self.root / "failing.pdf").is_file())
        self.assertTrue(Path(list(failed)[0]).is_file())
        self.assertIsNone(session.project)
        self.assertIsNone(session.project_digest)
        retry = session.execute("save", dict(state, returnFallbacks=True))
        self.assertEqual(retry["name"], "failing.plx")
        self.assertEqual(retry["companion"], "failing.source.pdf")
        self.assertNotIn("warnings", retry)
        self.assertEqual(session.last_save_warnings, [])
        self.assertEqual(core.Document.load_project(target, None, self.catalog)[0].pdf_path.name,
                         "failing.source.pdf")

    def test_workspace_create_blank_surfaces_warning_and_resets_on_next_save(self):
        workspace = Workspace(self.root, self.root / "library")
        workspace.catalog = self.catalog
        with self.cleanup_fault((".pdf",)):
            result = workspace.call("create_blank", dict(output="agent.plx"))
        self.assertEqual(result["output"], "agent.plx")
        warning, = result["warnings"]
        self.assertEqual((warning["kind"], warning["file_type"], warning["target"]),
                         ("cleanup", "pdf", "agent.pdf"))
        self.assertEqual(workspace.last_save_warnings, result["warnings"])
        self.assert_sanitized(result["warnings"])
        copied = workspace.call("save_project", dict(project="agent.plx", output="copy.plx"))
        self.assertNotIn("warnings", copied)
        self.assertEqual(workspace.last_save_warnings, [])


if __name__ == "__main__":
    unittest.main()
