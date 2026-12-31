# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Paper changes operate on document millimetres before work offsets are applied."""
import copy

from .core import FillItem, PaperInkError, _finite, background_box_mm, fit_scale
from .drawing import checked_drawings
from .project_rules import validate_region


def paper_box(doc, page):
    """Desktop consumes an unscaled raster and an x/y/width/height rectangle."""
    x, y, right, bottom = background_box_mm(doc, page)
    return [x, y, right-x, bottom-y]


def _scale(value, factor):
    return round(_finite(value, "尺寸") * factor, 12)


def _place(x, y, source, target, factor):
    coords = [round((value-source[i]/2)*factor+target[i]/2, 12)
              for i, value in enumerate((x, y))]
    if min(coords) < -1e-8:
        raise PaperInkError("缩放后笔迹超出范围，请调整纸张大小")
    return [max(0, v) for v in coords]


def _fit_text(item, source, target, factor):
    block = item.to_dict()
    block.update(layout=None, layout_sha256="", layout_state="unplanned")
    for name in ("runs", "paragraphs", "simulation"):
        if name in block:
            block[name] = copy.deepcopy(block[name])
    block["x_mm"], block["y_mm"] = _place(item.x_mm, item.y_mm, source, target, factor)
    for key in ("width_mm", "height_mm", "font_size_mm", "line_height_mm", "letter_spacing_mm"):
        if key in block:
            block[key] = _scale(block[key], factor)
    for styles in (block.get("runs", {}), block.get("paragraphs", {})):
        for style in styles.values():
            for key in ("size", "gap", "line"):
                if key in style:
                    style[key] = _scale(style[key], factor)
    sim = block.get("simulation", {})
    if sim.get("correct") or "gap" in sim:
        sim["gap"] = _scale(sim.get("gap", .6), factor)
        sim["stroke_scale"] = _scale(sim.get("stroke_scale", 1), factor)
    result = FillItem.from_dict(block)
    validate_region(result, target)
    return result


def _fit_drawing(item, source, target, factor):
    b = dict(item)
    b["x"], b["y"] = _place(b["x"], b["y"], source, target, factor)
    for key in ("dash_pitch", "hatch_pitch"):
        if key in b:
            b[key] = _scale(b[key], factor)
    for key in ("paths", "solid_paths"):
        if key not in b:
            continue
        b[key] = [[[_scale(x, factor), _scale(y, factor)] for x, y in line] for line in b[key]]
        for line in b[key]:
            previous = None
            for x, y in line:
                local = (round(x, 3), round(y, 3))
                absolute = (round(b["x"]+x, 3), round(b["y"]+y, 3))
                if previous and (local == previous[0] or absolute == previous[1]):
                    raise PaperInkError("缩放后相邻绘迹点在 0.001 mm 精度下重合，请增大纸张")
                previous = local, absolute
    return b


def _verify_fit(old, new, page, factor):
    w, h = old.page_sizes_mm[page-1]
    tw, th = new.page_sizes_mm[page-1]
    old._ensure_layout(page)
    new._ensure_layout(page)
    for a, b in zip(old.fills(page), new.fills(page), strict=True):
        if a.layout_state != "valid":
            continue
        if b.layout_state != "valid":
            raise PaperInkError("缩放后笔迹超出范围，请调整纸张大小")
        left, right = a.layout["placements"], b.layout["placements"]
        if len(left) != len(right) or any(
                x["glyph_id"] != y["glyph_id"] or
                abs((x["origin_mm"][0]-w/2)*factor+tw/2-y["origin_mm"][0]) > .002 or
                abs((x["origin_mm"][1]-h/2)*factor+th/2-y["origin_mm"][1]) > .002
                for x, y in zip(left, right)):
            raise PaperInkError("缩放将改变文字布局，已保留原尺寸")
        if a.locked:
            for x, y in zip(left, right):
                src, dst = x["strokes_mm"], y["strokes_mm"]
                if len(src) != len(dst) or any(len(u) != len(v) or any(
                        abs((i-w/2)*factor+tw/2-k) > .002 or abs((j-h/2)*factor+th/2-l) > .002
                        for (i, j), (k, l) in zip(u, v)) for u, v in zip(src, dst)):
                    raise PaperInkError("锁定笔迹无法等比缩放，已保留原尺寸")


def resize_page(doc, page, size, *, fit):
    """Validate before committing. Only a real size change invalidates the page origin."""
    doc._check_page(page)
    if type(fit) is not bool:
        raise PaperInkError("纸张适配选项无效")
    source = doc.page_sizes_mm[page-1]
    target = doc.paper_size(size)
    if target == source:
        return
    frames = dict(getattr(doc, "fit_frames", {}))
    sizes = list(doc.page_sizes_mm)
    sizes[page-1] = target
    drawings = doc.drawings.get(page, [])
    if fit:
        frame = frames.setdefault(str(page), list(source))
        factor = fit_scale(target, frame) / fit_scale(source, frame)
        fitted = [_fit_text(i, source, target, factor) for i in doc.fills(page)]
        scaled = [_fit_drawing(b, source, target, factor) for b in drawings]
        checked = checked_drawings(scaled, target, {i.id for i in fitted}, precision=12)
        # Layout validation must not populate or change the original page on failure.
        old, new = copy.copy(doc), copy.copy(doc)
        old._fills = {page: [copy.copy(i) for i in doc.fills(page)]}
        new._fills = {page: fitted}
        new.page_sizes_mm = sizes
        _verify_fit(old, new, page, factor)
        doc._fills[page] = fitted
        if drawings:
            doc.drawings[page] = checked
    else:
        w, h = target
        if any(b.x_mm+b.width_mm > w+.001 or b.y_mm+b.height_mm > h+.001 for b in doc.fills(page)):
            raise PaperInkError("新纸张放不下本页的书写区")
        if any(b["x"]+b["w"] > w+.00051 or b["y"]+b["h"] > h+.00051 for b in drawings):
            raise PaperInkError("新纸张放不下本页的绘迹")
        frames.pop(str(page), None)
    doc.page_sizes_mm = sizes
    doc.fit_frames = frames
    doc.calibrations.pop(page, None)
    doc.suggested_origins.pop(page, None)
