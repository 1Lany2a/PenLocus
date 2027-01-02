# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Legacy JSON project boundary. Parse once for resource selection and document loading."""
from dataclasses import dataclass
import errno
import json
import os
from pathlib import Path
import re

from .document_model import resources
from .project_rules import prepare_project
from .core import (CALIBRATION_SCHEMA, DRAWING_SCHEMA, PAPER_SCHEMA, SCHEMA, SIMULATION_SCHEMA,
                   STYLED_SCHEMA, SUPPORTED_SCHEMAS, Calibration, Document, FillItem, PaperInkError,
                   digest_bytes)


PROJECT_FIELDS = {"schema", "pdf_filename", "pdf_sha256", "page_count", "page_sizes_mm",
                  "pdf_page_sizes_mm", "current_page", "catalog_sha256", "next_id", "export_options",
                  "fills_by_page", "drawings_by_page", "fit_frames", "suggested_origins", "calibrations"}
DRAWING_FIELDS = {"id", "kind", "x", "y", "w", "h", "locked", "dashed", "paths", "solid_paths",
                  "dash_pitch", "hatch_pitch", "hatch_angle"}


def _known(data, allowed):
    if not isinstance(data, dict) or data.keys() - allowed:
        raise PaperInkError("工程含无法保留的未知字段或对象")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise PaperInkError("工程含重复字段")
    return data


def _invalid_constant(_):
    raise PaperInkError("工程包含无效数字")


def _checked_pdf_basename(name, *, legacy):
    if (not isinstance(name, str) or not name
            or any(c in name for c in "/\\:") or any(ord(c) < 32 for c in name)
            or getattr(os.path, "isreserved", lambda s: False)(name)):
        raise PaperInkError("工程的配套 PDF 文件名无效")
    if name.startswith("."):
        if not legacy or not name.lower().endswith(".pdf"):
            raise PaperInkError("工程的配套 PDF 文件名无效")
        return name
    if Path(name).suffix.lower() != ".pdf":
        raise PaperInkError("工程的配套 PDF 文件名无效")
    return name


def checked_pdf_name(name):
    """New companion references use one visible basename ending in .pdf."""
    return _checked_pdf_basename(name, legacy=False)


def legacy_pdf_name(name):
    """Read-only compatibility for verified historic hidden basenames."""
    return _checked_pdf_basename(name, legacy=True)


def is_legacy_pdf_name(name):
    try:
        legacy_pdf_name(name)
    except PaperInkError:
        return False
    return name.startswith(".")


_FALLBACK_COMPANION_STEM = "companion"


def _visible_companion_stem(target):
    name = target.name
    lower = name.lower()
    for suffix in (".plx", ".paperink"):
        if lower.endswith(suffix):
            stem = name[:-len(suffix)].lstrip(".")
            break
    else:
        stem = target.stem.lstrip(".")
    if not stem.strip(" ."):
        return _FALLBACK_COMPANION_STEM
    try:
        checked_pdf_name(stem + ".pdf")
    except PaperInkError:
        return _FALLBACK_COMPANION_STEM
    return stem


def _fresh_companion(target, reserved=None):
    """Pick an unused visible companion name; exclusive creation still arbitrates races."""
    stem = _visible_companion_stem(target)
    candidate = target.with_name(stem + ".pdf")
    index = 1
    while (reserved is not None and candidate == reserved) or os.path.lexists(candidate):
        suffix = ".source.pdf" if index == 1 else f".source-{index}.pdf"
        candidate = target.with_name(stem + suffix)
        index += 1
    checked_pdf_name(candidate.name)
    return candidate


class _CompanionChanged(PaperInkError):
    pass


@dataclass(frozen=True)
class ProjectSource:
    path: Path
    record: dict
    digest: str

    @property
    def pdf_name(self):
        return legacy_pdf_name(self.record.get("pdf_filename"))

    @property
    def catalog_digest(self):
        return self.record["catalog_sha256"]


def read_project(path):
    path = Path(path).resolve()
    if path.suffix.lower() not in (".plx", ".paperink") or not path.is_file():
        raise PaperInkError("请选择有效的 .plx 工程文件")
    data = path.read_bytes()
    try:
        record = json.loads(data.decode("utf8"), object_pairs_hook=_unique, parse_constant=_invalid_constant)
    except PaperInkError:
        raise
    except (ValueError, RecursionError) as exc:
        raise PaperInkError("工程文件损坏") from exc
    _known(record, PROJECT_FIELDS)
    version = record.get("schema")
    if not isinstance(version, str) or version not in SUPPORTED_SCHEMAS:
        raise PaperInkError("工程文件版本不受支持")
    if not isinstance(record.get("catalog_sha256"), str):
        raise PaperInkError("工程缺少字体资产校验值")
    for field in ("fills_by_page", "drawings_by_page", "fit_frames", "suggested_origins", "calibrations"):
        pages = record.get(field, {})
        if not isinstance(pages, dict) or any(not re.fullmatch(r"[1-9][0-9]{0,8}", k) for k in pages):
            raise PaperInkError("工程页码无效")
    if "drawings_by_page" in record and version != DRAWING_SCHEMA:
        raise PaperInkError("工程版本不支持绘迹")
    return ProjectSource(path, record, digest_bytes(data))


def load_document(source, pdf_path, catalog, cls=Document):
    try:
        return _decode(source, pdf_path, catalog, cls)
    except PaperInkError:
        raise
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError) as exc:
        raise PaperInkError("工程文件损坏") from exc


def _decode(source, pdf_path, catalog, cls):
    project_path, project = source.path, source.record
    if pdf_path is None:
        name = source.pdf_name
        pdf_path = project_path.with_name(name)
        if pdf_path.is_symlink():
            raise PaperInkError("请手动选择真实底稿文件")
    pdf_path = Path(pdf_path).resolve()
    if project_path == pdf_path:
        raise PaperInkError("工程与原稿路径冲突")
    if not pdf_path.is_file():
        raise PaperInkError("底稿 PDF 不存在：%s" % pdf_path.name)
    source_bytes = pdf_path.read_bytes()
    actual = digest_bytes(source_bytes)
    if actual != project.get("pdf_sha256"):
        raise PaperInkError("PDF 版本/内容已变化，禁止套用旧填写位置（工程与 PDF 校验值不同）")
    doc = cls(pdf_path, catalog, source_bytes=source_bytes)
    if type(project.get("page_count")) is not int or project["page_count"] != doc.page_count:
        raise PaperInkError("工程页数与 PDF 不一致，禁止套用")
    doc.fit_frames = doc.checked_frames(project.get("fit_frames", {}))
    recorded_catalog = project.get("catalog_sha256")
    if recorded_catalog != catalog.source_sha256 and recorded_catalog not in catalog.compatible_project_sha256s:
        raise PaperInkError("字体资产版本与工程保存时不同，禁止静默替换字形")
    # Keep the PDF fingerprint and native dimensions independent of the physical sheet.
    if project["schema"] in (PAPER_SCHEMA, SIMULATION_SCHEMA, DRAWING_SCHEMA):
        if project.get("pdf_page_sizes_mm") != doc.pdf_page_sizes_mm:
            raise PaperInkError("原始 PDF 页面尺寸与工程记录不一致")
        doc.page_sizes_mm = doc.checked_sizes(project.get("page_sizes_mm"))
    elif project.get("page_sizes_mm") != doc.page_sizes_mm:
        raise PaperInkError("页面尺寸与工程记录不一致，禁止套用旧版面")
    seen = set()
    for key, records in project.get("fills_by_page", {}).items():
        page = int(key)
        doc._check_page(page)
        if not isinstance(records, list):
            raise PaperInkError("工程填写层结构错误")
        items = []
        for record in records:
            if not isinstance(record, dict):
                raise PaperInkError("工程填写层结构错误")
            item = FillItem.from_dict(record)
            if any(key not in catalog.fonts for key in item.fallback_fonts):
                raise PaperInkError("工程缺少补充字体，请先在字体库导入原字体文件后再打开")
            for font in [item.font_key, *(style.get("font") for style in item.runs.values())]:
                if isinstance(font, str) and font.startswith("local-") and font not in catalog.fonts:
                    raise PaperInkError("工程缺少本地字体，请先在字体库导入原字体文件后再打开")
            if type(item.page_number) is not int or item.page_number != page or item.id in seen:
                raise PaperInkError("工程填写块的页号或标识无效")
            if not re.fullmatch(r"fill-[0-9]{3,16}", item.id) or item.id != f"fill-{int(item.id[5:]):03d}" or not 1 <= int(item.id[5:]) < 2**53-1:
                raise PaperInkError("书写区编号格式无效")
            if item.align not in ("left", "center", "right") or item.layout_state not in ("unplanned", "valid", "overflow", "missing") or item.write_state not in ("unplanned", "need_review", "written_atomic", "partial", "unknown"):
                raise PaperInkError("工程填写块状态无效")
            if project["schema"] in (PAPER_SCHEMA, SIMULATION_SCHEMA, DRAWING_SCHEMA):
                w, h = doc.page_sizes_mm[page - 1]
                if (min(item.x_mm, item.y_mm) < 0 or item.x_mm + item.width_mm > w + .001
                        or item.y_mm + item.height_mm > h + .001):
                    raise PaperInkError("书写区超出纸张范围")
            seen.add(item.id)
            items.append(item)
        doc._fills[page] = items
    for key, point in project.get("suggested_origins", {}).items():
        if not isinstance(point, list) or len(point) != 2:
            raise PaperInkError("建议原点坐标格式错误")
        doc.suggest_origin(int(key), *point)
    if project["schema"] == DRAWING_SCHEMA:
        from .drawing import checked_drawings
        drawings = project.get("drawings_by_page")
        if not isinstance(drawings, dict) or not drawings:
            raise PaperInkError("工程缺少绘迹")
        for key, records in drawings.items():
            page = int(key)
            doc._check_page(page)
            if isinstance(records, list):
                for drawing in records:
                    _known(drawing, DRAWING_FIELDS)
            doc.drawings[page] = checked_drawings(records, doc.page_sizes_mm[page-1], seen,
                                                  precision=12 if key in doc.fit_frames else 3)
    for key, data in project.get("calibrations", {}).items():
        page = int(key)
        doc._check_page(page)
        if not isinstance(data, dict):
            raise PaperInkError("标定记录格式错误")
        if type(data.get("page_number")) is not int or data.get("page_number") != page or data.get("pdf_sha256") != doc.pdf_sha256:
            raise PaperInkError("标定页或底稿版本与工程不一致")
        if data.get("schema") == CALIBRATION_SCHEMA:
            _known(data, {"schema", "page_number", "pdf_sha256", "bounds_mm", "origin_page_mm",
                          "confirmed", "transform", "basis", "legacy_registration"})
        else:
            _known(data, {"schema", "page_number", "pdf_sha256", "bounds_mm", "device",
                          "anchor_page_mm", "pen_work_mm", "x_towards", "y_towards", "confirmed"})
        cal = Calibration.from_dict(data, page_size_mm=doc.page_sizes_mm[page - 1])
        if cal.is_valid and page in doc.suggested_origins:
            raise PaperInkError("同一页不能同时包含建议原点和已确认原点")
        doc.calibrations[page] = cal
    # Older project/4 files have no export options. Their fill records
    # are unchanged; use the same possible defaults as the pure generator
    # (Z3 down, no return). The GUI explicitly offers its return setting
    # for a new export in this window, without migrating the opened file.
    opts = project.get("export_options")
    if "export_options" in project:
        base_options = {"pen_down_mm", "return_to_start"}
        if (not isinstance(opts, dict) or not isinstance(opts.get("pen_down_mm"), (int, float))
                or not isinstance(opts.get("return_to_start"), bool)
                or not base_options <= set(opts) <= base_options | {"dot_dwell_ms", "serpentine"}):
            raise PaperInkError("工程出码设置格式无效")
        try:
            doc.set_export_options(**opts)
        except PaperInkError as exc:
            raise PaperInkError("工程出码设置无效：%s" % exc) from exc
    cursor = project.get("next_id", 1)
    if type(cursor) is not int or not 1 <= cursor < 2**53:
        raise PaperInkError("工程对象编号无效")
    doc.next_id = max(cursor, max((int(i[5:]) for i in seen), default=0) + 1)
    current = project.get("current_page", 1)
    doc._check_page(current)
    prepare_project(doc)
    doc.project_digest = source.digest
    return doc, current


def project_record(doc, current_page: int = 1) -> dict:
    doc._check_page(current_page)
    tuple(resources(doc))  # Validate shared IDs and font references before writing.
    doc._ensure_layout()
    fills = {str(p): [i.to_dict() for i in doc.fills(p)] for p in range(1, doc.page_count + 1)}
    export_options = doc.export_job_options()
    # Keep ordinary files openable by v0.7. With no single-point marking
    # requested there is no extra persisted setting; an enabled choice is
    # always stored explicitly so reopening never turns it off silently.
    if export_options["dot_dwell_ms"] is None:
        del export_options["dot_dwell_ms"]
    schema = STYLED_SCHEMA if any(i.runs or i.paragraphs or i.letter_spacing_mm
                                  for items in doc._fills.values() for i in items) else SCHEMA
    if doc.page_sizes_mm != doc.pdf_page_sizes_mm or any(i.locked for items in doc._fills.values() for i in items):
        schema = PAPER_SCHEMA
    if export_options.get("serpentine") or any(i.simulation or i.fallback_fonts for items in doc._fills.values() for i in items):
        schema = SIMULATION_SCHEMA
    drawings = {}
    for p, items in doc.drawings.items():
        doc._check_page(p)
        for drawing in items:
            _known(drawing, DRAWING_FIELDS)
        if items:
            drawings[str(p)] = items
    if drawings:
        schema = DRAWING_SCHEMA
    return {
        **({"drawings_by_page": drawings} if drawings else {}),
        **({"fit_frames": doc.fit_frames} if getattr(doc, "fit_frames", {}) else {}),
        "schema": schema,
        **({"pdf_page_sizes_mm": doc.pdf_page_sizes_mm} if schema in (PAPER_SCHEMA, SIMULATION_SCHEMA, DRAWING_SCHEMA) else {}),
        "pdf_sha256": doc.pdf_sha256, "page_count": doc.page_count,
        "page_sizes_mm": doc.page_sizes_mm, "current_page": current_page,
        **({"suggested_origins": dict(doc.suggested_origins)} if doc.suggested_origins else {}),
        "fills_by_page": fills, "calibrations": {str(k): v.to_dict() for k, v in doc.calibrations.items()},
        "catalog_sha256": doc.catalog.source_sha256, "next_id": doc.next_id,
        "export_options": export_options,
    }


def encode_project(doc, page, pdf_name, *, compact=False):
    record = project_record(doc, page)
    record["pdf_filename"] = checked_pdf_name(pdf_name)
    text = json.dumps(record, ensure_ascii=False, indent=None if compact else 2, allow_nan=False)
    return (text if compact else text+"\n").encode("utf8")


def _project_cleanup_warnings(items, file_type, target):
    mapped = []
    for item in items:
        if not isinstance(item, dict) or "staging" not in item:
            continue
        mapped.append({
            "kind": item.get("kind", "cleanup"),
            "file_type": file_type,
            "target": target.name,
            "staging": Path(item["staging"]).name,
            "reason": str(item.get("reason", "暂存文件清理失败")),
        })
    return mapped


def _attach_cleanup_warnings(exc, items):
    if not items:
        return
    try:
        exc.cleanup_warnings = [dict(item) for item in items]
    except Exception:
        pass


def _save_failure_detail(exc):
    if isinstance(exc, PaperInkError):
        detail = str(exc).strip()
    elif isinstance(exc, OSError):
        detail = getattr(exc, "strerror", None)
        detail = detail.strip() if isinstance(detail, str) else ""
        if any(sep in detail for sep in ("/", "\\")) or re.search(r"[A-Za-z]:", detail):
            detail = ""
        code = errno.errorcode.get(getattr(exc, "errno", None))
        detail = ("".join(ch for ch in detail if ord(ch) >= 32)[:160] or "写入失败")
        if code:
            detail += f"（{code}）"
    else:
        detail = "写入失败"
    return detail or "写入失败"


def save_document(doc, project_path, pdf_path, current_page, *, create_only=False, expected_digest=None,
                  compact=False, limit=None, exclusive_pdf=False, warnings=None):
    """Publish one project. Only a checked current version can replace an existing file."""
    from .core import _atomic_write

    target = Path(project_path).absolute()
    if target.suffix.lower() not in (".plx", ".paperink"):
        raise PaperInkError("工程文件必须使用 .plx 后缀")
    create_only = create_only or expected_digest is None
    if target.is_symlink() or (create_only and target.exists()):
        raise FileExistsError(target)
    if target == doc.pdf_path:
        raise PaperInkError("工程不能保存为原稿 PDF")
    source = Path(pdf_path).absolute() if pdf_path is not None else target.with_name(doc.pdf_path.name)
    old_companion = doc.pdf_path
    migrated = pdf_path is None and is_legacy_pdf_name(source.name)
    if migrated:
        source = _fresh_companion(target, reserved=old_companion if old_companion.parent == target.parent else None)
    checked_pdf_name(source.name)
    if source.parent.resolve() != target.parent.resolve():
        raise PaperInkError("配套 PDF 必须与工程保存在同一目录")
    if source.is_symlink() or (exclusive_pdf and source.exists()):
        raise FileExistsError(source)
    if not exclusive_pdf and pdf_path is not None and (source == doc.pdf_path or
            (source.exists() and doc.pdf_path.exists() and source.samefile(doc.pdf_path))):
        raise PaperInkError("新副本必须和只读底稿分开")
    create_pdf = migrated or not source.exists()
    if not create_pdf and (not source.is_file() or digest_bytes(source.read_bytes()) != doc.pdf_sha256):
        raise PaperInkError("目标 PDF 已存在且内容不同，未覆盖")
    encoded = encode_project(doc, current_page, source.name, compact=compact)
    if limit is not None and len(encoded) > limit:
        raise PaperInkError("工程超过 160 MB，请拆分")
    collected = []

    def forward(raw, file_type, target):
        mapped = _project_cleanup_warnings(raw, file_type, target)
        collected.extend(mapped)
        if warnings is not None:
            warnings.extend(dict(item) for item in mapped)
        return mapped

    if create_pdf:
        raw_pdf = []
        try:
            _atomic_write(source, doc._source_bytes, create_only=True, warnings=raw_pdf)
        except BaseException as exc:
            forward(raw_pdf, "pdf", source)
            _attach_cleanup_warnings(exc, collected)
            raise
        forward(raw_pdf, "pdf", source)

    def verify_companion():
        if source.is_symlink() or not source.is_file():
            raise _CompanionChanged("配套 PDF 在保存完成前已失效，工程未保存；请另存为新工程并保留现有文件")
        if digest_bytes(source.read_bytes()) != doc.pdf_sha256:
            raise _CompanionChanged("配套 PDF 在保存完成前已发生变化，工程未保存；请另存为新工程并保留外部文件")

    raw_project = []
    try:
        _atomic_write(target, encoded, create_only=create_only,
                      expected_digest=None if create_only else expected_digest, pre_publish=verify_companion,
                      warnings=raw_project)
    except _CompanionChanged as exc:
        forward(raw_project, "plx", target)
        _attach_cleanup_warnings(exc, collected)
        raise
    except (OSError, PaperInkError) as exc:
        forward(raw_project, "plx", target)
        if create_pdf:
            warning_note = f"；另有 {len(collected)} 条暂存清理警告" if collected else ""
            error = PaperInkError(
                f"工程未保存，未删除新建的底稿副本：{source.name}；{_save_failure_detail(exc)}{warning_note}")
            error.original_error = exc
            _attach_cleanup_warnings(error, collected)
            raise error from exc
        _attach_cleanup_warnings(exc, collected)
        raise
    forward(raw_project, "plx", target)
    doc.pdf_path = source
    return digest_bytes(encoded)
