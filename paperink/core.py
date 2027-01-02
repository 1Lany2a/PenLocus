# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Pure document, layout and path model.  No GUI, PDF writes or hardware.

All stored geometry is in PDF-style page millimetres (origin top left, X right,
Y down).  Screen pixels, device origin and firmware steps never enter this
model.  A layout snapshot belongs to one immutable PDF digest and one page.
"""

from __future__ import annotations

import base64
import copy
import errno
import gzip
import hashlib
import json
import math
import os
import re
import stat
import tempfile
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf as fitz

from .variation import corrected_strokes, correction_choices, wrong_glyph, transform_glyph, glyph_stream_seed
from .open_strokes import OPEN_DATA, demo_catalog, read_medians


SCHEMA = "paperink.project/4"
STYLED_SCHEMA = "paperink.project/5"
PAPER_SCHEMA = "paperink.project/6"
SIMULATION_SCHEMA = "paperink.project/7"
DRAWING_SCHEMA = "paperink.project/8"
SUPPORTED_SCHEMAS = {DRAWING_SCHEMA, SIMULATION_SCHEMA, PAPER_SCHEMA, "paperink.project/1", "paperink.project/2", "paperink.project/3", SCHEMA, STYLED_SCHEMA}
CALIBRATION_SCHEMA = "paperink.page-origin/1"
TRANSFORM_IDENTITY = "page_offset_from_aligned_origin"
VARIATION_FIELDS = ("variation_enabled", "variation_seed", "variation_height", "variation_width",
                    "variation_rotation", "variation_stroke", "variation_bend")
VARIATION_STRENGTH_FIELDS = ("variation_height", "variation_width", "variation_rotation", "variation_stroke", "variation_bend")
DEFAULT_VARIATION_STRENGTH = 50.0
# Projects written before variation existed keep their frozen ink and their
# historical fixed-shape editing behaviour.  New blocks use the v0.9 defaults.
LEGACY_VARIATION_DEFAULTS = {"variation_enabled": False, **{key: 100.0 for key in VARIATION_STRENGTH_FIELDS}}


def _normalize_work_bounds(value):
    """Validate an optional operator-declared range; never a hardware query."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"x", "y"} or any(not isinstance(value[k], (list, tuple)) or len(value[k]) != 2 for k in value):
        raise PaperInkError("申报的工作范围需为 x/y 各一组上下限")
    bx = [_finite(value["x"][i], "工作范围 X") for i in (0, 1)]
    by = [_finite(value["y"][i], "工作范围 Y") for i in (0, 1)]
    if bx[0] > bx[1] or by[0] > by[1]:
        raise PaperInkError("工作范围下限不能大于上限")
    if any(abs(v) > 1e6 for v in bx + by):
        raise PaperInkError("工作范围数值过大")
    return {"x": bx, "y": by}
FONTS_DEFAULT = Path(__file__).resolve().parents[1] / "assets" / "original_glyphs.json"
FONTS_EXPANDED_NAME = "glyphs.json"
FONT_COLLECTION_NAME = "collection.json"
FONT_COLLECTION_SCHEMA = "paperink.favorite-font-collection/1"
FONT_MEMBER_SCHEMA = "paperink.favorite-font-member/1"
# Keep only the active handwriting templates in memory. Frozen project layouts
# already carry their own geometry and never need the template again.
FONT_CACHE_LIMIT = 3
POSITION_TOLERANCE_MM = 0.001


def preferred_font_asset(project_root: Path | str | None = None) -> Path:
    """Prefer existing collections, then open data, then samples or line exercises.

    A corrupt installed asset always raises instead of silently changing ink.
    """
    assets = Path(project_root) / "assets" if project_root is not None else FONTS_DEFAULT.parent
    for name in (FONT_COLLECTION_NAME, FONTS_EXPANDED_NAME, OPEN_DATA):
        candidate = assets / name
        if candidate.is_file():
            return candidate
    return FONTS_DEFAULT


def is_spacing(char):
    """Spacing characters affect layout, never font coverage."""
    return char.isspace() or char in ("\u200b", "\ufeff")


class PaperInkError(ValueError):
    """An explicit refusal with a user-readable reason."""


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_obj(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return digest_bytes(raw.encode("utf-8"))


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PaperInkError("%s 必须是有限数值" % name)
    result = float(value)
    if not (-1e7 < result < 1e7):
        raise PaperInkError("%s 超出可用数值范围" % name)
    return result


@contextmanager
def _project_lock(path):
    # OS releases the lock on process exit. Never unlink another writer's lock.
    try:
        if os.name == "nt":
            fd = os.open(str(path) + ".lock", os.O_CREAT | os.O_EXCL | os.O_TEMPORARY | os.O_RDWR)
        else:
            import fcntl
            fd = os.open(path.parent, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError:
                os.close(fd)
                raise
    except (FileExistsError, PermissionError) as exc:
        raise PaperInkError("工程正在保存或目录不可写，请稍后重试") from exc
    try:
        yield
    finally:
        os.close(fd)


def _cleanup_reason(exc):
    code = errno.errorcode.get(getattr(exc, "errno", None))
    detail = getattr(exc, "strerror", None)
    detail = detail.strip() if isinstance(detail, str) else ""
    if detail and not any(sep in detail for sep in ("/", "\\")) and not re.search(r"[A-Za-z]:", detail):
        detail = "".join(ch for ch in detail if ord(ch) >= 32)[:160]
        reason = f"暂存文件清理失败：{detail}"
    else:
        reason = "暂存文件清理失败"
    if code:
        reason += f"（{code}）"
    return reason


def _cleanup_warning(path, temp, exc=None, *, reason=None):
    if reason is None:
        reason = _cleanup_reason(exc)
    return {"kind": "cleanup", "target": path.name, "staging": temp.name, "reason": reason}


def _verify_staged_file(temp, identity, data):
    """Confirm the path still names this writer's regular, unchanged staging file."""
    if identity is None or not stat.S_ISREG(identity.st_mode):
        raise PaperInkError("暂存文件身份无效，未发布")
    try:
        current = os.lstat(temp)
    except OSError as exc:
        raise PaperInkError("暂存文件已失效，未发布") from exc
    if stat.S_ISLNK(current.st_mode) or not stat.S_ISREG(current.st_mode):
        raise PaperInkError("暂存文件类型异常，未发布")
    if not os.path.samestat(identity, current) or current.st_size != len(data):
        raise PaperInkError("暂存文件已发生变化，未发布")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(temp, flags)
    except OSError as exc:
        raise PaperInkError("无法校验暂存文件，未发布") from exc
    try:
        opened = os.fstat(fd)
        if (stat.S_ISLNK(opened.st_mode) or not stat.S_ISREG(opened.st_mode)
                or not os.path.samestat(identity, opened) or opened.st_size != len(data)):
            raise PaperInkError("暂存文件身份不符，未发布")
        chunks = []
        remaining = len(data) + 1
        while remaining > 0:
            chunk = os.read(fd, min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        actual = b"".join(chunks)
        if len(actual) != len(data) or actual != data:
            raise PaperInkError("暂存文件内容已发生变化，未发布")
    except OSError as exc:
        raise PaperInkError("无法校验暂存文件，未发布") from exc
    finally:
        os.close(fd)
    try:
        after = os.lstat(temp)
    except OSError as exc:
        raise PaperInkError("暂存文件已失效，未发布") from exc
    if (stat.S_ISLNK(after.st_mode) or not stat.S_ISREG(after.st_mode)
            or not os.path.samestat(identity, after) or after.st_size != len(data)):
        raise PaperInkError("暂存文件在校验期间发生变化，未发布")


def _target_change_state(path):
    """Return regular-file identity and change metadata, or None if unsafe/missing."""
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return None
    return info


def _same_target_change_state(before, after):
    return (before is not None and after is not None
            and stat.S_ISREG(before.st_mode) and stat.S_ISREG(after.st_mode)
            and os.path.samestat(before, after)
            and before.st_size == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns
            and before.st_ctime_ns == after.st_ctime_ns)


def _verify_expected_target(path, expected_digest):
    before = _target_change_state(path)
    if before is None:
        raise PaperInkError("工程文件已在外部更改，请另存为")
    try:
        actual = digest_bytes(path.read_bytes())
    except FileNotFoundError:
        raise PaperInkError("工程文件已在外部更改，请另存为") from None
    after = _target_change_state(path)
    if not _same_target_change_state(before, after) or actual != expected_digest:
        raise PaperInkError("工程文件已在外部更改，请另存为")
    return after


_CREATE_ONLY_RENAME = os.name == "nt"


def _atomic_write(path: Path, data: bytes, *, create_only=False, expected_digest=None, warnings=None) -> list:
    path = path.absolute() if create_only else path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    cleanup_warnings = []
    owns_temp = True
    pending_error = None
    temp_identity = None

    def record(warning):
        cleanup_warnings.append(warning)
        if warnings is not None:
            warnings.append(dict(warning))
        if pending_error is not None:
            try:
                pending_error.cleanup_warnings = [dict(item) for item in cleanup_warnings]
            except Exception:
                pass

    try:
        try:
            with handle:
                temp_identity = os.fstat(handle.fileno())
                written = handle.write(data)
                if written != len(data):
                    raise OSError("写入长度不足，未发布不完整文件")
                handle.flush()
                os.fsync(handle.fileno())
                temp_identity = os.fstat(handle.fileno())
            if expected_digest is not None:
                # Serialize cooperating writers and check *after* staging the new bytes.
                with _project_lock(path):
                    target_state = _verify_expected_target(path, expected_digest)
                    _verify_staged_file(temp, temp_identity, data)
                    if not _same_target_change_state(target_state, _target_change_state(path)):
                        raise PaperInkError("工程文件已在外部更改，请另存为")
                    os.replace(temp, path)
                    owns_temp = False
            elif not create_only:
                _verify_staged_file(temp, temp_identity, data)
                os.replace(temp, path)
                owns_temp = False
            elif _CREATE_ONLY_RENAME:
                # Windows rename fails if another writer has claimed the destination.
                _verify_staged_file(temp, temp_identity, data)
                os.rename(temp, path)
                owns_temp = False
            else:
                # link publishes a second name; temp still belongs to this writer.
                _verify_staged_file(temp, temp_identity, data)
                os.link(temp, path)
        except BaseException as exc:
            pending_error = exc
            raise
    finally:
        if owns_temp:
            try:
                current = os.lstat(temp)
            except FileNotFoundError:
                current = None
            except Exception as exc:
                record(_cleanup_warning(path, temp, reason="无法检查暂存文件，未删除：" + _cleanup_reason(exc)))
                current = None
            if current is not None:
                if temp_identity is None or not os.path.samestat(temp_identity, current):
                    record(_cleanup_warning(path, temp, reason="暂存文件名已被其他文件占用，未删除非本次写入的文件"))
                else:
                    try:
                        temp.unlink(missing_ok=True)
                    except Exception as exc:
                        record(_cleanup_warning(path, temp, exc))
    return cleanup_warnings


@dataclass(frozen=True)
class Glyph:
    glyph_id: str
    advance_mm: float
    strokes: tuple[tuple[tuple[float, float], ...], ...]  # absolute in the OWN rect, mm
    font_key: str
    char: str
    bounds_mm: tuple[float, float, float, float]


class _LazyVariants(Mapping):
    """Expose one font's character mapping without loading it until needed."""

    def __init__(self, catalog, font_key):
        self._catalog = catalog
        self._font_key = font_key

    def _data(self):
        return self._catalog._member_variants(self._font_key)

    def __getitem__(self, char):
        return self._data()[char]

    def __iter__(self):
        return iter(self._data())

    def __len__(self):
        return self._catalog._members[self._font_key]["declared_count"]

    def __repr__(self):
        return "<font %s: %d characters, load on demand>" % (self._font_key, len(self))


class GlyphCatalog:
    """Load original samples or an authentic multi-font collection.

    Older one-file libraries keep their eager format. A collected library
    reads its manifest for names/counts and checks each gzip member on demand.
    Its compressed members contain actual captured strokes, not system fonts.
    """

    def __init__(self, asset_path: Path | str | None = None):
        path = Path(asset_path or FONTS_DEFAULT)
        if asset_path is None and not path.exists():
            path = preferred_font_asset()
        self.source_path = path.resolve()
        if path == FONTS_DEFAULT and not path.exists():
            raw = demo_catalog()
            self.source_sha256 = digest_obj(raw)
        elif path.name == OPEN_DATA:
            try:
                self.source_sha256, raw = read_medians(path)
            except ValueError as exc:
                raise PaperInkError(str(exc)) from exc
        else:
            data = path.read_bytes()
            self.source_sha256 = digest_bytes(data)
            raw = json.loads(data.decode("utf-8"))
        if raw.get("schema") not in ("paperink.original-glyphs/1", FONT_COLLECTION_SCHEMA):
            raise PaperInkError("字形资源版本不受支持：%s" % self.source_path)
        self.kind = raw.get("kind")
        self.complete_font = bool(raw.get("complete_font", False))
        self.synthetic_fixture = raw.get("__synthetic_test_only") is True
        self.capture_evidence = raw.get("capture_evidence") if isinstance(raw.get("capture_evidence"), dict) else None
        self.compatible_project_sha256s = frozenset()
        self.fonts = {}
        self._members = {}
        self._resident = OrderedDict()
        self._member_chars = {}
        if raw.get("schema") == FONT_COLLECTION_SCHEMA:
            self._init_collection(raw)
            return
        for font in raw.get("fonts", []):
            key = str(font["key"])
            if key in self.fonts:
                raise PaperInkError("字形资源字体键重复：%s" % key)
            self.fonts[key] = self._load_font(key, font)
        if not self.fonts:
            raise PaperInkError("字形资源没有可用字体")

    def _load_font(self, key, font):
        variants = {}
        for char, entries in font.get("variants", {}).items():
            if len(char) != 1:
                raise PaperInkError("字形资源键必须为单字符")
            loaded = []
            for entry in entries:
                strokes = tuple(tuple((_finite(p[0], "x"), _finite(p[1], "y")) for p in s) for s in entry["strokes"])
                if not strokes or any(not s for s in strokes):
                    raise PaperInkError("字形 %s 含空笔画" % entry.get("id"))
                xs = [p[0] for s in strokes for p in s]
                ys = [p[1] for s in strokes for p in s]
                identity = digest_obj({"id": entry["id"], "strokes": strokes, "advance": entry["advance_mm"]})
                loaded.append(Glyph(identity, _finite(entry["advance_mm"], "advance_mm"), strokes, key, char, (min(xs), min(ys), max(xs), max(ys))))
            variants[char] = tuple(loaded)
        name = font.get("name")
        if not isinstance(name, str) or not name.strip():
            raise PaperInkError("字形字体缺少名称：%s" % key)
        return {"name": name, "variants": variants}

    def _init_collection(self, raw):
        """Read only the manifest first; verify and load members explicitly."""
        compatible = raw.get("compatible_project_sha256s", [])
        if not isinstance(compatible, list) or any(not isinstance(s, str) or not re.fullmatch(r"[0-9a-f]{64}", s) for s in compatible):
            raise PaperInkError("字库兼容校验值格式错误")
        self.compatible_project_sha256s = frozenset(compatible)
        entries = raw.get("fonts")
        if not isinstance(entries, list) or not entries:
            raise PaperInkError("字库清单没有可用字体")
        keys = set()
        for member in entries:
            if not isinstance(member, dict):
                raise PaperInkError("字库清单的字体条目无效")
            key = member.get("key")
            name = member.get("name")
            count = member.get("declared_count")
            filename = member.get("file")
            checksum = member.get("file_sha256")
            if not isinstance(key, str) or not re.fullmatch(r"cx_font_id_\d+", key) or key in keys:
                raise PaperInkError("字库清单的字体键无效或重复：%r" % (key,))
            if not isinstance(name, str) or not name.strip() or isinstance(count, bool) or not isinstance(count, int) or count <= 0:
                raise PaperInkError("字库清单的字体名称或字数无效：%s" % key)
            if not isinstance(filename, str) or not filename or Path(filename).is_absolute() or ".." in Path(filename).parts or "\\" in filename:
                raise PaperInkError("字库清单的成员路径无效：%s" % key)
            if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                raise PaperInkError("字库清单的成员校验值无效：%s" % key)
            if isinstance(member.get("file_bytes"), bool) or not isinstance(member.get("file_bytes"), int) or member["file_bytes"] <= 0:
                raise PaperInkError("字库清单的成员大小无效：%s" % key)
            keys.add(key)
            self._members[key] = dict(member)
            self.fonts[key] = {"name": name, "variants": _LazyVariants(self, key)}

    def _member_variants(self, font_key):
        if font_key not in self._members:
            raise PaperInkError("字形字体不存在：%s" % font_key)
        if font_key in self._resident:
            self._resident.move_to_end(font_key)
            return self._resident[font_key]
        font = self._member_font(font_key)
        member = self._members[font_key]
        loaded = self._load_font(font_key, font)
        if len(loaded["variants"]) != member["declared_count"]:
            raise PaperInkError("字库成员字数与清单不符：%s" % member["name"])
        self._resident[font_key] = loaded["variants"]
        while len(self._resident) > FONT_CACHE_LIMIT:
            self._resident.popitem(last=False)
        return loaded["variants"]

    def _member_font(self, font_key):
        member = self._members[font_key]
        member_path = (self.source_path.parent / member["file"]).resolve()
        try:
            member_path.relative_to(self.source_path.parent)
        except ValueError as exc:
            raise PaperInkError("字库成员路径越出资源目录：%s" % font_key) from exc
        if not member_path.is_file():
            raise PaperInkError("字库文件缺失：%s" % member["name"])
        try:
            packed = member_path.read_bytes()
            if len(packed) != member["file_bytes"] or digest_bytes(packed) != member["file_sha256"]:
                raise PaperInkError("字库文件校验失败：%s" % member["name"])
            raw = json.loads(gzip.decompress(packed).decode("utf-8"))
        except PaperInkError:
            raise
        except Exception as exc:
            raise PaperInkError("字库文件无法读取：%s（%s）" % (member["name"], type(exc).__name__)) from exc
        if not isinstance(raw, dict) or raw.get("schema") != FONT_MEMBER_SCHEMA or not isinstance(raw.get("font"), dict):
            raise PaperInkError("字库成员格式不受支持：%s" % member["name"])
        font = raw["font"]
        if font.get("key") != font_key or font.get("name") != member["name"]:
            raise PaperInkError("字库成员身份不符：%s" % member["name"])
        if self.synthetic_fixture != (raw.get("__synthetic_test_only") is True):
            raise PaperInkError("字库成员来源标记不符：%s" % member["name"])
        return font

    def matching_chars(self, key, chars):
        # Index lazy collection members without decoding every stroke or evicting active faces.
        if key in self._members:
            if key not in self._member_chars:
                data = self._resident.get(key)
                if data is None:
                    data = self._member_font(key).get("variants")
                    if (not isinstance(data, dict) or len(data) != self._members[key]["declared_count"]
                            or any(len(char) != 1 or not isinstance(entries, list) or not entries
                                   for char, entries in data.items())):
                        raise PaperInkError("字库成员格式不受支持：%s" % self._members[key]["name"])
                self._member_chars[key] = frozenset(c for c, variants in data.items() if variants)
            return self._member_chars[key].intersection(chars)
        variants = self._font(key)["variants"]
        return {c for c in chars if variants.get(c)}

    def sample_variants(self, key, chars):
        # Browsing the library should not evict fonts in use by the document.
        if key not in self._members or key in self._resident:
            return self._font(key)["variants"]
        font = self._member_font(key)
        data = font["variants"]
        font["variants"] = {c: data[c] for c in dict.fromkeys(chars) if c in data}
        if not font["variants"]:
            font["variants"] = dict(list(data.items())[:7])
        return self._load_font(key, font)["variants"]

    def font_choices(self):
        return [(key, f["name"]) for key, f in self.fonts.items()]

    def coverage(self, font_key: str):
        font = self._font(font_key)
        variants = font["variants"]
        return "".join(sorted(variants))

    def coverage_count(self, font_key: str) -> int:
        if font_key in self._members:
            return self._members[font_key]["declared_count"]
        return len(self._font(font_key)["variants"])

    def coverage_summary(self, font_key: str) -> str:
        """Short label for large inventories; do not paint thousands of characters."""
        font = self._font(font_key)
        count = self.coverage_count(font_key)
        if self.complete_font:
            return "%s · %d 字" % (font["name"], count)
        variants = font["variants"]
        chars = " ".join(sorted(variants))
        return "%s · %d 字：%s" % (font["name"], count, chars)

    def resolve(self, font_key: str, char: str, variant: str | None) -> Glyph | None:
        self._font(font_key)
        variants = self.fonts[font_key]["variants"]
        options = variants.get(char, ())
        if not options:
            return None
        if variant is None:
            return options[0]
        for item in options:
            if item.glyph_id == variant:
                return item
        raise PaperInkError("固定字形变体不存在：%r" % char)

    def _font(self, font_key: str):
        if font_key not in self.fonts:
            raise PaperInkError("字形字体不存在：%s" % font_key)
        return self.fonts[font_key]


class Calibration:
    """Operator confirmation that the real pen is at the printed page origin.

    Version 0.3 chooses a printed feature as the origin. The operator manually
    puts the nib there. Work XY is the displacement from that feature in page
    millimetres: X grows to the right and Y towards the bottom.

    This is NOT a controller-origin write or a hardware query.  If the machine
    uses another origin, axes or rotation, the operator must establish the
    same zero frame in the sending software/controller before drawing.
    """

    def __init__(self, *, page_number: int, pdf_sha256: str, bounds_mm=None, page_size_mm=None):
        self.schema = CALIBRATION_SCHEMA
        self.page_number = page_number
        self.pdf_sha256 = pdf_sha256
        self.bounds_mm = _normalize_work_bounds(bounds_mm)
        self.page_size_mm = tuple(page_size_mm) if page_size_mm is not None else None
        self.origin_page_mm = None
        self.confirmed = False
        self.legacy_registration = None
        self.legacy_mapping = None

    @property
    def is_valid(self) -> bool:
        return (self.confirmed is True and isinstance(self.origin_page_mm, tuple)
                and len(self.origin_page_mm) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in self.origin_page_mm))

    @property
    def anchor_page_mm(self):
        """Compatibility name for the aligned origin (not an offset to add)."""
        return self.origin_page_mm

    def map_point(self, page_x_mm: float, page_y_mm: float) -> tuple[float, float]:
        """Return XY relative to the aligned printed origin; never sends."""
        if not self.is_valid:
            raise PaperInkError("此页尚未确认纸张原点，不能生成书写指令")
        ox, oy = self.origin_page_mm
        return _finite(page_x_mm, "page_x_mm") - ox, _finite(page_y_mm, "page_y_mm") - oy

    def to_dict(self):
        return {
            "schema": CALIBRATION_SCHEMA, "page_number": self.page_number,
            "pdf_sha256": self.pdf_sha256, "bounds_mm": self.bounds_mm,
            "origin_page_mm": list(self.origin_page_mm) if self.origin_page_mm is not None else None,
            "confirmed": self.confirmed,
            "transform": TRANSFORM_IDENTITY,
            "basis": "operator_aligned_printed_feature_right_x_down_y",
            "legacy_registration": self.legacy_registration,
        }

    @classmethod
    def from_dict(cls, data, page_size_mm=None):
        page = int(data["page_number"])
        if not isinstance(data.get("pdf_sha256"), str) or not data["pdf_sha256"]:
            raise PaperInkError("标定记录缺少底稿校验值")
        cal = cls(page_number=page, pdf_sha256=data["pdf_sha256"], bounds_mm=data.get("bounds_mm"), page_size_mm=page_size_mm)
        tag = data.get("schema")
        if tag == CALIBRATION_SCHEMA:
            if not isinstance(data.get("transform"), str) or data["transform"] != TRANSFORM_IDENTITY:
                raise PaperInkError("纸张原点记录的坐标规则不受支持")
            if not isinstance(data.get("confirmed"), bool):
                raise PaperInkError("纸张原点记录缺少确认状态")
            origin = data.get("origin_page_mm")
            if data.get("confirmed") is True:
                if not isinstance(origin, list) or len(origin) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in origin):
                    raise PaperInkError("纸张原点格式错误")
                ox, oy = float(origin[0]), float(origin[1])
                if page_size_mm is not None:
                    w, h = page_size_mm
                    if not (0 <= ox <= w and 0 <= oy <= h):
                        raise PaperInkError("纸张原点不在本页范围内")
                elif not (-1e6 <= ox <= 1e6 and -1e6 <= oy <= 1e6):
                    raise PaperInkError("纸张原点超出范围")
                cal.origin_page_mm = (ox, oy)
                cal.confirmed = True
            elif data.get("confirmed") is False:
                if origin is not None:
                    raise PaperInkError("未确认记录不应带原点")
                history = data.get("legacy_registration")
                if history is not None and (not isinstance(history, str) or len(history) > 1000):
                    raise PaperInkError("旧版登记说明格式错误")
                cal.legacy_registration = history
            else:
                raise PaperInkError("纸张原点确认状态无效")
            return cal
        if tag is None or tag == "paperink.calibration/1":
            # v1 free-text confirmation and v2 manually-transcribed pen
            # coordinates are different frames.  Neither is proof the machine
            # origin is at the paper top-left.  Keep read-only history only.
            cal.legacy_registration = str(data.get("device") or "旧版人工确认登记")[:1000]
            if tag == "paperink.calibration/1":
                anchor, pen = data.get("anchor_page_mm"), data.get("pen_work_mm")
                if isinstance(anchor, list) and len(anchor) == 2:
                    cal.legacy_mapping = {"anchor_page_mm": anchor, "pen_work_mm": pen,
                                          "x_towards": data.get("x_towards"), "y_towards": data.get("y_towards")}
            return cal
        raise PaperInkError("标定记录版本不受支持")


MIN_TEXT_MM = .001
MAX_TEXT_MM = 2000


def validate_styles(text, gap, runs, paragraphs, size, line):
    """Offsets use UTF-16 units, matching textarea selections on Windows."""
    if not all(MIN_TEXT_MM <= _finite(v, "字号或行距") <= MAX_TEXT_MM for v in (size, line)):
        raise PaperInkError("字号或行距不在可用范围")
    if not 0 <= _finite(gap, "字间距") <= MAX_TEXT_MM:
        raise PaperInkError("字间距应在 0–2000 mm 之间")
    if not isinstance(runs, dict) or not isinstance(paragraphs, dict):
        raise PaperInkError("局部格式记录无效")
    if not runs and not paragraphs:
        return
    length = len(text.encode("utf-16-le")) // 2
    for mapping, allowed in ((runs, {"size", "gap", "font"}), (paragraphs, {"align", "line"})):
        for pos, style in mapping.items():
            if not isinstance(pos, str) or not re.fullmatch(r"0|[1-9][0-9]{0,8}", pos) or int(pos) > length:
                raise PaperInkError("局部格式位置无效")
            if not isinstance(style, dict) or not style.keys() <= allowed:
                raise PaperInkError("局部格式内容无效")
            for key, value in style.items():
                if key == "align":
                    if value not in ("left", "center", "right"):
                        raise PaperInkError("段落对齐方式无效")
                elif key == "font":
                    if not isinstance(value, str) or not value:
                        raise PaperInkError("局部字体无效")
                else:
                    lo, hi = (0 if key == "gap" else MIN_TEXT_MM), MAX_TEXT_MM
                    if not lo <= _finite(value, key) <= hi:
                        raise PaperInkError("局部排版参数超出范围")


@dataclass
class FillItem:
    """Editable fill block and its typeset snapshot, scoped to one PDF digest."""

    id: str
    page_number: int
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    text: str = ""
    font_size_mm: float = 6.2
    line_height_mm: float = 8.6
    align: str = "left"
    font_key: str | None = None
    layout_state: str = "unplanned"  # unplanned | valid | overflow | missing
    layout_sha256: str = ""
    layout: dict | None = None
    write_state: str = "unplanned"  # unplanned | need_review | written_atomic | partial | unknown
    # Independent variation. New blocks are randomized by default at half the
    # original observed ranges. Records saved in older projects are explicit
    # (or restored to their historical off state by from_dict).
    variation_enabled: bool = True
    variation_seed: int = 1
    variation_height: float = DEFAULT_VARIATION_STRENGTH
    variation_width: float = DEFAULT_VARIATION_STRENGTH
    variation_rotation: float = DEFAULT_VARIATION_STRENGTH
    variation_stroke: float = DEFAULT_VARIATION_STRENGTH
    variation_bend: float = DEFAULT_VARIATION_STRENGTH
    letter_spacing_mm: float = 0.0
    runs: dict = field(default_factory=dict)
    paragraphs: dict = field(default_factory=dict)
    locked: bool = False
    simulation: dict = field(default_factory=dict)
    fallback_fonts: list[str] = field(default_factory=list)
    # Absent in ordinary files. Version 1 treats non-ASCII spaces as glyphs.
    layout_version: int | None = None

    @staticmethod
    def validate_simulation(settings):
        limits = {"variant_rate": (0, 100), "vertical": (0, 100), "rate": (0, 100), "strength": (0, 100),
                  "pair": (0, 100), "swap": (0, 100), "height": (25, 75), "gap": (0, 5), "stroke_scale": (.001, 1000)}
        if not isinstance(settings, dict) or not settings.keys() <= limits.keys() | {"seed", "correct", "draft_version"}:
            raise PaperInkError("手写模拟参数无效")
        if not isinstance(settings.get("correct", False), bool):
            raise PaperInkError("随机涂改开关无效")
        version = settings.get("draft_version", 3)
        if type(version) is not int or version not in (1, 2, 3):
            raise PaperInkError("随机涂改版本无效")
        seed = settings.get("seed", 71)
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise PaperInkError("随机涂改种子无效")
        for name in settings.keys() & limits.keys():
            low, high = limits[name]
            if not low <= _finite(settings[name], name) <= high:
                raise PaperInkError("手写模拟参数超出范围")

    def spacing(self, char):
        if self.locked and self.layout_version == 1:
            return char in " \t\r\n"
        return is_spacing(char)

    def font_requests(self):
        # Run keys use the UTF-16 offsets exposed by the editor.
        requests = {}
        pos = 0
        for char in self.text:
            if not self.spacing(char):
                key = self.runs.get(str(pos), {}).get("font", self.font_key)
                requests.setdefault(key, set()).add(char)
            pos += 2 if ord(char) > 0xffff else 1
        return requests

    def edit(self, **changes):
        """Changing a block invalidates its frozen geometry, never source PDF."""
        if self.locked:
            raise PaperInkError("书写区已锁定，请先解锁")
        fields = {"fallback_fonts", "simulation", "text", "x_mm", "y_mm", "width_mm", "height_mm", "font_size_mm", "line_height_mm", "align", "font_key", "letter_spacing_mm", "runs", "paragraphs"} | set(VARIATION_FIELDS)
        if not changes.keys() <= fields:
            raise PaperInkError("不支持修改字段：%s" % sorted(changes.keys() - fields))
        checked = dict(changes)
        self.validate_simulation(checked.get("simulation", self.simulation))
        if "text" in changes and changes["text"] != self.text:
            checked.setdefault("runs", {})
            checked.setdefault("paragraphs", {})
        validate_styles(checked.get("text", self.text), checked.get("letter_spacing_mm", self.letter_spacing_mm),
                        checked.get("runs", self.runs), checked.get("paragraphs", self.paragraphs),
                        checked.get("font_size_mm", self.font_size_mm), checked.get("line_height_mm", self.line_height_mm))
        if "variation_enabled" in checked and not isinstance(checked["variation_enabled"], bool):
            raise PaperInkError("手写变化开关必须是明确的勾选状态")
        if "variation_seed" in checked:
            seed = checked["variation_seed"]
            if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 4294967295:
                raise PaperInkError("手写变化种子需为 0–4294967295 的整数")
        for key in ("variation_height", "variation_width", "variation_rotation", "variation_stroke", "variation_bend"):
            if key in checked:
                value = _finite(checked[key], key)
                if not 0 <= value <= 100:
                    raise PaperInkError("随机变化强度须为 0–100%；100% 对应原版实测范围，0% 关闭该层")
                checked[key] = value
        if any(getattr(self, k) != v for k, v in changes.items()) and self.layout_state in ("valid", "overflow", "missing"):
            self.layout_state, self.layout_sha256, self.layout = "unplanned", "", None
            if self.write_state == "written_atomic":
                # Editing after a confirmed write is not silently treated as fresh.
                self.write_state = "unknown"
        for key, value in checked.items():
            if key not in fields:
                raise PaperInkError("不支持修改字段：%s" % key)
            if key == "fallback_fonts":
                if (not isinstance(value, list) or len(value) > 8 or not all(isinstance(k, str) for k in value)
                        or len(set(value)) != len(value)):
                    raise PaperInkError("补充字体列表无效")
                value = value.copy()
            elif key in ("runs", "paragraphs", "simulation"):
                value = copy.deepcopy(value)
            elif key in ("text", "align", "font_key"):
                if value is not None and not isinstance(value, str):
                    raise PaperInkError("%s 必须是字符串" % key)
            elif key not in ("variation_enabled", "variation_seed"):
                value = _finite(value, key)
                if key in ("width_mm", "height_mm", "font_size_mm", "line_height_mm") and value <= 0:
                    raise PaperInkError("%s 必须大于零" % key)
            setattr(self, key, value)
        if self.align not in ("left", "center", "right"):
            self.align = "left"
        return self

    def to_dict(self):
        return {key: getattr(self, key) for key in self.__dataclass_fields__
                if key not in ("runs", "paragraphs", "letter_spacing_mm", "locked", "simulation", "fallback_fonts", "layout_version") or getattr(self, key)}

    @classmethod
    def from_dict(cls, data):
        allowed = set(cls.__dataclass_fields__)
        if set(data) - allowed:
            raise PaperInkError("填写块含未知字段")
        obj = cls(**{key: copy.deepcopy(data[key]) for key in allowed if key in data})
        if (not isinstance(obj.fallback_fonts, list) or len(obj.fallback_fonts) > 8
                or any(not isinstance(k, str) for k in obj.fallback_fonts)
                or len(set(obj.fallback_fonts)) != len(obj.fallback_fonts)):
            raise PaperInkError("补充字体列表无效")
        for key, old_default in LEGACY_VARIATION_DEFAULTS.items():
            if key not in data:
                setattr(obj, key, old_default)
        for attr in ("x_mm", "y_mm", "width_mm", "height_mm", "font_size_mm", "line_height_mm"):
            setattr(obj, attr, _finite(getattr(obj, attr), attr))
        if isinstance(obj.simulation, dict):
            obj.simulation.pop("frequency", None)  # Retired from the initial desktop preview.
        cls.validate_simulation(obj.simulation)
        if "layout_version" in data and (type(obj.layout_version) is not int
                                         or obj.layout_version not in (1, 2) or not obj.locked):
            raise PaperInkError("工程填写块排版版本无效")
        if not isinstance(obj.locked, bool):
            raise PaperInkError("书写区锁定状态无效")
        if not isinstance(obj.variation_enabled, bool):
            raise PaperInkError("工程手写变化开关必须是布尔值")
        seed = obj.variation_seed
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 4294967295:
            raise PaperInkError("工程手写变化种子无效")
        for attr in ("variation_height", "variation_width", "variation_rotation", "variation_stroke", "variation_bend"):
            setattr(obj, attr, _finite(getattr(obj, attr), attr))
            if not 0 <= getattr(obj, attr) <= 100:
                raise PaperInkError("工程手写变化强度须在 0–100%")
        if any(getattr(obj, attr) <= 0 for attr in ("width_mm", "height_mm", "font_size_mm", "line_height_mm")):
            raise PaperInkError("工程填写区的尺寸和排版参数必须大于零")
        if not all(isinstance(getattr(obj, a), str) for a in ("id", "text", "align", "layout_state", "write_state")):
            raise PaperInkError("填写块字段类型错误")
        validate_styles(obj.text, obj.letter_spacing_mm, obj.runs, obj.paragraphs,
                        obj.font_size_mm, obj.line_height_mm)
        return obj


def fit_scale(size, frame):
    return min(size[0]/frame[0], size[1]/frame[1])


def background_box_mm(doc, page_number):
    width, height = doc.page_sizes_mm[page_number - 1]
    frame = getattr(doc, "fit_frames", {}).get(str(page_number))
    if not frame:
        return 0, 0, width, height
    scale = fit_scale((width, height), frame)
    dx, dy = (width - frame[0] * scale) / 2, (height - frame[1] * scale) / 2
    return dx, dy, width - dx, height - dy


class Document:
    """Read-only PDF pages plus editable fill blocks kept outside the PDF."""

    def __init__(self, pdf_path: Path, catalog: GlyphCatalog, *, source_bytes=None):
        self.pdf_path = Path(pdf_path).resolve()
        if source_bytes is None and not self.pdf_path.is_file():
            raise PaperInkError("底稿 PDF 不存在：%s" % self.pdf_path.name)
        # One immutable in-memory source for every render, path export and
        # project save.  The on-disk original is never reopened for writing.
        self._source_bytes = self.pdf_path.read_bytes() if source_bytes is None else source_bytes
        self.pdf_sha256 = digest_bytes(self._source_bytes)
        self.catalog = catalog
        self.page_count = 0
        self.page_sizes_mm = []
        self._read_pdf(readonly=True)
        self.drawings: dict[int, list[dict]] = {}
        self._fills: dict[int, list[FillItem]] = {}
        self.calibrations: dict[int, Calibration] = {}
        self.suggested_origins = {}
        # Variation is deterministic and depends on the glyph/index/settings,
        # never on the block rectangle. Keep recent native-mm shapes so a
        # move or resize does not re-run the random transform for every glyph.
        # This is UI-only acceleration; all page geometry still uses _layout.
        self._native_shape_cache: OrderedDict = OrderedDict()
        self.images: dict[int, bytes] = {}  # keyed by digest; read-only render cache
        self._render_cache: dict[tuple, bytes] = {}
        # Export-only physical parameters. They never change ink geometry or
        # the original PDF, and are not silently written on project load.
        self.export_options = {"pen_down_mm": 3.0, "return_to_start": False, "dot_dwell_ms": None}
        self.next_id = 1

    def _read_pdf(self, readonly: bool):
        # PyMuPDF documents are always edited in RAM, not saved.  Opening the
        # file as bytes also makes it harder to accidentally write it back.
        try:
            pdf = fitz.open(stream=self._source_bytes, filetype="pdf")
        except Exception as exc:
            raise PaperInkError("PDF 无法读取：%s" % exc) from exc
        try:
            if pdf.needs_pass:
                raise PaperInkError("不支持带打开密码的 PDF")
            if pdf.page_count < 1 or pdf.page_count > 1000:
                raise PaperInkError("初版仅支持 1–1000 页的 PDF")
            sizes = []
            for index, page in enumerate(pdf):
                rect = page.rect
                sizes.append([round(rect.width * 25.4 / 72, 6), round(rect.height * 25.4 / 72, 6)])
            self.page_count = pdf.page_count
            self.pdf_page_sizes_mm = sizes
            self.page_sizes_mm = copy.deepcopy(sizes)
        finally:
            pdf.close()

    @staticmethod
    def paper_size(pair, original=None):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise PaperInkError("请提供纸张宽度和高度")
        size = [_finite(value, "纸张尺寸") for value in pair]
        if size != original and (min(size) < 6 or max(size) > 2000):
            raise PaperInkError("纸张宽高须在 6–2000 mm 之间")
        return size

    def checked_frames(self, frames):
        if not isinstance(frames, dict) or any(not isinstance(k, str) or not re.fullmatch(r"[1-9][0-9]{0,8}", k)
                                               or int(k) > self.page_count for k in frames):
            raise PaperInkError("纸张适配记录无效")
        return {k: self.paper_size(size, self.pdf_page_sizes_mm[int(k)-1]) for k, size in frames.items()}

    def checked_sizes(self, sizes):
        if not isinstance(sizes, list) or len(sizes) != self.page_count:
            raise PaperInkError("纸张尺寸与底稿页数不符")
        return [self.paper_size(pair, original) for pair, original in zip(sizes, self.pdf_page_sizes_mm)]

    @classmethod
    def blank(cls, catalog, size=(210, 297)):
        width, height = cls.paper_size(size)
        with fitz.open() as pdf:
            pdf.new_page(width=width * 72 / 25.4, height=height * 72 / 25.4)
            return cls(Path("Untitled.pdf"), catalog, source_bytes=pdf.tobytes())

    @classmethod
    def open_pdf(cls, pdf_path, catalog):
        return cls(Path(pdf_path), catalog)

    def render(self, page_number: int, dpi: int = 110, *, raw=False) -> bytes:
        if page_number is not None:
            self._check_page(page_number)
        if not isinstance(dpi, int) or not 36 <= dpi <= 300:
            raise PaperInkError("渲染 DPI 必须在 36–300 之间")
        width, height = self.page_sizes_mm[page_number - 1]
        box = None if raw else background_box_mm(self, page_number)
        key = (page_number, dpi, self.pdf_sha256, width, height, box)
        if key not in self._render_cache:
            pdf = fitz.open(stream=self._source_bytes, filetype="pdf")
            try:
                page = pdf.load_page(page_number - 1)
                fitted = box and box != (0, 0, width, height)
                if fitted:
                    scale = min(dpi / 25.4, 6000 / max(width, height))
                    pw, ph = math.ceil(width * scale), math.ceil(height * scale)
                    sx, sy = pw / width, ph / height
                    left, top, right, bottom = box
                    # Page.rect already reflects CropBox and clockwise rotation.
                    matrix = fitz.Matrix((right - left) * sx / page.rect.width, 0, 0,
                                         (bottom - top) * sy / page.rect.height, left * sx, top * sy)
                elif [width, height] == self.pdf_page_sizes_mm[page_number - 1]:
                    scale = min(dpi / 72.0, 6000 / max(page.rect.width, page.rect.height))
                    matrix = fitz.Matrix(scale, scale)
                else:
                    scale = min(dpi / 25.4, 6000 / max(width, height))
                    matrix = fitz.Matrix(width * scale / page.rect.width, height * scale / page.rect.height)
                pix = page.get_pixmap(matrix=matrix, alpha=False, colorspace=fitz.csRGB)
                if fitted:
                    sheet = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, pw, ph), False)
                    sheet.clear_with(255)
                    sheet.copy(pix, sheet.irect)
                    pix = sheet
                data = pix.tobytes("png")
                if len(self._render_cache) >= 12:
                    old = self._render_cache.pop(next(iter(self._render_cache)))
                    self.images.pop(digest_bytes(old), None)
                self.images[digest_bytes(data)] = data
                self._render_cache[key] = data
            finally:
                pdf.close()
        return self._render_cache[key]

    def _check_page(self, page_number):
        if isinstance(page_number, bool) or not isinstance(page_number, int) or not 1 <= page_number <= self.page_count:
            raise PaperInkError("页码超出 PDF 范围")

    def fills(self, page_number: int) -> list[FillItem]:
        self._check_page(page_number)
        return self._fills.get(page_number, [])

    def calibration(self, page_number: int) -> Calibration:
        self._check_page(page_number)
        if page_number not in self.calibrations:
            self.calibrations[page_number] = Calibration(page_number=page_number, pdf_sha256=self.pdf_sha256, page_size_mm=self.page_sizes_mm[page_number - 1])
        return self.calibrations[page_number]

    def add_fill(self, page_number: int, x_mm: float, y_mm: float, width_mm: float, height_mm: float, **params) -> FillItem:
        self._check_page(page_number)
        values = {"x_mm": _finite(x_mm, "x_mm"), "y_mm": _finite(y_mm, "y_mm"), "width_mm": _finite(width_mm, "width_mm"), "height_mm": _finite(height_mm, "height_mm")}
        if values["width_mm"] < 1 or values["height_mm"] < 1:
            raise PaperInkError("填写区至少为 1 × 1 毫米")
        page_w, page_h = self.page_sizes_mm[page_number - 1]
        if not (0 <= values["x_mm"] < page_w and 0 <= values["y_mm"] < page_h):
            raise PaperInkError("填写区起点必须在纸张内")
        if values["x_mm"] + values["width_mm"] > page_w + POSITION_TOLERANCE_MM or values["y_mm"] + values["height_mm"] > page_h + POSITION_TOLERANCE_MM:
            raise PaperInkError("填写区超出纸张边界")
        defaults = {"font_key": self.catalog.font_choices()[0][0], "font_size_mm": 6.2, "line_height_mm": 8.6, "align": "left"}
        defaults.update(params)
        FillItem.validate_simulation(defaults.get("simulation", {}))
        validate_styles(defaults.get("text", ""), defaults.get("letter_spacing_mm", 0),
                        defaults.get("runs", {}), defaults.get("paragraphs", {}),
                        defaults["font_size_mm"], defaults["line_height_mm"])
        if defaults["font_key"] not in self.catalog.fonts:
            raise PaperInkError("手写字体不存在：%s" % defaults["font_key"])
        item_id = "fill-%03d" % self.next_id
        self.next_id += 1
        item = FillItem(id=item_id, page_number=page_number, **values, **defaults)
        self._fills.setdefault(page_number, []).append(item)
        return item

    def get_fill(self, fill_id: str) -> FillItem:
        for page_items in self._fills.values():
            for item in page_items:
                if item.id == fill_id:
                    return item
        raise PaperInkError("填写块不存在：%s" % fill_id)

    def update_fill(self, fill_id: str, **changes) -> FillItem:
        item = self.get_fill(fill_id)
        candidate = copy.copy(item)
        candidate.layout = copy.copy(item.layout)
        effective = {k: (v if v is not None else "") for k, v in changes.items()}
        # Validate the whole change on a copy. Nothing is committed unless the
        # typesetter can produce a valid snapshot for the resulting block.
        candidate.edit(**effective)
        candidate.layout = None
        candidate.layout_state = "unplanned"
        candidate.layout_sha256 = ""
        page_w, page_h = self.page_sizes_mm[item.page_number - 1]
        if candidate.width_mm < 1 or candidate.height_mm < 1:
            raise PaperInkError("填写区至少为 1 × 1 毫米")
        if candidate.x_mm < 0 or candidate.y_mm < 0 or candidate.x_mm + candidate.width_mm > page_w + POSITION_TOLERANCE_MM or candidate.y_mm + candidate.height_mm > page_h + POSITION_TOLERANCE_MM:
            raise PaperInkError("填写区必须完整位于纸张内")
        if candidate.align not in ("left", "center", "right"):
            raise PaperInkError("对齐方式无效")
        if any(k not in self.catalog.fonts for k in candidate.fallback_fonts):
            raise PaperInkError("补充字体不可用")
        if candidate.font_key not in self.catalog.fonts:
            raise PaperInkError("手写字体不存在")
        # Commit only the fields that the user changed, preserving object
        # identity for callers holding the block reference.
        if effective.keys() <= {"text"}:
            item.edit(**effective)
        else:
            for key in effective.keys() | {"runs", "paragraphs"}:
                setattr(item, key, getattr(candidate, key))
            item.layout = None
            item.layout_state = "unplanned"
            item.layout_sha256 = ""
            item.write_state = candidate.write_state
        # Only this item was edited; materialise its geometry now. Asking for
        # a full page snapshot here deep-copies every frozen block for no
        # consumer. Public layout()/preview/export still build it as needed.
        self._layout_item(item)
        return item

    def remove_fill(self, fill_id: str) -> None:
        item = self.get_fill(fill_id)
        if item.write_state in ("written_atomic", "partial", "unknown"):
            raise PaperInkError("有已写或未确认结果的填写块不能删除")
        if item.locked:
            raise PaperInkError("书写区已锁定，请先解锁")
        self._fills[item.page_number].remove(item)

    def _empty_snapshot(self):
        return {"schema": "paperink.layout/2", "items": [], "warnings": [], "catalog_sha256": self.catalog.source_sha256}

    def layout(self, page_number: int | None = None) -> dict:
        """Re-typeset only when editing parameters change.

        A valid frozen snapshot is reused by both preview and exported paths.
        Geometry is independent for each page and includes that page's digest.
        """
        self._ensure_layout(page_number)
        return self._snapshot(page_number)

    def restore_locked(self, item, original, lines=None):
        from .project_rules import restore_locked
        return restore_locked(self, item, original, lines)

    def _ensure_layout(self, page_number=None):
        """Prepare ink without copying every point into an unused snapshot."""
        if page_number is not None:
            self._check_page(page_number)
        pages = [page_number] if page_number is not None else self._fills
        for p in pages:
            for item in self.fills(p):
                self._layout_item(item)

    def _layout_item(self, item: FillItem):
        if item.locked:
            from .project_rules import has_locked_layout
            if has_locked_layout(item):
                return
        if item.layout_state in ("valid", "overflow", "missing") and item.layout is not None and item.layout_sha256:
            # Older projects can have a cached false missing-glyph result for spaces.
            stale = item.layout_state == "missing" and any(isinstance(c, str) and is_spacing(c) for c in item.layout.get("missing", []))
            if not stale and digest_obj(item.layout) == item.layout_sha256:
                return
            item.layout = None
            item.layout_state = "unplanned"
        if not item.text.strip():
            item.layout_state, item.layout_sha256, item.layout = "unplanned", "", None
            return
        if item.font_key is None or item.font_key not in self.catalog.fonts:
            item.layout_state, item.layout_sha256 = "missing", ""
            item.layout = {"error": "没有选择可用的手写字体", "missing": sorted(c for c in set(item.text) if not is_spacing(c))}
            return
        problems = self._layout(item)
        item.layout = problems
        item.layout_state = problems["state"]
        item.layout_sha256 = digest_obj(problems)

    def _layout(self, item: FillItem, *, lines=None, legacy=False, em_center=False) -> dict:
        """Typeset once in page mm. Optionally report cursor boxes to the editor."""
        base = item.font_size_mm / 6.85
        left, top, w, h = item.x_mm, item.y_mm, item.width_mm, item.height_mm
        missing, overflow, placements, content = set(), False, [], []
        page_w, page_h = self.page_sizes_mm[item.page_number - 1]
        if item.locked:
            version = item.simulation.get("draft_version")
            legacy = legacy or version == 1
            em_center = em_center or version == 2
        corrections = correction_choices(item, legacy=legacy)
        variant_rate = item.simulation.get("variant_rate", 0)
        previous = {}
        # Group lookups by face so a long mixed paragraph does not churn the two-font cache.
        glyphs = {}
        for key, chars in item.font_requests().items():
            variants = self.catalog._font(key)["variants"]
            for char in chars:
                glyphs[key, char] = variants.get(char)
        unresolved = {pair for pair, options in glyphs.items() if not options}
        for key in item.fallback_fonts:
            if not unresolved:
                break
            variants = self.catalog._font(key)["variants"]
            for pair in tuple(unresolved):
                choices = variants.get(pair[1])
                if choices:
                    glyphs[pair] = choices
                    unresolved.remove(pair)

        def choose_glyph(primary, char, position):
            choices = glyphs[primary, char]
            if not choices:
                return None
            if len(choices) == 1 or not variant_rate:
                return choices[0]
            face = choices[0].font_key
            identity = (face, char)
            last = previous.get(identity)
            index = last or 0
            if last is not None:
                draw = glyph_stream_seed(item.variation_seed, position, char, face, item.id + ":variant")
                if draw % 10000 < variant_rate * 100:
                    index = (last + 1 + (draw // 10000) % (len(choices) - 1)) % len(choices)
            previous[identity] = index
            return choices[index]

        def substitute(glyph, seed):
            face = self.catalog._font(glyph.font_key)
            variants = face["variants"]
            other = wrong_glyph(glyph, variants, seed)
            return (other, glyph.advance_mm) if other else None

        marks = {}
        placed_rows = []
        offset = 0
        limit = w - 1.2 * base + POSITION_TOLERANCE_MM
        for para in item.text.split("\n"):
            fmt = item.paragraphs.get(str(offset), {})
            row, used, start = [], 0.0, offset
            tokens = []
            for ch in para:
                pos = offset
                offset += 2 if ord(ch) > 0xffff else 1
                if ch == "\r":
                    continue
                style = item.runs.get(str(pos), {})
                scale = style.get("size", item.font_size_mm) / 6.85
                spacing = style.get("gap", item.letter_spacing_mm)
                if item.spacing(ch):
                    # Keep full-width paragraph indents and the editor's UTF-16 offsets.
                    if ch in ("\u3000", "\u2003"):
                        advance = 6.85 * scale
                    elif ch in ("\u200b", "\ufeff"):
                        advance = 0
                    else:
                        advance = 1.65 * scale * (2 if ch == "\t" else 1)
                    glyph = None
                else:
                    key = style.get("font", item.font_key)
                    glyph = choose_glyph(key, ch, pos)
                    if glyph is None:
                        missing.add(ch)
                    advance = (glyph.advance_mm if glyph else 6.85) * scale + 0.22 * scale
                tokens.append((ch, pos, glyph, scale, advance, spacing))
            # A draft and its rewrite wrap together. A pair can shrink to one letter.
            index = 0
            while index < len(tokens):
                ch, pos, glyph, scale, advance, spacing = tokens[index]
                if ch in (" ", "\t") and not used:
                    advance = 0
                before = row[-1][-1] if row else 0
                if item.spacing(ch) and ch in ("\u200b", "\ufeff"):
                    # Preserve the caret offset and carry the previous tracking through once.
                    spacing, before, scale = before, 0, 0
                count, shift, total = 1, 0, advance
                if glyph and pos in corrections:
                    pair, strike_seed = corrections[pos]
                    gap = item.simulation.get("gap", .6)
                    if pair and index + 1 < len(tokens):
                        nxt = tokens[index + 1]
                        pair_width = advance + spacing + nxt[4]
                        if nxt[2] and nxt[0].isalnum() and 2 * pair_width + gap <= limit:
                            count, total = 2, pair_width
                    mistakes = [None]
                    if legacy:
                        mistakes = [None] * count
                    elif count == 2:
                        # Swap only the draft, keeping the original layout and rewrite intact.
                        pair_glyphs = (glyph, nxt[2])
                        can_swap = ch != nxt[0] and ch.isalpha() and nxt[0].isalpha()
                        if can_swap and (strike_seed >> 8) % 100 < item.simulation.get("swap", 30):
                            mistakes = [(nxt[2], glyph.advance_mm), (glyph, nxt[2].advance_mm)]
                        else:
                            mistakes = [None, None]
                            first_slot = 0 if strike_seed % 4 else 1
                            for slot in (first_slot, 1 - first_slot):
                                mistakes[slot] = substitute(pair_glyphs[slot], strike_seed + slot)
                                if mistakes[slot]:
                                    break
                            else:
                                count, total, mistakes = 1, advance, [None]
                    elif strike_seed % 2:
                        mistakes[0] = substitute(glyph, strike_seed)
                    if not legacy and count == 1 and not mistakes[0] and not any(
                            a != b for line in glyph.strokes for a, b in zip(line, line[1:])):
                        mistakes[0] = substitute(glyph, strike_seed)
                        if not mistakes[0]:
                            # A dot has no partial path. Keep the original without a false correction.
                            mistakes = []
                    shift = total + gap if mistakes else 0
                    total += shift
                if used and used + before + total > limit and not item.spacing(ch):
                    placed_rows.append((row, used, start, pos, fmt))
                    row, used, start, before = [], 0.0, pos, 0
                if shift:
                    marks[pos] = (count, shift, strike_seed, mistakes)
                row.append((ch, pos, glyph, scale, used + before, advance + shift, spacing))
                if count == 2:
                    c, p, g, s, a, gap = tokens[index + 1]
                    row.append((c, p, g, s, used + before + shift + advance + spacing, a, gap))
                used += before + total
                index += count
            placed_rows.append((row, used, start, offset, fmt))
            offset += 1
        y = top + 0.6 * base
        glyph_index = 0
        for row, advance, start, end, fmt in placed_rows:
            align = fmt.get("align", item.align)
            if align == "center":
                origin = left + (w - advance) / 2
            elif align == "right":
                origin = left + w - advance - 0.6 * base
            else:
                origin = left + 0.6 * base
            if advance > limit:
                overflow = True
            tallest = max((t[3] for t in row if t[3]), default=base)
            if lines is not None:
                lines.append({"a": start, "z": end, "x": origin, "w": advance,
                              "top": y - top, "y": y + tallest * 6.85, "h": tallest * 6.85,
                              "chars": [{"i": i, "x": dx, "w": width}
                                        for _, i, _, _, dx, width, _ in row]})
                if missing:
                    # Report actual unresolved occurrences, including repeated characters.
                    # A run may cover a glyph that another font on this same line lacks.
                    for cell, (char, _, glyph, *_) in zip(lines[-1]["chars"], row, strict=True):
                        if glyph is None and not item.spacing(char):
                            cell["missing"] = True
            if y + 7.9 * tallest > top + h + POSITION_TOLERANCE_MM:
                overflow = True
                content.append({"kind": "unplaced_line", "text": "".join(t[0] for t in row if not item.spacing(t[0]))})
            else:
                pending = None
                for ch, pos, glyph, s, dx, width, spacing in row:
                    if item.spacing(ch):
                        continue
                    x = origin + dx
                    if pos in marks:
                        count, shift, strike_seed, mistakes = marks[pos]
                        x += shift
                        pending = (len(placements), count, shift, strike_seed, mistakes)
                    line_start = y + (tallest - s) * 6.85
                    if glyph is None:
                        content.append({"kind": "missing", "char": ch, "x_mm": round(x, 6), "baseline_mm": round(line_start + s * 6.85, 6)})
                        continue
                    variation = None
                    source = glyph.strokes
                    if item.variation_enabled:
                        shape_key = (item.id, item.variation_seed,
                                     item.variation_height, item.variation_width, item.variation_rotation,
                                     item.variation_stroke, item.variation_bend, item.simulation.get("vertical", 0),
                                     glyph_index, glyph.char, glyph.font_key, glyph.glyph_id)
                        cached = self._native_shape_cache.get(shape_key)
                        if cached is None:
                            varied_source, varied_trace = transform_glyph(
                                glyph.strokes, seed=item.variation_seed, index=glyph_index,
                                char=glyph.char, font_key=glyph.font_key, namespace=item.id,
                                height_pct=item.variation_height, width_pct=item.variation_width,
                                rotation_pct=item.variation_rotation, stroke_pct=item.variation_stroke,
                                bend_pct=item.variation_bend, vertical_pct=item.simulation.get("vertical", 0))
                            varied_trace["glyph_source_id"] = glyph.glyph_id
                            cached = (varied_source, varied_trace)
                            self._native_shape_cache[shape_key] = cached
                            if len(self._native_shape_cache) > 8192:
                                self._native_shape_cache.popitem(last=False)
                        else:
                            self._native_shape_cache.move_to_end(shape_key)
                        source, variation = cached[0], copy.deepcopy(cached[1])
                    strokes = []
                    min_x, min_y, max_x, max_y = float("inf"), float("inf"), float("-inf"), float("-inf")
                    for stroke in source:
                        converted = [[round(x + gx * s, 6), round(line_start + gy * s, 6)] for gx, gy in stroke]
                        strokes.append(converted)
                        xs = [p[0] for p in converted]
                        ys = [p[1] for p in converted]
                        min_x, min_y = min(min_x, *xs), min(min_y, *ys)
                        max_x, max_y = max(max_x, *xs), max(max_y, *ys)
                    inside_paper = min_x >= -POSITION_TOLERANCE_MM and min_y >= -POSITION_TOLERANCE_MM and max_x <= page_w + POSITION_TOLERANCE_MM and max_y <= page_h + POSITION_TOLERANCE_MM
                    inside_block = min_x >= left - POSITION_TOLERANCE_MM and min_y >= top - POSITION_TOLERANCE_MM and max_x <= left + w + POSITION_TOLERANCE_MM and max_y <= top + h + POSITION_TOLERANCE_MM
                    if not inside_paper or not inside_block:
                        overflow = True
                    placement = {
                        "kind": "glyph", "char": glyph.char, "glyph_id": glyph.glyph_id,
                        "font_key": glyph.font_key, "origin_mm": [round(x, 6), round(line_start, 6)],
                        "scale": round(s, 9), "row_top_mm": round(y, 6), "strokes_mm": strokes,
                        "bounds_mm": [round(min_x, 6), round(min_y, 6), round(max_x, 6), round(max_y, 6)],
                        "inside_block": inside_block, "inside_paper": inside_paper,
                    }
                    if variation is not None:
                        placement["variation"] = variation
                    placements.append(placement)
                    if pending and len(placements) == pending[0] + pending[1]:
                        first, count, shift, strike_seed, mistakes = pending
                        group = placements[first:]
                        draft = corrected_strokes(group, shift, strike_seed, item.simulation, mistakes,
                                                  legacy=legacy, em_center=em_center)
                        lead = group[0]
                        lead["correction_count"] = count
                        lead["strokes_mm"] = draft + lead["strokes_mm"]
                        for stroke in draft:
                            for px, py in stroke:
                                valid_page = 0 <= px <= page_w and 0 <= py <= page_h
                                valid_box = left <= px <= left + w and top <= py <= top + h
                                lead["inside_paper"] &= valid_page
                                lead["inside_block"] &= valid_box
                                overflow |= not (valid_page and valid_box)
                                bounds = lead["bounds_mm"]
                                bounds[:] = [min(bounds[0], px), min(bounds[1], py),
                                             max(bounds[2], px), max(bounds[3], py)]
                        pending = None
                    glyph_index += 1
                    content.append({"kind": "glyph", "char": glyph.char, "x_mm": round(x, 6)})
            y += fmt.get("line", item.line_height_mm)
        state = "missing" if missing else ("overflow" if overflow else "valid")
        return {"state": state, "missing": sorted(missing), "overflow": overflow, "placements": placements, "content": content,
                "block_mm": [left, top, w, h], "font_key": item.font_key, "text_sha256": digest_bytes(item.text.encode("utf-8"))}

    def _snapshot(self, page_number: int | None):
        result = self._empty_snapshot()
        pages = [page_number] if page_number is not None else range(1, self.page_count + 1)
        for p in pages:
            items = []
            for item in self.fills(p):
                items.append({"id": item.id, "page_number": p, "layout_state": item.layout_state, "layout_sha256": item.layout_sha256, "layout": copy.deepcopy(item.layout), "write_state": item.write_state})
            result["items"].append({"page_number": p, "pdf_sha256": self.pdf_sha256, "width_mm": self.page_sizes_mm[p - 1][0], "height_mm": self.page_sizes_mm[p - 1][1], "fill_items": items})
        for p in pages:
            for i in self.fills(p):
                if i.layout_state == "missing":
                    result["warnings"].append("%s 第%d页：缺字 %s" % (i.id, p, " ".join(i.layout.get("missing", []))))
                elif i.layout_state == "overflow":
                    result["warnings"].append("%s 第%d页：正文超出可写区" % (i.id, p))
        return result

    def preview_paths(self, page_number: int) -> list[dict]:
        self._check_page(page_number)
        snap = self.layout(page_number)
        return self._pen_down_paths(page_number, snap)

    def set_export_options(self, **changes) -> dict:
        """Validate motion and pen options without sending instructions."""
        from .machine import validate_dot_dwell_ms, validate_pen_down_mm, validate_return_to_start
        if not changes or not changes.keys() <= {"pen_down_mm", "return_to_start", "dot_dwell_ms", "serpentine"}:
            raise PaperInkError("出码选项无效")
        updated = dict(self.export_options)
        if "pen_down_mm" in changes:
            updated["pen_down_mm"] = round(validate_pen_down_mm(changes["pen_down_mm"]), 3)
        if "return_to_start" in changes:
            updated["return_to_start"] = validate_return_to_start(changes["return_to_start"])
        if "dot_dwell_ms" in changes:
            updated["dot_dwell_ms"] = validate_dot_dwell_ms(changes["dot_dwell_ms"])
        if "serpentine" in changes:
            if type(changes["serpentine"]) is not bool:
                raise PaperInkError("弓形书写开关无效")
            if changes["serpentine"]:
                updated["serpentine"] = True
            else:
                updated.pop("serpentine", None)
        self.export_options = updated
        return dict(self.export_options)

    def export_job_options(self) -> dict:
        return dict(self.export_options)

    @staticmethod
    def _ordered_glyphs(items, serpentine):
        groups = []
        for item in items:
            if item["layout_state"] != "valid":
                continue
            glyphs = iter(item["layout"]["placements"])
            for glyph in glyphs:
                if not serpentine:
                    yield item["id"], glyph
                    continue
                # Keep crossed-out copies and rewrites together, including two-letter edits.
                group = [glyph]
                if glyph.get("correction_count") == 2:
                    other = next(glyphs, None)
                    if other is None:
                        raise PaperInkError("涂改排版不完整，请重新排版")
                    group.append(other)
                x, y = glyph["origin_mm"]
                # Use the actual line top even when glyphs of different sizes share a row.
                groups.append((glyph.get("row_top_mm", y), x, item["id"], group))
        # Allow for a small vertical offset between independently drawn boxes.
        rows = []
        line_tops = {}
        for entry in sorted(groups, key=lambda g: g[0]):
            top, _, block, _ = entry
            # A tolerance may align adjacent boxes, never two lines of one box.
            if not rows or top - rows[-1][0][0] > 1 or line_tops.get(block, top) != top:
                rows.append([])
                line_tops.clear()
            line_tops[block] = top
            rows[-1].append(entry)
        for index, row in enumerate(rows):
            for _, _, fill_id, group in sorted(row, key=lambda g: g[1], reverse=bool(index % 2)):
                for glyph in group:
                    yield fill_id, glyph

    def _pen_down_paths(self, page_number: int, snap: dict | None = None, *, serpentine=False) -> list[dict]:
        if snap is None:
            snap = self.layout(page_number)
        paths = []
        for fill_id, glyph in self._ordered_glyphs(snap["items"][0]["fill_items"], serpentine):
            for stroke in glyph["strokes_mm"]:
                paths.append({"fill_id": fill_id, "page_number": page_number,
                              "glyph_id": glyph["glyph_id"], "char": glyph["char"],
                              "pen_down": True, "points_mm": stroke})
        # Drawings retain creation order, independently of text line ordering.
        for item in self.drawings.get(page_number, []):
            key = "drawing-%d" % item["id"]
            for line in item["paths"]:
                paths.append({"fill_id": key, "page_number": page_number,
                              "glyph_id": key, "char": "", "pen_down": True,
                              "points_mm": [[round(item["x"]+x, 3), round(item["y"]+y, 3)] for x, y in line]})
        return paths

    def export_paths(self, page_number: int, review_only: bool = False) -> dict:
        """Export a read-only coordinate plan; never G-code, serial or print.

        Checks are snapshots for review only.  The source rendered by the UI
        is never altered by exporting a plan, and a plan cannot dispatch it.
        """
        self._check_page(page_number)
        snap = self.layout(page_number)
        reasons = self.review_reasons(page_number)
        if reasons:
            state = "blocked"
        elif review_only:
            state = "dry_run"
        else:
            raise PaperInkError("路径导出在离线原型只接受 review_only=True（纯检查，不发送）")
        paths = self._pen_down_paths(page_number, snap) if not reasons else []
        return {"schema": "paperink.pen-plan/1", "status": state, "safety_notice": "仅用于只读校对；此清单止于页面毫米坐标，不上机、不含机器工作坐标或设备命令。",
                "pdf_sha256": self.pdf_sha256, "page_number": page_number, "coordinate_system": "pdf_page_top_left_mm",
                "calibration": self.calibration(page_number).to_dict(), "blockers": reasons,
                "layout": snap, "pen_down_paths": paths}

    def review_reasons(self, page_number: int) -> list[str]:
        reasons = []
        for item in self.fills(page_number):
            if not item.text.strip():
                continue
            if item.layout_state != "valid":
                reasons.append("%s：%s" % (item.id, {"overflow": "正文超出可写区", "missing": "字体缺字", "unplanned": "尚未排版"}.get(item.layout_state, item.layout_state)))
            if item.write_state in ("partial", "unknown", "written_atomic"):
                reasons.append("%s：%s" % (item.id, item.write_state))
        if not self.drawings.get(page_number) and not any(i.text.strip() and i.layout_state == "valid" for i in self.fills(page_number)):
            reasons.append("此页没有可输出的新填写内容")
        if page_number in self.suggested_origins or not self.calibration(page_number).is_valid:
            reasons.append("此页尚未确认纸张原点（请把笔尖对到所选参照点并确认）")
        return reasons

    def set_calibration(self, page_number: int, *, origin_page_mm, pen_at_origin=True, bounds_mm=None) -> Calibration:
        """Record the operator's physical alignment; never move the machine.

        No numeric machine coordinates or axis guesses are requested.  The
        printed feature is the origin, and work XY is its page-relative offset. bounds_mm remains an
        optional operator-declared check, not a hardware capability query.
        """
        self._check_page(page_number)
        if pen_at_origin is not True:
            raise PaperInkError("请先把实际笔尖停在所选印刷参照点，再确认原点")
        if not isinstance(origin_page_mm, (list, tuple)) or len(origin_page_mm) != 2:
            raise PaperInkError("纸张原点需要 X、Y 两个页面毫米坐标")
        ax, ay = _finite(origin_page_mm[0], "纸张原点 X"), _finite(origin_page_mm[1], "纸张原点 Y")
        w, h = self.page_sizes_mm[page_number - 1]
        if not (0 <= ax <= w and 0 <= ay <= h):
            raise PaperInkError("纸张原点必须位于第 %d 页的 PDF 页面内" % page_number)
        bounds = _normalize_work_bounds(bounds_mm)
        self._ensure_layout(page_number)
        cal = Calibration(page_number=page_number, pdf_sha256=self.pdf_sha256, bounds_mm=bounds, page_size_mm=(w, h))
        cal.origin_page_mm = (ax, ay)
        cal.confirmed = True
        if not cal.is_valid:
            raise PaperInkError("标定数据未通过验证")
        self.suggested_origins.pop(page_number, None)
        self.calibrations[page_number] = cal
        return cal

    def work_paths(self, page_number: int) -> list[dict]:
        """The work XY is the paper XY; no numeric offset or axis flip."""
        self._check_page(page_number)
        cal = self.calibration(page_number)
        if page_number in self.suggested_origins or not cal.is_valid:
            raise PaperInkError("此页尚未确认纸张原点，不能生成书写指令")
        converted = []
        for stroke in self.preview_paths(page_number):
            converted.append({
                "fill_id": stroke["fill_id"], "page_number": page_number,
                "glyph_id": stroke["glyph_id"], "char": stroke["char"], "pen_down": True,
                "points_mm": [list(cal.map_point(x, y)) for x, y in stroke["points_mm"]],
            })
        return converted

    def machine_plan(self, page_number: int, *, serpentine=False) -> dict:
        """Return paper-frame coordinates for review; no port is opened."""
        self._check_page(page_number)
        snapshot = self.layout(page_number)
        cal = self.calibration(page_number)
        reasons = self.review_reasons(page_number)
        page_paths = self._pen_down_paths(page_number, snapshot, serpentine=serpentine) if not reasons else []
        work = []
        if not reasons:
            for stroke in page_paths:
                work.append({
                    "fill_id": stroke["fill_id"], "glyph_id": stroke["glyph_id"], "char": stroke["char"],
                    "page_number": page_number, "pen_down": True,
                    "page_points_mm": stroke["points_mm"],
                    "work_points_mm": [list(cal.map_point(x, y)) for x, y in stroke["points_mm"]],
                })
            if cal.bounds_mm is not None:
                lowx, highx = cal.bounds_mm["x"]
                lowy, highy = cal.bounds_mm["y"]
                if (not all(lowx <= p[0] <= highx and lowy <= p[1] <= highy for s in work for p in s["work_points_mm"])) and "超出所申报的笔尖工作范围" not in reasons:
                    reasons.append("超出所申报的笔尖工作范围")
            if reasons:
                work = []
        return {
            "schema": "paperink.work-plan/2", "mode": "offline_coordinate_plan_only", "dispatch_allowed": False,
            "status": "blocked" if reasons else "review_only",
            "notice": "纸张坐标直接作为输出坐标；本对象不含机器指令，也不发送任何数据。",
            "pdf_sha256": self.pdf_sha256, "page_number": page_number,
            "calibration": cal.to_dict(),
            "units": "mm", "frames": {
                "page": "第 %d 页左上为 (0,0)，X 向右，Y 向下，单位 mm。" % page_number,
                "work": "以已对位的纸面参照点为 (0,0)，X 向右、Y 向下。输出点 = 页面坐标 − 所选原点；实际笔尖须先停在该参照点。",
            },
            "transform": {"x": "X = page_x_mm - origin_x_mm", "y": "Y = page_y_mm - origin_y_mm", "scale": 1, "rotation_deg": 0, "origin": "operator_aligned_printed_feature"},
            "scope": {"page_count": 1, "other_pages_included": False, "source_pdf_included": False, "travel_points_included": False},
            "blockers": reasons, "pen_down_strokes": work,
        }

    def clear_calibration(self, page_number: int) -> None:
        self._check_page(page_number)
        self.suggested_origins.pop(page_number, None)
        self.calibrations[page_number] = Calibration(page_number=page_number, pdf_sha256=self.pdf_sha256, page_size_mm=self.page_sizes_mm[page_number - 1])

    def export_work_plan(self, page_number: int) -> dict:
        """Build a detached offline coordinate snapshot for the current page."""
        return self.machine_plan(page_number)

    def suggest_origin(self, page, x, y):
        self._check_page(page)
        w, h = self.page_sizes_mm[page - 1]
        x, y = _finite(x, "X"), _finite(y, "Y")
        if not (0 <= x <= w and 0 <= y <= h):
            raise PaperInkError("建议原点超出纸张范围")
        # Older readers must not mistake a superseded calibration for approval.
        previous = self.calibrations.get(page)
        if previous:
            self.calibrations[page] = Calibration(page_number=page, pdf_sha256=self.pdf_sha256,
                                                  bounds_mm=previous.bounds_mm, page_size_mm=(w, h))
        self.suggested_origins[page] = (x, y)

    def to_project(self, current_page: int = 1) -> dict:
        self._check_page(current_page)
        self._ensure_layout()
        fills = {str(p): [i.to_dict() for i in self._fills.get(p, [])] for p in range(1, self.page_count + 1)}
        export_options = self.export_job_options()
        # Keep ordinary files openable by v0.7. With no single-point marking
        # requested there is no extra persisted setting; an enabled choice is
        # always stored explicitly so reopening never turns it off silently.
        if export_options["dot_dwell_ms"] is None:
            del export_options["dot_dwell_ms"]
        schema = STYLED_SCHEMA if any(i.runs or i.paragraphs or i.letter_spacing_mm
                                      for items in self._fills.values() for i in items) else SCHEMA
        if self.page_sizes_mm != self.pdf_page_sizes_mm or any(i.locked for items in self._fills.values() for i in items):
            schema = PAPER_SCHEMA
        if export_options.get("serpentine") or any(i.simulation or i.fallback_fonts for items in self._fills.values() for i in items):
            schema = SIMULATION_SCHEMA
        drawings = {str(p): copy.deepcopy(items) for p, items in self.drawings.items() if items}
        if drawings:
            schema = DRAWING_SCHEMA
        return {
            **({"drawings_by_page": drawings} if drawings else {}),
            **({"fit_frames": self.fit_frames} if getattr(self, "fit_frames", {}) else {}),
            "schema": schema,
            **({"pdf_page_sizes_mm": copy.deepcopy(self.pdf_page_sizes_mm)} if schema in (PAPER_SCHEMA, SIMULATION_SCHEMA, DRAWING_SCHEMA) else {}),
            "pdf_sha256": self.pdf_sha256, "page_count": self.page_count,
            "page_sizes_mm": copy.deepcopy(self.page_sizes_mm), "current_page": current_page,
            **({"suggested_origins": dict(self.suggested_origins)} if self.suggested_origins else {}),
            "fills_by_page": fills, "calibrations": {str(k): v.to_dict() for k, v in self.calibrations.items()},
            "catalog_sha256": self.catalog.source_sha256, "next_id": self.next_id,
            "export_options": export_options,
        }

    def peek_project(self, path: Path | str) -> dict:
        """Validate equality before the caller decides what to do with a PDF version."""
        path = Path(path).resolve()
        if not path.is_file():
            raise PaperInkError("PDF 文件不存在")
        project = json.loads(Path(path).read_text(encoding="utf-8"))
        actual = digest_bytes(self.pdf_path.read_bytes())
        return {"expected_pdf_sha256": project.get("pdf_sha256"), "actual_pdf_sha256": actual, "matches": project.get("pdf_sha256") == actual, "project_page_count": project.get("page_count"), "actual_page_count": self.page_count}

    def save_project(self, project_path: Path | str, pdf_path: Path | str | None = None,
                     current_page: int = 1, *, create_only=False, expected_digest=None) -> str:
        target = Path(project_path).absolute() if create_only else Path(project_path).resolve()
        if target.suffix.lower() not in (".plx", ".paperink"):
            raise PaperInkError("工程文件必须使用 .plx 后缀")
        if target == self.pdf_path:
            raise PaperInkError("工程不能保存为原稿 PDF")
        # A saved project stores a PDF filename beside it.  An identical PDF
        # already there is reused; never leave it pointing at another folder.
        if pdf_path is None:
            relative = target.with_name(self.pdf_path.name)
            if relative != self.pdf_path and relative.is_file():
                if digest_bytes(relative.read_bytes()) != self.pdf_sha256:
                    raise PaperInkError("工程目录已有同名但内容不同的 PDF，未覆盖；请另选工程名。")
                pdf_path = relative
        created_pdf = None
        data = self.to_project(current_page)
        data["pdf_filename"] = self.pdf_path.name
        if pdf_path is not None:
            source = Path(pdf_path).absolute()
            if source.is_symlink():
                raise FileExistsError(source)
            if source == self.pdf_path or (source.exists() and self.pdf_path.exists() and source.samefile(self.pdf_path)):
                raise PaperInkError("新副本必须和只读底稿分开")
            if source.exists():
                if digest_bytes(source.read_bytes()) != self.pdf_sha256:
                    raise PaperInkError("目标 PDF 已存在且内容不同，未覆盖")
            else:
                created_pdf = source
            data["pdf_filename"] = source.name
        encoded = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
        if created_pdf:
            _atomic_write(created_pdf, self._source_bytes, create_only=True)
        try:
            _atomic_write(target, encoded, create_only=create_only, expected_digest=expected_digest)
        except (OSError, PaperInkError) as exc:
            if created_pdf:
                # A second writer could already reference or have replaced the PDF.
                raise PaperInkError(f"工程未保存，未删除新建的底稿副本：{created_pdf.name}") from exc
            raise
        return digest_bytes(encoded)

    @classmethod
    def load_project(cls, project_path: Path | str, pdf_path: Path | str | None, catalog: GlyphCatalog) -> tuple["Document", int]:
        project_path, = (Path(project_path).resolve(),)
        if project_path.suffix.lower() not in (".plx", ".paperink") or not project_path.is_file():
            raise PaperInkError("请选择有效的 .plx 工程文件")
        try:
            project_bytes = project_path.read_bytes()
            project = json.loads(project_bytes.decode("utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise PaperInkError("工程文件损坏：%s" % exc) from exc
        if project.get("schema") not in SUPPORTED_SCHEMAS:
            raise PaperInkError("工程文件版本不受支持")
        if pdf_path is None:
            name = project.get("pdf_filename", "")
            if not isinstance(name, str) or not name.lower().endswith(".pdf") or any(c in name for c in "/\\:"):
                raise PaperInkError("工程的配套 PDF 文件名无效")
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
        if project.get("page_count") != doc.page_count:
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
                item = FillItem.from_dict(record)
                if any(key not in catalog.fonts for key in item.fallback_fonts):
                    raise PaperInkError("工程缺少补充字体，请先在字体库导入原字体文件后再打开")
                for font in [item.font_key, *(style.get("font") for style in item.runs.values())]:
                    if isinstance(font, str) and font.startswith("local-") and font not in catalog.fonts:
                        raise PaperInkError("工程缺少本地字体，请先在字体库导入原字体文件后再打开")
                if item.page_number != page or item.id in seen or not re.fullmatch(r"fill-\d{3,}", item.id):
                    raise PaperInkError("工程填写块的页号或标识无效")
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
                if not key.isdecimal() or len(key) > 9 or str(int(key)) != key:
                    raise PaperInkError("绘迹页号无效")
                page = int(key)
                doc._check_page(page)
                doc.drawings[page] = checked_drawings(records, doc.page_sizes_mm[page-1], seen,
                                                      precision=12 if key in doc.fit_frames else 3)
        for key, data in project.get("calibrations", {}).items():
            page = int(key)
            doc._check_page(page)
            if not isinstance(data, dict):
                raise PaperInkError("标定记录格式错误")
            if data.get("page_number") != page or data.get("pdf_sha256") != doc.pdf_sha256:
                raise PaperInkError("标定页或底稿版本与工程不一致")
            cal = Calibration.from_dict(data, page_size_mm=doc.page_sizes_mm[page - 1])
            doc.calibrations[page] = cal
        # Older project/4 files have no export options. Their fill records
        # are unchanged; use the same possible defaults as the pure generator
        # (Z3 down, no return). The GUI explicitly offers its return setting
        # for a new export in this window, without migrating the opened file.
        opts = project.get("export_options")
        if opts is not None:
            base_options = {"pen_down_mm", "return_to_start"}
            if (not isinstance(opts, dict) or not isinstance(opts.get("pen_down_mm"), (int, float))
                    or not isinstance(opts.get("return_to_start"), bool)
                    or not base_options <= set(opts) <= base_options | {"dot_dwell_ms", "serpentine"}):
                raise PaperInkError("工程出码设置格式无效")
            try:
                doc.set_export_options(**opts)
            except PaperInkError as exc:
                raise PaperInkError("工程出码设置无效：%s" % exc) from exc
        doc.next_id = max([int(project.get("next_id", 1))] + [int(i.split("-")[1]) + 1 for i in seen])
        current = project.get("current_page", 1)
        doc._check_page(current)
        from .project_rules import verify_locked_items
        verify_locked_items(doc)
        doc._ensure_layout()
        doc.project_digest = digest_bytes(project_bytes)
        return doc, current
