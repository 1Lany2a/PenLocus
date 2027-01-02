# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Agent workspace. Edits always create a fresh PLX beside its source PDF."""
import ctypes
import io
import math
import copy
import os
from pathlib import Path

from PIL import Image, ImageDraw

from .core import (MIN_TEXT_MM, MAX_TEXT_MM, Document, FillItem, GlyphCatalog, PaperInkError, VARIATION_STRENGTH_FIELDS,
                   preferred_font_asset)
from .drawing import (MAX_ITEMS, MAX_POINTS, checked_drawings, drawing_item, erase_drawings,
                      read_strokes, transform_drawings)
from .font_library import (EXTENSIONS, FontLibrary, font_directory,
                           plan_fallbacks, project_catalog, sample_strokes)
from .machine import checked_gcode_bytes, review_grbl_job, write_grbl_job
from .paper import resize_page
from .project_io import load_document, read_project, save_document
from .project_rules import validate_editable
from .preview import composite_pdf_files, ink_pdf_bytes

LIMIT = 160 * 1024 * 1024
RECT = "x_mm y_mm width_mm height_mm"
STYLE = "font_key font_size_mm letter_spacing_mm line_height_mm align random_handwriting random_strength"
FALLBACK = "fallback_fonts auto_fallback fallback_limit"
SIMULATION = {
    "vertical_shift": "vertical", "variant_rate": "variant_rate",
    "random_correction": "correct", "correction_rate": "rate", "correction_strength": "strength",
    "pair_chance": "pair", "swap_chance": "swap", "strike_height": "height", "rewrite_gap_mm": "gap", "correction_seed": "seed",
}
STYLE += " variation_seed " + " ".join((*VARIATION_STRENGTH_FIELDS, *SIMULATION))
PAPER = {"A3": (297, 420), "A4": (210, 297), "A5": (148, 210), "A6": (105, 148),
         "B4": (250, 353), "B5": (176, 250), "B5-JIS": (182, 257), "B6": (125, 176),
         "Letter": (215.9, 279.4), "Legal": (215.9, 355.6)}
SIZE = "preset width_mm height_mm landscape"
EXPORT = "serpentine pen_down_mm return_to_start dot_dwell_ms"
# One definition drives validation, CLI flags and MCP discovery.
TOOLS = {
    "create_blank": ("新建空白 PLX 和同名 PDF，默认 A4，或指定纸型或宽高", "output", SIZE),
    "set_paper_size": ("设置本页实际纸型或宽高，保持书写区毫米位置，尺寸改变会清除本页原点",
                       "project output", "page " + SIZE),
    "create_project": ("从 PDF 创建新 PLX，保留同目录底稿", "pdf output", ""),
    "open_project": ("校验工程并查看当前页书写区和绘迹，不切换全局状态", "project", "page"),
    "save_project": ("将工程另存为新 PLX", "project output", ""),
    "get_document_info": ("查看页面毫米尺寸、原点和出码参数", "project", ""),
    "render_page": ("查看原始 PDF 页面 PNG，左上角为零点", "project", "page dpi output"),
    "import_font": ("将工作目录内指定字体持久导入本机域笔字体库，返回字体键", "font_file", ""),
    "render_font": ("预览字体实际笔迹 PNG，可提供最多 16 个字符", "font_key", "project text output"),
    "list_fonts": ("按名称搜索字体并列出字体键及字数，可指定工程", "", "project query"),
    "check_glyphs": ("检查缺字，可指定工程和字体键", "text", "project font_key " + FALLBACK),
    "list_drawings": ("仅列出本页绘迹的数字 ID、形状、毫米位置、锁定及虚线状态", "project", "page"),
    "erase_drawings": ("沿纸面轨迹擦除本页未锁定绘迹，半径以毫米计，单点可局部擦除", "project output points_mm radius_mm", "page"),
    "add_drawing": ("添加一道自由笔或形状，使用纸面绝对毫米坐标", "project output kind points_mm", "page dashed hatch dash_pitch hatch_pitch hatch_angle"),
    "import_gcode": ("仅导入毫米制 G0/G1 落笔轨迹，默认按已保存原点放置，无原点则居中。不会执行指令",
                     "project output gcode_file", "page origin_x_mm origin_y_mm"),
    "move_drawings": ("按毫米相对移动同页绘迹，正值向右、向下", "project output drawing_ids dx_mm dy_mm", "page"),
    "copy_drawings": ("复制为新绘迹，默认右移 4、下移 7 毫米，返回副本 ID", "project output drawing_ids", "page dx_mm dy_mm"),
    "transform_drawings": ("变换绘迹或调整虚线和填充", "project output drawing_ids effect", "page dash_pitch hatch_pitch hatch_angle"),
    "set_drawings_locked": ("按 ID 批量锁定或解锁绘迹，解锁需用户同意", "project output drawing_ids locked", "page"),
    "delete_drawings": ("在新工程中移除指定绘迹", "project output drawing_ids", "page"),
    "list_blocks": ("列出本页书写区、位置和样式", "project", "page"),
    "add_block": ("创建书写区，坐标和尺寸单位为毫米，另存工程", "project output text " + RECT, "page " + STYLE + " " + FALLBACK),
    "update_block": ("按 ID 修改书写区并另存。替换正文会重置局部格式", "project output block_id", "text " + RECT + " " + STYLE + " " + FALLBACK),
    "set_blocks_locked": ("按 ID 批量锁定或解锁同页书写区，解锁需用户同意", "project output block_ids locked", ""),
    "format_selection": ("设置局部字体、字号或字间距，按字符从 0 计数，含起点不含终点",
                         "project output block_id start end", "font_key font_size_mm letter_spacing_mm"),
    "delete_block": ("在新工程中移除指定书写区", "project output block_id", ""),
    "render_preview": ("预览叠加效果、纯笔迹或抬落笔路径", "project", "page dpi output view serpentine"),
    "validate_layout": ("逐块检查本页缺字、溢出及空内容", "project", "page"),
    "set_origin": ("在新工程中建议本页原点，待用户核对", "project output x_mm y_mm", "page"),
    "export_pdf": ("导出含底稿和笔迹的静态 PDF，默认按页码合并，不保留交互字段或批注对象",
                   "project output", "page pages separate"),
    "export_ink_pdf": ("逐页导出新增笔迹 PDF，不含底稿", "project output", "page pages"),
    "set_export_options": ("另存本工程的出码设置，不生成设备指令", "project output", EXPORT),
    "export_gcode": ("本机弹窗确认原点与参数后导出 GRBL 文件，绝不连接设备", "project output", "page pages serpentine"),
}
FIELDS = {
    "pages": dict(type="array", items=dict(type="integer", minimum=1), minItems=1, uniqueItems=True,
                  description="从 1 开始，不能与 page 混用。多页分开保存时在文件名后追加页码"),
    "separate": dict(type="boolean", description="每页单独输出 PDF，默认按页码合并"),
    "fallback_fonts": dict(type="array", items=dict(type="string", minLength=1, maxLength=255),
                           uniqueItems=True, maxItems=8, description="依次补字的字体键，空列表清除原有选择"),
    "auto_fallback": dict(type="boolean", description="自动匹配缺字。新建和检查默认开启，更新默认保留原有选择"),
    "fallback_limit": dict(type="integer", minimum=1, maximum=8, description="补充上限，默认 3，不截断已有或指定字体"),
    "page": dict(type="integer", minimum=1, default=1, description="从 1 开始的页码"),
    "dpi": dict(type="integer", minimum=36, maximum=200, default=110),
    "text": dict(type="string", maxLength=20000),
    "align": dict(type="string", enum=["left", "center", "right"]),
    "random_handwriting": dict(type="boolean"),
    "random_strength": dict(type="number", minimum=0, maximum=100, description="随机笔迹总强度，分项参数优先"),
    "preset": dict(type="string", enum=list(PAPER), description="纸型，与自定义宽高二选一"),
    "landscape": dict(type="boolean", description="横向放置，省略时保持输入宽高"),
    "radius_mm": dict(type="number", minimum=.1, maximum=50),
    "kind": dict(type="string", enum=["pen", "polyline", "line", "rect", "ellipse", "triangle", "arrow"]),
    "points_mm": dict(type="array", minItems=1, maxItems=MAX_POINTS,
                      description="二维坐标数组 [[x,y],...]，自由笔用连续点，直线和箭头用起终点，其他形状用外框对角点",
                      items=dict(type="array", minItems=2, maxItems=2, items=dict(type="number", minimum=0, maximum=2000))),
    "drawing_ids": dict(type="array", items=dict(type="integer", minimum=1, maximum=2**53-2),
                        minItems=1, maxItems=MAX_ITEMS, uniqueItems=True, description="list_drawings 返回的同页整数 ID"),
    "effect": dict(type="string", enum=["left", "right", "flip_x", "flip_y", "dash", "solid", "hatch",
                                  "clear_hatch", "hatch_dash", "pattern"],
                   description="旋转、翻转、虚实线、填充、取消填充、虚线填充、调整已有参数"),
    "view": dict(type="string", enum=["overlay", "ink", "route"], description="叠加、纯笔迹、书写路径"),
    "dashed": dict(type="boolean", description="虚线每周期 60% 落笔，40% 抬笔"),
    "hatch": dict(type="boolean", description="为矩形、三角形、椭圆添加平行填充线"),
    "dash_pitch": dict(type="number", minimum=2.5, maximum=20, description="虚线周期 mm，默认 5"),
    "hatch_pitch": dict(type="number", minimum=1, maximum=15, description="填充间距 mm，默认 3"),
    "hatch_angle": dict(type="number", minimum=0, maximum=180, description="逆时针角度，默认 45"),
    "gcode_file": dict(type="string", description="工作目录中的 .gcode、.nc、.tap 或 .ngc 文件名"),
    "block_ids": dict(type="array", items=dict(type="string"), minItems=1, maxItems=150, uniqueItems=True),
    "locked": dict(type="boolean"),
    "start": dict(type="integer", minimum=0, maximum=19999),
    "end": dict(type="integer", minimum=1, maximum=20000),
    "font_file": dict(type="string", description="工作目录中的 TTF、OTF、单款笔画 JSON、JSON.GZ 或 graphics.txt"),
    "random_correction": dict(type="boolean", description="随机划掉一至两个字并重写，默认关闭"),
    "strike_height": dict(type="number", minimum=25, maximum=75, description="划线位置百分比，50 为字形中部"),
    "rewrite_gap_mm": dict(type="number", minimum=0, maximum=5),
    "serpentine": dict(type="boolean", description="弓形书写，隔行反向排列字，保留字内笔顺"),
    "pen_down_mm": dict(type="number", minimum=.01, maximum=12, description="落笔绝对 Z 位置，单位毫米"),
    "return_to_start": dict(type="boolean"),
    "dot_dwell_ms": dict(type="integer", minimum=0, maximum=5000, description="0 关闭，或 10 至 5000 毫秒"),
    "output": dict(type="string", description="工作目录内未被使用的新文件名，编辑操作返回新工程"),
    "project": dict(type="string", description="工作目录内的 PLX 文件名，每次显式指定"),
}
for key in ("dx_mm", "dy_mm"):
    FIELDS[key] = dict(type="number", minimum=-2000, maximum=2000)
for key in ("origin_x_mm", "origin_y_mm"):
    FIELDS[key] = dict(type="number", minimum=-1e7, maximum=1e7, description="文件零点在纸面的位置，须同时提供 X、Y")
for key in ("font_size_mm", "line_height_mm", "letter_spacing_mm"):
    FIELDS[key] = dict(type="number", minimum=0 if key == "letter_spacing_mm" else MIN_TEXT_MM,
                       maximum=MAX_TEXT_MM)
for key in RECT.split():
    FIELDS[key] = dict(type="number", minimum=0)


for key in (*VARIATION_STRENGTH_FIELDS, "vertical_shift", "variant_rate", "correction_rate", "correction_strength", "pair_chance", "swap_chance"):
    FIELDS[key] = dict(type="number", minimum=0, maximum=100, description="百分比")
FIELDS["swap_chance"]["description"] = "双字涂改中调换相邻两字顺序的概率，默认 30%"
for key in ("variation_seed", "correction_seed"):
    FIELDS[key] = dict(type="integer", minimum=0, maximum=2**32-1, description="更换种子可重新生成")


def schema(name):
    description, required, optional = TOOLS[name]
    properties = {k: FIELDS.get(k, {"type": "string"}) for k in (required + " " + optional).split()}
    if name == "render_font":
        properties["text"] = dict(type="string", maxLength=16)
    if name in ("create_blank", "set_paper_size"):
        for k in ("width_mm", "height_mm"):
            properties[k] = dict(type="number", minimum=6, maximum=2000)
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
                               "boolean": (bool,), "string": (str,), "array": (list,)}[kind]:
            raise PaperInkError(f"{key} 类型不正确")
        if key == "points_mm":
            if not 1 <= len(value) <= MAX_POINTS or not all(
                    isinstance(pt, list) and len(pt) == 2 and all(
                        type(v) in (int, float) and 0 <= v <= 2000 for v in pt) for pt in value):
                raise PaperInkError("请提供有效的毫米坐标列表")
        elif key == "pages":
            if ("page" in args or not value or not all(type(n) is int and n > 0 for n in value)
                    or len(set(value)) != len(value)):
                raise PaperInkError("请使用不重复的正整数页码，不能同时指定 page 和 pages")
        elif key == "fallback_fonts":
            if (len(value) > 8 or not all(isinstance(k, str) and 1 <= len(k) <= 255 for k in value)
                    or len(set(value)) != len(value)):
                raise PaperInkError("补充字体列表无效")
        elif key == "drawing_ids":
            if (not 1 <= len(value) <= MAX_ITEMS or not all(type(v) is int and 1 <= v < 2**53-1 for v in value)
                    or len(set(value)) != len(value)):
                raise PaperInkError("请提供不重复的整数绘迹 ID")
        elif kind == "array" and (not 1 <= len(value) <= 150 or not all(
                isinstance(v, str) and 1 <= len(v) <= 255 for v in value) or len(set(value)) != len(value)):
            raise PaperInkError("请提供不重复的书写区 ID 列表")
        if kind in ("number", "integer"):
            if not math.isfinite(value) or not rule["minimum"] <= value <= rule.get("maximum", 1e6):
                raise PaperInkError(f"{key} 超出允许范围")
        if kind == "string" and (len(value) > rule.get("maxLength", 255) or "\0" in value
                                 or ("enum" in rule and value not in rule["enum"])):
            raise PaperInkError(f"{key} 内容无效")


def paper_size(args, blank=False):
    custom = "width_mm" in args or "height_mm" in args
    if custom:
        if "preset" in args or not {"width_mm", "height_mm"} <= args.keys():
            raise PaperInkError("请指定预设或同时指定宽高")
        size = [args["width_mm"], args["height_mm"]]
    elif blank or "preset" in args:
        size = PAPER[args.get("preset", "A4")]
    else:
        raise PaperInkError("请指定纸张尺寸")
    if "landscape" in args:
        size = sorted(size, reverse=args["landscape"])
    return Document.paper_size(size)


def change_size(doc, page, size):
    resize_page(doc, page, size, fit=False)


def drawing_info(b):
    return dict(id=b["id"], kind=b["kind"], locked=b["locked"], dashed=b["dashed"],
                x_mm=b["x"], y_mm=b["y"], width_mm=b["w"], height_mm=b["h"],
                path_count=len(b["paths"]), hatch="hatch_pitch" in b,
                dash_pitch=b.get("dash_pitch", 5) if b["dashed"] else None,
                hatch_pitch=b.get("hatch_pitch"), hatch_angle=b.get("hatch_angle"))


def shape_paths(kind, points):
    if kind == "polyline":
        vertices = []
        for point in points:
            vertex = [round(v, 3) for v in point]
            if not vertices or vertex != vertices[-1]:
                vertices.append(vertex)
        points = vertices
        if len(points) < 2:
            raise PaperInkError("折线至少需要两个点")
        return [points]
    if kind == "pen":
        return [points]
    if len(points) != 2 or points[0] == points[1]:
        raise PaperInkError("请为形状提供两个不同的坐标点")
    (x, y), (u, v) = points
    dx, dy = u-x, v-y
    if kind == "line":
        return [points]
    if kind == "arrow":
        angle = math.atan2(dy, dx)
        length = min(5, math.hypot(dx, dy)*.3)

        def wing(t):
            return [u-length*math.cos(angle+t), v-length*math.sin(angle+t)]

        return [points, [wing(.5), [u, v], wing(-.5)]]
    if not dx or not dy:
        raise PaperInkError("形状的宽高须大于零")
    if kind == "rect":
        return [[[x, y], [u, y], [u, v], [x, v], [x, y]]]
    if kind == "triangle":
        tip = [x+dx/2, y]
        return [[tip, [u, v], [x, v], tip]]
    if kind == "ellipse":
        steps = min(384, max(24, 4*math.ceil(math.pi*math.sqrt(max(abs(dx), abs(dy))/.12)/4)))
        angles = (i*math.tau/steps for i in range(steps+1))
        return [[[x+dx*(1+math.cos(t))/2, y+dy*(1+math.sin(t))/2] for t in angles]]
    raise PaperInkError("未知形状")


def place_import(doc, page, args, path):
    lines = read_strokes(path)
    w, h = doc.page_sizes_mm[page-1]
    if ("origin_x_mm" in args) != ("origin_y_mm" in args):
        raise PaperInkError("请同时提供文件零点 X 和 Y")
    x, y = map(min, zip(*(pt for line in lines for pt in line)))
    right, bottom = map(max, zip(*(pt for line in lines for pt in line)))
    if right-x > w+.00051 or bottom-y > h+.00051:
        raise PaperInkError("轨迹放不下，请先增大纸张")
    mark = origin(doc, page)
    if "origin_x_mm" in args:
        dx, dy = args["origin_x_mm"], args["origin_y_mm"]
    elif mark and mark["status"] == "saved":
        dx, dy = mark["xy_mm"]
        if x+dx < 0 or y+dy < 0 or right+dx > w or bottom+dy > h:
            raise PaperInkError("按本页原点放置会超出纸面，请指定文件零点")
    else:
        dx, dy = (w-x-right)/2, (h-y-bottom)/2
    dx, dy = round(dx, 3), round(dy, 3)
    items = [drawing_item(doc.next_id+i, "gcode", [[[a+dx, b+dy] for a, b in line]])
             for i, line in enumerate(lines)]
    return items, [dx, dy]


def edit_drawings(doc, page, name, args, import_path=None):
    size = doc.page_sizes_mm[page-1]
    existing = doc.drawings.get(page, [])
    if name == "erase_drawings":
        after = erase_drawings(existing, size, args["points_mm"], args["radius_mm"])
        doc.drawings[page] = after
        updated = {b["id"]: b for b in after}
        return {"changed_ids": [b["id"] for b in existing if updated.get(b["id"]) != b]}
    ids = set(args.get("drawing_ids", []))
    selected = [item for item in existing if item["id"] in ids]
    if len(selected) != len(ids):
        raise PaperInkError("本页找不到指定绘迹，请核对页码和绘迹 ID")
    if name not in ("copy_drawings", "set_drawings_locked") and any(b["locked"] for b in selected):
        raise PaperInkError("选区含已锁定的绘迹")
    result = {}
    params = {k: args[k] for k in ("dash_pitch", "hatch_pitch", "hatch_angle") if k in args}
    effect = args.get("effect")
    if name == "add_drawing":
        if args.get("hatch"):
            effect = "hatch_dash" if args.get("dashed") else "hatch"
        elif args.get("dashed"):
            effect = "dash"
    if effect == "pattern" and not params:
        raise PaperInkError("请指定虚线周期、填充间距或角度")
    if "dash_pitch" in params and not (effect in ("dash", "hatch_dash") or
                                      effect == "pattern" and all(b["dashed"] for b in selected)):
        raise PaperInkError("调整虚线周期前请开启虚线")
    if params.keys() & {"hatch_pitch", "hatch_angle"} and not (
            effect in ("hatch", "hatch_dash") or effect == "pattern" and all("hatch_pitch" in b for b in selected)):
        raise PaperInkError("调整填充参数前请开启填充")
    if name == "import_gcode":
        additions, result["file_origin_mm"] = place_import(doc, page, args, import_path)
    elif name == "add_drawing":
        kind = args["kind"]
        lines = shape_paths(kind, args["points_mm"])
        additions = checked_drawings([drawing_item(doc.next_id, kind, lines)], size, set())
        if effect:
            additions = transform_drawings(additions, size, effect, params)
    elif name == "copy_drawings":
        additions = [dict(b, id=doc.next_id+i, locked=False,
                          x=b["x"]+args.get("dx_mm", 4), y=b["y"]+args.get("dy_mm", 7))
                     for i, b in enumerate(selected)]
    else:
        additions = []
        if name == "move_drawings":
            changed = [dict(b, x=b["x"]+args["dx_mm"], y=b["y"]+args["dy_mm"]) for b in selected]
        elif name == "transform_drawings":
            changed = transform_drawings(selected, size, effect, params)
        elif name == "set_drawings_locked":
            changed = [dict(b, locked=args["locked"]) for b in selected]
        elif name == "delete_drawings":
            changed = []
        else:
            raise PaperInkError("未知绘迹操作")
        updates = {b["id"]: b for b in changed}
        existing = [updates.get(b["id"], b) for b in existing if b["id"] not in ids or b["id"] in updates]
    doc.drawings[page] = checked_drawings(existing+additions, size, set())
    doc.next_id += len(additions)
    result["drawing_ids"] = [b["id"] for b in additions or selected]
    return result


def resolve_fonts(catalog, item, args, auto):
    preferred = args.get("fallback_fonts", item.fallback_fonts)
    if any(key not in catalog.fonts for key in preferred):
        raise PaperInkError("补充字体不可用，请用 list_fonts 查看字体键")
    _, skipped = plan_fallbacks(catalog, item, preferred, args.get("auto_fallback", auto),
                                args.get("fallback_limit", 3))
    return dict(fallback_fonts=item.fallback_fonts, skipped_fonts=skipped)


def edit_block(doc, block, args, *, new=False):
    changes = {k: args[k] for k in ("text " + RECT + " " + STYLE).split() if k in args}
    if "random_handwriting" in changes:
        changes["variation_enabled"] = changes.pop("random_handwriting")
    if "random_strength" in changes:
        strength = changes.pop("random_strength")
        for field in VARIATION_STRENGTH_FIELDS:
            changes.setdefault(field, strength)
    settings = {field: changes.pop(k) for k, field in SIMULATION.items() if k in changes}
    if "random_strength" in args:
        settings.setdefault("vertical", strength)
    if settings:
        changes["simulation"] = {**block.simulation, **settings}
    result = {}
    if new or any(k in args for k in FALLBACK.split()) or "text" in changes or "font_key" in changes:
        trial = copy.copy(block)
        trial.edit(**changes)
        if trial.font_key not in doc.catalog.fonts:
            raise PaperInkError("手写字体不存在")
        result = resolve_fonts(doc.catalog, trial, args, new)
        changes["fallback_fonts"] = trial.fallback_fonts
    if not changes:
        raise PaperInkError("请指定需要修改的属性")
    doc.update_fill(block.id, **changes)
    return result


def format_selection(doc, block, args):
    start, end = args["start"], args["end"]
    if not start < end <= len(block.text):
        raise PaperInkError("选区超出正文范围")
    style = {short: args[k] for k, short in (("font_key", "font"), ("font_size_mm", "size"),
                                            ("letter_spacing_mm", "gap")) if k in args}
    if not style or ("font" in style and style["font"] not in doc.catalog.fonts):
        raise PaperInkError("请选择可用字体、字号或字间距")
    runs = dict(block.runs)
    # The desktop editor stores UTF-16 offsets, callers count Unicode characters.
    pos = len(block.text[:start].encode("utf-16-le")) // 2
    for c in block.text[start:end]:
        if c != "\n":
            runs[str(pos)] = {**runs.get(str(pos), {}), **style}
        pos += 1 + (ord(c) > 0xffff)
    doc.update_fill(block.id, runs=runs)


def font_preview(catalog, key, text):
    strokes, meta = sample_strokes(catalog, key, text)
    scale = min(20, 3000 / meta["width"])
    image = Image.new("RGB", (round(meta["width"]*scale)+32, 180), "white")
    draw = ImageDraw.Draw(image)
    for line in strokes:
        points = [(16+x*scale, 16+y*scale) for x, y in line]
        if len(points) == 1:
            draw.circle(points[0], 3, fill="black")
        else:
            draw.line(points, fill="black", width=2 if meta["outline"] else 5, joint="curve")
    stream = io.BytesIO()
    image.save(stream, "PNG")
    return dict(font_key=key, name=catalog.fonts[key]["name"], outline=meta["outline"],
                missing=list(meta["missing"]), width_px=image.width, height_px=image.height), stream.getvalue()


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
                drawing_count=len(doc.drawings.get(page, [])),
                valid=(bool(doc.drawings.get(page)) or any(b["state"] == "valid" for b in blocks))
                and all(b["state"] in ("valid", "unplanned") for b in blocks))


def render(doc, page, dpi, view):
    with Image.open(io.BytesIO(doc.render(page, dpi))) as image:
        w, h = doc.page_sizes_mm[page-1]
        sx, sy = image.width / w, image.height / h
        if view in ("ink", "route"):
            image.paste("white", (0, 0, *image.size))
        if view:
            scale = 3 if image.width * image.height <= 2_000_000 else 1
            mask = Image.new("L", (image.width * scale, image.height * scale))
            pen = ImageDraw.Draw(mask)
            if view == "route":
                opts = doc.export_job_options()
                strokes = doc._pen_down_paths(page, serpentine=opts.get("serpentine", False))
                mark = origin(doc, page)
                start = mark["xy_mm"] if mark and mark["status"] == "saved" else None
                last = start
                travel = ImageDraw.Draw(image)
                for stroke in strokes:
                    path = stroke["points_mm"]
                    if last:
                        travel.line((last[0]*sx, last[1]*sy, path[0][0]*sx, path[0][1]*sy),
                                    fill="#aabdd1", width=max(1, round(.32*sx)))
                    last = path[-1]
                if start and opts["return_to_start"] and strokes:
                    travel.line((last[0]*sx, last[1]*sy, start[0]*sx, start[1]*sy),
                                fill="#aabdd1", width=max(1, round(.32*sx)))
            else:
                strokes = doc.preview_paths(page)
            for stroke in strokes:
                points = [(x*sx*scale, y*sy*scale) for x, y in stroke["points_mm"]]
                if len(points) == 1:
                    pen.circle(points[0], max(1, .135*sx*scale), fill=255)
                else:
                    pen.line(points, fill=255, width=max(1, round(.43*sx*scale)), joint="curve")
            if scale > 1:
                mask = mask.resize(image.size, Image.Resampling.LANCZOS)
            image.paste("#182637", (0, 0, *image.size), mask)
        if view == "overlay":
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
    return checked_gcode_bytes(reviewed_job(doc, page))


def reviewed_job(doc, page):
    mark = origin(doc, page)
    if not mark:
        raise PaperInkError("请先选择本页书写原点")
    # Preview the proposed mark in isolation. Declining must not calibrate the document.
    trial = copy.copy(doc)
    trial.calibrations = doc.calibrations.copy()
    trial.suggested_origins = doc.suggested_origins.copy()
    old = doc.calibrations.get(page)
    trial.set_calibration(page, origin_page_mm=mark["xy_mm"], bounds_mm=old.bounds_mm if old else None)
    job, _, _ = review_grbl_job(trial, page)
    x, y = mark["xy_mm"]
    msg = (f"第 {page} 页 · {job['strokes']} 笔 · 原点 X {x} / Y {y} mm\n"
           f"纸张 {doc.page_sizes_mm[page-1][0]:g} × {doc.page_sizes_mm[page-1][1]:g} mm，"
           f"书写顺序 {'弓形' if job['serpentine'] else '逐行从左到右'}\n"
           f"抬笔 Z0，落笔 Z{job['pen_down_mm']} mm，进给 {job['feed_mm_min']} mm/min\n"
           f"抬笔回程 {'是' if job['returns_to_start'] else '否'}，单点停留 {job['dot_dwell_ms'] or 0} ms\n"
           "向右为正 X，向下为正 Y。请检查纸面原点、轴向和行程。\n"
           "确认此原点和设置并保存 G-code？仅生成文件，不发送到机器。\n\n" + doc.pdf_path.name)
    if not confirm(msg):
        raise PaperInkError("未获本机用户确认，未导出。可在 Windows 桌面版中打开工程核对。")
    return job


class ExportWriteError(PaperInkError):
    """Carry the complete receipt when publishing reviewed G-code stops early."""

    def __init__(self, published, failed, not_attempted, warnings=None):
        self.published = [dict(item) for item in published]
        self.failed = [dict(item) for item in failed]
        self.not_attempted = list(not_attempted)
        self.warnings = [dict(item) for item in (warnings or [])]
        self.receipt = dict(published=self.published, failed=self.failed,
                            not_attempted=self.not_attempted)
        if self.warnings:
            self.receipt["warnings"] = self.warnings
        published_names = "、".join(item["name"] for item in self.published[:3])
        if len(self.published) > 3:
            published_names += "…"
        reason = self.failed[0]["error"] if self.failed else "未知原因"
        failure = self.failed[0]["name"] if self.failed else "输出文件"
        if self.published:
            summary = f"已发布 {len(self.published)} 个文件（{published_names}）"
        else:
            summary = "未发布任何文件"
        pending = f"，另有 {len(self.not_attempted)} 个文件未尝试" if self.not_attempted else ""
        warning_note = f"，另有 {len(self.warnings)} 条清理警告" if self.warnings else ""
        super().__init__(f"{summary}，{failure} 写入失败：{reason}{pending}{warning_note}。请检查后重新校对未保存的页面")


def _write_failure_reason(exc):
    if isinstance(exc, PaperInkError):
        return str(exc)[:220]
    if isinstance(exc, OSError):
        return "无法完成文件写入，请检查目录权限或磁盘状态"
    return "写入失败"


class Workspace:
    def __init__(self, directory, font_dir=None):
        self.root = Path(directory).resolve(strict=True)
        if not self.root.is_dir() or self.root == Path(self.root.anchor):
            raise PaperInkError("请选择独立的文档目录")
        self.catalog = None
        self.font_dir = font_dir or font_directory()
        self.library = None
        self.last_save_warnings = []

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

    def export_pages(self, doc, name, args, page):
        numbers = sorted(args.get("pages", [page]))
        machine = name == "export_gcode"
        suffix = ".gcode" if machine else ".pdf"
        separate = name != "export_pdf" or args.get("separate", False)
        split = separate and len(numbers) > 1
        base = self.file(args["output"], (suffix,), True)
        targets = [self.file(f"{base.stem}-{n}{suffix}", (suffix,), True)
                   for n in numbers] if split else [base]
        if "serpentine" in args:
            doc.set_export_options(serpentine=args["serpentine"])
        for n in numbers:
            doc._check_page(n)
            if name == "export_pdf":
                doc._ensure_layout(n)
                if any(b.text.strip() and b.layout_state != "valid" for b in doc.fills(n)):
                    raise PaperInkError(f"请先校验第 {n} 页排版")
            elif not report(doc, n)["valid"]:
                raise PaperInkError(f"请先用 validate_layout 校验并修正第 {n} 页排版")
            if machine and not origin(doc, n):
                raise PaperInkError(f"请先选择第 {n} 页书写原点")
        # Finish validation and any local confirmations before creating the first file.
        if name == "export_pdf":
            payloads = list(composite_pdf_files(doc, numbers, merge=not separate).values())
        elif machine:
            jobs = [reviewed_job(doc, n) for n in numbers]
        else:
            payloads = [ink_pdf_bytes(doc, n) for n in numbers]
        if machine:
            published = []
            warnings = []
            for index, (target, job) in enumerate(zip(targets, jobs, strict=True)):
                try:
                    write_grbl_job(job, target, warnings=warnings)
                except (OSError, PaperInkError) as exc:
                    failed = [dict(name=target.name, error=_write_failure_reason(exc))]
                    raise ExportWriteError(published, failed,
                                           [path.name for path in targets[index+1:]], warnings=warnings) from exc
                published.append(dict(name=target.name, sha256=job["sha256"]))
            if not split:
                result = dict(output=base.name, published=published)
            else:
                result = dict(pages=numbers, outputs=[item["name"] for item in published], published=published)
            if warnings:
                result["warnings"] = warnings
            return result
        for target, data in zip(targets, payloads, strict=True):
            with target.open("xb") as stream:
                stream.write(data)
        if not split:
            return dict(output=base.name)
        return dict(pages=numbers, outputs=[path.name for path in targets])

    def load(self, args):
        if self.catalog is None:
            self.catalog = GlyphCatalog(preferred_font_asset())
        if self.library is None:
            self.library = FontLibrary(self.catalog, self.font_dir)
        if "project" not in args:
            return None, 1
        path = self.file(args["project"], (".plx", ".paperink"))
        source = read_project(path)
        pdf = self.file(source.pdf_name, (".pdf",))
        catalog = project_catalog(self.catalog, source.catalog_digest, self.library)
        doc, current = load_document(source, pdf, catalog)
        validate_editable(doc)
        return doc, current

    def call(self, name, args):
        validate(name, args)
        self.last_save_warnings = []
        doc, current = self.load(args)
        catalog = doc.catalog if doc else self.catalog
        if name == "import_font":
            key = self.library.add(self.file(args["font_file"], EXTENSIONS))
            return dict(font_key=key, name=catalog.fonts[key]["name"], count=catalog.coverage_count(key),
                        outline=bool(catalog.fonts[key].get("outline")))
        if name == "list_fonts":
            return dict(fonts=[dict(key=k, name=n, count=catalog.coverage_count(k),
                                    outline=bool(catalog.fonts[k].get("outline")), imported=k in self.library.imported)
                               for k, n in catalog.font_choices() if args.get("query", "").strip().casefold() in n.casefold()], skipped=self.library.skipped)
        if name in ("check_glyphs", "render_font"):
            key = args.get("font_key", catalog.font_choices()[0][0])
            if key not in catalog.fonts:
                raise PaperInkError("字体不可用，请用 list_fonts 查看字体键")
            if name == "check_glyphs":
                item = FillItem("check", 1, 0, 0, 100, 100, text=args["text"], font_key=key)
                matches = resolve_fonts(catalog, item, args, True)
                missing = set(item.font_requests().get(key, ()))
                for face in [key, *item.fallback_fonts]:
                    missing -= catalog.matching_chars(face, missing)
                return dict(font_key=key, missing=sorted(missing), **matches)
            info, data = font_preview(catalog, key, args.get("text", ""))
            if "output" not in args:
                return {**info, "png": data}
            path = self.file(args["output"], (".png",), True)
            with path.open("xb") as stream:
                stream.write(data)
            return {**info, "output": path.name}
        if name == "create_blank":
            target = self.file(args["output"], (".plx",), True)
            pdf = self.file(target.with_suffix(".pdf").name, (".pdf",), True)
            size = paper_size(args, blank=True)
            doc = Document.blank(catalog, size)
            doc.page_sizes_mm[0] = size
        if name == "create_project":
            doc = Document.open_pdf(self.file(args["pdf"], (".pdf",)), catalog)
        page = args.get("page", current if name in ("open_project", "save_project") else 1)
        doc._check_page(page)
        if name == "get_document_info":
            return dict(pdf=doc.pdf_path.name, page_count=doc.page_count, sizes_mm=doc.page_sizes_mm,
                        origins=[origin(doc, i+1) for i in range(doc.page_count)], options=doc.export_job_options())
        if name == "list_drawings":
            return dict(page=page, drawings=[drawing_info(b) for b in doc.drawings.get(page, [])])
        if name in ("list_blocks", "open_project"):
            fields = ("id text locked simulation fallback_fonts " + RECT + " " + STYLE + " variation_enabled runs paragraphs").split()
            return dict(page=page, page_count=doc.page_count, size_mm=doc.page_sizes_mm[page-1],
                        **({"drawings": [drawing_info(b) for b in doc.drawings.get(page, [])]} if name == "open_project" else {}),
                        origin=origin(doc, page), blocks=[{k: v for k,v in b.to_dict().items()
                        if k in fields or k.startswith("variation_")} for b in doc.fills(page)])
        if name == "validate_layout":
            return report(doc, page)
        result = {}
        if name in ("render_page", "render_preview"):
            view = args.get("view", "overlay") if name == "render_preview" else None
            if "serpentine" in args:
                if view != "route":
                    raise PaperInkError("仅书写路径预览支持临时弓形切换")
                doc.set_export_options(serpentine=args["serpentine"])
            result, data = render(doc, page, args.get("dpi", 110), view)
            if name == "render_preview":
                result.update(report(doc, page))
            if "output" not in args:
                return {**result, "png": data}
            path = self.file(args["output"], (".png",), True)
        elif name in ("export_pdf", "export_ink_pdf", "export_gcode"):
            return self.export_pages(doc, name, args, page)
        else:
            path = self.file(args["output"], (".plx",), True)
            if name == "create_blank":
                result.update(pdf=pdf.name, size_mm=size)
            elif name == "set_paper_size":
                size = paper_size(args)
                change_size(doc, page, size)
                result.update(size_mm=size)
            elif name == "set_export_options":
                changes = {k: args[k] for k in EXPORT.split() if k in args}
                if "pen_down_mm" in changes:
                    changes["pen_down_mm"] = float(changes["pen_down_mm"])
                if changes.get("dot_dwell_ms") == 0:
                    changes["dot_dwell_ms"] = None
                result["options"] = doc.set_export_options(**changes)
            elif name in ("add_drawing", "import_gcode", "erase_drawings") or "drawing_ids" in args:
                source = self.file(args["gcode_file"], (".gcode", ".nc", ".tap", ".ngc")) if name == "import_gcode" else None
                result.update(edit_drawings(doc, page, name, args, source))
            elif name == "set_blocks_locked":
                blocks = [doc.get_fill(k) for k in args["block_ids"]]
                page = blocks[0].page_number
                if any(b.page_number != page for b in blocks):
                    raise PaperInkError("请选择同一页的书写区")
                for block in blocks:
                    if block.locked == args["locked"]:
                        continue
                    if block.simulation.get("correct") or "draft_version" in block.simulation:
                        block.simulation["draft_version"] = 3
                    block.layout_version = None
                    block.layout, block.layout_sha256, block.layout_state = None, "", "unplanned"
                    block.locked = args["locked"]
                result.update(block_ids=args["block_ids"], locked=args["locked"])
            elif name == "format_selection":
                block = doc.get_fill(args["block_id"])
                page = block.page_number
                format_selection(doc, block, args)
                result.update(block_id=block.id)
            elif name == "set_origin":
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
                    result.update(edit_block(doc, block, args, new=name == "add_block"))
                result["block_id"] = block.id
            result.update(report(doc, page))
            blank = name == "create_blank"
            save_warnings = []
            try:
                save_document(doc, path, pdf if blank else None, page, create_only=True,
                              compact=True, limit=LIMIT, exclusive_pdf=blank, warnings=save_warnings)
            except BaseException as exc:
                collected = getattr(exc, "cleanup_warnings", None)
                if collected is None:
                    collected = save_warnings
                self.last_save_warnings = [dict(item) for item in collected]
                raise
            self.last_save_warnings = [dict(item) for item in save_warnings]
            if save_warnings:
                result["warnings"] = [dict(item) for item in save_warnings]
            return {**result, "output": path.name}
        with path.open("xb") as stream:
            stream.write(data)
        return {**result, "output": path.name}
