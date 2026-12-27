# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Bounded, millimetre-only line geometry. Imported commands never reach the writer."""
from __future__ import annotations

import math
import re

from .core import PaperInkError, _finite

MAX_ITEMS = 5000
MAX_POINTS = 150000
KINDS = ("pen", "polyline", "line", "rect", "ellipse", "triangle", "arrow", "gcode")


def checked_drawings(records, size, seen):
    if not isinstance(records, list) or len(records) > MAX_ITEMS:
        raise PaperInkError("每页最多 5000 道绘制笔迹")
    items = []
    count = originals = 0
    for b in records:
        if not isinstance(b, dict) or b.get("kind") not in KINDS:
            raise PaperInkError("笔迹类型无效")
        key = b.get("id")
        if type(key) is not int or not 1 <= key < 2**53-1 or f"fill-{key:03d}" in seen:
            raise PaperInkError("笔迹编号重复或无效")
        seen.add(f"fill-{key:03d}")
        locked, dashed = b.get("locked", False), b.get("dashed", False)
        if type(locked) is not bool or type(dashed) is not bool:
            raise PaperInkError("笔迹属性无效")
        x, y = (round(_finite(b.get(k), "笔迹位置"), 3) for k in ("x", "y"))
        paths = b.get("paths")
        if not isinstance(paths, list) or not paths:
            raise PaperInkError("笔迹缺少路径")
        lines = []
        w = h = 0
        for path in paths:
            if not isinstance(path, list) or not path:
                raise PaperInkError("笔迹路径为空")
            count += len(path)
            if count > MAX_POINTS:
                raise PaperInkError("每页绘制笔迹最多 15 万个坐标点")
            line = []
            for point in path:
                if not isinstance(point, list) or len(point) != 2:
                    raise PaperInkError("笔迹坐标格式错误")
                u, v = (round(_finite(n, "笔迹坐标"), 3) for n in point)
                if min(x, y, u, v) < 0 or x+u > size[0]+.00051 or y+v > size[1]+.00051:
                    raise PaperInkError("绘制笔迹超出纸张范围")
                if line and line[-1] == [u, v]:
                    raise PaperInkError("笔迹包含重复的相邻点")
                w, h = max(w, u), max(h, v)
                line.append([u, v])
            lines.append(line)
        item = dict(id=key, kind=b["kind"], x=x, y=y, w=w, h=h,
                    locked=locked, dashed=dashed, paths=lines)
        if "solid_paths" in b:
            if not dashed:
                raise PaperInkError("只有虚线可附带实线轨迹")
            source = checked_drawings([dict(id=key, kind=b["kind"], x=x, y=y,
                                            paths=b["solid_paths"])], size, set())[0]
            originals += sum(map(len, source["paths"]))
            if originals > MAX_POINTS or w > source["w"] or h > source["h"]:
                raise PaperInkError("虚线的原始轨迹无效")
            item.update(solid_paths=source["paths"], w=source["w"], h=source["h"])
        items.append(item)
    return items


def drawing_item(key, kind, lines):
    """Convert absolute paper coordinates to local paths without changing pen order."""
    points = [pt for line in lines for pt in line]
    if not points or len(points) > MAX_POINTS:
        raise PaperInkError("请提供 1 至 15 万个绘迹点")
    x, y = map(min, zip(*points))
    right, bottom = map(max, zip(*points))
    return dict(id=key, kind=kind, locked=False, dashed=False, x=x, y=y,
                w=round(right-x, 3), h=round(bottom-y, 3),
                paths=[[[round(u-x, 3), round(v-y, 3)] for u, v in line] for line in lines])


def erase_drawings(items, size, points, radius):
    """Subtract the swept disk from path segments in page millimetres."""
    r = _finite(radius, "橡皮半径")
    if not .1 <= r <= 50 or not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
        raise PaperInkError("橡皮半径须为 0.1 至 50 mm，请提供有效轨迹")
    trail = []
    for p in points:
        if not isinstance(p, list) or len(p) != 2 or not all(
                0 <= _finite(n, "橡皮位置") <= limit+.00051 for n, limit in zip(p, size)):
            raise PaperInkError("橡皮位置超出纸张")
        if not trail or p != trail[-1]:
            trail.append(p)
    # Index capsules by horizontal strips, then reject non-overlapping boxes.
    bins = {}
    budget = 3000000
    for a, b in zip(trail, trail[1:] or trail):
        x, y = a
        u, v = b
        length = math.hypot(u-x, v-y) or 1
        cap = (min(x,u)-r, max(x,u)+r, a, b, (u-x)/length, (v-y)/length, length)
        for k in range(int((min(y,v)-r)//8), int((max(y,v)+r)//8)+1):
            bins.setdefault(k, []).append(cap)
            budget -= 1
            if budget < 0:
                raise PaperInkError("擦除轨迹过长，请分段擦除")

    def cuts(a, b):
        nonlocal budget
        x, y = a
        u, v = b
        dx, dy = u-x, v-y
        norm = dx*dx+dy*dy
        seen = set()
        for k in range(int(min(y,v)//8), int(max(y,v)//8)+1):
            for cap in bins.get(k, ()):
                budget -= 1
                if budget < 0:
                    raise PaperInkError("擦除范围过大，请分段擦除")
                left, right, p, q, ex, ey, length = cap
                if left > max(x,u) or right < min(x,u) or id(cap) in seen:
                    continue
                seen.add(id(cap))
                # Each capsule is a rectangle plus two circular caps.
                for cx, cy in (p,q):
                    h, j = cx-x, cy-y
                    if not norm:
                        if h*h+j*j <= r*r:
                            yield 0, 1
                            return
                        continue
                    disc = r*r*norm-(h*dy-j*dx)**2
                    if disc > 0:
                        center, half = (h*dx+j*dy)/norm, math.sqrt(disc)/norm
                        yield center-half, center+half
                if p == q:
                    continue
                h, j = x-p[0], y-p[1]
                lo, hi = 0, 1
                for start, delta, low, high in (
                        (h*ex+j*ey, dx*ex+dy*ey, 0, length),
                        (j*ex-h*ey, dy*ex-dx*ey, -r, r)):
                    if abs(delta) < 1e-12:
                        if not low <= start <= high:
                            break
                    else:
                        t, s = (low-start)/delta, (high-start)/delta
                        lo, hi = max(lo,min(t,s)), min(hi,max(t,s))
                else:
                    yield lo, hi

    result = []
    for item in items:
        if item["locked"]:
            result.append(item)
            continue
        remaining = []
        changed = False
        for path in item["paths"]:
            line = [[round(item["x"]+x,3), round(item["y"]+y,3)] for x,y in path]
            part = []
            for a,b in zip(line,line[1:] or line):
                def at(t):
                    return [round(x+t*(y-x),3) for x,y in zip(a,b)]
                start = 0
                for low,high in sorted(cuts(a,b)):
                    if min(1,high) <= max(start,low):
                        continue
                    changed = True
                    if low > start and at(start) != at(low):
                        if not part:
                            part.append(at(start))
                        part.append(at(low))
                    if part:
                        remaining.append(part)
                        part = []
                    start = min(1,high)
                    if start == 1:
                        break
                if start < 1:
                    if not part:
                        part.append(at(start))
                    if part[-1] != b:
                        part.append(b)
                    elif len(line)>1 and len(part)==1:
                        part = []
            if part:
                remaining.append(part)
        if not changed:
            result.append(item)
        elif remaining:
            result.append(drawing_item(item["id"], "pen", remaining))
    return checked_drawings(result, size, set())


def dashed_paths(lines, limit):
    """Three millimetres down, two up, preserving corners across segment boundaries."""
    out = []
    for line in lines:
        if len(line) == 1:
            out.append(line)
            limit -= 1
            continue
        on, left, current = True, 3., [line[0]]
        for (x, y), (u, v) in zip(line, line[1:]):
            dx, dy = u-x, v-y
            length = math.hypot(dx, dy)
            t = 0.
            while t < length - 1e-8:
                step = min(left, length-t)
                t += step
                left -= step
                point = [round(x+dx*t/length, 3), round(y+dy*t/length, 3)]
                if on and point != current[-1]:
                    current.append(point)
                if left < 1e-8:
                    if on and len(current) > 1:
                        out.append(current)
                        limit -= len(current)
                    current = [point]
                    on = not on
                    left = 3. if on else 2.
                if limit < 0:
                    raise PaperInkError("虚线分段后超过 15 万个坐标点")
        if on and len(current) > 1:
            out.append(current)
            limit -= len(current)
    return out


def transform_drawings(items, size, effect):
    """Transform around the common centre. Reject the entire edit on failure."""
    if not items or any(b["locked"] for b in items):
        raise PaperInkError("请选择未锁定的绘迹")
    turns = {"left": lambda x, y: (y, -x), "right": lambda x, y: (-y, x),
             "flip_x": lambda x, y: (-x, y), "flip_y": lambda x, y: (x, -y)}
    if effect not in (*turns, "dash", "solid"):
        raise PaperInkError("未知绘迹效果")
    cx = (min(b["x"] for b in items) + max(b["x"]+b["w"] for b in items))/2
    cy = (min(b["y"] for b in items) + max(b["y"]+b["h"] for b in items))/2
    result, remaining = [], MAX_POINTS
    for old in items:
        b = old.copy()
        if effect in turns:
            turn = turns[effect]
            corners = [turn(x, y) for x in (0, b["w"]) for y in (0, b["h"])]
            ox, oy = map(min, zip(*corners))
            dx, dy = turn(b["x"]-cx, b["y"]-cy)
            b.update(x=round(cx+dx+ox, 3), y=round(cy+dy+oy, 3))
            for key in ("paths", "solid_paths"):
                if key in b:
                    b[key] = [[[round(u-ox, 3), round(v-oy, 3)] for u, v in
                               (turn(x, y) for x, y in line)] for line in b[key]]
        elif effect == "dash" and not b["dashed"]:
            b["solid_paths"] = b["paths"]
            b["paths"] = dashed_paths(b["paths"], remaining)
            b["dashed"] = True
        elif effect == "solid" and b["dashed"]:
            if "solid_paths" not in b:
                raise PaperInkError("旧版虚线没有保留完整轨迹，无法还原实线")
            b["paths"] = b.pop("solid_paths")
            b["dashed"] = False
        remaining -= sum(map(len, b["paths"]))
        result.append(b)
    return checked_drawings(result, size, set())


_WORD = re.compile(r"([A-Z])\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))")


def read_strokes(path):
    """Read linear XY in mm, relative to the file's initial position (0, 0)."""
    if path.stat().st_size > 12 * 1024 * 1024:
        raise PaperInkError("G-code 文件超过 12 MB，请先拆分")
    try:
        text = path.read_text("utf-8-sig")
    except UnicodeError as exc:
        raise PaperInkError("请使用 UTF-8 或 ASCII 编码的 G-code") from exc
    moves = []
    has_z = False
    absolute, motion = True, None
    for n, raw in enumerate(text.splitlines(), 1):
        if len(raw) > 2048 or n > 300000:
            raise PaperInkError("G-code 行过长或行数过多")
        line = re.sub(r"\([^()]*\)", "", raw.partition(";")[0]).upper().strip()
        if not line or line == "%":
            continue
        error = f"第 {n} 行不是支持的直线指令，请使用毫米制 G0/G1 和独立的 Z 抬落笔"
        if _WORD.sub("", line).strip():
            raise PaperInkError(error)
        fields, codes = {}, set()
        for key, token in _WORD.findall(line):
            if len(token) > 20:
                raise PaperInkError(error)
            value = _finite(float(token), "G-code 参数")
            if key == "G" and value in (0, 1, 4, 21, 90, 91):
                if value in codes:
                    raise PaperInkError(error)
                codes.add(value)
            elif key in "XYZFPNM" and key not in fields:
                fields[key] = value
            else:
                raise PaperInkError(error)
        if "M" in fields:
            if fields["M"] not in (2, 30) or codes or fields.keys()-{"M", "N"}:
                raise PaperInkError(error)
            break
        if {90, 91} <= codes or {0, 1} <= codes or ("P" in fields) != (4 in codes):
            raise PaperInkError(error)
        if 90 in codes or 91 in codes:
            absolute = 90 in codes
        if 0 in codes or 1 in codes:
            motion = int(1 in codes)
        xy = bool(fields.keys() & {"X", "Y"})
        z = "Z" in fields
        if 4 in codes:
            if xy or z or codes != {4}:
                raise PaperInkError(error)
            continue
        if not (xy or z):
            continue
        if (xy and z) or motion is None:
            raise PaperInkError(error)
        has_z |= z
        moves.append((n, motion, absolute, fields))
    x = y = z = 0
    strokes, active = [], None
    count = 0
    for n, motion, absolute, fields in moves:
        def target(axis, old):
            if axis not in fields:
                return old
            return round(_finite(fields[axis] + (0 if absolute else old), "轨迹位置"), 3)

        if "Z" in fields:
            z = target("Z", z)
            if z < 0:
                raise PaperInkError(f"第 {n} 行的 Z 为负，仅支持 Z0 抬笔、正 Z 落笔")
            if not z:
                active = None
            elif active is None:
                active = [[x, y]]
                strokes.append(active)
                count += 1
        else:
            a, b = target("X", x), target("Y", y)
            if motion == 0:
                if z:
                    raise PaperInkError(f"第 {n} 行在落笔时快速移动，无法判断笔迹")
                active = None
            elif (z or not has_z) and (a, b) != (x, y):
                if active is None:
                    active = [[x, y]]
                    strokes.append(active)
                    count += 1
                active.append([a, b])
                count += 1
            x, y = a, b
        if len(strokes) > MAX_ITEMS or count > MAX_POINTS:
            raise PaperInkError("轨迹超过 5000 笔或 15 万点，请先拆分")
    if not strokes:
        raise PaperInkError("文件中没有可导入的落笔轨迹")
    return strokes
