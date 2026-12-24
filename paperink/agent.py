# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Agent workspace. Edits always create a fresh PLX beside its source PDF."""
import ctypes
import io
import json
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw

from .core import (FONTS_DEFAULT, Document, GlyphCatalog, PaperInkError, VARIATION_STRENGTH_FIELDS,
                   preferred_font_asset)
from .desktop import Session
from .machine import build_grbl_job
from .preview import ink_pdf_bytes
from .replay import compare_grbl_job, replay_grbl

LIMIT = 160 * 1024 * 1024
RECT = "x_mm y_mm width_mm height_mm"
STYLE = "font_key font_size_mm letter_spacing_mm line_height_mm align random_handwriting random_strength"
# One definition drives validation, CLI flags and MCP discovery.
TOOLS = {
    "create_project": ("从 PDF 创建新 PLX，保留同目录底稿", "pdf output", ""),
    "open_project": ("校验工程并查看当前页书写区，不切换全局状态", "project", "page"),
    "save_project": ("将工程另存为新 PLX", "project output", ""),
    "get_document_info": ("查看页面毫米尺寸、原点和出码参数", "project", ""),
    "render_page": ("查看原始 PDF 页面 PNG，左上角为零点", "project", "page dpi output"),
    "list_fonts": ("列出字体键及字数，可指定工程", "", "project"),
    "check_glyphs": ("检查缺字，可指定工程和字体键", "text", "project font_key"),
    "list_blocks": ("列出本页书写区、位置和样式", "project", "page"),
    "add_block": ("创建书写区，坐标和尺寸单位为毫米，另存工程", "project output text " + RECT, "page " + STYLE),
    "update_block": ("按 ID 修改书写区并另存。替换正文会重置局部格式", "project output block_id", "text " + RECT + " " + STYLE),
    "delete_block": ("在新工程中移除指定书写区", "project output block_id", ""),
    "render_preview": ("查看底稿和有效笔迹，红框表示需修正的区域，十字标记原点", "project", "page dpi output"),
    "validate_layout": ("逐块检查本页缺字、溢出及空内容", "project", "page"),
    "set_origin": ("在新工程中建议本页原点，待用户核对", "project output x_mm y_mm", "page"),
    "export_ink_pdf": ("仅导出通过校验的本页新增笔迹 PDF", "project output", "page"),
    "export_gcode": ("本机弹窗确认原点与参数后导出 GRBL 文件，绝不连接设备", "project output", "page"),
}
FIELDS = {
    "page": dict(type="integer", minimum=1, default=1, description="从 1 开始的页码"),
    "dpi": dict(type="integer", minimum=36, maximum=200, default=110),
    "text": dict(type="string", maxLength=20000),
    "align": dict(type="string", enum=["left", "center", "right"]),
    "random_handwriting": dict(type="boolean"),
    "random_strength": dict(type="number", minimum=0, maximum=100),
    "output": dict(type="string", description="工作目录内未被使用的新文件名，编辑操作返回新工程"),
    "project": dict(type="string", description="工作目录内的 PLX 文件名，每次显式指定"),
}
for key in (RECT + " font_size_mm letter_spacing_mm line_height_mm").split():
    FIELDS[key] = dict(type="number", minimum=0)


def schema(name):
    description, required, optional = TOOLS[name]
    properties = {k: FIELDS.get(k, {"type": "string"}) for k in (required + " " + optional).split()}
    return dict(name=name, description=description, inputSchema=dict(
        type="object", properties=properties, required=required.split(), additionalProperties=False))


def validate(name, args):
    if name not in TOOLS or not isinstance(args, dict):
        raise PaperInkError("未知工具或参数格式错误")
    spec = schema(name)["inputSchema"]
    props = spec["properties"]
    if args.keys() - props.keys() or set(spec["required"]) - args.keys():
        raise PaperInkError("参数多余或缺失，请核对工具说明")
    for key, value in args.items():
        rule = props[key]
        kind = rule["type"]
        if type(value) not in {"integer": (int,), "number": (int, float),
                               "boolean": (bool,), "string": (str,)}[kind]:
            raise PaperInkError(f"{key} 类型不正确")
        if kind in ("number", "integer"):
            if not math.isfinite(value) or not rule["minimum"] <= value <= rule.get("maximum", 1e6):
                raise PaperInkError(f"{key} 超出允许范围")
        if kind == "string" and (len(value) > rule.get("maxLength", 255) or "\0" in value
                                 or ("enum" in rule and value not in rule["enum"])):
            raise PaperInkError(f"{key} 内容无效")


def origin(doc, page):
    point = doc.suggested_origins.get(page)
    cal = doc.calibrations.get(page)
    if point:
        return {"status": "suggested", "xy_mm": point}
    if cal and cal.is_valid:
        return {"status": "saved", "xy_mm": cal.origin_page_mm}
    return None


def report(doc, page):
    doc._ensure_layout(page)
    blocks = [dict(id=b.id, state=b.layout_state, missing=(b.layout or {}).get("missing", []),
                   overflow=(b.layout or {}).get("overflow", False)) for b in doc.fills(page)]
    return dict(page=page, blocks=blocks, origin=origin(doc, page),
                valid=any(b["state"] == "valid" for b in blocks)
                and all(b["state"] in ("valid", "unplanned") for b in blocks))


def render(doc, page, dpi, overlay):
    with Image.open(io.BytesIO(doc.render(page, dpi))) as image:
        w, h = doc.page_sizes_mm[page-1]
        sx, sy = image.width / w, image.height / h
        if overlay:
            scale = 3 if image.width * image.height <= 2_000_000 else 1
            mask = Image.new("L", (image.width * scale, image.height * scale))
            pen = ImageDraw.Draw(mask)
            for stroke in doc.preview_paths(page):
                points = [(x*sx*scale, y*sy*scale) for x, y in stroke["points_mm"]]
                if len(points) == 1:
                    pen.circle(points[0], max(1, .135*sx*scale), fill=255)
                else:
                    pen.line(points, fill=255, width=max(1, round(.43*sx*scale)), joint="curve")
            if scale > 1:
                mask = mask.resize(image.size, Image.Resampling.LANCZOS)
            image.paste("#182637", (0, 0, *image.size), mask)
            draw = ImageDraw.Draw(image)
            for b in doc.fills(page):
                if b.layout_state in ("missing", "overflow"):
                    draw.rectangle((b.x_mm*sx, b.y_mm*sy, (b.x_mm+b.width_mm)*sx,
                                    (b.y_mm+b.height_mm)*sy), outline="#dc2626", width=2)
            mark = origin(doc, page)
            if mark:
                x, y = mark["xy_mm"]
                x, y = x*sx, y*sy
                draw.line((x-10,y,x+10,y), fill="#087f83", width=2)
                draw.line((x,y-10,x,y+10), fill="#087f83", width=2)
        stream = io.BytesIO()
        image.save(stream, "PNG")
        return dict(width_px=image.width, height_px=image.height, width_mm=w, height_mm=h), stream.getvalue()


def confirm(message):
    if os.name != "nt":
        return False
    # Yes/No, warning, default No. No client-controlled approval flag.
    return ctypes.windll.user32.MessageBoxW(None, message, "域笔PenLocus · 导出确认", 0x10134) == 6


def reviewed_code(doc, page):
    mark = origin(doc, page)
    if not mark:
        raise PaperInkError("请先选择本页书写原点")
    old = doc.calibrations.get(page)
    doc.set_calibration(page, origin_page_mm=mark["xy_mm"], bounds_mm=old.bounds_mm if old else None)
    job = build_grbl_job(doc, page, **doc.export_job_options())
    if not compare_grbl_job(job, replay_grbl(job["gcode"]))["passed"]:
        raise PaperInkError("虚拟回放校验失败")
    x, y = mark["xy_mm"]
    msg = (f"第 {page} 页 · {job['strokes']} 笔 · 原点 X {x} / Y {y} mm\n"
           f"抬笔 Z0，落笔 Z{job['pen_down_mm']} mm，进给 {job['feed_mm_min']} mm/min\n"
           f"抬笔回程 {'是' if job['returns_to_start'] else '否'}，单点停留 {job['dot_dwell_ms'] or 0} ms\n"
           "向右为正 X，向下为正 Y。请检查纸面原点、轴向和行程。\n"
           "确认此原点和设置并保存 G-code？仅生成文件，不发送到机器。\n\n" + doc.pdf_path.name)
    if not confirm(msg):
        raise PaperInkError("未获本机用户确认，未导出。可在 Windows 桌面版中打开工程核对。")
    return job["gcode"].encode("ascii")


class Workspace:
    def __init__(self, directory):
        self.root = Path(directory).resolve(strict=True)
        if not self.root.is_dir() or self.root == Path(self.root.anchor):
            raise PaperInkError("请选择独立的文档目录")
        self.catalog = None

    def file(self, name, suffixes, new=False):
        if (not isinstance(name, str) or not name or any(c in name for c in "/\\:")
                or name.startswith(".") or any(ord(c) < 32 for c in name)
                or getattr(os.path, "isreserved", lambda s: False)(name)):
            raise PaperInkError("只接受工作目录内的普通文件名")
        p = self.root / name
        if p.suffix.lower() not in suffixes or p.is_symlink() or p.resolve().parent != self.root:
            raise PaperInkError("文件类型或位置不允许")
        if new and p.exists():
            raise PaperInkError("文件已存在，请另选新文件名")
        if not new and (not p.is_file() or p.stat().st_size > LIMIT):
            raise PaperInkError("文件不存在或超过 160 MB")
        return p

    def load(self, args):
        if self.catalog is None:
            self.catalog = GlyphCatalog(preferred_font_asset())
        if "project" not in args:
            return None, 1
        path = self.file(args["project"], (".plx", ".paperink"))
        meta = json.loads(path.read_text("utf8"))
        pdf = self.file(meta["pdf_filename"], (".pdf",))
        catalog = self.catalog
        if meta.get("catalog_sha256") != catalog.source_sha256:
            fallback = GlyphCatalog(FONTS_DEFAULT)
            if meta.get("catalog_sha256") == fallback.source_sha256:
                catalog = fallback
        doc, current = Document.load_project(path, pdf, catalog)
        # Reconstruct trusted strokes from validated text as in the desktop editor.
        adapter = Session(catalog, None)
        adapter.keys = list(dict(catalog.font_choices()))
        adapter.fonts = catalog.fonts
        adapter.doc = doc
        for p in range(1, doc.page_count+1):
            for item in doc.fills(p):
                adapter.item(p, adapter.block(item, adapter.keys))
                item.layout, item.layout_sha256, item.layout_state = None, "", "unplanned"
        return doc, current

    def call(self, name, args):
        validate(name, args)
        doc, current = self.load(args)
        catalog = doc.catalog if doc else self.catalog
        if name == "list_fonts":
            return dict(fonts=[dict(key=k, name=n, count=catalog.coverage_count(k))
                               for k, n in catalog.font_choices()])
        if name == "check_glyphs":
            key = args.get("font_key", catalog.font_choices()[0][0])
            missing = sorted(set(args["text"]) - set(catalog.coverage(key)) - set(" \t\r\n"))
            return dict(font_key=key, missing=missing)
        if name == "create_project":
            doc = Document.open_pdf(self.file(args["pdf"], (".pdf",)), catalog)
        page = args.get("page", current if name in ("open_project", "save_project") else 1)
        doc._check_page(page)
        if name == "get_document_info":
            return dict(pdf=doc.pdf_path.name, page_count=doc.page_count, sizes_mm=doc.page_sizes_mm,
                        origins=[origin(doc, i+1) for i in range(doc.page_count)], options=doc.export_job_options())
        if name in ("list_blocks", "open_project"):
            fields = ("id text " + RECT + " " + STYLE + " variation_enabled runs paragraphs").split()
            return dict(page=page, page_count=doc.page_count, size_mm=doc.page_sizes_mm[page-1],
                        origin=origin(doc, page), blocks=[{k: v for k,v in b.to_dict().items()
                        if k in fields or k.startswith("variation_")} for b in doc.fills(page)])
        if name == "validate_layout":
            return report(doc, page)
        result = {}
        if name in ("render_page", "render_preview"):
            result, data = render(doc, page, args.get("dpi", 110), name == "render_preview")
            if name == "render_preview":
                result.update(report(doc, page))
            if "output" not in args:
                return {**result, "png": data}
            path = self.file(args["output"], (".png",), True)
        elif name in ("export_ink_pdf", "export_gcode"):
            code = name == "export_gcode"
            path = self.file(args["output"], (".gcode",) if code else (".pdf",), True)
            if not report(doc, page)["valid"]:
                raise PaperInkError("请先用 validate_layout 校验并修正本页排版")
            data = reviewed_code(doc, page) if code else ink_pdf_bytes(doc, page)
        else:
            path = self.file(args["output"], (".plx",), True)
            if name == "set_origin":
                doc.suggest_origin(page, args["x_mm"], args["y_mm"])
            elif name.endswith("_block"):
                if name == "add_block":
                    if len(doc.fills(page)) >= 150:
                        raise PaperInkError("每页最多 150 个书写区")
                    block = doc.add_fill(page, **{k: args[k] for k in RECT.split()})
                else:
                    block = doc.get_fill(args["block_id"])
                    page = block.page_number
                if name == "delete_block":
                    doc.remove_fill(block.id)
                else:
                    changes = {k: args[k] for k in ("text " + RECT + " " + STYLE).split() if k in args}
                    if "random_handwriting" in changes:
                        changes["variation_enabled"] = changes.pop("random_handwriting")
                    if "random_strength" in changes:
                        changes.update(dict.fromkeys(VARIATION_STRENGTH_FIELDS, changes.pop("random_strength")))
                    if not changes:
                        raise PaperInkError("请指定需要修改的属性")
                    doc.update_fill(block.id, **changes)
                result["block_id"] = block.id
            result.update(report(doc, page))
            project = doc.to_project(page)
            project["pdf_filename"] = doc.pdf_path.name
            data = json.dumps(project, ensure_ascii=False, allow_nan=False).encode("utf8")
            if len(data) > LIMIT:
                raise PaperInkError("工程超过 160 MB，请拆分")
        with path.open("xb") as stream:
            stream.write(data)
        return {**result, "output": path.name}
