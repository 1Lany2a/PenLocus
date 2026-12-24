# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Independent strict replay of PaperInk's emitted relative GRBL text.

This is a virtual controller, not a serial driver or a claim about a physical
machine. It reads ONLY the G-code. Feed, relative XY, absolute Z, raised
travel and explicit single-point dwells are tracked separately from Document
and machine_plan. A G4 acknowledgement would not establish real ink or timing.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation


class ReplayError(ValueError):
    pass


_WORD = re.compile(r"([A-Z])([+-]?(?:\d+(?:\.\d+)?|\.\d+))(?![A-Z0-9.])")
_ALLOWED = {"G": {"1", "4"}, "X": None, "Y": None, "Z": None, "F": None, "P": None}


def replay_grbl(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise ReplayError("G-code 为空")
    units = distance_xy = distance_z = None
    x = y = Decimal("0")
    z = None
    feed = None
    raised = None
    active = None
    strokes = []
    vertices = []
    dwell_marks = []
    movements = 0
    down_cycles = 0
    last_raise_line = last_lower_line = last_xy_while_raised = None
    pen_down_z = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        if not raw or raw != raw.strip():
            raise ReplayError("第%d行包含空行或首尾空白" % lineno)
        words = []
        pos = 0
        for m in _WORD.finditer(raw):
            if raw[pos:m.start()].strip() or m.group(1) not in _ALLOWED:
                raise ReplayError("第%d行含不识别指令或词：%s" % (lineno, raw))
            key, val = m.group(1), m.group(2)
            try:
                number = Decimal(val)
            except InvalidOperation as exc:
                raise ReplayError("第%d行数值无效" % lineno) from exc
            if not number.is_finite():
                raise ReplayError("第%d行数值不是有限数" % lineno)
            words.append((key, val, number))
            pos = m.end()
        if raw[pos:].strip() or not words:
            raise ReplayError("第%d行未完整解析：%s" % (lineno, raw))
        keys = [k for k, _, _ in words]
        if len(set(keys)) != len(keys):
            raise ReplayError("第%d行同字样重复" % lineno)
        if keys == ["G", "P"] and words[0][1] == "4":
            # VIRTUAL only: recognize the explicitly emitted pen-down hold.
            # It does not add a line, a vertex or another pen-down cycle.
            if units != "mm" or distance_z != "abs" or distance_xy == "moving" or active is None or raised is not False:
                raise ReplayError("第%d行原地停留必须处于明确的落笔状态" % lineno)
            hold = words[1][2]
            if hold < Decimal("0.010") or hold > Decimal("5") or hold != hold.quantize(Decimal("0.001")):
                raise ReplayError("第%d行单点停留时间不在 10–5000 ms 或超过毫秒精度" % lineno)
            if len(active) != 1 or any(m["line"] > last_lower_line for m in dwell_marks):
                raise ReplayError("第%d行原地停留只允许紧跟单点笔画，不可用于线段或空等" % lineno)
            dwell_marks.append({"line": lineno, "xy": [x, y], "z_mm": z, "ms": int(hold * 1000)})
            continue
        if keys == ["G"] and words[0][1] == "21":
            if units is not None:
                raise ReplayError("第%d行单位重复声明" % lineno)
            units = "mm"
        elif keys == ["G"] and words[0][1] in ("90", "91"):
            if distance_xy == "moving":
                raise ReplayError("第%d行动作行内切换模式" % lineno)
            if words[0][1] == "90":
                distance_z, distance_xy = "abs", "ready"
            else:
                if distance_z != "abs":
                    raise ReplayError("第%d行在未声明绝对 Z 模式前切到相对 XY" % lineno)
                distance_xy = "rel"
        elif keys == ["G", "Z", "F"] and words[0][1] == "1":
            if units != "mm" or distance_z != "abs" or distance_xy not in ("ready", "rel"):
                raise ReplayError("第%d行 Z 动作缺少 G21/G90 模式" % lineno)
            if x is None or y is None:
                raise ReplayError("第%d行在 XY 定位前抬落笔" % lineno)
            target = words[1][2]
            speed = words[2][2]
            if speed <= 0 or speed != int(speed):
                raise ReplayError("第%d行进给无效" % lineno)
            if raised is None:
                if target != 0:
                    raise ReplayError("第%d行未先保持抬笔" % lineno)
                raised = True
                z = target
                feed = speed
                last_raise_line = lineno
            elif target == z:
                feed = speed
                if z == 0:
                    last_raise_line = lineno
            elif not raised and target == 0:
                if active is None:
                    raise ReplayError("第%d行重复抬笔" % lineno)
                if len(active) == 1 and not any(m["line"] > last_lower_line for m in dwell_marks):
                    raise ReplayError("第%d行存在没有线段的落笔" % lineno)
                strokes.append(active)
                active = None
                raised = True
                z = target
                feed = speed
                last_raise_line = lineno
            elif raised and target > 0:
                if active is not None:
                    raise ReplayError("第%d行画线中重复落笔" % lineno)
                active = [[x, y]]
                vertices.append([x, y])
                raised = False
                z = target
                down_cycles += 1
                feed = speed
                pen_down_z.append(float(z))
                last_lower_line = lineno
            else:
                raise ReplayError("第%d行 Z 跳转不符合抬/落笔状态" % lineno)
        elif keys in (["G", "X", "Y", "F"], ["X", "Y", "F"]):
            if keys[0] == "G" and words[0][1] != "1":
                raise ReplayError("第%d行不是 G1 动作" % lineno)
            if keys[0] == "G":
                vals = words[1:]
            else:
                vals = words
            if units != "mm" or distance_xy != "rel" or raised is None:
                raise ReplayError("第%d行 XY 动作不处于已声明抬笔后的相对模式" % lineno)
            dx, dy, speed = vals[0][2], vals[1][2], vals[2][2]
            if speed <= 0 or speed != int(speed) or (feed is not None and speed != feed):
                raise ReplayError("第%d行进给不一致或无效" % lineno)
            feed = speed
            new_x, new_y = x + dx, y + dy
            if raised:
                if active is not None:
                    raise ReplayError("第%d行抬笔移动时仍有未结束笔画" % lineno)
                last_xy_while_raised = lineno
            else:
                # Physical style: no zero-length draws, keep first lowered
                # location as vertex even when there is no travel at Z-down.
                if dx == 0 and dy == 0:
                    raise ReplayError("第%d行落笔空移动" % lineno)
                if len(active) == 1 and any(m["line"] > last_lower_line for m in dwell_marks):
                    raise ReplayError("第%d行单点停顿后又走了线，不能把静止打点当线段" % lineno)
                active.append([new_x, new_y])
                vertices.append([new_x, new_y])
            x, y = new_x, new_y
            movements += 1
        else:
            raise ReplayError("第%d行不在允许的 G 指令子集：%s" % (lineno, raw))
    if units != "mm" or raised is not True or active is not None or z not in (Decimal("0"), None):
        raise ReplayError("程序未以抬起笔结束")
    if not strokes:
        raise ReplayError("没有实际落笔轨迹")
    # A redundant Z0 at the END of the same raised interval is still after the
    # XY move and must be raised. Do not use the last raise line for ordering.
    returned = (x == 0 and y == 0 and last_raise_line is not None and last_lower_line is not None
                and last_xy_while_raised is not None and last_xy_while_raised > last_lower_line)
    return {
        "schema": "paperink.replay/1", "mode": "virtual_no_hardware",
        "strokes": [[[float(px), float(py)] for px, py in stroke] for stroke in strokes],
        "pen_down_points": [[float(px), float(py)] for px, py in vertices],
        "pen_cycles": down_cycles, "xy_moves": movements,
        "final_mm": [float(x), float(y)], "final_z_mm": float(z),
        "pen_down_z_mm": pen_down_z, "returned_to_start": returned,
        "dwell_marks": [dict(mark, xy=[float(mark["xy"][0]), float(mark["xy"][1])], z_mm=float(mark["z_mm"])) for mark in dwell_marks],
        "dwell_count": len(dwell_marks), "dwell_total_ms": sum(mark["ms"] for mark in dwell_marks),
        "units": "mm", "relative_xy": True, "absolute_z": True,
    }


def compare_grbl_job(job: dict, replayed: dict) -> dict:
    """Verify the controller-text replay against the frozen absolute targets.

    Checks every vertex (including a single-point stroke), every pen cycle,
    every explicit hold, and return to paper origin. It is a text-arithmetic
    audit only: not firmware emulation, hardware reachability or ink proof.
    """
    issues = []
    if not isinstance(job, dict) or job.get("schema") != "paperink.grbl-job/3":
        raise ReplayError("没有可核对的域笔PenLocus GRBL 导出计划")
    if not isinstance(replayed, dict) or replayed.get("mode") != "virtual_no_hardware":
        raise ReplayError("回放结果不是无硬件的虚拟文本校验")
    planned = job.get("coordinate_plan", {}).get("pen_down_strokes", [])
    actual_strokes = replayed.get("strokes", [])
    flattened = replayed.get("pen_down_points", [])
    expected_rounded = []
    maximum_error = Decimal("0")
    try:
        for index, planned_stroke in enumerate(planned):
            raw = planned_stroke["work_points_mm"]
            rounded = [[round(float(x), 3), round(float(y), 3)] for x, y in raw]
            expected_rounded.extend(rounded)
            actual = actual_strokes[index] if index < len(actual_strokes) else []
            if len(actual) != len(raw):
                issues.append("第%d笔落点数不符" % (index + 1))
                continue
            for (ax, ay), (ex, ey) in zip(actual, rounded):
                if [ax, ay] != [ex, ey]:
                    issues.append("第%d笔实际回放点与已取整目标不符" % (index + 1))
                    break
            # Compare exact decimal command results against raw plan coordinates,
            # without floating-point accumulation or flattened-index drift.
            for (ax, ay), (rx, ry) in zip(actual, raw):
                maximum_error = max(maximum_error, abs(Decimal(str(ax)) - Decimal(str(rx))),
                                    abs(Decimal(str(ay)) - Decimal(str(ry))))
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ReplayError("回放核对数据格式无效：%s" % exc) from exc
    if flattened != expected_rounded:
        issues.append("全部落笔点的回放序列与纸面计划不符")
    if len(actual_strokes) != len(planned) or len(planned) != job.get("strokes") or replayed.get("pen_cycles") != job.get("strokes"):
        issues.append("笔画数、实际落笔次数或计划数不符")
    if len(flattened) != job.get("pen_down_points") or len(flattened) != len(expected_rounded):
        issues.append("落笔点总数不符")
    if maximum_error > Decimal("0.0005"):
        issues.append("回放顶点偏离原计划超过 0.0005 mm 的指令取整界限")
    down_z = job.get("pen_down_mm")
    z_values = replayed.get("pen_down_z_mm", [])
    if len(z_values) != len(planned) or any(z != down_z for z in z_values):
        issues.append("落笔高度或落笔次数与设备参数不符")
    if replayed.get("final_z_mm") != job.get("pen_up_mm"):
        issues.append("末尾没有停在本计划的抬笔高度")
    if replayed.get("returned_to_start") != job.get("returns_to_start"):
        issues.append("抬笔回程状态与计划不符")
    if replayed.get("final_mm") != job.get("final_position_in_origin_frame_mm"):
        issues.append("最终落笔点抬起后的回放位置与计划不符")
    dwell_ms = job.get("dot_dwell_ms")
    expected_dots = [{"xy": [round(float(x), 3), round(float(y), 3)], "z_mm": down_z, "ms": dwell_ms}
                     for stroke in planned if len(stroke["work_points_mm"]) == 1 for x, y in stroke["work_points_mm"]]
    marks = replayed.get("dwell_marks", [])
    actual_dots = [{"xy": mark.get("xy"), "z_mm": mark.get("z_mm"), "ms": mark.get("ms")} for mark in marks]
    if dwell_ms is not None and down_z is None:
        issues.append("缺少单点停留的落笔 Z 配置")
    elif actual_dots != expected_dots:
        issues.append("单点停留的位置、下笔高度或时长与选项不符")
    if job.get("single_point_count") != len(expected_dots) or job.get("single_point_dwell_count") != (len(expected_dots) if dwell_ms is not None else 0):
        issues.append("单点笔画数或实际打点数与概要不符")
    if replayed.get("dwell_count") != len(actual_dots) or replayed.get("dwell_total_ms") != sum(mark["ms"] for mark in actual_dots):
        issues.append("停留指令次数或总时长记录不符")
    if dwell_ms is None and marks:
        issues.append("未启用单点停留，却发现 G4 指令")
    return {"passed": not issues, "issues": issues, "strokes_compared": len(planned), "points_compared": len(expected_rounded),
            "single_point_strokes": len(expected_dots), "dwell_marks_compared": len(marks),
            "requested_dwell_ms": dwell_ms, "dwell_total_ms": replayed.get("dwell_total_ms", 0),
            "max_xy_target_error_mm": float(maximum_error), "xy_rounding_bound_mm": 0.0005,
            "final_mm": replayed.get("final_mm"), "final_z_mm": replayed.get("final_z_mm"),
            "returned_to_start": replayed.get("returned_to_start"), "mode": "virtual_text_only",
            "basis": "deterministic_command_arithmetic_not_ink_or_machine_accuracy"}
