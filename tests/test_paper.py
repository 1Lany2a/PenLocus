"""Compare paper geometry, preview, work offsets and actual GRBL replay."""
from pathlib import Path
from unittest import TestCase, skipUnless

from paperink.core import GlyphCatalog, PaperInkError
from paperink.desktop import Session
from paperink.machine import build_grbl_job
from paperink.replay import compare_grbl_job, replay_grbl

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "assets" / "graphics.txt"


class PaperTests(TestCase):
    @skipUnless(FONT.is_file(), "Install the bundled font first")
    def test_sample_all_orientations(self):
        sample = ROOT / "docs/samples/B5.plx"
        session = Session(GlyphCatalog(FONT), lambda *args: sample)
        state = dict(session.open("open"), page=1)
        baseline = session.snapshot(state).preview_paths(1)
        self.assertTrue(any(b.get("dashed") for b in state["pages"][0]))
        self.assertTrue(any(b.get("hatch_pitch") for b in state["pages"][0]))
        for w, h in [(176, 250), (210, 297), (297, 210), (148, 210), (210, 148), (250, 176), (176, 250)]:
            with self.subTest(width=w, height=h):
                result = session.execute("fitPage", dict(state, target=[w, h]))
                state.update(pages=[result["blocks"]], frames={"1": result["frame"]},
                             sizes=[[w, h]], anchors=[None])
                with self.assertRaises(PaperInkError):
                    build_grbl_job(session.snapshot(state), 1)
                state["anchors"] = [dict(x=7, y=8)]
                doc = session.snapshot(state)
                factor = min(w / 176, h / 250)
                for original, fitted in zip(baseline, doc.preview_paths(1), strict=True):
                    self.assertEqual(original["fill_id"], fitted["fill_id"])
                    for (x, y), (u, v) in zip(original["points_mm"], fitted["points_mm"], strict=True):
                        self.assertTrue(0 <= u <= w and 0 <= v <= h)
                        self.assertAlmostEqual((x - 88) * factor + w / 2, u, delta=.001)
                        self.assertAlmostEqual((y - 125) * factor + h / 2, v, delta=.001)
                for snake in (False, True):
                    state["options"]["serpentine"] = snake
                    preview = session.execute("pathPreview", state)
                    job = build_grbl_job(doc, 1, serpentine=snake, x_bounds=(-7, w-7), y_bounds=(-8, h-8))
                    plan = doc.machine_plan(1, serpentine=snake)
                    for path, line in zip(preview, plan["pen_down_strokes"], strict=True):
                        for (x, y), (u, v) in zip(path, line["work_points_mm"], strict=True):
                            self.assertAlmostEqual(x - 7, u, delta=.001)
                            self.assertAlmostEqual(y - 8, v, delta=.001)
                    self.assertTrue(compare_grbl_job(job, replay_grbl(job["gcode"]))["passed"])
                with self.assertRaises(PaperInkError):
                    build_grbl_job(doc, 1, x_bounds=(0, 1))
