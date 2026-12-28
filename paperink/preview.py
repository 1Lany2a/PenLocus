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


def composite_pdf_bytes(doc, numbers):
    with pymupdf.open(stream=doc._source_bytes, filetype="pdf") as source, pymupdf.open() as out:
        for number in numbers:
            width, height = doc.page_sizes_mm[number - 1]
            page = out.new_page(width=width * MM, height=height * MM)
            if source[number - 1].get_contents():
                page.show_pdf_page(page.rect, source, number - 1, keep_proportion=False)
            data = ink_pdf_bytes(doc, number, allow_empty=True)
            with pymupdf.open(stream=data, filetype="pdf") as ink:
                if ink[0].get_contents():
                    page.show_pdf_page(page.rect, ink)
        return out.tobytes(garbage=4, deflate=True)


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
