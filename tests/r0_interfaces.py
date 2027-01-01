# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Read-only B5 comparison using the desktop adapter, CLI and MCP subprocesses."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image
import pymupdf

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from paperink import agent, core
from paperink.desktop import Session
from paperink.drawing import drawing_item
from paperink.preview import composite_pdf_files


def require(value, key):
    if not value:
        raise AssertionError(key)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def gateway_images(doc, out, project, cases):
    def invoke(name, *args, stdin=None):
        cmd = [sys.executable, "-B", "-m", "paperink."+name, "--workspace", str(out)]
        result = subprocess.run(cmd+list(args), input=stdin, capture_output=True, check=True, timeout=90)
        return result.stdout

    req = [dict(jsonrpc="2.0", id=1, method="initialize"),
           dict(jsonrpc="2.0", method="notifications/initialized")]
    for n, (page, view, dpi) in enumerate(cases, 2):
        args = dict(project=project, view=view, output=f"mcp-{page}-{view}.png", page=page, dpi=dpi)
        req.append(dict(jsonrpc="2.0", id=n, method="tools/call",
                        params=dict(name="render_preview", arguments=args)))
    stream = "".join(json.dumps(r)+"\n" for r in req).encode()
    (out/"requests.jsonl").write_bytes(stream)
    replies = invoke("mcp", stdin=stream)
    (out/"responses.jsonl").write_bytes(replies)
    rpc = {item["id"]: item["result"] for item in map(json.loads, replies.splitlines())}
    images = {}
    for n, (page, view, dpi) in enumerate(cases, 2):
        key = f"{page}-{view}"
        cli = invoke("cli", "render-preview", project, "--page", str(page), "--dpi", str(dpi),
                     "--view", view, "--output", f"cli-{key}.png")
        (out/(key+".json")).write_bytes(cli)
        require(not rpc[n].get("isError"), key)
        expected = agent.report(doc, page)
        for response in [json.loads(cli)["result"], json.loads(rpc[n]["content"][0]["text"])]:
            require(all(response[k] == v for k, v in expected.items()), ("report", key))
        first, second = [(out/f"{route}-{key}.png").read_bytes() for route in ("cli", "mcp")]
        require(first == second, ("gateway PNG", key))
        images[page, view] = first
    return images


def compare_interfaces(out):
    inputs = {n: (ROOT/"docs/samples"/n).read_bytes() for n in ("B5.plx", "B5.pdf")}
    for n, data in inputs.items():
        (out/n).write_bytes(data)
    session = Session(core.GlyphCatalog(ROOT/"assets/graphics.txt"), lambda *_: out/"B5.plx")
    state = dict(session.open("open"), page=1)
    doc = session.snapshot(state)
    views = ("ink", "overlay", "route")
    expected = agent.report(doc, 1)
    require(expected["valid"], "invalid B5")
    images = gateway_images(doc, out, "B5.plx", [(1, view, 110) for view in views])
    result = {}
    for view in views:
        # The desktop is SVG. Compare the same document via the PNG renderer.
        _, png = agent.render(doc, 1, 110, view)
        require(png == images[1, view], ("PNG", view))
        result[view] = sha(png)
    for n, data in inputs.items():
        require((out/n).read_bytes() == data, n)
    return dict(png=result, report=expected, inputs={n:sha(b) for n,b in inputs.items()})


def composite_png(doc, page):
    output = composite_pdf_files(doc, [page], merge=True)["PenLocus.pdf"]
    with pymupdf.open(stream=output, filetype="pdf") as pdf:
        return pdf[0].get_pixmap(dpi=200).tobytes("png")


def check_marks(png, centers, width, height, *, background):
    """Measure the entire ink stroke, not just where it crosses a scan line."""
    records = []
    with Image.open(io.BytesIO(png)) as image:
        expected = (width*200/25.4, height*200/25.4)
        require(all(abs(a-b) <= 1 for a, b in zip(image.size, expected)), ("sheet size", image.size))
        for x, y in centers:
            u, v = x*image.width/width, y*image.height/height
            red, ink = [], []
            # A 4 mm half-stroke plus a 3 mm displacement fits in either direction.
            for i in range(round(u)-64, round(u)+65):
                for j in range(round(v)-64, round(v)+65):
                    r, g, b = image.getpixel((i, j))
                    if r > 200 and g < 60 and b < 60:
                        red.append((i, j))
                    elif max(r, g, b) < 150:
                        ink.append((i, j))
            require(bool(red) == background and ink, ("marker visibility", x, y))

            def centroid(points):
                return [sum(axis)/len(points)+.5 for axis in zip(*points)]

            a, b = centroid(red) if background else (u, v)
            i, j = centroid(ink)
            row = dict(mm=[x, y], dx=a-u, dy=b-v, ink_dx=i-a, ink_dy=j-b)
            require(max(map(abs, (a-u, b-v, i-a, j-b, i-u, j-v))) <= 1.5, ("misaligned", row))
            records.append(row)
    return records


def reject_shifted_paths(doc, page, centers, width, height):
    from unittest.mock import patch
    paths = doc.preview_paths(page)
    for dx, dy in [(3, 0), (-3, 0), (0, 3), (0, -3)]:
        shifted = [dict(s, points_mm=[[x+dx, y+dy] for x, y in s["points_mm"]]) for s in paths]
        with patch.object(doc, "preview_paths", return_value=shifted):
            for png in (agent.render(doc, page, 200, "overlay")[1], composite_png(doc, page)):
                try:
                    check_marks(png, centers, width, height, background=True)
                except AssertionError as exc:
                    require(exc.args[0][0] == "misaligned", exc)
                else:
                    raise AssertionError(("undetected shift", page, dx, dy))


def measure_marks(out):
    """Record both axes of the two-marker test from test_paper.py at 200 dpi."""
    out = out/"markers"
    out.mkdir()
    mm = 72/25.4
    with pymupdf.open() as pdf:
        for angle in (0, 90):
            page = pdf.new_page(width=230*mm, height=317*mm)
            page.set_cropbox(pymupdf.Rect(10*mm, 10*mm, 220*mm, 307*mm))
            for x in (30, 180):
                page.draw_circle((x*mm, 70*mm), 2*mm, color=None, fill=(1, 0, 0))
            page.set_rotation(angle)
        (out/"marks.pdf").write_bytes(pdf.tobytes())
    doc = core.Document.open_pdf(out/"marks.pdf", core.GlyphCatalog(ROOT/"assets/graphics.txt"))
    doc.fit_frames = {"1": [210, 297], "2": [297, 210]}
    w, h = 215.9, 279.4
    doc.page_sizes_mm = [[w,h],[w,h]]
    records, targets = [], {}
    for p in (1, 2):
        fw, fh = doc.fit_frames[str(p)]
        scale = min(w/fw, h/fh)
        centers = [(w/2 + a*scale, h/2 + b*scale) for a,b in
                   ([(x-105, -78.5) for x in (30,180)] if p==1 else [(78.5, x-105) for x in (30,180)])]
        doc.drawings[p] = [drawing_item(p*10+i, "line", [[[x, y-4], [x, y+4]]])
                           for i,(x,y) in enumerate(centers)]
        targets[p] = centers
    doc.next_id = 22
    doc.save_project(out/"marks.plx", create_only=True)
    cases = [(p, view, 200) for p in targets for view in ("ink", "overlay")]
    images = gateway_images(doc, out, "marks.plx", cases)
    for p, centers in targets.items():
        raw = doc.render(p, 200, raw=True)
        overlay, ink = images[p, "overlay"], images[p, "ink"]
        require(ink != overlay, ("view routing", p))
        _, local_overlay = agent.render(doc, p, 200, "overlay")
        require(overlay == local_overlay, ("in-process overlay", p))
        composite = composite_png(doc, p)
        (out/f"{p}-composite.png").write_bytes(composite)
        for name, png in [("overlay", overlay), ("ink", ink), ("composite", composite)]:
            rows = check_marks(png, centers, w, h, background=name != "ink")
            records.extend(dict(page=p, kind=name, **row) for row in rows)
        reject_shifted_paths(doc, p, centers, w, h)
        doc.fit_frames.pop(str(p))
        require(raw == doc.render(p, 200), "stale background")
    return records


def compatibility(out):
    from unittest.mock import patch
    with patch.object(core, "FONTS_DEFAULT", out/"synthetic.json"):
        demo = core.GlyphCatalog()
    stats = {}
    for n in (4, 5, 6, 7):
        doc = core.Document.blank(demo)
        doc.add_fill(1, 12, 18, 135, 30, text="一二三十", letter_spacing_mm=.25 if n==5 else 0)
        if n == 6:
            agent.change_size(doc, 1, [215.9, 279.4])
        if n == 7:
            doc.set_export_options(serpentine=True)
        planned = doc.preview_paths(1)
        base = out/f"case-{n}.plx"
        doc.save_project(base, base.with_suffix(".pdf"), create_only=True)
        original = sha(base.read_bytes())
        require(json.loads(base.read_bytes())["schema"] == f"paperink.project/{n}", n)
        loaded, _ = core.Document.load_project(base, None, demo)
        copy = out/f"copy-{n}.plx"
        loaded.save_project(copy, copy.with_suffix(".pdf"), create_only=True)
        reopened, _ = core.Document.load_project(copy, None, demo)
        require(planned == loaded.preview_paths(1) == reopened.preview_paths(1), n)
        require(loaded.to_project(1) == reopened.to_project(1) and sha(base.read_bytes()) == original, n)
        stats[n] = dict(path=core.digest_obj(planned), strokes=len(planned), font=demo.source_sha256)
    return stats


def probe_text(out):
    session = Session(core.GlyphCatalog(ROOT/"assets/graphics.txt"), None)
    state = dict(session.open("blank"), page=1, fontPolicy=dict(auto=False, limit=3))
    rows = []
    for text in ("甲\U00020000乙", "一\n\u3000\u3000二\u00a0三\u200b十"):
        block = dict(id=1, text=text, x=20, y=35, w=150, h=60, size=6.85, gap=0, line=14,
                     font=0, random=False, power=50, seed=37, align="start")
        row = session.execute("layout", dict(state, blocks=[block]))[0]
        rows.append(row)
    cells = rows[0]["lines"][0]["chars"]
    require([c["i"] for c in cells]==[0,1,3], "UTF-16")
    require(rows[0]["missing"] == ["\U00020000"] and cells[1].get("missing"), "missing offset")
    require(not rows[1]["missing"], "space")
    return rows


def probe_protection(out):
    catalog = core.GlyphCatalog(ROOT/"assets/graphics.txt")
    sample = out/"B5.plx"
    doc, _ = core.Document.load_project(sample, None, catalog)
    paths = doc.preview_paths(1)
    copy = out/"copy-8.plx"
    doc.save_project(copy, copy.with_suffix(".pdf"), create_only=True)
    second, _ = core.Document.load_project(copy, None, catalog)
    require(paths==second.preview_paths(1), "B5 save copy")
    agent.change_size(second, 1, [210,297])
    require(paths==second.preview_paths(1), "unscaled resize")
    result = {}
    for case, operation in [
        ("collision", lambda: doc.save_project(copy, create_only=True)),
        ("missing", lambda: core.Document.load_project(sample, out/"absent.pdf", catalog)),
        ("wrong_pdf", lambda: core.Document.load_project(sample, out/"case-4.pdf", catalog)),
        ("too_small", lambda: agent.change_size(second, 1, [148,210])),
    ]:
        files = {p.name:sha(p.read_bytes()) for p in out.iterdir() if p.is_file()}
        try:
            operation()
        except (core.PaperInkError, FileExistsError) as error:
            result[case] = type(error).__name__
        else:
            raise AssertionError(case)
        require(files=={p.name:sha(p.read_bytes()) for p in out.iterdir() if p.is_file()},case)
    require(second.page_sizes_mm==[[210,297]] and second.preview_paths(1)==paths, "resize rollback")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ["LOCALAPPDATA"] = str(out/"profile")
    if os.name!="nt":
        os.environ["HOME"] = str(out/"profile")
    result = dict(interfaces=compare_interfaces(out), marks=measure_marks(out),
                  legacy=compatibility(out), text=probe_text(out), protection=probe_protection(out))
    (out/"results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(result["interfaces"]["png"], len(result["marks"]))
