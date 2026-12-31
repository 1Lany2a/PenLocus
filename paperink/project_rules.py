# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Validate project items and discard untrusted previews without a UI."""
from .core import PaperInkError


def positive_id(value):
    if type(value) is not int or not 1 <= value < 2**53:
        raise PaperInkError("书写区编号无效")
    return value


def validate_region(item, size):
    if len(item.text) > 20000:
        raise PaperInkError("单个书写区最多可容纳 20000 个字符")
    w, h = size
    if (min(item.x_mm, item.y_mm) < 0 or min(item.width_mm, item.height_mm) < 1
            or item.x_mm + item.width_mm > w + .001 or item.y_mm + item.height_mm > h + .001):
        raise PaperInkError("书写区必须完整位于纸张内")


def validate_loaded_item(item, keys):
    if item.write_state not in ("unplanned", "need_review"):
        raise PaperInkError("工程含已书写或结果未确认的区域，请在旧版中核对")
    if item.font_key not in keys or any("font" in run and run["font"] not in keys for run in item.runs.values()):
        raise PaperInkError("工程缺少原字体，请先导入对应的字体文件")
    number = positive_id(int(item.id[5:]))
    if f"fill-{number:03d}" != item.id:
        raise PaperInkError("书写区编号格式无效")
    return number


def prepare_project(doc, *, keep_preview=False):
    """Only the desktop may retain untrusted display data for its first frame."""
    for page in range(1, doc.page_count + 1):
        for item in doc.fills(page):
            validate_loaded_item(item, doc.catalog.fonts)
            validate_region(item, doc.page_sizes_mm[page-1])
            verified = item.locked and item.simulation.get("correct") and item.layout_state == "valid"
            if not keep_preview and not verified:
                item.layout, item.layout_sha256, item.layout_state = None, "", "unplanned"
