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
from paperink.preview import composite_pdf_files


def require(value, key):
    if not value:
        raise AssertionError(key)


def sha(data):
    return hashlib.sha256(data).hexdigest()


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
    req = [dict(jsonrpc="2.0", id=1, method="initialize"),
           dict(jsonrpc="2.0", method="notifications/initialized")]
    for n, view in enumerate(views, 2):
        args = dict(project="B5.plx", view=view, output="mcp-"+view+".png")
        req.append(dict(jsonrpc="2.0", id=n, method="tools/call",
                        params=dict(name="render_preview", arguments=args)))
    stream = "".join(json.dumps(r)+"\n" for r in req).encode()
    (out/"requests.jsonl").write_bytes(stream)

    def invoke(name, *args, stdin=None):
        cmd = [sys.executable, "-B", "-m", "paperink."+name, "--workspace", str(out)]
        result = subprocess.run(cmd+list(args), input=stdin, capture_output=True, check=True, timeout=90)
        return result.stdout

    replies = invoke("mcp", stdin=stream)
    (out/"responses.jsonl").write_bytes(replies)
    rpc = {item["id"]: item["result"] for item in map(json.loads, replies.splitlines())}
    result = {}
    for n, view in enumerate(views, 2):
        cli = invoke("cli", "render-preview", "B5.plx", "--view", view, "--output", "cli-"+view+".png")
        (out/(view+".json")).write_bytes(cli)
        for response in [json.loads(cli)["result"], json.loads(rpc[n]["content"][0]["text"])]:
            require(all(response[k] == v for k, v in expected.items()), ("report", view))
        # A shared rasterizer compares the document models. The actual desktop is SVG.
        _, png = agent.render(doc, 1, 110, view)
        files = [(out/(key+"-"+view+".png")).read_bytes() for key in ("cli", "mcp")]
        require(png == files[0] == files[1], ("PNG", view))
        result[view] = sha(png)
    for n, data in inputs.items():
        require((out/n).read_bytes() == data, n)
    return dict(png=result, report=expected, inputs={n:sha(b) for n,b in inputs.items()})


def measure_marks(out):
    """Record both axes of the two-marker test from test_paper.py at 200 dpi."""
    mm = 72/25.4
    with pymupdf.open() as pdf:
        for angle in (0, 90):
            page = pdf.new_page(width=230*mm, height=317*mm)
            page.set_cropbox(pymupdf.Rect(10*mm, 10*mm, 220*mm, 307*mm))
            for x in (30, 180):
                page.draw_circle((x*mm, 70*mm), 2*mm, color=None, fill=(1, 0, 0))
            page.set_rotation(angle)
        doc = core.Document(out/"marks.pdf", core.GlyphCatalog(), source_bytes=pdf.tobytes())
    doc.fit_frames = {"1": [210, 297], "2": [297, 210]}
    w, h = 215.9, 279.4
    doc.page_sizes_mm = [[w,h],[w,h]]
    records = []
    for p in (1, 2):
        fw, fh = doc.fit_frames[str(p)]
        scale = min(w/fw, h/fh)
        centers = [(w/2 + a*scale, h/2 + b*scale) for a,b in
                   ([(x-105, -78.5) for x in (30,180)] if p==1 else [(78.5, x-105) for x in (30,180)])]
        doc.drawings[p] = [dict(id=p*10+i, kind="line", x=x, y=y-4, w=0, h=8, paths=[[[0,0],[0,8]]])
                           for i,(x,y) in enumerate(centers)]
        raw = doc.render(p, 200, raw=True)
        _, overlay = agent.render(doc, p, 200, "overlay")
        output = composite_pdf_files(doc, [p], merge=True)["PenLocus.pdf"]
        with pymupdf.open(stream=output, filetype="pdf") as pdf:
            composite = pdf[0].get_pixmap(dpi=200).tobytes("png")
        for name, png in [("overlay",overlay), ("composite",composite)]:
            (out/f"{p}-{name}.png").write_bytes(png)
            with Image.open(io.BytesIO(png)) as image:
                for x,y in centers:
                    u,v = round(x*image.width/w),round(y*image.height/h)
                    def center(red, vertical=False):
                        hits = []
                        for i in range(-22,23):
                            r,g,b = image.getpixel((u+7,v+i) if vertical else (u+i,v))
                            match = (r>200 and g<60 and b<60) if red else (r<150 and b<150)
                            if match:
                                hits.append(i)
                        require(hits, "invisible marker")
                        return (min(hits)+max(hits))/2
                    dx,dy = center(True),center(True,True)
                    diff = dx-center(False)
                    records.append(dict(page=p, kind=name, mm=[x,y], dx=dx, dy=dy, ink_dx=diff))
                    require(max(map(abs,[dx,dy,diff]))<=1.5,records[-1])
        doc.fit_frames.pop(str(p))
        require(raw==doc.render(p,200), "stale background")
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
