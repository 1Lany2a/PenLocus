# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Derived, immutable views. Editable content stays with its native owner."""
from dataclasses import dataclass

from .core import PaperInkError


@dataclass(frozen=True, slots=True)
class PageObject:
    number: int
    page: int
    kind: str
    rect_mm: tuple[float, float, float, float]
    locked: bool
    font_keys: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Resource:
    id: str
    kind: str
    sha256: str
    source: str
    portability: str
    references: tuple[int, ...]


def page_objects(doc, page):
    """Keep text before drawings. The integer ID namespace spans all pages."""
    for item in doc.fills(page):
        fonts = [item.font_key, *(s["font"] for s in item.runs.values() if "font" in s),
                 *item.fallback_fonts]
        rect = (item.x_mm, item.y_mm, item.width_mm, item.height_mm)
        yield PageObject(int(item.id[5:]), page, "text", rect, item.locked,
                         tuple(dict.fromkeys(k for k in fonts if k is not None)))
    for b in doc.drawings.get(page, []):
        yield PageObject(b["id"], page, b["kind"], (b["x"], b["y"], b["w"], b["h"]), b["locked"])


def resources(doc):
    """Rebuild references from live objects. Do not copy font data or absolute paths."""
    yield Resource("pdf:"+doc.pdf_sha256, "pdf", doc.pdf_sha256, "background",
                   "companion", tuple(range(1, doc.page_count+1)))
    users = {}
    seen = set()
    for p in range(1, doc.page_count+1):
        for obj in page_objects(doc, p):
            if type(obj.number) is not int or not 1 <= obj.number < 2**53-1 or obj.number in seen:
                raise PaperInkError("工程对象编号重复或无效")
            seen.add(obj.number)
            for key in obj.font_keys:
                users.setdefault(key, []).append(obj.number)
    for key, ids in users.items():
        if key not in doc.catalog.fonts:
            raise PaperInkError("工程缺少原字体，请先导入对应的字体文件")
        if key.startswith("local-"):
            origin, digest = "import", key[6:]
        elif key in doc.catalog._members:
            origin, digest = "member", doc.catalog._members[key]["file_sha256"]
        else:
            origin, digest = "catalog", doc.catalog.source_sha256
        yield Resource("font:"+key, "font", digest, origin, "reference", tuple(ids))
