# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Atomic, receipt-bearing G-code publication through Agent, CLI and MCP."""
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from contextlib import contextmanager

import pymupdf

from paperink import core
from paperink.agent import ExportWriteError, Workspace


SUBPROCESS_FAULT = r'''
import errno, os, runpy, sys
from pathlib import Path
from unittest.mock import patch
from paperink import agent, core
mode = os.environ["PL_FAULT"]
folder = Path(os.environ["PL_WORK"])
real_named = core.tempfile.NamedTemporaryFile
real_fsync = core.os.fsync
real_rename = core.os.rename
real_link = core.os.link
real_unlink = Path.unlink
state = {"temp": 0, "fsync": 0, "prompts": 0}
cleanup_modes = ("cleanup", "cleanup_then_fail", "publish_cleanup")
fault_temp = []
class FaultFile:
    def __init__(self, inner):
        self.inner = inner
    @property
    def name(self):
        return self.inner.name
    def __enter__(self):
        self.inner.__enter__()
        return self
    def __exit__(self, *args):
        return self.inner.__exit__(*args)
    def write(self, data):
        if mode == "short":
            self.inner.write(data[:17])
            return min(17, len(data))
        self.inner.write(data[:32])
        raise OSError(errno.ENOSPC, "no space for reviewed output")
    def flush(self):
        return self.inner.flush()
    def fileno(self):
        return self.inner.fileno()
class TamperFile:
    def __init__(self, inner):
        self.inner = inner
    @property
    def name(self):
        return self.inner.name
    def __enter__(self):
        self.inner.__enter__()
        return self
    def __exit__(self, *args):
        result = self.inner.__exit__(*args)
        path = Path(self.name)
        size = path.stat().st_size
        if mode == "staged_replace":
            path.unlink()
            path.write_bytes(b"X" * size)
        else:
            with path.open("r+b") as handle:
                handle.write(b"X" * size)
        return result
    def write(self, data):
        return self.inner.write(data)
    def flush(self):
        return self.inner.flush()
    def fileno(self):
        return self.inner.fileno()
def factory(*args, **kwargs):
    state["temp"] += 1
    handle = real_named(*args, **kwargs)
    if mode in cleanup_modes and state["temp"] == 2:
        fault_temp.append(Path(handle.name))
    if state["temp"] == 2 and mode in ("short", "enospc"):
        return FaultFile(handle)
    if state["temp"] == 2 and mode in ("staged_replace", "staged_inplace"):
        return TamperFile(handle)
    return handle
def fsync(fd):
    state["fsync"] += 1
    if state["fsync"] == 2:
        if mode == "late_claim":
            (folder / "batch-2.gcode").write_bytes(b"external")
        elif mode == "fsync":
            raise OSError(errno.EIO, "failed fsync")
    return real_fsync(fd)
def publish(real):
    def call(src, dst):
        name = Path(dst).name
        if mode in ("publish", "publish_cleanup") and name == "batch-2.gcode":
            raise OSError(errno.EIO, "failed publish")
        if mode == "cleanup_then_fail" and name == "batch-3.gcode":
            raise OSError(errno.EIO, "failed publish after cleanup warning")
        return real(src, dst)
    return call
def unlink(path, *args, **kwargs):
    if path in fault_temp:
        raise OSError(errno.EIO, "simulated post-publication cleanup failure")
    return real_unlink(path, *args, **kwargs)
def confirm(message):
    state["prompts"] += 1
    return mode != "denied" or state["prompts"] != 2
if os.environ["PL_GATEWAY"] == "cli":
    sys.argv = ["penlocus-cli", "--workspace", str(folder), "export-gcode", "ready.plx",
                "--pages", "1", "2", "3", "--output", "batch.gcode"]
    target = "paperink.cli"
else:
    sys.argv = ["penlocus-mcp", "--workspace", str(folder)]
    target = "paperink.mcp"
with patch.object(core, "FONTS_DEFAULT", folder / "empty.json"), \
        patch.object(core, "_CREATE_ONLY_RENAME", False if mode in cleanup_modes else core._CREATE_ONLY_RENAME), \
        patch.object(agent, "confirm", side_effect=confirm), \
        patch.object(core.os, "fsync", side_effect=fsync), \
        patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory), \
        patch.object(core.os, "rename", side_effect=publish(real_rename)), \
        patch.object(core.os, "link", side_effect=publish(real_link)), \
        patch.object(Path, "unlink", unlink):
    runpy.run_module(target, run_name="__main__")
'''


class AtomicExportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        gateways = TemporaryDirectory()
        self.addCleanup(gateways.cleanup)
        self.gateway_root = Path(gateways.name)
        with pymupdf.open() as pdf:
            for _ in range(3):
                pdf.new_page()
            pdf.save(self.folder / "form.pdf")
        self.ws = Workspace(self.folder, self.folder / "library")
        with patch.object(core, "FONTS_DEFAULT", self.folder / "empty.json"):
            self.ws.catalog = core.GlyphCatalog(core.FONTS_DEFAULT)
        self.ws.call("create_project", dict(pdf="form.pdf", output="p0.plx"))
        previous = "p0.plx"
        for number in (1, 2, 3):
            name = f"b{number}.plx"
            self.ws.call("add_block", dict(project=previous, output=name, page=number, text="一二",
                                           x_mm=20, y_mm=30, width_mm=65, height_mm=16))
            previous = name
        self.ws.call("set_origin", dict(project=previous, output="o1.plx", page=1, x_mm=10, y_mm=10))
        self.ws.call("set_origin", dict(project="o1.plx", output="o2.plx", page=2, x_mm=10, y_mm=10))
        self.ws.call("set_origin", dict(project="o2.plx", output="ready.plx", page=3, x_mm=10, y_mm=10))

    def export(self, output="batch.gcode", pages=(1, 2, 3), **extra):
        args = dict(project="ready.plx", pages=list(pages), output=output, **extra)
        return self.ws.call("export_gcode", args)

    def assertPartReceipt(self, caught, expected_failed="batch-2.gcode"):
        error = caught.exception
        self.assertIsInstance(error, ExportWriteError)
        self.assertEqual([item["name"] for item in error.published], ["batch-1.gcode"])
        self.assertEqual(error.published[0]["sha256"], hashlib.sha256((self.folder / "batch-1.gcode").read_bytes()).hexdigest())
        self.assertEqual(error.failed[0]["name"], expected_failed)
        self.assertTrue(error.failed[0]["error"])
        self.assertEqual(error.not_attempted, ["batch-3.gcode"])
        self.assertEqual(error.receipt, dict(published=error.published, failed=error.failed,
                                             not_attempted=error.not_attempted))
        self.assertIn("已发布 1 个文件", str(error))

    def assertStagingClean(self):
        self.assertEqual([path.name for path in self.folder.glob("*.tmp")], [])
        self.assertEqual([path.name for path in self.folder.glob("*.lock")], [])

    def assertSecondPageProtected(self):
        self.assertEqual([path.name for path in self.folder.glob("batch-*.gcode")], ["batch-1.gcode"])
        self.assertStagingClean()

    @contextmanager
    def link_cleanup_fault(self, *, publish_fail=(), cleanup_pages=(2,)):
        """Exercise the POSIX link branch, using a real hard link even on Windows."""
        state = {"temps": [], "faults": set()}
        real_named = core.tempfile.NamedTemporaryFile
        real_unlink = Path.unlink
        real_link = core.os.link

        def factory(*args, **kwargs):
            handle = real_named(*args, **kwargs)
            temp = Path(handle.name)
            state["temps"].append(temp)
            if len(state["temps"]) in cleanup_pages:
                state["faults"].add(temp)
            return handle

        def unlink(path, *args, **kwargs):
            if path in state["faults"]:
                raise OSError(errno.EIO, "simulated post-publication cleanup failure")
            return real_unlink(path, *args, **kwargs)

        def link(src, dst):
            if Path(dst).name in publish_fail:
                raise OSError(errno.EIO, "simulated publish failure")
            return real_link(src, dst)

        with patch.object(core, "_CREATE_ONLY_RENAME", False), \
                patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory), \
                patch.object(Path, "unlink", unlink), \
                patch.object(core.os, "link", side_effect=link):
            yield state

    def assertCleanupWarning(self, warning, state, page=2, target="batch-2.gcode"):
        self.assertEqual(warning["kind"], "cleanup")
        self.assertEqual(warning["page"], page)
        self.assertEqual(warning["target"], target)
        self.assertEqual(warning["staging"], state["temps"][page - 1].name)
        self.assertFalse(Path(warning["staging"]).is_absolute())
        self.assertNotIn("/", warning["staging"])
        self.assertNotIn("\\", warning["staging"])
        self.assertIn("simulated", warning["reason"])
        self.assertNotIn(str(self.folder), warning["reason"])

    def test_success_keeps_existing_fields_and_adds_receipts(self):
        with patch("paperink.agent.confirm", return_value=True) as prompt:
            single = self.export(output="single.gcode", pages=(2,))
            batch = self.export()
        self.assertEqual(prompt.call_count, 4)
        self.assertEqual(single["output"], "single.gcode")
        self.assertEqual(single["published"], [dict(name="single.gcode",
                         sha256=hashlib.sha256((self.folder / "single.gcode").read_bytes()).hexdigest())])
        self.assertEqual(batch["pages"], [1, 2, 3])
        self.assertEqual(batch["outputs"], ["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"])
        self.assertEqual([item["name"] for item in batch["published"]], batch["outputs"])
        for item in batch["published"]:
            self.assertEqual(item["sha256"], hashlib.sha256((self.folder / item["name"]).read_bytes()).hexdigest())
        self.assertNotIn("warnings", single)
        self.assertNotIn("warnings", batch)

    def test_all_pages_confirmed_before_first_publish(self):
        with patch("paperink.agent.confirm", side_effect=[True, False, True]) as prompt:
            with self.assertRaisesRegex(core.PaperInkError, "未获本机用户确认"):
                self.export()
        self.assertEqual(prompt.call_count, 2)
        self.assertEqual(list(self.folder.glob("batch-*.gcode")), [])

    def test_second_page_late_claim_keeps_both_files_and_reports_receipt(self):
        real = core.os.fsync
        calls = 0

        def claim(fd):
            nonlocal calls
            calls += 1
            if calls == 2:
                (self.folder / "batch-2.gcode").write_bytes(b"external")
            return real(fd)

        with patch("paperink.agent.confirm", return_value=True), patch.object(core.os, "fsync", claim):
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        self.assertPartReceipt(caught)
        self.assertStagingClean()
        self.assertEqual(sorted(path.name for path in self.folder.glob("batch-*.gcode")),
                         ["batch-1.gcode", "batch-2.gcode"])
        self.assertEqual((self.folder / "batch-2.gcode").read_bytes(), b"external")
        self.assertFalse((self.folder / "batch-3.gcode").exists())

    def test_silent_short_write_never_publishes_partial_gcode(self):
        real = core.tempfile.NamedTemporaryFile
        calls = 0

        class ShortFile:
            def __init__(self, inner):
                self.inner = inner
            @property
            def name(self):
                return self.inner.name
            def __enter__(self):
                self.inner.__enter__()
                return self
            def __exit__(self, *args):
                return self.inner.__exit__(*args)
            def write(self, data):
                self.inner.write(data[:19])
                return min(19, len(data))
            def flush(self):
                return self.inner.flush()
            def fileno(self):
                return self.inner.fileno()

        def factory(*args, **kwargs):
            nonlocal calls
            calls += 1
            handle = real(*args, **kwargs)
            return ShortFile(handle) if calls == 2 else handle

        with patch("paperink.agent.confirm", return_value=True), \
                patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory):
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        self.assertEqual(calls, 2)
        self.assertPartReceipt(caught)
        self.assertSecondPageProtected()
        self.assertFalse((self.folder / "batch-2.gcode").exists())
        self.assertFalse((self.folder / "batch-3.gcode").exists())

    def test_enospc_after_partial_write_cleans_staging_file(self):
        real = core.tempfile.NamedTemporaryFile
        calls = 0

        class FullDisk:
            def __init__(self, inner):
                self.inner = inner
            @property
            def name(self):
                return self.inner.name
            def __enter__(self):
                self.inner.__enter__()
                return self
            def __exit__(self, *args):
                return self.inner.__exit__(*args)
            def write(self, data):
                self.inner.write(data[:32])
                raise OSError(errno.ENOSPC, "No space left on device")
            def flush(self):
                return self.inner.flush()
            def fileno(self):
                return self.inner.fileno()

        def factory(*args, **kwargs):
            nonlocal calls
            calls += 1
            handle = real(*args, **kwargs)
            return FullDisk(handle) if calls == 2 else handle

        with patch("paperink.agent.confirm", return_value=True), \
                patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory):
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        self.assertPartReceipt(caught)
        self.assertSecondPageProtected()
        self.assertFalse((self.folder / "batch-2.gcode").exists())
        self.assertFalse((self.folder / "batch-3.gcode").exists())

    def test_fsync_failure_rejects_second_page(self):
        real = core.os.fsync
        calls = 0

        def fail(fd):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError(errno.EIO, "failed fsync")
            return real(fd)

        with patch("paperink.agent.confirm", return_value=True), patch.object(core.os, "fsync", fail):
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        self.assertPartReceipt(caught)
        self.assertSecondPageProtected()
        self.assertFalse((self.folder / "batch-2.gcode").exists())
        self.assertFalse((self.folder / "batch-3.gcode").exists())

    def test_publish_failure_rejects_second_page(self):
        real_rename, real_link = core.os.rename, core.os.link

        def guard(real):
            def publish(src, dst):
                if Path(dst).name == "batch-2.gcode":
                    raise OSError(errno.EIO, "failed publish")
                return real(src, dst)
            return publish

        with patch("paperink.agent.confirm", return_value=True), \
                patch.object(core.os, "rename", side_effect=guard(real_rename)), \
                patch.object(core.os, "link", side_effect=guard(real_link)):
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        self.assertPartReceipt(caught)
        self.assertSecondPageProtected()
        self.assertFalse((self.folder / "batch-2.gcode").exists())
        self.assertFalse((self.folder / "batch-3.gcode").exists())

    def test_post_publish_cleanup_warning_keeps_second_page_published_and_continues(self):
        with patch("paperink.agent.confirm", return_value=True), self.link_cleanup_fault() as state:
            result = self.export()
        warnings = result["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertCleanupWarning(warnings[0], state)
        self.assertEqual(warnings[0]["reason"], "暂存文件清理失败：simulated post-publication cleanup failure（EIO）")
        self.assertEqual(result["pages"], [1, 2, 3])
        self.assertEqual(result["outputs"], ["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"])
        self.assertEqual([item["name"] for item in result["published"]], result["outputs"])
        for item in result["published"]:
            self.assertEqual(item["sha256"], hashlib.sha256((self.folder / item["name"]).read_bytes()).hexdigest())
        self.assertTrue(state["temps"][1].exists())
        self.assertFalse(state["temps"][0].exists())
        self.assertFalse(state["temps"][2].exists())
        for value in warnings[0].values():
            self.assertNotIn(str(self.folder), str(value))

    def test_publish_failure_with_cleanup_failure_preserves_original_error_and_warning(self):
        collected = []
        with self.link_cleanup_fault(publish_fail=("direct.gcode",), cleanup_pages=(1,)) as state:
            with self.assertRaises(OSError) as caught:
                core._atomic_write(self.folder / "direct.gcode", b"G21\n",
                                   create_only=True, warnings=collected)
        error = caught.exception
        self.assertEqual(error.strerror, "simulated publish failure")
        self.assertFalse((self.folder / "direct.gcode").exists())
        self.assertEqual(len(error.cleanup_warnings), 1)
        self.assertEqual(collected, error.cleanup_warnings)
        warning = collected[0]
        self.assertEqual(warning["target"], "direct.gcode")
        self.assertEqual(warning["staging"], state["temps"][0].name)
        self.assertIn("simulated post-publication cleanup failure", warning["reason"])
        self.assertTrue(state["temps"][0].exists())

    def test_second_page_publish_and_cleanup_failure_keeps_failed_and_warning(self):
        with patch("paperink.agent.confirm", return_value=True), \
                self.link_cleanup_fault(publish_fail=("batch-2.gcode",), cleanup_pages=(2,)) as state:
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        error = caught.exception
        self.assertEqual([item["name"] for item in error.published], ["batch-1.gcode"])
        self.assertEqual(error.failed[0]["name"], "batch-2.gcode")
        self.assertEqual(error.not_attempted, ["batch-3.gcode"])
        self.assertEqual(len(error.warnings), 1)
        self.assertCleanupWarning(error.warnings[0], state)
        self.assertEqual(error.receipt["warnings"], error.warnings)
        self.assertIn("另有 1 条清理警告", str(error))
        self.assertEqual([path.name for path in self.folder.glob("batch-*.gcode")], ["batch-1.gcode"])
        self.assertTrue(state["temps"][1].exists())

    def test_cleanup_warning_before_later_failure_keeps_grouping(self):
        with patch("paperink.agent.confirm", return_value=True), \
                self.link_cleanup_fault(publish_fail=("batch-3.gcode",), cleanup_pages=(2,)) as state:
            with self.assertRaises(ExportWriteError) as caught:
                self.export()
        error = caught.exception
        self.assertEqual([item["name"] for item in error.published], ["batch-1.gcode", "batch-2.gcode"])
        self.assertEqual(error.published[1]["sha256"],
                         hashlib.sha256((self.folder / "batch-2.gcode").read_bytes()).hexdigest())
        self.assertEqual(error.failed[0]["name"], "batch-3.gcode")
        self.assertEqual(error.not_attempted, [])
        self.assertEqual(len(error.warnings), 1)
        self.assertCleanupWarning(error.warnings[0], state)
        self.assertEqual(error.receipt["warnings"], error.warnings)
        self.assertEqual(sorted(path.name for path in self.folder.glob("batch-*.gcode")),
                         ["batch-1.gcode", "batch-2.gcode"])
        self.assertTrue(state["temps"][1].exists())

    def test_atomic_write_rejects_post_sync_staging_tamper_before_publish(self):
        for mode in ("replace", "inplace"):
            for create_only, operation in ((True, "rename"), (True, "link"), (False, "replace")):
                with self.subTest(mode=mode, operation=operation):
                    folder = self.folder / f"tamper-{mode}-{operation}"
                    folder.mkdir()
                    target = folder / "target.gcode"
                    old = b"OLD-VERSION-MUST-SURVIVE"
                    expected = b"ORIGINAL-EXPECTED-BYTES"
                    if not create_only:
                        target.write_bytes(old)
                    real_named = core.tempfile.NamedTemporaryFile
                    seen = []

                    class Tamper:
                        def __init__(self, inner):
                            self.inner = inner
                            self.name = inner.name

                        def __enter__(self):
                            self.inner.__enter__()
                            return self

                        def __exit__(self, *args):
                            result = self.inner.__exit__(*args)
                            path = Path(self.name)
                            size = path.stat().st_size
                            if mode == "replace":
                                path.unlink()
                                path.write_bytes(b"X" * size)
                            else:
                                with path.open("r+b") as handle:
                                    handle.write(b"X" * size)
                            seen.append(path)
                            return result

                        def write(self, data):
                            return self.inner.write(data)

                        def flush(self):
                            return self.inner.flush()

                        def fileno(self):
                            return self.inner.fileno()

                    def factory(*args, **kwargs):
                        return Tamper(real_named(*args, **kwargs))

                    collected = []
                    with patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory):
                        if create_only:
                            with patch.object(core, "_CREATE_ONLY_RENAME", operation == "rename"):
                                with self.assertRaisesRegex(core.PaperInkError, "暂存文件.*已发生变化"):
                                    core._atomic_write(target, expected, create_only=True, warnings=collected)
                        else:
                            with self.assertRaisesRegex(core.PaperInkError, "暂存文件.*已发生变化"):
                                core._atomic_write(target, expected, create_only=False, warnings=collected)
                    if create_only:
                        self.assertFalse(target.exists())
                    else:
                        self.assertEqual(target.read_bytes(), old)
                    if mode == "replace":
                        self.assertEqual(seen[0].read_bytes(), b"X" * len(expected))
                        self.assertEqual(len(collected), 1)
                        self.assertIn("未删除非本次写入的文件", collected[0]["reason"])
                    else:
                        self.assertFalse(seen[0].exists())
                        self.assertEqual(collected, [])

    def test_atomic_write_rejects_target_changed_during_staging_verification(self):
        for mode in ("replace", "inplace"):
            with self.subTest(mode=mode):
                folder = self.folder / f"target-change-{mode}"
                folder.mkdir()
                target = folder / "target.gcode"
                old = b"OLD-VERSION-MUST-SURVIVE"
                external = b"EXTERNAL-COMPLETE-VERSION" if mode == "replace" else b"EXTERNAL-VERSION!"
                new = b"LOCAL-UNSAVED-BYTES"
                target.write_bytes(old)
                real = core._verify_staged_file
                changed = []

                def verify(temp, identity, data):
                    real(temp, identity, data)
                    if mode == "replace":
                        incoming = folder / "incoming.gcode"
                        incoming.write_bytes(external)
                        os.replace(incoming, target)
                    else:
                        target.write_bytes(external)
                    changed.append(target)

                collected = []
                with patch.object(core, "_verify_staged_file", side_effect=verify):
                    with self.assertRaisesRegex(core.PaperInkError, "工程文件已在外部更改，请另存为"):
                        core._atomic_write(target, new, expected_digest=core.digest_bytes(old),
                                           warnings=collected)
                self.assertEqual(changed, [target])
                self.assertEqual(target.read_bytes(), external)
                self.assertEqual(collected, [])
                self.assertEqual(list(folder.glob("*.tmp")), [])

    def test_staged_verification_rejects_symlink_type_without_following(self):
        target = self.folder / "staged.txt"
        target.write_bytes(b"data")
        identity = os.stat(target)
        fake = type("FakeStat", (), {"st_mode": stat.S_IFLNK | 0o777, "st_size": 4})()
        with patch.object(core.os, "lstat", return_value=fake):
            with self.assertRaisesRegex(core.PaperInkError, "暂存文件类型异常"):
                core._verify_staged_file(target, identity, b"data")

    def test_rename_and_replace_never_unlink_recreated_temp_name(self):
        for create_only, operation in ((True, "rename"), (False, "replace")):
            with self.subTest(operation=operation):
                folder = self.folder / f"safe-{operation}"
                folder.mkdir()
                target = folder / "target.gcode"
                if not create_only:
                    target.write_bytes(b"old")
                real = getattr(core.os, operation)
                recreated = []

                def publish(src, dst):
                    result = real(src, dst)
                    Path(src).write_bytes(b"new owner")
                    recreated.append(Path(src))
                    return result

                warnings = []
                options = {"create_only": True} if create_only else {}
                with patch.object(core, "_CREATE_ONLY_RENAME", True), \
                        patch.object(core.os, operation, side_effect=publish):
                    result = core._atomic_write(target, b"published", warnings=warnings, **options)
                self.assertEqual(target.read_bytes(), b"published")
                self.assertEqual(recreated[0].read_bytes(), b"new owner")
                self.assertTrue(recreated[0].exists())
                self.assertEqual(result, [])
                self.assertEqual(warnings, [])

    def test_cleanup_warning_reason_scrubs_paths(self):
        def unlink(path, *args, **kwargs):
            raise OSError(errno.EIO, f"cannot remove {path}")

        warnings = []
        target = self.folder / "scrubbed.gcode"
        with patch.object(core, "_CREATE_ONLY_RENAME", False), \
                patch.object(Path, "unlink", unlink):
            core._atomic_write(target, b"G21\n", create_only=True, warnings=warnings)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["reason"], "暂存文件清理失败（EIO）")
        self.assertEqual(warnings[0]["staging"], Path(warnings[0]["staging"]).name)
        self.assertNotIn(str(self.folder), warnings[0]["reason"])
        self.assertTrue(target.is_file())

    def test_reused_temp_name_is_not_deleted_and_warns_after_link(self):
        real_link = core.os.link
        reused = []

        def link(src, dst):
            result = real_link(src, dst)
            if Path(dst).name == "batch-2.gcode":
                Path(src).unlink()
                Path(src).write_bytes(b"new owner")
                reused.append(Path(src))
            return result

        with patch("paperink.agent.confirm", return_value=True), \
                patch.object(core, "_CREATE_ONLY_RENAME", False), \
                patch.object(core.os, "link", side_effect=link):
            result = self.export()
        self.assertEqual(reused[0].read_bytes(), b"new owner")
        self.assertEqual(len(result["warnings"]), 1)
        warning = result["warnings"][0]
        self.assertEqual((warning["kind"], warning["page"], warning["target"]),
                         ("cleanup", 2, "batch-2.gcode"))
        self.assertEqual(warning["staging"], reused[0].name)
        self.assertIn("未删除非本次写入的文件", warning["reason"])
        self.assertEqual(result["outputs"], ["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"])
        for item in result["published"]:
            self.assertEqual(item["sha256"], hashlib.sha256((self.folder / item["name"]).read_bytes()).hexdigest())

    def test_agent_does_not_read_back_published_page(self):
        real_link = core.os.link
        real_read = Path.read_bytes
        published = set()

        def link(src, dst):
            result = real_link(src, dst)
            if Path(dst).name == "batch-2.gcode":
                published.add(Path(dst))
            return result

        def unreadable(path):
            if path in published:
                raise PermissionError("verify unavailable")
            return real_read(path)

        with patch("paperink.agent.confirm", return_value=True), \
                patch.object(core, "_CREATE_ONLY_RENAME", False), \
                patch.object(core.os, "link", side_effect=link), \
                patch.object(Path, "read_bytes", unreadable):
            result = self.export()
        self.assertEqual(result["outputs"], ["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"])
        self.assertEqual([item["name"] for item in result["published"]], result["outputs"])
        self.assertNotIn("warnings", result)
        for item in result["published"]:
            self.assertEqual(item["sha256"], hashlib.sha256((self.folder / item["name"]).read_bytes()).hexdigest())

    def gateway_run(self, gateway, mode):
        work = self.gateway_root / f"{gateway}-{mode}"
        work.mkdir()
        record = json.loads((self.folder / "ready.plx").read_text("utf8"))
        for name in ("ready.plx", record["pdf_filename"]):
            shutil.copyfile(self.folder / name, work / name)
        env = dict(os.environ, PL_GATEWAY=gateway, PL_FAULT=mode, PL_WORK=str(work), PYTHONUTF8="1")
        stdin = b""
        if gateway == "mcp":
            lines = [
                dict(jsonrpc="2.0", id=1, method="initialize", params=dict(protocolVersion="2025-11-25")),
                dict(jsonrpc="2.0", id=2, method="tools/call", params=dict(
                    name="export_gcode", arguments=dict(project="ready.plx", pages=[1, 2, 3], output="batch.gcode"))),
            ]
            stdin = ("\n".join(json.dumps(line) for line in lines) + "\n").encode("utf8")
        completed = subprocess.run([sys.executable, "-B", "-c", SUBPROCESS_FAULT], cwd=Path(__file__).resolve().parents[1],
                                   env=env, input=stdin, capture_output=True, timeout=40)
        if gateway == "cli":
            lines = [line for line in completed.stdout.decode("utf8").splitlines() if line.strip()]
            self.assertTrue(lines, completed.stderr.decode("utf8", "replace"))
            return json.loads(lines[-1]), work
        lines = [line for line in completed.stdout.decode("utf8").splitlines() if line.strip()]
        self.assertTrue(lines, completed.stderr.decode("utf8", "replace"))
        response = json.loads(lines[-1])
        self.assertEqual(response["id"], 2)
        return response["result"], work

    def test_real_cli_and_mcp_success_and_fault_receipts(self):
        for mode in ("success", "late_claim", "short", "enospc", "fsync", "publish", "denied",
                     "staged_replace", "staged_inplace"):
            for gateway in ("cli", "mcp"):
                with self.subTest(mode=mode, gateway=gateway):
                    result, work = self.gateway_run(gateway, mode)
                    if mode == "success":
                        if gateway == "cli":
                            self.assertTrue(result["ok"])
                            data = result["result"]
                        else:
                            self.assertFalse(result.get("isError"))
                            data = json.loads(result["content"][0]["text"])
                        self.assertEqual(data["outputs"], ["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"])
                        self.assertTrue(all(item["sha256"] for item in data["published"]))
                        continue
                    if mode == "denied":
                        self.assertEqual(list(work.glob("batch-*.gcode")), [])
                        if gateway == "cli":
                            self.assertFalse(result["ok"])
                            self.assertIn("未获本机用户确认", result["error"])
                            self.assertNotIn("published", result)
                        else:
                            self.assertTrue(result["isError"])
                            self.assertIn("未获本机用户确认", result["content"][0]["text"])
                        continue
                    expected = b"external" if mode == "late_claim" else None
                    if gateway == "cli":
                        self.assertFalse(result["ok"])
                        self.assertEqual([item["name"] for item in result["published"]], ["batch-1.gcode"])
                        self.assertEqual(result["failed"][0]["name"], "batch-2.gcode")
                        self.assertEqual(result["not_attempted"], ["batch-3.gcode"])
                        published = result["published"]
                        failure_error = result["failed"][0]["error"]
                        failure_warnings = result.get("warnings", [])
                    else:
                        self.assertTrue(result["isError"])
                        data = json.loads(result["content"][0]["text"])
                        self.assertEqual(data, result["structuredContent"])
                        self.assertEqual([item["name"] for item in data["published"]], ["batch-1.gcode"])
                        self.assertEqual(data["failed"][0]["name"], "batch-2.gcode")
                        self.assertEqual(data["not_attempted"], ["batch-3.gcode"])
                        published = data["published"]
                        failure_error = data["failed"][0]["error"]
                        failure_warnings = data.get("warnings", [])
                    self.assertEqual(sorted(path.name for path in work.glob("batch-*.gcode")),
                                     ["batch-1.gcode", "batch-2.gcode"] if expected else ["batch-1.gcode"])
                    self.assertEqual(hashlib.sha256((work / "batch-1.gcode").read_bytes()).hexdigest(),
                                     published[0]["sha256"])
                    target = work / "batch-2.gcode"
                    if expected:
                        self.assertEqual(target.read_bytes(), expected)
                    else:
                        self.assertFalse(target.exists())
                    if mode in ("staged_replace", "staged_inplace"):
                        self.assertIn("暂存文件", failure_error)
                        self.assertIn("未发布", failure_error)
                        if mode == "staged_replace":
                            self.assertEqual(len(failure_warnings), 1)
                            warning = failure_warnings[0]
                            self.assertEqual((warning["kind"], warning["page"], warning["target"]),
                                             ("cleanup", 2, "batch-2.gcode"))
                            self.assertTrue((work / warning["staging"]).is_file())
                            tampered = (work / warning["staging"]).read_bytes()
                            self.assertTrue(tampered)
                            self.assertEqual(set(tampered), {88})
                        else:
                            self.assertEqual(failure_warnings, [])
                    self.assertFalse((work / "batch-3.gcode").exists())
                    self.assertEqual(list(work.glob("*.tmp")), [])
                    self.assertEqual(list(work.glob("*.lock")), [])
        self.assertEqual(len(list(self.gateway_root.iterdir())), 18)

    def test_real_cli_and_mcp_cleanup_warning_receipts(self):
        expected = {
            "cleanup": (["batch-1.gcode", "batch-2.gcode", "batch-3.gcode"], None, None),
            "cleanup_then_fail": (["batch-1.gcode", "batch-2.gcode"], "batch-3.gcode", []),
            "publish_cleanup": (["batch-1.gcode"], "batch-2.gcode", ["batch-3.gcode"]),
        }
        for mode in expected:
            for gateway in ("cli", "mcp"):
                with self.subTest(mode=mode, gateway=gateway):
                    result, work = self.gateway_run(gateway, mode)
                    if gateway == "cli":
                        if mode == "cleanup":
                            self.assertTrue(result["ok"])
                            data = result["result"]
                        else:
                            self.assertFalse(result["ok"])
                            data = result
                    elif mode == "cleanup":
                        self.assertFalse(result.get("isError"))
                        data = json.loads(result["content"][0]["text"])
                    else:
                        self.assertTrue(result["isError"])
                        data = json.loads(result["content"][0]["text"])
                        self.assertEqual(data, result["structuredContent"])
                    names, failed, pending = expected[mode]
                    self.assertEqual([item["name"] for item in data["published"]], names)
                    for item in data["published"]:
                        self.assertEqual(item["sha256"],
                                         hashlib.sha256((work / item["name"]).read_bytes()).hexdigest())
                    self.assertEqual(sorted(path.name for path in work.glob("batch-*.gcode")), names)
                    if failed is None:
                        self.assertEqual(data["pages"], [1, 2, 3])
                        self.assertEqual(data["outputs"], names)
                        self.assertNotIn("failed", data)
                        self.assertNotIn("not_attempted", data)
                    else:
                        self.assertEqual(data["failed"][0]["name"], failed)
                        self.assertEqual(data["not_attempted"], pending)
                        self.assertTrue(data["error"])
                    self.assertEqual(len(data["warnings"]), 1)
                    warning = data["warnings"][0]
                    self.assertEqual((warning["kind"], warning["page"], warning["target"]),
                                     ("cleanup", 2, "batch-2.gcode"))
                    self.assertFalse(Path(warning["staging"]).is_absolute())
                    self.assertNotIn("/", warning["staging"])
                    self.assertNotIn("\\", warning["staging"])
                    self.assertIn("simulated post-publication cleanup failure", warning["reason"])
                    for value in warning.values():
                        self.assertNotIn(str(work), str(value))
                    self.assertTrue((work / warning["staging"]).is_file())
        self.assertEqual(len(list(self.gateway_root.iterdir())), 6)


if __name__ == "__main__":
    unittest.main()
