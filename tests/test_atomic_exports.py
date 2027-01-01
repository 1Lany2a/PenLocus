# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Atomic, receipt-bearing G-code publication through Agent, CLI and MCP."""
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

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
state = {"temp": 0, "fsync": 0, "prompts": 0}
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
def factory(*args, **kwargs):
    state["temp"] += 1
    handle = real_named(*args, **kwargs)
    return FaultFile(handle) if state["temp"] == 2 and mode in ("short", "enospc") else handle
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
        if mode == "publish" and Path(dst).name == "batch-2.gcode":
            raise OSError(errno.EIO, "failed publish")
        return real(src, dst)
    return call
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
        patch.object(agent, "confirm", side_effect=confirm), \
        patch.object(core.os, "fsync", side_effect=fsync), \
        patch.object(core.tempfile, "NamedTemporaryFile", side_effect=factory), \
        patch.object(core.os, "rename", side_effect=publish(real_rename)), \
        patch.object(core.os, "link", side_effect=publish(real_link)):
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
        for mode in ("success", "late_claim", "short", "enospc", "fsync", "publish", "denied"):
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
                    else:
                        self.assertTrue(result["isError"])
                        data = json.loads(result["content"][0]["text"])
                        self.assertEqual(data, result["structuredContent"])
                        self.assertEqual([item["name"] for item in data["published"]], ["batch-1.gcode"])
                        self.assertEqual(data["failed"][0]["name"], "batch-2.gcode")
                        self.assertEqual(data["not_attempted"], ["batch-3.gcode"])
                        published = data["published"]
                    self.assertEqual(sorted(path.name for path in work.glob("batch-*.gcode")),
                                     ["batch-1.gcode", "batch-2.gcode"] if expected else ["batch-1.gcode"])
                    self.assertEqual(hashlib.sha256((work / "batch-1.gcode").read_bytes()).hexdigest(),
                                     published[0]["sha256"])
                    target = work / "batch-2.gcode"
                    if expected:
                        self.assertEqual(target.read_bytes(), expected)
                    else:
                        self.assertFalse(target.exists())
                    self.assertFalse((work / "batch-3.gcode").exists())
                    self.assertEqual(list(work.glob("*.tmp")), [])
                    self.assertEqual(list(work.glob("*.lock")), [])
        self.assertEqual(len(list(self.gateway_root.iterdir())), 14)


if __name__ == "__main__":
    unittest.main()
