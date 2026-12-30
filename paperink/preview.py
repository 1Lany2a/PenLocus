# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Build ink-only PDFs and optional composites.

Ink-only output always starts with a blank page. Only composite output
reads the original PDF from the document snapshot.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops

from .core import Document, PaperInkError


MM = 72 / 25.4


def ink_pdf_bytes(doc: Document, page_number: int, *, allow_empty=False) -> bytes:
    doc._check_page(page_number)
    paths = doc.preview_paths(page_number)
    invalid = [i for i in doc.fills(page_number) if i.text.strip() and i.layout_state != "valid"]
    if invalid:
        raise PaperInkError("有未通过排版校验的填写块，不导出预览：" + "、".join(i.id for i in invalid))
    if not paths and not allow_empty:
        raise PaperInkError("本页没有可预览的新增笔迹")
    width_mm, height_mm = doc.page_sizes_mm[page_number - 1]
    with pymupdf.open() as out:
        page = out.new_page(width=width_mm * MM, height=height_mm * MM)
        # A blank texture-free sheet: only pen-down paths, not background,
        # printed text, bounding boxes, selection handles, or travel moves.
        for stroke in paths:
            points = [pymupdf.Point(x * MM, y * MM) for x, y in stroke["points_mm"]]
            if len(points) == 1:
                page.draw_circle(points[0], radius=0.135 * MM, color=None, fill=(0.06, 0.12, 0.16))
            else:
                page.draw_polyline(points, color=(0.06, 0.12, 0.16), width=0.43 * MM, lineCap=1, lineJoin=1, overlay=True)
        return out.tobytes(garbage=4, deflate=True)


def _appearance(page):
    # Bound memory even for posters. Only used for pages with annotations.
    scale = min(2, 2048 / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), annots=True)


def _same_appearance(before, after):
    if before.irect != after.irect:
        return False

    def rgb(pix):
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    # Highlight blending can round a channel by one level during bake.
    # Never permit a larger local change, even on a very large page.
    delta = ImageChops.difference(rgb(before), rgb(after))
    if any(high > 1 for _, high in delta.getextrema()):
        return False
    red, green, blue = delta.split()
    changed = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return changed.histogram()[1] * 100 <= before.width * before.height


def _freeze_appearances(source, numbers, original):
    if source.xref_get_key(source.pdf_catalog(), "AcroForm/XFA")[0] != "null":
        raise PaperInkError("不支持动态 XFA 表单，请先将底稿另存为静态 PDF")
    regenerate = source.xref_get_key(source.pdf_catalog(), "AcroForm/NeedAppearances")[1] == "true"
    before = {}
    for n in numbers:
        page = source[n - 1]
        for xref, kind, _ in page.annot_xrefs():
            if kind == pymupdf.PDF_ANNOT_LINK:
                continue
            if kind == pymupdf.PDF_ANNOT_WIDGET and (
                    regenerate or source.xref_get_key(xref, "AP/N")[0] == "null"):
                raise PaperInkError(f"第 {n} 页表单缺少可靠外观，请先将底稿另存为静态 PDF")
            if n not in before:
                before[n] = _appearance(page).digest
    if not before:
        return
    # A live page retains its old annotation cache across bake and can render twice.
    del page
    source.bake(annots=True, widgets=True)
    for n, expected in before.items():
        after = _appearance(source[n - 1])
        if after.digest != expected:
            # Rerender only mismatches. Avoid retaining every page's pixmap.
            with pymupdf.open(stream=original, filetype="pdf") as pristine:
                if not _same_appearance(_appearance(pristine[n - 1]), after):
                    raise PaperInkError(f"第 {n} 页表单或批注外观发生变化，请先将底稿另存为静态 PDF")


def _composite(doc, source, numbers):
    with pymupdf.open() as out:
        for number in numbers:
            width, height = doc.page_sizes_mm[number - 1]
            page = out.new_page(width=width * MM, height=height * MM)
            original = source[number - 1]
            if original.get_contents():
                # Import the unrotated CropBox. PDF /Rotate is clockwise, while
                # show_pdf_page rotates counterclockwise. Ink is already visual.
                rotation = original.rotation
                if rotation:
                    original.set_rotation(0)
                frame = getattr(doc, "fit_frames", {}).get(str(number), (width, height))
                scale = min(width/frame[0], height/frame[1])
                dx, dy = (width-frame[0]*scale)/2, (height-frame[1]*scale)/2
                box = pymupdf.Rect(dx*MM, dy*MM, (width-dx)*MM, (height-dy)*MM)
                page.show_pdf_page(box, source, number - 1, rotate=-rotation, keep_proportion=False)
            data = ink_pdf_bytes(doc, number, allow_empty=True)
            with pymupdf.open(stream=data, filetype="pdf") as ink:
                if ink[0].get_contents():
                    page.show_pdf_page(page.rect, ink)
        return out.tobytes(garbage=4, deflate=True)


def composite_pdf_files(doc, numbers, *, merge):
    # Each selected page is consumed exactly once from a private memory copy.
    with pymupdf.open(stream=doc._source_bytes, filetype="pdf") as source:
        try:
            _freeze_appearances(source, numbers, doc._source_bytes)
        except PaperInkError:
            raise
        except Exception as exc:
            raise PaperInkError("无法保留底稿表单或批注，请先将底稿另存为静态 PDF") from exc
        if merge:
            return {"PenLocus.pdf": _composite(doc, source, numbers)}
        return {f"PenLocus-{n}.pdf": _composite(doc, source, [n]) for n in numbers}


def export_ink_pdf(doc: Document, page_number: int, output_path) -> str:
    destination = Path(output_path).resolve()
    if destination == doc.pdf_path or destination.suffix.lower() != ".pdf":
        raise PaperInkError("预览请导出为新 PDF，不能覆盖原稿")
    payload = ink_pdf_bytes(doc, page_number)
    temp = destination.with_name(".%s.%s.tmp" % (destination.name, os.getpid()))
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise PaperInkError("目标预览 PDF 已存在，未覆盖")
    try:
        with temp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, destination)
    finally:
        if temp.exists():
            temp.unlink()
    return str(destination)
