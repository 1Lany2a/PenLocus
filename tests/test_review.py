# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""One offline review path, separate approval and file policies."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from paperink import agent, core, machine
from paperink.desktop import Session


class ReviewTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        with patch.object(core, "FONTS_DEFAULT", self.base/"demo.json"):
            catalog = core.GlyphCatalog()
        self.target = self.base/"out.gcode"
        self.session = Session(catalog, lambda *_: self.target)
        self.state = dict(self.session.open("blank"), page=1)
        self.state["pages"][0].append(dict(id=1, x=12, y=10, w=90, h=45, text="一二\n三十",
                                           align="start", font=0, size=6, line=10, random=False,
                                           power=50, seed=37))
        self.state["anchors"][0] = dict(x=10, y=10)
        self.doc = self.session.snapshot(self.state)

    def test_equal_payloads_and_proposed_origin_does_not_become_permanent(self):
        job, expected, report = machine.review_grbl_job(self.doc, 1)
        self.assertTrue(report["passed"])
        self.assertFalse(job["dispatch_allowed"])
        self.doc.suggest_origin(1, 10, 10)
        with self.assertRaises(core.PaperInkError):
            machine.review_grbl_job(self.doc, 1)
        with patch.object(agent, "confirm", side_effect=[False, True]) as prompt:
            with self.assertRaises(core.PaperInkError):
                agent.reviewed_code(self.doc, 1)
            self.assertIn(1, self.doc.suggested_origins)
            self.assertEqual(agent.reviewed_code(self.doc, 1), expected)
            self.assertEqual(prompt.call_count, 2)
        self.assertFalse(self.doc.calibration(1).is_valid)
        self.assertIn(1, self.doc.suggested_origins)
        for review, write in (("review", "gcode"), ("batchReview", "batchGcode")):
            self.target = self.base/(write+".gcode")
            state = dict(self.state, numbers=[1]) if review == "batchReview" else self.state
            self.session.execute(review, state)
            self.session.execute(write, state)
            self.assertEqual(self.target.read_bytes(), expected)

    def test_digest_and_replay_fail_before_picker_or_approval(self):
        self.session.pick = lambda *_: self.fail("unexpected file picker")
        job = machine.build_grbl_job(self.doc, 1, **self.doc.export_job_options())
        invalid = dict(job, sha256="0"*64)
        for bad in (patch.object(machine, "build_grbl_job", return_value=invalid),
                    patch.object(machine, "compare_grbl_job", return_value=dict(passed=False))):
            self.session.execute("review", self.state)
            with bad, patch.object(agent, "confirm") as prompt:
                for op in ("gcode", "review", "batchReview", "batchGcode"):
                    with self.assertRaisesRegex(core.PaperInkError, "摘要|回放"):
                        self.session.execute(op, dict(self.state, numbers=[1]))
                with self.assertRaisesRegex(core.PaperInkError, "摘要|回放"):
                    agent.reviewed_code(self.doc, 1)
                prompt.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_review_binds_content_order_and_anchor(self):
        for field in ("content", "order", "anchor"):
            with self.subTest(field=field):
                self.session.execute("review", self.state)
                state = copy.deepcopy(self.state)
                if field == "order":
                    state["options"]["serpentine"] = not state["options"].get("serpentine", False)
                elif field == "anchor":
                    state["anchors"][0]["x"] += 1
                else:
                    state["pages"][0][0]["text"] = "三二"
                with self.assertRaisesRegex(core.PaperInkError, "重新校对"):
                    self.session.execute("gcode", state)
                self.assertFalse(self.target.exists())
