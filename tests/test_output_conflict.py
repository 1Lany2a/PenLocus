# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Regression for a G-code destination claimed during staging."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from paperink import core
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
