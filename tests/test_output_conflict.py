# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Regression for a G-code destination claimed during staging."""
import errno
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pymupdf

from paperink import core
from paperink.desktop import BatchWriteError, Session
from paperink.machine import write_grbl_job


class OutputConflictTests(TestCase):
    def test_claim_after_preflight(self):
        data = b"G21\n"
        job = dict(schema="paperink.grbl-job/3", status="generated_not_sent", dispatch_allowed=False,
                   gcode=data.decode(), sha256=hashlib.sha256(data).hexdigest())
        real_sync = core.os.fsync
        with TemporaryDirectory() as tmp:
            for suffix in (".nc", ".gcode"):
                with self.subTest(suffix=suffix):
                    target = Path(tmp)/("output" + suffix)

                    def claim(fd):
                        real_sync(fd)
                        with target.open("xb") as handle:
                            handle.write(b"other writer")

                    with patch.object(core.os, "fsync", claim):
                        try:
                            write_grbl_job(job, target)
                        except core.PaperInkError:
                            pass
                        else:
                            self.fail(f"late claim accepted, final bytes {target.read_bytes()!r}")
                    self.assertEqual(target.read_bytes(), b"other writer")

    def test_late_batch_conflict_keeps_first_file_and_requires_review(self):
        with TemporaryDirectory() as tmp, patch.object(core, "FONTS_DEFAULT", Path(tmp)/"empty.json"):
            folder = Path(tmp)
            with pymupdf.open() as pdf:
                for _ in range(3):
                    pdf.new_page()
                pdf.save(folder/"paper.pdf")
            app = Session(core.GlyphCatalog(), lambda kind, *_: folder if kind == "folder" else folder/"paper.pdf")
            state = dict(app.open("import"), page=1, numbers=[1, 2, 3])
            for i in state["numbers"]:
                state["pages"][i-1].append(dict(id=i, text="一二", x=20, y=30, w=90, h=25, size=6.2,
                                              gap=0, line=9, align="start", font=0, random=False, power=50, seed=1))
                state["anchors"][i-1] = dict(x=5, y=5)
            app.execute("batchReview", state)
            first, other, pending = [folder/f"PenLocus-{i}.gcode" for i in state["numbers"]]
            real_sync = core.os.fsync

            def claim_second(fd):
                real_sync(fd)
                if first.exists() and not other.exists():
                    with other.open("xb") as handle:
                        handle.write(b"external")

            with patch.object(core.os, "fsync", claim_second), self.assertRaises(BatchWriteError) as caught:
                app.execute("batchGcode", state)
            error = caught.exception
            self.assertEqual((error.saved, error.failed, error.pending), ((first.name,), other.name, (pending.name,)))
            self.assertIn("已保存 1 个文件", str(error))
            self.assertIn(first.name, str(error))
            self.assertIn(other.name, str(error))
            self.assertIn(b"G21", first.read_bytes())
            self.assertEqual(other.read_bytes(), b"external")
            self.assertFalse(pending.exists())
            self.assertIsNone(app.review)
            with self.assertRaisesRegex(core.PaperInkError, "重新校对"):
                app.execute("batchGcode", state)
            app.execute("batchReview", dict(state, numbers=[3]))
            app.pick = lambda *_: pending
            app.execute("batchGcode", dict(state, numbers=[3]))
            self.assertTrue(pending.is_file())

    def test_batch_cleanup_warning_keeps_all_pages_on_desktop_session(self):
        with TemporaryDirectory() as tmp, patch.object(core, "FONTS_DEFAULT", Path(tmp)/"empty.json"):
            folder = Path(tmp)
            with pymupdf.open() as pdf:
                for _ in range(3):
                    pdf.new_page()
                pdf.save(folder/"paper.pdf")
            app = Session(core.GlyphCatalog(), lambda kind, *_: folder if kind == "folder" else folder/"paper.pdf")
            state = dict(app.open("import"), page=1, numbers=[1, 2, 3])
            for i in state["numbers"]:
                state["pages"][i-1].append(dict(id=i, text="一二", x=20, y=30, w=90, h=25, size=6.2,
                                              gap=0, line=9, align="start", font=0, random=False, power=50, seed=1))
                state["anchors"][i-1] = dict(x=5, y=5)
            app.execute("batchReview", state)
            real_named = core.tempfile.NamedTemporaryFile
            real_unlink = Path.unlink
            temps = []

            def factory(*args, **kwargs):
                handle = real_named(*args, **kwargs)
                temps.append(Path(handle.name))
                return handle

            def unlink(path, *args, **kwargs):
                if len(temps) >= 2 and path == temps[1]:
                    raise OSError(errno.EIO, "simulated post-publication cleanup failure")
                return real_unlink(path, *args, **kwargs)

            with patch.object(core, "_CREATE_ONLY_RENAME", False), \
                    patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory), \
                    patch.object(Path, "unlink", unlink):
                result = app.execute("batchGcode", state)
            self.assertEqual(result, "3 个文件 · 1 条暂存清理警告")
            self.assertEqual(len(app.last_export_warnings), 1)
            warning = app.last_export_warnings[0]
            self.assertEqual((warning["kind"], warning["page"], warning["target"]),
                             ("cleanup", 2, "PenLocus-2.gcode"))
            self.assertEqual(warning["staging"], temps[1].name)
            self.assertTrue((folder / warning["staging"]).is_file())
            for i in (1, 2, 3):
                path = folder / f"PenLocus-{i}.gcode"
                self.assertTrue(path.is_file())
                self.assertIn(b"G21", path.read_bytes())
            self.assertIsNone(app.review)
