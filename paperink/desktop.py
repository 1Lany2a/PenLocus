# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Local WebView2 host. Paths enter the application only through native dialogs."""

from __future__ import annotations

import base64
import copy
import hashlib
import re
from collections import OrderedDict
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .core import (Document, FillItem, GlyphCatalog, PaperInkError, VARIATION_STRENGTH_FIELDS,
                   FONTS_DEFAULT, _finite, digest_bytes, digest_obj, preferred_font_asset)
from .drawing import checked_drawings, read_strokes, transform_drawings
from .core import _atomic_write
from .font_library import EXTENSIONS, FontLibrary, sample
from .machine import build_grbl_job, write_grbl_job
from .preview import export_ink_pdf, composite_pdf_files, ink_pdf_bytes
from .replay import compare_grbl_job, replay_grbl


TITLE = "域笔PenLocus"
UI = Path(__file__).with_name("ui")
ALIGN = {"start": "left", "center": "center", "end": "right"}
REVERSE = {v: k for k, v in ALIGN.items()}


def theme_path():
    return Path(os.environ["LOCALAPPDATA"]) / "PenLocus" / "theme.txt"


def save_theme(theme):
    if theme not in ("light", "dark"):
        raise PaperInkError("主题无效")
    path = theme_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(theme, encoding="ascii")


def preferences_file(name):
    return theme_path().with_name(name + ".json")


def read_preferences(name):
    try:
        path = preferences_file(name)
        if path.stat().st_size <= 8192:
            data = json.loads(path.read_text("utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, KeyError):
        pass
    return {}


def write_preferences(name, data):
    if not isinstance(data, dict):
        raise PaperInkError("设置格式无效")
    raw = json.dumps(data, allow_nan=False).encode("utf-8")
    if len(raw) > 8192:
        raise PaperInkError("设置内容过长")
    _atomic_write(preferences_file(name), raw)


def page_html():
    html = (UI / "index.html").read_text("utf-8")
    try:
        if theme_path().read_bytes() == b"dark":
            html = html.replace('data-theme="light"', 'data-theme="dark"')
    except (KeyError, OSError):
        pass
    scripts = []
    for name in ("components.css", "editor.css", "locale.js", "components.js", "editor.js", "drawing.js", "workspace.js", "desktop.js", "tips.js"):
        data = (UI / name).read_text("utf-8")
        if name.endswith(".js"):
            digest = hashlib.sha256(data.encode("utf-8")).digest()
            scripts.append("'sha256-" + base64.b64encode(digest).decode("ascii") + "'")
        html = html.replace("{{" + name + "}}", data)
    html = html.replace("{{scripts}}", " ".join(scripts))
    for theme in ("light", "dark"):
        data = base64.b64encode((UI / f"pen-logo-{theme}.svg").read_bytes()).decode("ascii")
        html = html.replace("{{" + theme + "}}", "data:image/svg+xml;base64," + data)
    return html


def translate(mapping, key, convert):
    return {pos: {k: convert(v) if k == key else v for k, v in style.items()}
            for pos, style in mapping.items()}


def positive_id(value):
    if type(value) is not int or not 1 <= value < 2**53:
        raise PaperInkError("书写区编号无效")
    return value


def ink_data(layout):
    strokes, dots = [], []
    for glyph in layout["placements"]:
        for stroke in glyph["strokes_mm"]:
            if len(stroke) == 1:
                dots.append(stroke[0])
            else:
                strokes.append("M" + " ".join(f"{x},{y}" for x, y in stroke))
    return {"path": "".join(strokes), "dots": dots, "missing": layout["missing"],
            "overflow": layout["overflow"]}


def project_catalog(catalog, recorded, library=None):
    """Resolve only known bundled assets, never a font path from the project."""
    from .open_strokes import OPEN_DATA, SHA256
    if recorded == catalog.source_sha256 or recorded in catalog.compatible_project_sha256s:
        return catalog
    path = FONTS_DEFAULT
    if recorded == SHA256:
        path = catalog.source_path.with_name(OPEN_DATA)
        if not path.is_file():
            raise PaperInkError("工程需要文鼎楷体中线，请安装配套的 graphics.txt")
    if path.resolve() == catalog.source_path:
        return catalog
    fallback = GlyphCatalog(path)
    if recorded != fallback.source_sha256:
        return catalog  # Document.load_project reports the mismatch.
    if library:
        fallback.fonts.update(library.imported)
    return fallback


def plan_fallbacks(catalog, item, priority, auto, limit, *, with_menus=False):
    """Use the same font order and coverage rules for desktop, CLI and MCP."""
    keys = list(catalog.fonts)
    item.fallback_fonts = []
    missing = set()
    for key, chars in item.font_requests().items():
        missing.update(chars - catalog.matching_chars(key, chars))
    menus, skipped = [], []
    if not missing:
        return menus, skipped

    # Project choices are part of the layout. The preference only limits new matches.
    coverage = {}
    remaining = missing.copy()
    for key in priority:
        if not remaining:
            break
        coverage[key] = catalog.matching_chars(key, missing)
        if remaining.intersection(coverage[key]):
            item.fallback_fonts.append(key)
            remaining.difference_update(coverage[key])
    if not with_menus and (not remaining or not auto or len(item.fallback_fonts) >= limit):
        return menus, skipped

    # Only optional candidates may fail. Primary, run and requested faces above are strict.
    for i, key in enumerate(keys):
        if key in coverage:
            continue
        try:
            coverage[key] = catalog.matching_chars(key, missing)
        except PaperInkError:
            if key not in catalog._members:
                raise
            skipped.append(i)
    slot = 0
    while missing and (slot < len(item.fallback_fonts) or slot < limit):
        available = [i for i, key in enumerate(keys)
                     if key in coverage and not coverage[key].isdisjoint(missing)]
        if not available:
            break
        if with_menus:
            menus.append(available)
        if slot == len(item.fallback_fonts):
            if not auto:
                break
            best = max(available, key=lambda i: len(coverage[keys[i]] & missing))
            item.fallback_fonts.append(keys[best])
        missing.difference_update(coverage[item.fallback_fonts[slot]])
        slot += 1
    return menus, skipped


class Session:
    """All PDF and glyph operations run in one worker. Never trust browser paths or strokes."""

    def __init__(self, catalog, pick, font_dir=None):
        self.library = FontLibrary(catalog, font_dir) if font_dir else None
        self.samples = {}
        self.catalog = catalog
        self.pick = pick
        self.version = 0
        self.doc = None
        self.review = None

    def font(self, index):
        if type(index) is not int or not 0 <= index < len(self.keys):
            raise PaperInkError("字体不可用，请检查字库")
        return self.keys[index]

    def block(self, item, keys):
        if item.write_state not in ("unplanned", "need_review"):
            raise PaperInkError("工程含已书写或结果未确认的区域，请在旧版中核对")
        if item.font_key not in keys or any("font" in run and run["font"] not in keys for run in item.runs.values()):
            raise PaperInkError("工程缺少原字体，请先导入对应的字体文件")
        strengths = [getattr(item, k) for k in VARIATION_STRENGTH_FIELDS]
        number = positive_id(int(item.id[5:]))
        if f"fill-{number:03d}" != item.id:
            raise PaperInkError("书写区编号格式无效")
        return dict(id=number, locked=item.locked, text=item.text, x=item.x_mm, y=item.y_mm,
                    w=item.width_mm, h=item.height_mm, size=item.font_size_mm, gap=item.letter_spacing_mm,
                    line=item.line_height_mm, align=REVERSE[item.align], font=keys.index(item.font_key),
                    random=item.variation_enabled, power=round(sum(strengths) / len(strengths), 2),
                    fallbacks=[keys.index(k) for k in item.fallback_fonts],
                    strengths=strengths, seed=item.variation_seed, simulation=copy.deepcopy(item.simulation),
                    runs=translate(item.runs, "font", keys.index),
                    paras=translate(item.paragraphs, "align", REVERSE.__getitem__))

    def open(self, action, size=(210, 297)):
        current = 1
        if action == "blank":
            doc = Document.blank(self.catalog, size)
        else:
            path = self.pick("pdf" if action == "import" else "plx")
            if path is None:
                return None
            if action == "import":
                doc = Document.open_pdf(path, self.catalog)
            else:
                recorded = json.loads(path.read_text("utf-8")).get("catalog_sha256")
                catalog = project_catalog(self.catalog, recorded, self.library)
                try:
                    doc, current = Document.load_project(path, None, catalog)
                except PaperInkError as exc:
                    if not str(exc).startswith(("底稿 PDF 不存在", "PDF 版本/内容已变化")):
                        raise
                    pdf = self.pick("pdf")
                    if not pdf:
                        return None
                    doc, current = Document.load_project(path, pdf, catalog)
        pages, origins = [], []
        fonts = dict(doc.catalog.font_choices())
        keys = list(fonts)
        for p, dims in enumerate(doc.page_sizes_mm, 1):
            if min(dims) < 6:
                raise PaperInkError("底稿页面宽高不能小于 6 mm")
            pages.append([self.block(i, keys) for i in doc.fills(p)])
            pages[-1].extend(copy.deepcopy(doc.drawings.get(p, [])))
            cal = doc.calibrations.get(p)
            if p in doc.suggested_origins:
                x, y = doc.suggested_origins[p]
                origins.append(dict(x=x, y=y, suggested=True))
            else:
                origins.append(dict(zip(("x", "y"), cal.origin_page_mm)) if cal and cal.is_valid else None)
        self.project = path if action == "open" and path.suffix.lower() == ".plx" else None
        self.project_digest = doc.project_digest if self.project else None
        self.layouts = OrderedDict()
        self.layout_points = 0
        self.doc, self.keys, self.fonts = doc, keys, fonts
        self.multiform = {}
        self.blank = action == "blank"
        self.version += 1
        self.review = None
        # Display-only first frame. No SVG markup or browser coordinates enter the writer.
        initial = {}
        for item in doc.fills(current):
            if item.layout_state != "valid" or not item.layout:
                continue
            try:
                data = ink_data(item.layout)
                if not re.fullmatch(r"[M0-9., +eE-]*", data["path"]):
                    continue
                data["dots"] = [[_finite(x, "X"), _finite(y, "Y")] for x, y in data["dots"]]
                initial[int(item.id[5:])] = data
            except (TypeError, KeyError, IndexError, ValueError, PaperInkError):
                continue
        return dict(initialInk=initial, project=self.project.name if self.project else None,
                    frames=getattr(doc, "fit_frames", {}), version=self.version, pages=pages, first=current - 1, anchors=origins, sizes=copy.deepcopy(doc.page_sizes_mm),
                    name="空白底稿" if action == "blank" else doc.pdf_path.name, blank=action == "blank",
                    fontErrors=self.library.skipped if self.library else 0,
                    fonts=list(self.fonts.values()), options=doc.export_job_options(), nextId=doc.next_id)

    def multiple_shapes(self, key):
        if key not in self.multiform:
            face = self.doc.catalog.fonts[key]
            self.multiform[key] = not face.get("outline") and any(
                len(entries) > 1 for entries in face["variants"].values())
        return self.multiform[key]

    def font_plan(self, item, block, policy, *, with_menus=False):
        if not isinstance(policy, dict):
            raise PaperInkError("补充字体列表无效")
        auto, limit = policy.get("auto", True), policy.get("limit", 3)
        preferred = block.get("fallbacks", [])
        if (type(auto) is not bool or type(limit) is not int or not 1 <= limit <= 8
                or not isinstance(preferred, list) or len(preferred) > 8):
            raise PaperInkError("补充字体列表无效")
        priority = [self.font(i) for i in preferred]
        catalog = self.doc.catalog
        return plan_fallbacks(catalog, item, priority, auto, limit, with_menus=with_menus)

    def item(self, p, b, size=None):
        text = b["text"]
        if not isinstance(text, str) or len(text) > 20000:
            raise PaperInkError("单个书写区最多可容纳 20000 个字符")
        number = positive_id(b["id"])
        strengths = b.get("strengths", [b["power"]] * 5)
        if len(strengths) != 5:
            raise PaperInkError("手写变化参数无效")
        values = dict(id=f"fill-{number:03d}", page_number=p, locked=b.get("locked", False), text=text, x_mm=b["x"], y_mm=b["y"],
                      width_mm=b["w"], height_mm=b["h"], font_key=self.font(b["font"]),
                      font_size_mm=b["size"], line_height_mm=b["line"], align=ALIGN[b["align"]],
                      letter_spacing_mm=b.get("gap", 0), variation_enabled=b["random"], variation_seed=b["seed"],
                      simulation=b.get("simulation", {}),
                      runs=translate(b.get("runs", {}), "font", self.font),
                      paragraphs=translate(b.get("paras", {}), "align", ALIGN.__getitem__),
                      **dict(zip(VARIATION_STRENGTH_FIELDS, strengths)))
        item = FillItem.from_dict(values)
        w, h = size or self.doc.page_sizes_mm[p - 1]
        if (min(item.x_mm, item.y_mm) < 0 or min(item.width_mm, item.height_mm) < 1
                or item.x_mm + item.width_mm > w + .001 or item.y_mm + item.height_mm > h + .001):
            raise PaperInkError("书写区必须完整位于纸张内")
        for style in item.runs.values():
            if style.get("font", item.font_key) not in self.fonts:
                raise PaperInkError("选区字体不可用")
        return item

    def restore_locked(self, doc, item, lines=None):
        """Use the old correction algorithm only when it reproduces the saved ink."""
        if not item.locked or not item.simulation.get("correct") or "draft_version" in item.simulation:
            return
        original = next((i for i in self.doc.fills(item.page_number) if i.id == item.id), None)
        if not original or not original.locked or original.layout_state != "valid":
            return
        # Never take coordinates from the browser or trust a project checksum alone.
        if digest_obj(original.layout) != original.layout_sha256:
            return
        # Verify both the original full drafts and the earlier em-centred substitutions.
        for compatibility in ({"legacy": True}, {"em_center": True}):
            old_lines = [] if lines is not None else None
            data = doc._layout(item, lines=old_lines, **compatibility)
            if data["state"] == "valid" and data == original.layout:
                item.simulation["draft_version"] = 1 if compatibility.get("legacy") else 2
                item.layout, item.layout_state = data, "valid"
                item.layout_sha256 = digest_obj(data)
                if lines is not None:
                    lines.extend(old_lines)
                return True

    def layout_key(self, doc, item, block, policy):
        return digest_obj([item.to_dict(), block.get("fallbacks", []), policy,
                           doc.page_sizes_mm[item.page_number - 1], len(self.keys)])

    def snapshot(self, state, *, single=False, selected=None):
        # Share immutable PDF bytes and native glyph cache, never accept frozen paths from JS.
        doc = copy.copy(self.doc)
        doc._fills, doc.calibrations, doc.suggested_origins = {}, {}, {}
        doc.drawings = {}
        seen = set()
        doc.page_sizes_mm = doc.checked_sizes(state.get("sizes", doc.page_sizes_mm))
        doc.fit_frames = doc.checked_frames(state.get("frames", {}))
        pages = state["pages"]
        if len(pages) != doc.page_count or len(state["anchors"]) != doc.page_count:
            raise PaperInkError("底稿页数已变化")
        for p, blocks in enumerate(pages, 1):
            if (single and p != state["page"]) or (selected is not None and p not in selected):
                continue
            items, drawings = [], []
            for block in blocks:
                if "kind" in block:
                    drawings.append(block)
                    continue
                item = self.item(p, block, doc.page_sizes_mm[p - 1])
                policy = state.get("fontPolicy", {})
                hit = self.layouts.get(self.layout_key(doc, item, block, policy))
                if hit is not None:
                    item = copy.copy(hit[0])
                else:
                    self.font_plan(item, block, policy)
                    self.restore_locked(doc, item)
                if item.id in seen:
                    raise PaperInkError("书写区编号重复")
                seen.add(item.id)
                items.append(item)
            doc._fills[p] = items
            if drawings:
                doc.drawings[p] = checked_drawings(drawings, doc.page_sizes_mm[p-1], seen,
                                                   precision=12 if str(p) in doc.fit_frames else 3)
            origin = state["anchors"][p - 1]
            if origin is not None:
                old = self.doc.calibrations.get(p)
                if origin.get("suggested"):
                    if old:
                        doc.calibrations[p] = old
                    doc.suggest_origin(p, origin["x"], origin["y"])
                    continue
                doc.set_calibration(p, origin_page_mm=[origin["x"], origin["y"]],
                                    bounds_mm=old.bounds_mm if old else None)
        doc.next_id = max([doc.next_id] + [int(key[5:]) + 1 for key in seen])
        opts = state["options"]
        doc.set_export_options(serpentine=opts.get("serpentine", False),
                               pen_down_mm=_finite(opts["pen_down_mm"], "落笔 Z"),
                               return_to_start=opts["return_to_start"], dot_dwell_ms=opts["dot_dwell_ms"])
        return doc

    def save(self, doc, p, save_as=False):
        current = self.project
        dest = self.pick("plx", "PenLocus.plx") if save_as or not current else current
        if not dest:
            return None
        new_file = save_as or not current
        if new_file and os.path.lexists(dest):
            raise PaperInkError("工程文件已存在，请另选名称")
        if not new_file:
            if not current.is_file() or digest_bytes(current.read_bytes()) != self.project_digest:
                raise PaperInkError("工程文件已在外部更改，请另存为")
        pdf = None
        if (self.blank or doc.pdf_path.parent != dest.parent or not doc.pdf_path.is_file()
                or digest_bytes(doc.pdf_path.read_bytes()) != doc.pdf_sha256):
            pdf = dest.with_suffix(".pdf")
            index = 1
            while pdf == doc.pdf_path or os.path.lexists(pdf):
                suffix = ".source.pdf" if index == 1 else f".source-{index}.pdf"
                pdf = dest.with_suffix(suffix)
                index += 1
        try:
            saved_digest = doc.save_project(dest, pdf, current_page=p, create_only=new_file,
                                            expected_digest=None if new_file else self.project_digest)
        except FileExistsError as exc:
            raise PaperInkError("文件名已被占用，请重新保存") from exc
        if pdf:
            self.blank = False
            self.doc.pdf_path = pdf
        self.project = dest
        self.project_digest = saved_digest
        return dest.name

    def export_pages(self, op, state):
        numbers = state["numbers"]
        if (not isinstance(numbers, list) or not numbers or
                any(type(n) is not int or not 1 <= n <= self.doc.page_count for n in numbers)
                or numbers != sorted(set(numbers))):
            raise PaperInkError("请选择有效页码")
        doc = self.snapshot(state, selected=set(numbers))
        files, reports, jobs = {}, [], {}
        machine = op in ("batchReview", "batchGcode")
        if op in ("mergedPdf", "fullPages"):
            files = composite_pdf_files(doc, numbers, merge=op == "mergedPdf")
        else:
            for n in numbers:
                try:
                    if op == "inkPages":
                        files[f"PenLocus-{n}.pdf"] = ink_pdf_bytes(doc, n, allow_empty=True)
                        continue
                    if n in doc.suggested_origins or not doc.calibration(n).is_valid:
                        raise PaperInkError("请重新核对本页原点")
                    job = build_grbl_job(doc, n, **doc.export_job_options())
                    result = compare_grbl_job(job, replay_grbl(job["gcode"]))
                    data = job["gcode"].encode("ascii")
                    if not result["passed"] or hashlib.sha256(data).hexdigest() != job["sha256"]:
                        raise PaperInkError("虚拟回放与计划笔迹不一致，已阻止导出")
                    name = f"PenLocus-{n}.gcode"
                    jobs[name] = job
                    files[name] = data
                    reports.append(dict(page=n, strokes=job["strokes"], points=job["pen_down_points"],
                                        dots=job["single_point_count"], feed=job["feed_mm_min"],
                                        end=result["final_mm"]))
                except PaperInkError as exc:
                    raise PaperInkError(f"第 {n} 页 · {exc}") from exc
        if machine:
            signature = (digest_obj(state), tuple(digest_bytes(data) for data in files.values()))
            if op == "batchReview":
                self.review = signature
                return reports
            if signature != self.review:
                raise PaperInkError("内容或参数已改变，请重新校对")
        if len(files) == 1:
            target = self.pick("gcode" if machine else "pdf", next(iter(files)))
            if not target:
                return None
            paths = [target]
        else:
            folder = self.pick("folder")
            if not folder:
                return None
            paths = [folder / name for name in files]
        for path in paths:
            if path.exists() or path.is_symlink() or path.resolve() == doc.pdf_path:
                raise PaperInkError(f"{path.name} 已存在，请更换保存位置")
        for index, (path, name) in enumerate(zip(paths, files)):
            try:
                if machine:
                    write_grbl_job(jobs[name], path)
                else:
                    with path.open("xb") as handle:
                        handle.write(files[name])
            except OSError as exc:
                raise PaperInkError(f"已保存 {index} 个文件，写入失败，请检查 {path.name}") from exc
        if machine:
            self.review = None
        return paths[0].name if len(paths) == 1 else f"{len(paths)} 个文件"

    def fit_page(self, state):
        """Transform native mm geometry about the sheet centre, before calibration."""
        p = state["page"]
        old = self.snapshot(state, single=True)
        w, h = old.page_sizes_mm[p-1]
        tw, th = old.paper_size(state["target"])
        frame = old.fit_frames.get(str(p), [w, h])
        # Reuse the original aspect ratio across portrait/landscape round trips.
        blocks = copy.deepcopy(state["pages"][p-1])
        fw, fh = frame
        unit = min(w/fw, h/fh)
        # Keep the background reference even if ink was added in a side margin.
        originals = {item.id: item for item in old.fills(p)}
        factor = min(tw/fw, th/fh)/unit

        def scale(v):
            return round(_finite(v, "尺寸") * factor, 12)

        for b in blocks:
            b["x"] = round((b["x"]-w/2)*factor+tw/2, 12)
            b["y"] = round((b["y"]-h/2)*factor+th/2, 12)
            if min(b["x"], b["y"]) < -1e-8:
                raise PaperInkError("缩放后笔迹超出范围，请调整纸张大小")
            b["x"], b["y"] = max(0, b["x"]), max(0, b["y"])
            for k in ("w", "h", "size", "line", "gap", "dash_pitch", "hatch_pitch"):
                if k in b:
                    b[k] = scale(b[k])
            if "kind" in b:
                for k in ("paths", "solid_paths"):
                    if k in b:
                        b[k] = [[[scale(x), scale(y)] for x, y in line] for line in b[k]]
                        # Editing rounds local points. The writer rounds absolute page points.
                        for line in b[k]:
                            previous = None
                            for x, y in line:
                                point = (round(x, 3), round(y, 3))
                                absolute = (round(b["x"]+x, 3), round(b["y"]+y, 3))
                                if previous and (point == previous[0] or absolute == previous[1]):
                                    raise PaperInkError("缩放后相邻绘迹点在 0.001 mm 精度下重合，请增大纸张")
                                previous = point, absolute
                continue
            for styles in (b.get("runs", {}), b.get("paras", {})):
                for style in styles.values():
                    for key in ("size", "gap", "line"):
                        if key in style:
                            style[key] = scale(style[key])
            sim = b.get("simulation", {})
            version = originals[f"fill-{b['id']:03d}"].simulation.get("draft_version")
            if version and b.get("locked"):
                sim["draft_version"] = version
            if sim.get("correct") or "gap" in sim:
                sim["gap"] = scale(sim.get("gap", .6))
                sim["stroke_scale"] = scale(sim.get("stroke_scale", 1))
        pages, sizes, anchors = list(state["pages"]), list(state["sizes"]), list(state["anchors"])
        pages[p-1], sizes[p-1], anchors[p-1] = blocks, [tw, th], None
        frames = {**old.fit_frames, str(p): frame}
        new = self.snapshot(dict(state, pages=pages, sizes=sizes, anchors=anchors, frames=frames), single=True)
        old._ensure_layout(p)
        new._ensure_layout(p)
        for a, b in zip(old.fills(p), new.fills(p), strict=True):
            if a.layout_state != "valid":
                continue
            if b.layout_state != "valid":
                raise PaperInkError("缩放后笔迹超出范围，请调整纸张大小")
            # Reject rewraps and changed locked corrections instead of silently moving ink.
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
        return dict(blocks=blocks, frame=frame)

    def execute(self, op, state):
        if op in ("blank", "open", "import"):
            return self.open(op, state.get("size", (210, 297)))
        if not self.doc or state["version"] != self.version:
            raise PaperInkError("底稿已切换，请重试")
        p = state["page"]
        self.doc._check_page(p)
        if op == "fitPage":
            return self.fit_page(state)
        if op in ("drawingEffect", "eraseDrawings"):
            size = self.doc.paper_size(state["size"], self.doc.pdf_page_sizes_mm[p-1])
            drawings = checked_drawings(state["items"], size, set())
            if op == "eraseDrawings":
                from .drawing import erase_drawings
                return erase_drawings(drawings, size, state["points"], state["radius"])
            return transform_drawings(drawings, size, state["effect"], state.get("parameters"))
        if op == "importGcode":
            path = self.pick("gcode")
            return read_strokes(path) if path else None
        if op == "fontVariants":
            return self.multiple_shapes(self.font(state["font"]))
        if op == "fontSample":
            key = self.font(state["font"])
            text = state.get("text", "")
            if not isinstance(text, str) or len(text) > 16:
                raise PaperInkError("预览文字最多 16 个字符")
            cache_key = (self.doc.catalog.source_sha256, key, text)
            if cache_key not in self.samples:
                if len(self.samples) >= 96:
                    self.samples.pop(next(iter(self.samples)))
                self.samples[cache_key] = sample(self.doc.catalog, key, text)
            return self.samples[cache_key]
        if op == "importFont" and self.library:
            path = self.pick("font")
            if not path:
                return None
            key = self.library.add(path)
            face = self.library.imported[key]
            self.doc.catalog.fonts[key] = face
            self.keys.append(key)
            self.fonts[key] = face["name"]
            return list(self.fonts.values())
        if op == "render":
            raw = self.doc.render(p, 36 if state["small"] else 155, raw=True)
            return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
        if op == "layout":
            doc = copy.copy(self.doc)
            doc.page_sizes_mm = self.doc.page_sizes_mm.copy()
            size = state["size"] if "size" in state else state.get("sizes", doc.page_sizes_mm)[p - 1]
            doc.page_sizes_mm[p - 1] = doc.paper_size(size, doc.pdf_page_sizes_mm[p - 1])
            result = []
            for block in state["blocks"]:
                item = self.item(p, block, doc.page_sizes_mm[p - 1])
                policy = state.get("fontPolicy", {})
                key = self.layout_key(doc, item, block, policy)
                menus, skipped = self.font_plan(item, block, policy, with_menus=block["id"] in state.get("menuIds", [block["id"]]))
                lines = []
                self.restore_locked(doc, item, lines)
                data = item.layout or doc._layout(item, lines=lines)
                item.layout, item.layout_state, item.layout_sha256 = data, data["state"], digest_obj(data)
                # Limit both history depth and geometry, including very long pasted paragraphs.
                points = sum(len(line) for g in data["placements"] for line in g["strokes_mm"])
                self.layout_points -= self.layouts.pop(key, (None, 0))[1]
                if points <= 300000:
                    self.layouts[key] = (item, points)
                    self.layout_points += points
                while len(self.layouts) > 150 or self.layout_points > 300000:
                    self.layout_points -= self.layouts.popitem(last=False)[1][1]
                active = {item.font_key, *(g["font_key"] for g in data["placements"])}
                result.append(dict(lines=lines, fallbacks=[self.keys.index(k) for k in item.fallback_fonts],
                                   menus=menus, skippedFonts=skipped, multi=any(self.multiple_shapes(k) for k in active),
                                   **ink_data(data)))
            return result
        if op in ("batchReview", "batchGcode", "mergedPdf", "inkPages", "fullPages"):
            return self.export_pages(op, state)
        doc = self.snapshot(state, single=op != "save")
        if op == "pathPreview":
            # Use the writer's stroke order in page coordinates, even before calibration.
            doc._ensure_layout(p)
            items = [{"id": i.id, "layout_state": i.layout_state, "layout": i.layout} for i in doc.fills(p)]
            snap = {"items": [{"fill_items": items}]}
            strokes = doc._pen_down_paths(p, snap, serpentine=state["options"].get("serpentine", False))
            return [stroke["points_mm"] for stroke in strokes]
        if op == "save":
            name = self.save(doc, p, state.get("saveAs", False))
            if not name or not state.get("returnFallbacks"):
                return name
            # Persist the same effective choices in the live editor as in the saved file.
            chains = {int(item.id[5:]): [self.keys.index(k) for k in item.fallback_fonts]
                      for page in range(1, doc.page_count + 1) for item in doc.fills(page)}
            return dict(name=name, fallbacks=chains)
        if op == "pdf":
            target = self.pick("pdf", f"PenLocus-{p}.pdf")
            if target:
                export_ink_pdf(doc, p, target)
                return target.name
            return None
        if op not in ("review", "gcode") or p in doc.suggested_origins or not doc.calibration(p).is_valid:
            raise PaperInkError("请重新核对本页原点")
        job = build_grbl_job(doc, p, **doc.export_job_options())
        compared = compare_grbl_job(job, replay_grbl(job["gcode"]))
        if not compared["passed"]:
            raise PaperInkError("虚拟回放与计划笔迹不一致，已阻止导出")
        signature = (digest_obj(state), job["sha256"])
        if op == "review":
            self.review = signature
            return dict(strokes=job["strokes"], points=job["pen_down_points"], lines=job["command_lines"],
                        dots=job["single_point_count"], feed=job["feed_mm_min"], end=compared["final_mm"])
        if signature != self.review:
            raise PaperInkError("内容或参数已改变，请重新校对")
        target = self.pick("gcode", f"PenLocus-{p}.gcode")
        if not target:
            return None
        write_grbl_job(job, target)
        self.review = None
        return target.name


def choose(window, extension, filename=None):
    from webview import FileDialog
    from System import Action

    kind = FileDialog.SAVE if filename else FileDialog.OPEN
    legacy = extension == "plx" and not filename
    filters = "PenLocus (*.plx;*.paperink)" if legacy else f"{extension.upper()} (*.{extension})"
    if extension == "gcode" and not filename:
        filters = "GCode (*.gcode;*.nc;*.tap;*.ngc)"
    if extension == "font":
        filters = "Writing fonts (*.ttf;*.otf;*.json;*.gz;*.txt)"
    result = None

    def show_dialog():
        nonlocal result
        if extension == "folder":
            result = window.create_file_dialog(FileDialog.FOLDER)
            return
        result = window.create_file_dialog(kind, save_filename=filename or "",
                                           file_types=(filters,))

    # Explorer dialogs require an STA thread. The document worker is not one.
    window.native.Invoke(Action(show_dialog))
    if not result:
        return None
    path = Path(result[0] if isinstance(result, (tuple, list)) else result)
    if extension == "folder":
        if path.is_dir() and not path.is_symlink():
            return path.resolve()
        raise PaperInkError("请选择有效文件夹")
    if not path.suffix and filename:
        path = path.with_suffix("." + extension)
    allowed = (".plx", ".paperink") if legacy else ("." + extension,)
    if extension == "gcode" and not filename:
        allowed = (".gcode", ".nc", ".tap", ".ngc")
    if extension == "font":
        if path.is_symlink() or path.suffix.lower() not in EXTENSIONS:
            raise PaperInkError("请选择 TTF、OTF、域笔笔画字体或 graphics.txt")
        return path.resolve()
    if path.suffix.lower() not in allowed or path.is_symlink():
        raise PaperInkError("请指定有效的 ." + extension + " 文件")
    if not filename and path.stat().st_size > 160 * 1024 * 1024:
        raise PaperInkError("文件超过 160 MB，请先拆分")
    if filename and path.exists():
        raise PaperInkError("该文件已存在，请使用新文件名以保留原件")
    return path.resolve()


def shell_icon():
    """Select the contrasting mark for the Windows taskbar, independent of editor theme."""
    import winreg

    tile = "white"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            if winreg.QueryValueEx(key, "SystemUsesLightTheme")[0]:
                tile = "black"
    except OSError:
        pass
    return UI / f"penlocus-{tile}.ico"


def window_action(window, action):
    from webview.window import FixPoint

    if action == "close":
        window.destroy()
    elif action == "minimize":
        window.minimize()
    elif action == "toggle":
        from System import Action
        from System.Drawing import Rectangle
        from System.Windows.Forms import FormWindowState, Screen

        def toggle():
            form = window.native
            if form.WindowState == FormWindowState.Maximized:
                form.WindowState = FormWindowState.Normal
            else:
                screen = Screen.FromControl(form)
                area = screen.WorkingArea
                form.MaximizedBounds = Rectangle(area.X - screen.Bounds.X, area.Y - screen.Bounds.Y,
                                                  area.Width, area.Height)
                form.WindowState = FormWindowState.Maximized

        window.native.Invoke(Action(toggle))
    elif isinstance(action, dict) and action.get("edge") in ("n", "s", "e", "w", "ne", "nw", "se", "sw"):
        edge = action["edge"]
        fixed = FixPoint.SOUTH if "n" in edge else FixPoint.NORTH
        fixed |= FixPoint.EAST if "w" in edge else FixPoint.WEST
        width = max(760, min(16384, round(_finite(action["width"], "窗口宽度"))))
        height = max(560, min(16384, round(_finite(action["height"], "窗口高度"))))
        window.resize(width, height, fixed)
    else:
        raise PaperInkError("窗口操作无效")


def quit_prompt(settings):
    if settings.get("language") == "en":
        return "Discard unsaved changes and quit?"
    return "有未保存的修改，确定放弃并退出？"


def launch(root, *, on_start=None, hidden=False):
    import ctypes
    import webview

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PenLocus.Desktop")
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    webview.settings["DRAG_REGION_DIRECT_TARGET_ONLY"] = True
    webview.settings["DRAG_REGION_SELECTOR"] = ".top, .top > .line, .top .logo, .top .brand, .top .brand span"
    window = webview.create_window(TITLE, html=page_html(), width=1380, height=880,
                                   min_size=(760, 560), hidden=hidden, text_select=True,
                                   frameless=True, easy_drag=False,
                                   localization={"global.quitConfirmation": quit_prompt(read_preferences("settings"))})
    worker = ThreadPoolExecutor(max_workers=1)
    session = Session(GlyphCatalog(preferred_font_asset(root)), lambda *args: choose(window, *args),
                      theme_path().parent / "fonts")

    # Each window remembers its own layout. Only an actual exit publishes it.
    panels = read_preferences("panels")

    def request(op, state):
        nonlocal panels
        try:
            if op == "preferences":
                return {"data": dict(settings=read_preferences("settings"), panels=panels)}
            if op == "settings":
                write_preferences("settings", state)
                window.localization["global.quitConfirmation"] = quit_prompt(state)
                return {"data": True}
            if op == "panels":
                if not all(type(state.get(k)) is bool for k in ("rail", "side")):
                    raise PaperInkError("面板状态无效")
                panels = dict(rail=state["rail"], side=state["side"])
                return {"data": True}
            if op == "theme":
                save_theme(state)
                return {"data": True}
            if op == "window":
                window_action(window, state)
                return {"data": True}
            if op == "dirty":
                window.confirm_close = bool(state)
                return {"data": True}
            return {"data": worker.submit(session.execute, op, state).result()}
        except PaperInkError as exc:
            return {"error": str(exc)[:220]}
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
            if op == "importGcode":
                return {"error": "无法导入 G-code，请检查文件格式与毫米制直线指令"}
            if op == "open":
                return {"error": "工程结构或参数无效，请核对 PLX 文件及其配套底稿"}
            return {"error": "工程或排版参数无效，请检查底稿和字体版本"}
        except OSError:
            return {"error": "无法读写指定文件，请检查文件权限或更换目录"}
        except Exception:
            return {"error": "操作未完成，当前文件已保留"}

    def lock_navigation():
        from System.Drawing import Size
        from System.Windows.Forms import Screen

        form = window.native
        area = Screen.FromControl(form).WorkingArea
        form.Size = Size(min(form.Width, area.Width), min(form.Height, area.Height))
        initial = True

        def guard(sender, args):
            nonlocal initial
            # NavigateToString reports the initial document as a data URI.
            args.Cancel = not (initial and (args.Uri == "about:blank" or args.Uri.startswith("data:text/html")))
            initial = False

        window.native.webview.NavigationStarting += guard

    window.expose(request)
    window.events.before_show += lock_navigation
    window.events.maximized += lambda: window.run_js("setMaximized(true)")
    window.events.restored += lambda: window.run_js("setMaximized(false)")
    try:
        webview.start(on_start, (window, session) if on_start else None,
                      gui="edgechromium", icon=str(shell_icon()))
    finally:
        worker.shutdown(wait=True)
        if panels:
            try:
                write_preferences("panels", panels)
            except OSError:
                pass
