# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Deterministic handwriting variation for PaperInk's frozen stroke samples.

This is an independent implementation inspired by the ranges and layers
observed in the original application.  It does not import or run that
application, and it is not a bit-for-bit reproduction of its TPS solver.

All transforms happen in the glyph's native mm frame (nominal 6.85 mm),
before the single page-placement/scale step in Document._layout.  The result
is frozen inside the layout snapshot; preview, PDF and G-code keep using it.
"""
from __future__ import annotations

import hashlib
import math
import random

# Original runtime ranges established by historical experiments. Values here
# are relative strengths (percent); 100 means the recorded nominal range.
GLOBAL_SCALE_RANGE = (0.96, 1.04)   # separately on X and on Y (height/width)
GLOBAL_ROTATION_DEG = 2.0
STROKE_ROTATION_DEG = 1.0
STROKE_SHIFT_MM = 0.05
# Historical TPS single-run displacement reached roughly 0.512 mm at nominal
# size.  This lower-complexity sinusoidal field is deliberately bounded near
# that magnitude, but is a visual approximation, not the original solver.
BEND_COMPONENT_MM = 0.14


def _round(value):
    return round(float(value), 9)


def _rotate(x, y, cx, cy, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    dx, dy = x - cx, y - cy
    return cx + c * dx - s * dy, cy + s * dx + c * dy


def glyph_stream_seed(seed, index, char, font_key, namespace=""):
    """Stable per-glyph stream: independent of screen, zoom and PDF rendering."""
    material = "%d|%s|%d|%s|%s|paperink.variation/1" % (seed, namespace, index, char, font_key)
    return int.from_bytes(hashlib.sha256(material.encode("utf-8")).digest()[:8], "big")


def transform_glyph(strokes, *, seed, index, char, font_key, namespace="", height_pct=100.0,
                    width_pct=100.0, rotation_pct=100.0, stroke_pct=100.0,
                    bend_pct=100.0, vertical_pct=0.0):
    """Return transformed native-mm strokes and a small reproducible trace.

    Draw order is fixed: one global hand-height/width/lean variation, then
    independent per-stroke size/angle/shift, then a low-frequency smooth bend.
    Strengths are fractions of the original nominal ranges; 0 disables a layer.
    """
    rng = random.Random(glyph_stream_seed(seed, index, char, font_key, namespace))
    a_h, a_w = height_pct / 100.0, width_pct / 100.0
    a_r, a_s, a_b = rotation_pct / 100.0, stroke_pct / 100.0, bend_pct / 100.0
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    if not xs or not ys:
        raise ValueError("glyph has no points")
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0
    half_w = max((max(xs) - min(xs)) / 2.0, 1e-6)
    half_h = max((max(ys) - min(ys)) / 2.0, 1e-6)
    lo, hi = GLOBAL_SCALE_RANGE
    # Height is vertical scale; width is horizontal scale. Keep their signs
    # independent but expose separate strengths so a user can vary only one.
    v_scale = 1.0 + rng.uniform(lo - 1.0, hi - 1.0) * a_h
    u_scale = 1.0 + rng.uniform(lo - 1.0, hi - 1.0) * a_w
    angle = rng.uniform(-GLOBAL_ROTATION_DEG, GLOBAL_ROTATION_DEG) * a_r

    transformed = []
    strokes_trace = []
    for stroke in strokes:
        sx = 1.0 + rng.uniform(lo - 1.0, hi - 1.0) * a_s
        sy = 1.0 + rng.uniform(lo - 1.0, hi - 1.0) * a_s
        sa = rng.uniform(-STROKE_ROTATION_DEG, STROKE_ROTATION_DEG) * a_s
        dx = rng.uniform(-STROKE_SHIFT_MM, STROKE_SHIFT_MM) * a_s
        dy = rng.uniform(-STROKE_SHIFT_MM, STROKE_SHIFT_MM) * a_s
        scx = sum(p[0] for p in stroke) / len(stroke)
        scy = sum(p[1] for p in stroke) / len(stroke)
        out = []
        for x, y in stroke:
            # First: whole-hand shape about the complete glyph's visual centre.
            qx, qy = _rotate((x - cx) * u_scale, (y - cy) * v_scale, 0.0, 0.0, angle)
            qx, qy = qx + cx, qy + cy
            # Then: this stroke's own size/lean about its centre, plus shift.
            lx, ly = (qx - scx) * sx, (qy - scy) * sy
            lx, ly = _rotate(lx, ly, 0.0, 0.0, sa)
            out.append([lx + scx + dx, ly + scy + dy])
        strokes_trace.append({"scale_x": _round(sx), "scale_y": _round(sy),
                              "rotation_deg": _round(sa), "offset_mm": [_round(dx), _round(dy)]})
        transformed.append(out)

    # Smooth low-frequency field, same coefficients for the complete glyph.
    # At strength 100 each axis displacement is bounded by 0.28 mm nominal. It bends relative
    # arrangements smoothly and never adds strokes or random per-point noise.
    amp = BEND_COMPONENT_MM * a_b
    coeffs = [rng.uniform(-1.0, 1.0) for _ in range(4)]
    bent = []
    for stroke in transformed:
        out = []
        for x, y in stroke:
            u = max(-1.0, min(1.0, (x - cx) / half_w))
            v = max(-1.0, min(1.0, (y - cy) / half_h))
            bx = amp * (coeffs[0] * (1.0 - u * v) + coeffs[1] * v)
            by = amp * (coeffs[2] * u + coeffs[3] * u * v)
            out.append([x + bx, y + by])
        bent.append(out)
    trace = {
        "schema": "paperink.glyph-variation/1", "seed": seed, "index": index,
        "stream_seed": glyph_stream_seed(seed, index, char, font_key, namespace),
        "namespace": namespace,
        "char": char, "font_key": font_key,
        "strengths_pct": {"height": _round(height_pct), "width": _round(width_pct),
                          "rotation": _round(rotation_pct), "stroke": _round(stroke_pct), "bend": _round(bend_pct)},
        "global": {"scale_x": _round(u_scale), "scale_y": _round(v_scale), "rotation_deg": _round(angle)},
        "strokes": strokes_trace,
        "bend": {"model": "smooth_sinusoidal_approximation_not_original_tps",
                 "component_bound_mm": _round(amp * 2.0), "coeffs": [_round(c) for c in coeffs]},
    }
    if vertical_pct:
        # Apply one shift per glyph after all other draws to preserve existing seeds.
        offset = rng.uniform(-0.5, 0.5) * vertical_pct / 100
        for stroke in bent:
            for point in stroke:
                point[1] += offset
        trace["global"]["vertical_mm"] = _round(offset)
        trace["strengths_pct"]["vertical"] = vertical_pct
    return bent, trace


def variation_summary(item):
    """Short UI label; describes random ranges, never a manual slant slider."""
    if not item.variation_enabled:
        return "随机手写：关（使用固定字形）"
    return "高矮%d%% · 宽窄%d%% · 倾斜%d%% · 笔间%d%% · 弯曲%d%%" % (
        round(item.variation_height), round(item.variation_width), round(item.variation_rotation),
        round(item.variation_stroke), round(item.variation_bend))


def correction_choices(item, *, legacy=False):
    """Pick stable UTF-16 positions independently of text wrapping or ink variation."""
    settings = item.simulation
    rate = settings.get("rate", 5)
    if not settings.get("correct") or not rate or not settings.get("strength", 50):
        return {}
    letters = []
    offset = 0
    for char in item.text:
        if char.isalnum():
            letters.append(offset)
        offset += 2 if ord(char) > 0xffff else 1
    rng = random.Random(f"strike:{item.id}:{settings.get('seed', 71)}")
    count = math.ceil(len(letters) * rate / 100)
    if not legacy and count > 1 and len(letters) >= 4 * count:
        # Reserve two intervening characters without retries or losing any targets.
        slots = sorted(rng.sample(range(len(letters) - 2 * (count - 1)), count))
        letters = [letters[slot + 2 * i] for i, slot in enumerate(slots)]
    else:
        rng.shuffle(letters)
    return {pos: (rng.random() * 100 < settings.get("pair", 30), rng.getrandbits(32))
            for pos in letters[:count]}


def _crossout(left, right, centers, size, force, seed, unit=1):
    """One continuous gesture, with irregular bends and rounded changes of direction."""
    rng = random.Random(seed)
    passes = 1 + int(force >= .45) + int(force >= .8)
    width = right - left
    amplitude = size * (.048 + .085 * force)
    steps = min(16, max(6, round(width / size * 7)))
    slope = rng.uniform(-.85, .85)
    knots = []
    for sweep in range(passes):
        bow = rng.uniform(-.8, .8)
        lean = slope + rng.uniform(-.65, .65)
        drift = (sweep - (passes - 1) / 2) * .8
        for index in range(steps + 1):
            t = (index + rng.uniform(-.3, .3)) / steps
            if index in (0, steps):
                t = rng.uniform(.02, .09) if not index else rng.uniform(.93, .99)
            if sweep % 2:
                t = 1 - t
            # A broad wrist motion with small uneven deviations, not per-point noise.
            y = drift + lean * (t - .5) + bow * 4 * t * (1 - t) + rng.uniform(-.62, .62)
            knots.append((left + width * t, amplitude * y))

    # Anchor the first contact on the ink center and distribute the bends around it.
    bias = sum(y for _, y in knots[1:]) / (len(knots) - 1)
    knots = [(x, y - bias if i else 0) for i, (x, y) in enumerate(knots)]
    stroke = []

    def add_point(x, offset):
        x = min(right, max(left, x))
        x1, mid = centers[0]
        if len(centers) == 2:
            # Follow both glyphs when adjacent letters use different sizes or fonts.
            x2, other = centers[1]
            t = min(1, max(0, (x - x1) / max(.01 * unit, x2 - x1)))
            mid += (other - mid) * t * t * (3 - 2 * t)
        y = mid + min(.23 * size, max(-.23 * size, offset))
        if not stroke or math.dist(stroke[-1], (x, y)) >= .01 * unit:
            stroke.append([round(x, 6), round(y, 6)])

    # Sample a Catmull-Rom curve through the gesture, keeping its turns in the draft.
    points = [knots[0], *knots, knots[-1]]
    for a, b, c, d in zip(points, points[1:], points[2:], points[3:]):
        for t in (0, .25, .5, .75):
            x, y = (q + .5 * t * (r - p + t * (2*p - 5*q + 4*r - s + t * (3*(q-r) + s-p)))
                    for p, q, r, s in zip(a, b, c, d))
            add_point(x, y)
    add_point(*knots[-1])
    return stroke


# Each group contains visually similar characters, independent of handwriting style.
_LOOKALIKES = {}
for _group in (
    "一二三 十千干于 人入八 大太犬 天夫夭 木本术末未 末未朱 土士王 玉王主 日目白田由甲申 "
    "口囗回 夕久 了子予 刀力 九丸 几凡 牛午 手毛 己已巳 无元 夫失 云去 今令 金全 "
    "千干平 万方 以似 住往 休体 沐林 河何 清请情晴精睛 语悟 吗妈码马 抱泡跑炮 "
    "形彤 见贝 月用 有右石 历厉 庆床 庄压 近进 远运 连车 问间闷 开井升 并开 "
    "道首 时村对 待持诗特 得很 地他池也 风凤 之乏 心必 上止 下卞 水永冰 "
    "暖缓援 读续卖 级极吸及 拔拨 拆折 汉汊 洋样 羊半 美姜 是足 友反 早旱草 "
    "我找 钱线浅践 话活 祖组租 里重理 朋明 章童 常堂 席度 孝考 看着 兔免 "
    "你他 好如她 字学 宁宇 语话 说悦 更吏 故做 世廿 界介 永水 买卖 首自 文义 头买 实买 许计 乎平 目自 向问 "
    "0OQ 1Il 2Z 5S 6G 8B 9g bd pq mn uv ce ao EF HN PR VW"
).split():
    for _char in _group:
        _LOOKALIKES.setdefault(_char, []).extend(c for c in _group if c != _char)


def wrong_glyph(glyph, variants, seed):
    """Only use explicit lookalikes. Connected strokes can mask unrelated shapes."""
    rng = random.Random(seed)
    candidates = list(_LOOKALIKES.get(glyph.char, ()))
    rng.shuffle(candidates)
    for char in candidates:
        forms = variants.get(char)
        if forms:
            candidate = rng.choice(forms)
            if candidate.strokes != glyph.strokes:
                return candidate
    return None


def half_written(strokes, fraction=.5):
    """Stop near the midpoint of the pen-down distance, including single-stroke letters."""
    left = sum(math.dist(a, b) for line in strokes for a, b in zip(line, line[1:])) * fraction
    if not left:
        return strokes[:len(strokes) // 2]
    prefix = []
    for line in strokes:
        path = [line[0]]
        prefix.append(path)
        for a, b in zip(line, line[1:]):
            distance = math.dist(a, b)
            if distance >= left:
                path.append([x + (y - x) * left / distance for x, y in zip(a, b)])
                return prefix
            path.append(b)
            left -= distance
    return prefix


def corrected_strokes(group, shift, seed, settings, mistakes, *, legacy=False, em_center=False):
    """Write a draft, strike it, then keep the original glyphs as the rewrite."""
    force = settings.get("strength", 50) / 100
    draft, centers, heights = [], [], []
    level = (settings.get("height", 50) - 50) / 100
    for glyph, mistake in zip(group, mistakes, strict=True):
        ink = glyph["strokes_mm"]
        if mistake:
            # Fit the candidate into the original advance without stretching its aspect ratio.
            ox, oy = glyph["origin_mm"]
            scale = glyph["scale"]
            other, advance = mistake
            x1, y1, x2, y2 = other.bounds_mm
            factor = scale * min(1, advance / max(.01, x2 - x1), 6.85 / max(.01, y2 - y1))
            dx = ox + (advance * scale - (x1 + x2) * factor) / 2
            # The font's ink can sit well below its em centre. Match the actual
            # rewrite, including its seeded vertical movement and local size.
            _, top, _, bottom = glyph["bounds_mm"]
            center_y = oy + 6.85 * scale / 2 if em_center else (top + bottom) / 2
            dy = center_y - (y1 + y2) * factor / 2
            ink = [[(dx + x * factor, dy + y * factor) for x, y in line] for line in other.strokes]
        elif not legacy and len(group) == 1:
            ink = half_written(ink, random.Random(seed).triangular(.4, .6))
        xs = [x for line in ink for x, _ in line]
        ys = [y for line in ink for _, y in line]
        if not xs:
            return []
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
        if legacy:
            x1, y1, x2, y2 = glyph["bounds_mm"]
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        # The draft is scaled about its own ink bounds, not the font's em square.
        # Keep some adjustment range for flat glyphs such as 一.
        height = max((y2 - y1) * (1 - .09 * force), .3 * glyph["scale"] * 6.85)
        centers.append((cx - shift, cy + level * height))
        heights.append(height)
        for stroke in ink:
            draft.append([[round(cx + (x - cx) * (1 - .05 * force) - shift, 6),
                           round(cy + (y - cy) * (1 - .09 * force), 6)] for x, y in stroke])
    first = group[0]
    # Reach across the reserved cell, leaving the rewrite gap clear.
    left = first["origin_mm"][0] - shift
    right = first["origin_mm"][0] - settings.get("gap", .6)
    draft.append(_crossout(left, right, centers, min(heights), force, seed, settings.get("stroke_scale", 1)))
    return draft
