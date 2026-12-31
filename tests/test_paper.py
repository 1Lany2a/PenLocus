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
    def test_agent_background_matches_composite_and_resets_per_page(self):
        import io
        import pymupdf
        from PIL import Image
        from paperink.agent import change_size, render
        from paperink.core import Document, background_box_mm
        from paperink.preview import composite_pdf_files

        mm = 72 / 25.4
        with pymupdf.open() as pdf:
            for rotation in (0, 90):
                page = pdf.new_page(width=230 * mm, height=317 * mm)
                page.set_cropbox(pymupdf.Rect(10 * mm, 10 * mm, 220 * mm, 307 * mm))
                for x in (30, 180):
                    page.draw_circle((x * mm, 70 * mm), 2 * mm, color=None, fill=(1, 0, 0))
                page.set_rotation(rotation)
            doc = Document(Path("marks.pdf"), GlyphCatalog(), source_bytes=pdf.tobytes())
        doc.fit_frames = {"1": [210, 297], "2": [297, 210]}
        doc.page_sizes_mm = [[215.9, 279.4], [215.9, 279.4]]
        for number in (1, 2):
            width, height = doc.page_sizes_mm[number-1]
            factor = min(width / doc.fit_frames[str(number)][0], height / doc.fit_frames[str(number)][1])
            centers = [(width / 2 + (x - 105) * factor, height / 2 + (70 - 148.5) * factor)
                       if number == 1 else (width / 2 + (148.5 - 70) * factor, height / 2 + (x - 105) * factor)
                       for x in (30, 180)]
            doc.drawings[number] = [dict(id=number * 10 + i, kind="line", x=x, y=y-4, w=0, h=8,
                                         paths=[[[0, 0], [0, 8]]]) for i, (x, y) in enumerate(centers)]
            raw = doc.render(number, 200, raw=True)
            _, overlay = render(doc, number, 200, "overlay")
            self.assertNotEqual(raw, doc.render(number, 200))
            output = composite_pdf_files(doc, [number], merge=True)["PenLocus.pdf"]
            with pymupdf.open(stream=output, filetype="pdf") as pdf:
                composite = pdf[0].get_pixmap(dpi=200).tobytes("png")
            for png in (overlay, composite):
                with Image.open(io.BytesIO(png)) as image:
                    for x, y in centers:
                        u, v = round(x * image.width / width), round(y * image.height / height)
                        pixels = [(i, image.getpixel((u + i, v))) for i in range(-22, 23)]
                        red = [i for i, (r, g, b) in pixels if r > 200 and g < 60 and b < 60]
                        ink = [i for i, (r, g, b) in pixels if r < 150 and b < 150]
                        self.assertTrue(red and ink)
                        vertical = [j for j in range(-22, 23)
                                    if image.getpixel((u + 7, v + j))[1] < 60]
                        self.assertTrue(vertical)
                        self.assertAlmostEqual((min(vertical) + max(vertical)) / 2, 0, delta=1.5)
                        center = (min(red) + max(red)) / 2
                        self.assertAlmostEqual(center, 0, delta=1.5)
                        self.assertAlmostEqual(center, (min(ink) + max(ink)) / 2, delta=1.5)
            doc.fit_frames.pop(str(number))
            self.assertEqual(raw, doc.render(number, 200))
            doc.fit_frames[str(number)] = [210, 297] if number == 1 else [297, 210]
        doc.set_calibration(1, origin_page_mm=[10, 10])
        change_size(doc, 1, [297, 210])
        self.assertEqual(doc.fit_frames, {"2": [297, 210]})
        self.assertNotIn(1, doc.calibrations)
        self.assertEqual(background_box_mm(doc, 1), (0, 0, 297, 210))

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
