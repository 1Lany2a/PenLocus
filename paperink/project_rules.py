# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Validate project items and discard untrusted previews without a UI."""
import copy

from .core import PaperInkError, digest_obj, is_spacing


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


def has_locked_layout(item):
    """Only a genuinely empty record may be planned for the first time."""
    if not item.locked:
        return False
    if item.layout_state == "unplanned" and item.layout is None and item.layout_sha256 == "":
        return False
    if (item.layout_state not in ("valid", "missing", "overflow")
            or not isinstance(item.layout, dict) or item.layout.get("state") != item.layout_state
            or not isinstance(item.layout_sha256, str) or digest_obj(item.layout) != item.layout_sha256):
        raise PaperInkError(f"{item.id} 的锁定笔迹无法验证，请使用原工程或备份")
    return True


def restore_locked(doc, item, original, lines=None):
    """Verify exact output before using a historic spacing or correction rule."""
    if not item.locked or not original or not has_locked_layout(original):
        return False
    declared = item.simulation.get("draft_version")
    drafts = (declared,) if declared else (1, 2, 3)
    if not item.simulation.get("correct"):
        drafts = (None,)
    versions = (item.layout_version,)
    if item.layout_version is None and any(is_spacing(c) and c not in " \t\r\n" for c in item.text):
        versions = (None, 1)
    for version in versions:
        trial = copy.copy(item)
        trial.layout_version = version
        for draft in drafts:
            rows = [] if lines is not None else None
            data = doc._layout(trial, lines=rows, legacy=draft == 1, em_center=draft == 2)
            if data != original.layout or digest_obj(data) != original.layout_sha256:
                continue
            if draft is not None:
                item.simulation["draft_version"] = draft
            item.layout_version = version
            item.layout, item.layout_state = data, data["state"]
            item.layout_sha256 = original.layout_sha256
            if lines is not None:
                lines.extend(rows)
            return True
    raise PaperInkError(f"{item.id} 的锁定笔迹无法验证，请使用原工程或备份")


def verify_locked_items(doc):
    for page in range(1, doc.page_count + 1):
        for item in doc.fills(page):
            if not item.locked or restore_locked(doc, item, item):
                continue
            if item.simulation.get("correct"):
                item.simulation.setdefault("draft_version", 3)


def prepare_project(doc, *, keep_preview=False):
    """Only the desktop may retain untrusted display data for its first frame."""
    for page in range(1, doc.page_count + 1):
        for item in doc.fills(page):
            validate_loaded_item(item, doc.catalog.fonts)
            validate_region(item, doc.page_sizes_mm[page-1])
            if not keep_preview and not item.locked:
                item.layout, item.layout_sha256, item.layout_state = None, "", "unplanned"
