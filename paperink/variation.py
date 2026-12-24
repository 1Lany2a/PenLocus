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
                    bend_pct=100.0):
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
    return bent, trace


def variation_summary(item):
    """Short UI label; describes random ranges, never a manual slant slider."""
    if not item.variation_enabled:
        return "随机手写：关（使用固定字形）"
    return "高矮%d%% · 宽窄%d%% · 倾斜%d%% · 笔间%d%% · 弯曲%d%%" % (
        round(item.variation_height), round(item.variation_width), round(item.variation_rotation),
        round(item.variation_stroke), round(item.variation_bend))
