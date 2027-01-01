# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""R0 offline baseline. Run from the root under test. No ports or output machine files."""
import argparse
import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from paperink import core
from paperink.desktop import Session
from paperink.machine import build_grbl_job
from paperink.replay import compare_grbl_job, replay_grbl

SIZES = [(176, 250), (210, 297), (297, 210), (148, 210),
         (210, 148), (250, 176), (176, 250)]


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def reject(fn):
    try:
        fn()
    except core.PaperInkError as error:
        return str(error)
    raise AssertionError("Unexpected permission to export")


def compare(a, b):
    """Return the first differing page, object, stroke and vertex (one-based)."""
    for n, (left, right) in enumerate(zip(a, b), 1):
        where = dict(page=left["page_number"], object=left["fill_id"], stroke=n)
        for key in ("page_number", "fill_id", "glyph_id", "char"):
            if left[key] != right[key]:
                return dict(where, field=key, expected=left[key], actual=right[key])
        for i, (p, q) in enumerate(zip(left["points_mm"], right["points_mm"]), 1):
            if p != q:
                return dict(where, field="point", vertex=i, expected=p, actual=q)
        if len(left["points_mm"]) != len(right["points_mm"]):
            return dict(where, field="point_count")
    if len(a) != len(b):
        item = (a if len(a) > len(b) else b)[min(len(a), len(b))]
        return dict(page=item["page_number"], object=item["fill_id"],
                    stroke=min(len(a), len(b)) + 1, field="stroke_count")
    return None


def fault_tests(paths, first_glyph_strokes):
    results = {}
    check(compare(paths, copy.deepcopy(paths)) is None, "false positive")
    moved = copy.deepcopy(paths)
    moved[0]["points_mm"][0][0] += .002
    results["shift"] = compare(paths, moved)
    # Drop every stroke of a complete glyph, not a single segment.
    results["omission"] = compare(paths, paths[first_glyph_strokes:])
    swapped = list(paths)
    swapped[0], swapped[1] = swapped[1], swapped[0]
    results["swap"] = compare(paths, swapped)
    check(all(v and v["stroke"] == 1 for v in results.values()), results)
    check(results["shift"].get("vertex") == 1 and first_glyph_strokes > 0, results)
    return results


def measure_fit(base, current, width, height):
    scale = min(width / 176, height / 250)
    peak = {"text": 0, "drawing": 0}
    for n, (a, b) in enumerate(zip(base, current, strict=True), 1):
        for key in ("fill_id", "char", "glyph_id"):
            check(a[key] == b[key], (width, height, n, key))
        kind = "drawing" if a["fill_id"].startswith("drawing-") else "text"
        for (x, y), (u, v) in zip(a["points_mm"], b["points_mm"], strict=True):
            check(0 <= u <= width and 0 <= v <= height, ("bounds", n))
            peak[kind] = max(peak[kind], abs(u - ((x - 88) * scale + width / 2)),
                             abs(v - ((y - 125) * scale + height / 2)))
    check(max(peak.values()) <= .001 + 1e-10, peak)
    return peak


def capture(sample, out, reference):
    before = {p.suffix: core.digest_bytes(p.read_bytes()) for p in (sample, sample.with_suffix(".pdf"))}
    session = Session(core.GlyphCatalog(ROOT / "assets/graphics.txt"), lambda *_: sample)
    state = dict(session.open("open"), page=1)
    results = dict(source=before, catalog=session.catalog.source_sha256, cases=[])
    originals = {}
    diffs = []
    for i, (w, h) in enumerate(SIZES):
        if i:
            fitted = session.execute("fitPage", dict(state, target=[w, h]))
            state.update(sizes=[[w, h]], anchors=[None], pages=[fitted["blocks"]],
                         frames={"1": fitted["frame"]})
        check(state["sizes"] == [[w, h]], "paper size")
        texts = [b for b in state["pages"][0] if "kind" not in b]
        rows = session.execute("layout", dict(state, size=[w, h], blocks=texts, menuIds=[]))
        doc = session.snapshot(state)
        no_origin = reject(lambda: build_grbl_job(doc, 1))
        state["anchors"] = [dict(x=7, y=8)]
        doc = session.snapshot(state)
        doc.layout(1)
        blocks = {}
        for item, row in zip(doc.fills(1), rows, strict=True):
            check(item.layout_state == "valid" and not row["missing"] and not row["overflow"], item.id)
            blocks[item.id] = dict(locked=item.locked, lines=row["lines"],
                                   glyphs=[{k: g[k] for k in ("char", "glyph_id", "font_key",
                                           "origin_mm", "row_top_mm")} for g in item.layout["placements"]],
                                   ink=digest([g["strokes_mm"] for g in item.layout["placements"]]))
        counts = dict(text=len(blocks), drawing=len(doc.drawings[1]),
                      locked=sum(v["locked"] for v in blocks.values()),
                      glyphs=sum(len(v["glyphs"]) for v in blocks.values()),
                      lines=sum(len(v["lines"]) for v in blocks.values()))
        for snake in (False, True):
            state["options"]["serpentine"] = snake
            preview = session.execute("pathPreview", state)
            job = build_grbl_job(doc, 1, serpentine=snake, x_bounds=(-7, w-7), y_bounds=(-8, h-8))
            replay = compare_grbl_job(job, replay_grbl(job["gcode"]))
            check(replay["passed"] and job["dispatch_allowed"] is False, replay)
            paths, work = [], []
            for line, plan in zip(preview, job["coordinate_plan"]["pen_down_strokes"], strict=True):
                check(line == plan["page_points_mm"], "preview")
                for (x, y), (u, v) in zip(line, plan["work_points_mm"], strict=True):
                    check(max(abs(x-7-u), abs(y-8-v)) < 1e-8, "origin")
                work.append(plan["work_points_mm"])
                paths.append(dict(page_number=1, fill_id=plan["fill_id"], glyph_id=plan["glyph_id"],
                                  char=plan["char"], points_mm=line))
            if not i:
                originals[snake] = paths
                if not snake:
                    first = doc.fills(1)[0].layout["placements"][0]
                    results["faults"] = fault_tests(paths, len(first["strokes_mm"]))
            err = measure_fit(originals[snake], paths, w, h)
            if i == len(SIZES)-1:
                check(paths == originals[snake], ("B5 round trip", snake))
                check(job["sha256"] == results["cases"][int(snake)]["job"], "G-code round trip")
            name = f"{i}-{w}x{h}-" + ("snake" if snake else "forward")
            record = dict(name=name, counts=counts, geometry=err, layout=digest(blocks),
                          paths=digest(paths), job=job["sha256"], review=replay,
                          origin_block=no_origin, limit_block=reject(
                              lambda: build_grbl_job(doc, 1, serpentine=snake, x_bounds=(0, 1))))
            results["cases"].append(record)
            file = name+".json.gz"
            data = dict(paths=paths, work_mm=work, blocks=blocks, record=record)
            with (out/file).open("xb") as stream:
                stream.write(gzip.compress(encode(data), compresslevel=3, mtime=0))
            if reference:
                expected = json.loads(gzip.decompress((reference/file).read_bytes()))
                if encode(data) != encode(expected):
                    diffs.append(dict(case=name, first=compare(expected["paths"], paths),
                                      work_changed=work != expected["work_mm"],
                                      blocks=[k for k in sorted(blocks.keys() | expected["blocks"].keys())
                                              if blocks.get(k) != expected["blocks"].get(k)],
                                      fields=[k for k in record if record[k] != expected["record"].get(k)]))
    check(before == {p.suffix: core.digest_bytes(p.read_bytes()) for p in (sample, sample.with_suffix(".pdf"))},
          "sample changed")
    if reference and encode(results) != encode(json.loads((reference/"baseline.json").read_bytes())):
        diffs.append("baseline summary differs")
    (out/"baseline.json").write_bytes(encode(results))
    (out/"differences.json").write_bytes(encode(diffs))
    check(not diffs, diffs[:2])
    print(len(results["cases"]), "cases", digest(results), counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new evidence directory")
    parser.add_argument("--reference", type=Path, help="compare against an existing capture")
    parser.add_argument("--sample", type=Path, default=ROOT/"docs/samples/B5.plx")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    capture(args.sample.resolve(), args.out, args.reference)
