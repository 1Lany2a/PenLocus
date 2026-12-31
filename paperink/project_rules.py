# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Validate project items and discard untrusted previews without a UI."""
from .core import PaperInkError, digest_obj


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


def restore_locked(doc, item, original, lines=None):
    """Check saved corrections before any layout cache can be regenerated."""
    if not item.locked:
        return False
    if not original or not original.locked or original.layout_state != "valid":
        return False
    if original.layout and digest_obj(original.layout) == original.layout_sha256:
        declared = item.simulation.get("draft_version")
        # Unversioned projects must reproduce the exact saved ink. A declared
        # version is authoritative and must never fall back to another one.
        versions = (declared,) if declared else (1, 2, 3)
        if not item.simulation.get("correct"):
            versions = (None,)
        for version in versions:
            trial = [] if lines is not None else None
            data = doc._layout(item, lines=trial, legacy=version == 1, em_center=version == 2)
            if data["state"] == "valid" and data == original.layout:
                if version is not None:
                    item.simulation["draft_version"] = version
                item.layout, item.layout_state = data, "valid"
                item.layout_sha256 = digest_obj(data)
                if lines is not None:
                    lines.extend(trial)
                return True
    raise PaperInkError(f"{item.id} 的锁定笔迹无法验证，请使用原工程或备份")


def prepare_project(doc):
    """Verify protected ink before discarding any replaceable cache."""
    for page in range(1, doc.page_count + 1):
        for item in doc.fills(page):
            if item.locked and item.layout_state == "valid":
                restore_locked(doc, item, item)
            elif item.locked and item.simulation.get("correct") and item.layout_state == "unplanned":
                item.simulation.setdefault("draft_version", 3)
    doc.clear_runtime_caches()
    doc._ensure_layout()


def validate_editable(doc):
    for page in range(1, doc.page_count + 1):
        for item in doc.fills(page):
            validate_loaded_item(item, doc.catalog.fonts)
            validate_region(item, doc.page_sizes_mm[page-1])
