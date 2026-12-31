# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Local, content-addressed writing fonts. Never register a system font."""

from collections import OrderedDict
from collections.abc import Mapping
import gzip
import io
import os
import json
from pathlib import Path

import pymupdf
from pymupdf import mupdf

from .core import FONTS_DEFAULT, GlyphCatalog, FONT_MEMBER_SCHEMA, PaperInkError, Glyph, digest_bytes, digest_obj
from .open_strokes import EM_MM, decode_medians

LIMIT = 48 * 1024 * 1024
EXTENSIONS = (".ttf", ".otf", ".json", ".gz", ".txt")


class _Contours(mupdf.FzPathWalker2):
    """Flatten curves in the same millimetre space as single-line glyphs."""

    def __init__(self):
        super().__init__()
        self.use_virtual_moveto()
        self.use_virtual_lineto()
        self.use_virtual_curveto()
        self.use_virtual_closepath()
        self.paths = []

    def moveto(self, ctx, x, y):
        self.paths.append([(x, y)])

    def lineto(self, ctx, x, y):
        if self.paths[-1][-1] != (x, y):
            self.paths[-1].append((x, y))

    def curveto(self, ctx, ax, ay, bx, by, x, y):
        ox, oy = self.paths[-1][-1]
        # Bound chord error by the maximum second derivative of the cubic.
        bend = max(abs(a - 2*b + c) for a, b, c in (
            (ox, ax, bx), (ax, bx, x), (oy, ay, by), (ay, by, y)))
        steps = min(32, 1 + int((bend * 60) ** .5))
        for i in range(1, steps + 1):
            t = i / steps
            u = 1 - t
            self.lineto(ctx, u**3*ox + 3*u*u*t*ax + 3*u*t*t*bx + t**3*x,
                        u**3*oy + 3*u*u*t*ay + 3*u*t*t*by + t**3*y)

    def closepath(self, ctx):
        self.lineto(ctx, *self.paths[-1][0])


class _Outlines(Mapping):
    """Materialize only the characters used by the current document."""

    def __init__(self, data, key):
        if data[:4] not in (b"\0\1\0\0", b"true", b"OTTO"):
            raise ValueError
        self.font = pymupdf.Font(fontbuffer=data)
        self.key = key
        self.chars = dict.fromkeys(chr(c) for c in self.font.valid_codepoints()
                                   if 32 < c <= 0x10ffff and not 0xd800 <= c <= 0xdfff)
        self.cache = OrderedDict()
        if not any(self.get(c) for c in list(self.chars)[:128]):
            raise ValueError

    def __len__(self):
        return len(self.chars)

    def __iter__(self):
        return iter(self.chars)

    def __getitem__(self, char):
        if char not in self.chars:
            raise KeyError(char)
        if char not in self.cache:
            self.cache[char] = self._trace(char)
            if len(self.cache) > 1024:
                self.cache.popitem(last=False)
        self.cache.move_to_end(char)
        return self.cache[char]

    def _trace(self, char):
        gid = self.font.has_glyph(ord(char))
        if not gid:
            return ()
        matrix = mupdf.FzMatrix(EM_MM, 0, 0, -EM_MM, 0, EM_MM * .85)
        path = mupdf.fz_outline_glyph(self.font.this, gid, matrix)
        if not path.m_internal or path.fz_path_is_empty():
            return ()
        walker = _Contours()
        # MuPDF passes this exact pointer back to the Python path callbacks.
        mupdf.fz_walk_path(path, walker, walker.m_internal)
        strokes = tuple(tuple((round(x, 6), round(y, 6)) for x, y in line)
                        for line in walker.paths if len(line) > 1)
        if not strokes or sum(map(len, strokes)) > 20000:
            return ()
        xs, ys = zip(*(pt for line in strokes for pt in line))
        advance = self.font.glyph_advance(ord(char)) * EM_MM
        if not (0 <= advance <= 40 and all(-40 <= n <= 40 for n in (*xs, *ys))):
            return ()
        return (Glyph(digest_obj(strokes), advance, strokes, self.key, char,
                      (min(xs), min(ys), max(xs), max(ys))),)


def _decode(catalog, path, data, key):
    ext = path.suffix.lower()
    if ext in (".ttf", ".otf"):
        variants = _Outlines(data, key)
        return dict(name=variants.font.name + " · 轮廓", variants=variants, outline=True)
    if ext == ".txt":
        _, raw = decode_medians(data)
    else:
        if ext == ".gz":
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise PaperInkError("解压后的字体超过 48 MB")
        raw = json.loads(data.decode("utf-8-sig"))
    if raw["schema"] == FONT_MEMBER_SCHEMA:
        font = raw["font"]
    elif raw["schema"] == "paperink.original-glyphs/1" and len(raw["fonts"]) == 1:
        font = raw["fonts"][0]
    else:
        raise PaperInkError("请选择单款域笔笔画字体，暂不支持字库清单")
    if not font["variants"] or any(not entries for entries in font["variants"].values()):
        raise ValueError
    result = catalog._load_font(key, font)
    for entries in result["variants"].values():
        for glyph in entries:
            if (not 0 < glyph.advance_mm <= 40 or max(map(abs, glyph.bounds_mm)) > 40
                    or sum(map(len, glyph.strokes)) > 20000):
                raise ValueError
    return result


class FontLibrary:
    def __init__(self, catalog, directory):
        self.catalog = catalog
        self.directory = Path(directory)
        self.imported = {}
        self.skipped = 0
        try:
            for path in sorted(self.directory.glob("*")):
                if len(path.stem) != 64 or path.suffix not in EXTENSIONS:
                    continue
                try:
                    self.add(path, restore=True)
                except (OSError, PaperInkError):
                    self.skipped += 1
        except OSError:
            self.skipped += 1

    def add(self, path, restore=False):
        ext = path.suffix.lower()
        if ext not in EXTENSIONS or path.is_symlink() or not path.is_file():
            raise PaperInkError("请选择有效的字体文件")
        with path.open("rb") as stream:
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise PaperInkError("单个字体文件不得超过 48 MB")
        digest = digest_bytes(data)
        key = "local-" + digest
        if restore and digest != path.stem:
            raise PaperInkError("本地字体文件已变化")
        if key in self.catalog.fonts or digest == self.catalog.source_sha256 or any(
                m["file_sha256"] == digest for m in self.catalog._members.values()):
            raise PaperInkError("这款字体已在字体库中")
        try:
            face = _decode(self.catalog, path, data, key)
            name = face["name"].strip()
            if not name or not name.isprintable() or len(name) > 100:
                raise ValueError
            name.encode("utf-8")
        except PaperInkError:
            raise
        except Exception as exc:
            raise PaperInkError("字体损坏、格式不受支持或没有可书写的笔画") from exc
        if any(name == face_name for _, face_name in self.catalog.font_choices()):
            name += " · " + digest[:6]
        face["name"] = name
        if not restore:
            self.directory.mkdir(parents=True, exist_ok=True)
            try:
                with (self.directory / (digest + ext)).open("xb") as stream:
                    stream.write(data)
            except FileExistsError as exc:
                raise PaperInkError("本地已有同一字体文件，请重启后检查字体库") from exc
        self.catalog.fonts[key] = self.imported[key] = face
        return key


def sample_strokes(catalog, key, text):
    """Use real plotter geometry, including isolated taps and missing glyphs."""
    face = catalog.fonts[key]
    text = text.strip()
    examples = ("春风又绿江南岸", "山水之间", "PenLocus", "一二三十", "123456")
    variants = catalog.sample_variants(key, text or "".join(examples))
    if not text:
        text = next((s for s in examples
                     if all(variants.get(c) for c in s)), "")
        if not text:
            text = "".join(c for c in list(variants)[:128] if c.isprintable() and variants.get(c))[:7]
    strokes, missing = [], []
    x = 0
    for c in text:
        if c.isspace():
            x += 2
            continue
        options = variants.get(c)
        if not options:
            missing.append(c)
            continue
        glyph = options[0]
        for line in glyph.strokes:
            strokes.append([(a + x, b) for a, b in line])
        x += glyph.advance_mm + .22
    return strokes, dict(width=max(1, x), missing="".join(dict.fromkeys(missing)),
                count=catalog.coverage_count(key), outline=bool(face.get("outline")))

def sample(catalog, key, text):
    strokes, info = sample_strokes(catalog, key, text)
    paths = ["M" + " ".join(f"{x:.3f},{y:.3f}" for x, y in line) for line in strokes if len(line) > 1]
    return dict(path="".join(paths), dots=[line[0] for line in strokes if len(line) == 1], **info)

def font_directory():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "PenLocus" / "fonts"
    return Path.home() / ".local/share/PenLocus/fonts"


def project_catalog(catalog, recorded, library=None):
    """Resolve only known bundled assets, never a font path from the project."""
    from .open_strokes import OPEN_DATA, SHA256
    if recorded == catalog.source_sha256 or recorded in catalog.compatible_project_sha256s:
        return catalog
    path = FONTS_DEFAULT
    if recorded == SHA256:
        path = catalog.source_path.with_name(OPEN_DATA)
        if not path.is_file():
            raise PaperInkError("工程需要文鼎楷体中线，请安装配套的 graphics.txt")
    if path.resolve() == catalog.source_path:
        return catalog
    fallback = GlyphCatalog(path)
    if recorded != fallback.source_sha256:
        return catalog  # Document.load_project reports the mismatch.
    if library:
        fallback.fonts.update(library.imported)
    return fallback


def plan_fallbacks(catalog, item, priority, auto, limit, *, with_menus=False):
    """Use the same font order and coverage rules for desktop, CLI and MCP."""
    keys = list(catalog.fonts)
    item.fallback_fonts = []
    missing = set()
    for key, chars in item.font_requests().items():
        missing.update(chars - catalog.matching_chars(key, chars))
    menus, skipped = [], []
    if not missing:
        return menus, skipped

    # Project choices are part of the layout. The preference only limits new matches.
    coverage = {}
    remaining = missing.copy()
    for key in priority:
        if not remaining:
            break
        coverage[key] = catalog.matching_chars(key, missing)
        if remaining.intersection(coverage[key]):
            item.fallback_fonts.append(key)
            remaining.difference_update(coverage[key])
    if not with_menus and (not remaining or not auto or len(item.fallback_fonts) >= limit):
        return menus, skipped

    # Only optional candidates may fail. Primary, run and requested faces above are strict.
    for key in keys:
        if key in coverage:
            continue
        try:
            coverage[key] = catalog.matching_chars(key, missing)
        except PaperInkError:
            if key not in catalog._members:
                raise
            skipped.append(key)
    slot = 0
    while missing and (slot < len(item.fallback_fonts) or slot < limit):
        available = [key for key in keys
                     if key in coverage and not coverage[key].isdisjoint(missing)]
        if not available:
            break
        if with_menus:
            menus.append(available)
        if slot == len(item.fallback_fonts):
            if not auto:
                break
            best = max(available, key=lambda key: len(coverage[key] & missing))
            item.fallback_fonts.append(best)
        missing.difference_update(coverage[item.fallback_fonts[slot]])
        slot += 1
    return menus, skipped
