# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""GRBL-style pen commands derived from the same page geometry as the preview.

Offline generation only. No serial port, no subprocess, no network, no motion.
Defaults reproduce the historical stepper pen-lifter configuration (Z0 up,
Z3 down, F8000), not a hardware capability measurement. Change only if the
actual connected firmware/machine matches the chosen values.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal

from .core import Document, PaperInkError, _finite
from .replay import ReplayError, compare_grbl_job, replay_grbl


MODE = "offline_grbl_relative_plan_only"
DEFAULT_FEED = 8000
DEFAULT_UP = 0.0
DEFAULT_DOWN = 3.0
MIN_PEN_DOWN_MM = 0.01
MAX_PEN_DOWN_MM = 12.0
DEFAULT_DOT_DWELL_MS = None
DEFAULT_DOT_DWELL_PREVIEW_MS = 50
MIN_DOT_DWELL_MS = 10
MAX_DOT_DWELL_MS = 5000


def validate_pen_down_mm(value) -> float:
    """Validate the requested absolute dry-pen reference, not pressure feedback."""
    if isinstance(value, (bool, int)) or not isinstance(value, (int, float)):
        raise PaperInkError("落笔距离必须是带小数的 Z 轴毫米值，不是整数步数或开关")
    result = round(_finite(value, "落笔距离"), 3)
    if not MIN_PEN_DOWN_MM <= result <= MAX_PEN_DOWN_MM:
        raise PaperInkError("落笔距离应是 %.2f–%.2f mm 的绝对 Z 位置（不是相对抬起量的增量）" % (MIN_PEN_DOWN_MM, MAX_PEN_DOWN_MM))
    return result


def validate_return_to_start(value) -> bool:
    if not isinstance(value, bool):
        raise PaperInkError("抬笔回起点必须是明确的开关状态")
    return value


def validate_dot_dwell_ms(value) -> int | None:
    """Choose an explicit, nominal pen-down dwell for isolated dot strokes."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise PaperInkError("单点停留时间必须是整数毫秒（%d–%d ms），不是小数、布尔值或开关" % (MIN_DOT_DWELL_MS, MAX_DOT_DWELL_MS))
    if not MIN_DOT_DWELL_MS <= value <= MAX_DOT_DWELL_MS:
        raise PaperInkError("单点停留时间需在 %d–%d ms 之间" % (MIN_DOT_DWELL_MS, MAX_DOT_DWELL_MS))
    return value


def _number(value: float) -> str:
    value = round(float(value), 3)
    if value == 0:
        value = 0.0
    # Conventional plain decimal G-code words; avoid locale-dependent commas.
    return ("%.3f" % value).rstrip("0").rstrip(".") if "." in ("%.3f" % value) else "0"


def _xy(x: float, y: float, feed: int) -> str:
    return "G1 X%s Y%s F%d" % (_number(x), _number(y), feed)


def _z(z: float, feed: int) -> str:
    return "G1 Z%s F%d" % (_number(z), feed)


def _milli_ticks(value: float) -> int:
    """Canonical existing XY target rounded to .001 mm, in exact integer ticks."""
    # round(x, 3) is the target rule used by the review and preview audit.
    # Its shortest decimal spelling converts exactly without binary sum drift.
    return int(Decimal(str(round(float(value), 3))) * 1000)


def _ticks_number(ticks: int) -> str:
    sign = "-" if ticks < 0 else ""
    whole, fraction = divmod(abs(ticks), 1000)
    if not fraction:
        return "%s%d" % (sign, whole)
    return ("%s%d.%03d" % (sign, whole, fraction)).rstrip("0")


def _dot_dwell(ms: int) -> str:
    """GRBL G4 P uses decimal seconds, not milliseconds or a repeat count."""
    return "G4 P%s" % format(Decimal(ms) / 1000, "f")


def build_grbl_job(doc: Document, page_number: int, *, feed_mm_min=DEFAULT_FEED,
                   pen_up_mm=DEFAULT_UP, pen_down_mm=DEFAULT_DOWN,
                   x_bounds=None, y_bounds=None, return_to_start=False,
                   dot_dwell_ms=None, serpentine=False) -> dict:
    """Build a GRBL-relative single-page pen job for the historical setup.

    XY travels in G91 incremental mode from the operator-aligned nib position.
    No controller zero, G92 or WCO change is needed. Z is always moved in G90.
    Each absolute target is rounded once to .001 mm, then relative mill increments
    are computed exactly in integers. Nothing here opens a port or addresses hardware.
    Only positive Z as the configured pen-down position is accepted; travel
    begins raised and each stroke ends raised. The job does not home, unlock or
    rewrite settings. If return_to_start is true the last action is a raised
    relative XY return to the origin of the first travel, not machine zero.
    """
    doc._check_page(page_number)
    if type(serpentine) is not bool:
        raise PaperInkError("弓形书写开关无效")
    plan = doc.machine_plan(page_number, serpentine=True) if serpentine else doc.machine_plan(page_number)
    if plan["status"] != "review_only":
        raise PaperInkError("不能生成 G-code：" + "；".join(plan["blockers"]))
    if isinstance(feed_mm_min, bool) or not isinstance(feed_mm_min, int) or not 1 <= feed_mm_min <= 100000:
        raise PaperInkError("进给速度需要是 1–100000 mm/min 的整数")
    if isinstance(pen_up_mm, (bool, int)):
        raise PaperInkError("笔轴位置必须是带小数的 Z 轴毫米值，不是布尔值或步进数（默认 Z0 抬笔 / Z3.0 落笔）")
    up = _finite(pen_up_mm, "抬笔位置")
    if up != 0:
        raise PaperInkError("此版本仅支持 Z0 抬笔和高于 Z0 的落笔位置（默认 Z3）；不要让笔轴进入负值")
    down = round(validate_pen_down_mm(pen_down_mm), 3)
    return_enabled = validate_return_to_start(return_to_start)
    dwell_ms = validate_dot_dwell_ms(dot_dwell_ms)
    limits = {}
    for axis, given in (("X", x_bounds), ("Y", y_bounds)):
        if given is None:
            continue
        if not isinstance(given, (list, tuple)) or len(given) != 2:
            raise PaperInkError("%s 行程需要两个有限数值" % axis)
        lo, hi = _finite(given[0], axis), _finite(given[1], axis)
        if lo > hi:
            raise PaperInkError("%s 行程下限不能大于上限" % axis)
        limits[axis.lower()] = (lo, hi)
    reasons = list(plan["blockers"])
    for stroke in plan["pen_down_strokes"]:
        for x, y in stroke["work_points_mm"]:
            outside = any(not (lo - 1e-9 <= (x if axis == "x" else y) <= hi + 1e-9) for axis, (lo, hi) in limits.items())
            if outside:
                reasons.append("笔迹相对原点到达 (%.3f, %.3f) mm，超出本次设置的位移检查框 %s；须先核实机器行程或另选原点" % (x, y, limits))
                break
        if reasons:
            break
    if reasons:
        raise PaperInkError("不能生成 G-code：" + "；".join(reasons))
    if round(down - up, 3) <= 0:
        raise PaperInkError("落笔 Z 与抬笔 Z 过近，无法证明确已抬起；请核实笔轴设置")
    commands = ["G21", "G90", _z(up, feed_mm_min), "G91"]
    emitted_x_ticks = emitted_y_ticks = 0
    def move_to(tx, ty, *, draw):
        nonlocal emitted_x_ticks, emitted_y_ticks
        # Quantize each ABSOLUTE target once, then subtract integer ticks. The
        # previous approach rounded each delta and fed the rounded sum back;
        # a long page could reach .001 mm away from its recorded target.
        target_x_ticks, target_y_ticks = _milli_ticks(tx), _milli_ticks(ty)
        dx, dy = target_x_ticks - emitted_x_ticks, target_y_ticks - emitted_y_ticks
        emitted_x_ticks, emitted_y_ticks = target_x_ticks, target_y_ticks
        if dx != 0 or dy != 0:
            commands.append("G1 X%s Y%s F%d" % (_ticks_number(dx), _ticks_number(dy), feed_mm_min))
        elif draw:
            raise PaperInkError("有落笔点经 0.001 mm 输出取整后与上一点重合，请先处理重合点再生成")
    # Include the return target in the operator's optional travel box. No extra
    # drawing point, stroke or pen-down event is added. Coordinates are the
    # exact origin used for the first raised travel, not a WCS/machine zero.
    # A rectangular XY box is convex, so both ends inside implies straight-line
    # raised return stays inside too.
    planned_strokes = list(plan["pen_down_strokes"])
    if return_enabled:
        for axis in ("x", "y"):
            lo, hi = limits.get(axis, (-float("inf"), float("inf")))
            if not lo - 1e-9 <= 0.0 <= hi + 1e-9:
                raise PaperInkError("回程超出本次位移检查框：%s 轴的纸面起点不在范围内；回程只回笔尖起点，不是控制器归零" % axis)
    for stroke in planned_strokes:
        points = stroke["work_points_mm"]
        if len(points) < 2:
            if len(points) != 1:
                raise PaperInkError("笔迹含有无落点的空笔画，不能生成 G-code")
            if dwell_ms is None:
                raise PaperInkError("笔迹包含单点笔画；请在 G-code 校对窗勾选「单点停留打点」并确认停留毫秒后再生成")
    sections = []
    positions_emitted = []
    for stroke_index, stroke in enumerate(planned_strokes):
        points = stroke["work_points_mm"]
        is_last = stroke_index == len(planned_strokes) - 1
        is_dot = len(points) == 1
        start = len(commands)
        move_to(*points[0], draw=False)
        commands.extend(["G90", _z(down, feed_mm_min)])
        if is_dot:
            # Do not manufacture a segment, extra point or fake XY motion.
            # Hold Z at the actual requested dot position for decimal seconds.
            commands.append(_dot_dwell(dwell_ms))
            commands.append("G91")
        else:
            commands.append("G91")
            for x, y in points[1:]:
                move_to(x, y, draw=True)
        commands.extend(["G90", _z(up, feed_mm_min), "G91"])
        positions_emitted.append({"last_drawn_mm": [_milli_ticks(points[-1][0]) / 1000, _milli_ticks(points[-1][1]) / 1000],
                                  "raised_xy_command_mm": [emitted_x_ticks / 1000, emitted_y_ticks / 1000], "z_mm": up, "single_point_dwell": is_dot})
        if is_last and return_enabled:
            before_return = [emitted_x_ticks / 1000, emitted_y_ticks / 1000]
            if before_return == [0.0, 0.0]:
                raise PaperInkError("末点与起点计算后已重合，无法发出可验证的回程空移；请关闭回程并重试")
            move_to(0.0, 0.0, draw=False)
        sections.append(commands[start:].copy())
    # Explicit final absolute mode plus raised-pen Z stop. With a return, XY
    # already moved only after Z0. No homing, work-offset changes, extra
    # pen-down or dwell are emitted. Keeping G90 here preserves old job bytes.
    commands.append("G90")
    commands.append(_z(up, feed_mm_min))
    text = "\n".join(commands) + "\n"
    sha = hashlib.sha256(text.encode("ascii")).hexdigest()
    dot_count = sum(1 for stroke in planned_strokes if len(stroke["work_points_mm"]) == 1)
    return {
        "schema": "paperink.grbl-job/3", "mode": MODE, "dispatch_allowed": False,
        "status": "generated_not_sent",
        "notice": "已生成供核对的 GRBL 文件；未连接串口、未发送、未出墨。XY 为以实际笔尖停点为基准的相对移动；抬笔 Z0、落笔 Z、F 及选用的单点停留是纸面规划参数，未实测笔压、墨点或机器可达性。",
        "source_pdf_sha256": plan["pdf_sha256"], "page_number": page_number,
        "units": "mm", "work_origin": plan["calibration"]["origin_page_mm"],
        "assumptions": [
            "实际笔尖先手动停在所选纸面参照点并抬离纸面，作为机器当前位置；发送期间不要重置、归零或 jog。",
            "XY 在 G91 相对模式下发送，不需要控制器已显示 (0,0)。相对移动按页面向右 X 增大、向下 Y 增大；实际机器正负方向须与此一致。",
            "XY 增量均相对上一条已发送的目标位置；Z 用 G90 绝对定位。%s" % ("最后一笔先抬笔回 Z0，再相对回程到首次移动用过的纸面起点 (0,0)；不是控制器归零。" if return_enabled else "不自动回程，停在末笔位置；不回机器或工作坐标零点。"),
            "按纸面规划参数生成：G21/G90、Z0抬、Z%s落、F%s。不提供笔压/触纸反馈，也不改固件设置。%s" % (_number(down), feed_mm_min, "仅对单点笔画主动启用 G4 P%s 秒停留打点；墨点是否清晰需试写，普通线段不插入停顿。" % format(Decimal(dwell_ms) / 1000, "f") if dot_count and dwell_ms is not None else "不输出任何 G4 停留打点指令。"),
            "不会探测控制器当前位置、是否连通、真实限位或 A4 全页可达性。未提供行程框时不检查范围，仍须先以空移或抬笔小样核对可达范围。",
        ],
        "displacement_bounds_mm_optional": None if not limits else {"x": limits.get("x"), "y": limits.get("y"), "basis": "operator_declared_not_hardware_measurement"},
        "motion_mode_xy": "G91", "motion_mode_z": "G90", "relative_to": "operator_aligned_nib_at_start",
        "final_position_in_origin_frame_mm": [emitted_x_ticks / 1000, emitted_y_ticks / 1000], "returns_to_global_zero": False,
        "serpentine": serpentine, "returns_to_start": return_enabled, "return_travel": ({"from_xy_mm": before_return, "to_xy_mm": [emitted_x_ticks / 1000, emitted_y_ticks / 1000], "after_raise_to_z_mm": up} if return_enabled else None),
        "parameter_source": "paperink_export_options_not_measured_pressure",
        "feed_mm_min": feed_mm_min, "pen_up_mm": up, "pen_down_mm": down,
        "strokes": len(sections), "pen_down_points": sum(len(s["work_points_mm"]) for s in plan["pen_down_strokes"]),
        "quantization": {"xy_resolution_mm": 0.001, "rule": "round_each_absolute_target_then_subtract_exact_milli_ticks",
                         "max_target_error_bound_mm": 0.0005, "basis": "command_rounding_only_not_mechanical_accuracy"},
        "dot_dwell_ms": dwell_ms, "single_point_count": dot_count, "single_point_dwell_count": dot_count if dwell_ms is not None else 0,
        "single_point_marking": {"mode": "g4_pen_down_dwell" if dot_count and dwell_ms is not None else "none",
                                 "requested_ms": dwell_ms, "basis": "nominal_text_instruction_not_measured_ink"},
        "command_lines": len(commands), "gcode": text, "sha256": sha,
        "coordinate_plan": plan,
        "stroke_motion_records": positions_emitted,
    }


def checked_gcode_bytes(job):
    """Return exactly the reviewed offline payload, never device commands for dispatch."""
    if (job.get("schema") != "paperink.grbl-job/3" or job.get("status") != "generated_not_sent"
            or job.get("dispatch_allowed") is not False):
        raise PaperInkError("没有可落盘的离线 G-code 计划")
    payload = job["gcode"].encode("ascii")
    if hashlib.sha256(payload).hexdigest() != job.get("sha256"):
        raise PaperInkError("G-code 文本与预览摘要不一致，拒绝写出")
    return payload


def review_grbl_job(doc: Document, page: int):
    """Build, replay and verify one page. The caller owns approval and output."""
    if page in doc.suggested_origins or not doc.calibration(page).is_valid:
        raise PaperInkError("请重新核对本页原点")
    job = build_grbl_job(doc, page, **doc.export_job_options())
    payload = checked_gcode_bytes(job)
    try:
        result = compare_grbl_job(job, replay_grbl(job["gcode"]))
    except ReplayError as exc:
        raise PaperInkError("虚拟回放校验失败，已阻止导出") from exc
    if not result["passed"]:
        raise PaperInkError("虚拟回放与计划笔迹不一致，已阻止导出")
    return job, payload, result


def _cleanup_warnings(job, target, items):
    page = job.get("page_number") if isinstance(job, dict) else None
    return [dict(kind=item.get("kind", "cleanup"), page=page, target=target.name,
                 staging=item["staging"], reason=item["reason"]) for item in items]


def write_grbl_job(job: dict, destination, *, warnings=None) -> str:
    """Write a brand-new ASCII .gcode file. Refuse to overwrite any existing file."""
    from pathlib import Path
    from .core import _atomic_write
    payload = checked_gcode_bytes(job)
    target = Path(destination).absolute()
    if target.suffix.lower() not in (".gcode", ".nc"):
        raise PaperInkError("请使用新的 .gcode 或 .nc 文件名")
    if target.is_symlink() or target.exists():
        raise PaperInkError("目标文件已存在；为保留旧输出，请选择新文件名")
    raw_warnings = []
    try:
        _atomic_write(target, payload, create_only=True, warnings=raw_warnings)
    except FileExistsError as exc:
        cleanup = _cleanup_warnings(job, target, raw_warnings)
        if warnings is not None:
            warnings.extend(dict(item) for item in cleanup)
        error = PaperInkError("目标文件已存在；为保留旧输出，请选择新文件名")
        if cleanup:
            error.cleanup_warnings = [dict(item) for item in cleanup]
        raise error from exc
    except BaseException as exc:
        cleanup = _cleanup_warnings(job, target, raw_warnings)
        if warnings is not None:
            warnings.extend(dict(item) for item in cleanup)
        if cleanup:
            try:
                exc.cleanup_warnings = [dict(item) for item in cleanup]
            except Exception:
                pass
        raise
    cleanup = _cleanup_warnings(job, target, raw_warnings)
    if warnings is not None:
        warnings.extend(dict(item) for item in cleanup)
    return str(target)
