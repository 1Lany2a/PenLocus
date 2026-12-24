# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Native Windows display metrics for PaperInk's Tk windows.

This only affects screen layout/rendering.  Document millimetres, frozen ink,
PDF exports and G-code do not consult any value in this module.
"""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk


DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
_awareness = {"enabled": False, "method": "not initialized", "error": None}


def enable_dpi_awareness():
    """Ask Windows for native pixels before creating the first Tk window.

    Without this, a 2560x1600 / 150% screen gives Tk a 1707x1067 @ 96 dpi
    surface and Windows bitmap-enlarges the entire application by 1.5x.
    Returns the observed result; it never raises on an older Windows version.
    """
    if _awareness["enabled"] or _awareness["method"] not in ("not initialized",):
        return dict(_awareness)
    if sys.platform != "win32" or sys.maxsize <= 2 ** 32:
        _awareness["method"] = "not applicable"
        return dict(_awareness)
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_int
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
            _awareness.update(enabled=True, method="SetProcessDpiAwarenessContext(-4)",
                              context=int(user32.GetThreadDpiAwarenessContext()))
            return dict(_awareness)
        _awareness["error"] = "SetProcessDpiAwarenessContext returned 0; errno=%s" % ctypes.get_last_error()
    except (AttributeError, OSError) as exc:
        _awareness["error"] = repr(exc)
    # Windows 10 1703 or later is expected here; these are fallbacks only.
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            _awareness.update(enabled=True, method="SetProcessDpiAwareness(2)")
            return dict(_awareness)
    except (AttributeError, OSError) as exc:
        _awareness["error"] += "; shcore: " + repr(exc)
    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            _awareness.update(enabled=True, method="SetProcessDPIAware")
            return dict(_awareness)
    except (AttributeError, OSError) as exc:
        _awareness["error"] += "; user32: " + repr(exc)
    _awareness["method"] = "unavailable; use Windows bitmap scaling"
    return dict(_awareness)


def ui_scale(root) -> float:
    """Snap the actual Tk dpi to the nearest 25% layout step.

    The fonts are point-sized and scaled by Tk itself.  This factor is for
    widget spacing, hit areas and raster pixels, expressed relative to 96 dpi.
    An explicitly enlarged/shrunk Tk font scaling is handled separately in
    PaperInkApp; normal Windows DPI steps map to 1.0, 1.25, 1.5, ...
    """
    try:
        actual = float(root.winfo_fpixels("1i")) / 96.0
    except Exception:
        actual = 1.0
    return max(1.0, min(4.0, round(actual * 4.0) / 4.0))


def _scale_spec(value, factor):
    """Scale Tk's numeric pixel specs, including (left, top) tuples."""
    if isinstance(value, bool) or value in ("", None):
        return value
    if isinstance(value, (tuple, list)):
        return tuple(_scale_spec(v, factor) for v in value)
    if isinstance(value, int):
        return round(value * factor)
    if isinstance(value, str):
        parts = value.split()
        if parts and all(p.lstrip("-").isdigit() for p in parts):
            scaled = [str(round(int(p) * factor)) for p in parts]
            return " ".join(scaled)
    return value


def work_area():
    """Windows work area in physical px (excludes taskbar), else None."""
    if sys.platform != "win32":
        return None
    try:
        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
        rect = RECT()
        # SPI_GETWORKAREA. The process becomes DPI-aware before calling this.
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
            return int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top)
    except (AttributeError, OSError):
        pass
    return None


def fit_window(root, width, height):
    """Return a window geometry for logical width/height on this desktop.

    For test-owned windows and application dialogs. Clamp to the physical
    work area, leaving room for the title bar/border on Windows. Native fonts
    are already scaled; width/height supply only the designed pixel extent.
    """
    s = ui_scale(root)
    w, h = round(width * s), round(height * s)
    area = work_area()
    if area:
        left, top, avail_w, avail_h = area
        w = max(320, min(w, avail_w - 24))
        h = max(240, min(h, avail_h - 88))
        x = left + max(0, (avail_w - w) // 2)
        y = top + max(0, (avail_h - h - 52) // 2)
        return "%dx%d+%d+%d" % (w, h, x, y)
    return "%dx%d" % (w, h)


_SPACING = ("padx", "pady", "ipadx", "ipady")
_PIXEL_OPTIONS = ("wraplength", "spacing1", "spacing3", "borderwidth")


def scale_window_metrics(window, factor):
    """Preserve the designed proportions of one application-owned Tk window.

    Point-sized fonts are already scaled by Tk. Pixel margins, fixed pane/frame
    dimensions and wrap widths need the matching dpi factor. String widths of
    Entry/Text and button text-unit widths are deliberately not touched.
    Call once per widget tree; Toplevel/Tk roots are not included as children.
    """
    if abs(factor - 1.0) < 1e-6 or getattr(window, "_paperink_metrics", False):
        return
    window._paperink_metrics = True
    widgets = []

    def collect(w):
        for child in w.winfo_children():
            widgets.append(child)
            collect(child)

    collect(window)
    for w in widgets:
        for name in _SPACING:
            if name in w.keys():
                w.configure(**{name: _scale_spec(w.cget(name), factor)})
        for name in _PIXEL_OPTIONS:
            if name in w.keys():
                value = w.cget(name)
                if isinstance(value, (int, str)) and str(value).lstrip("-").isdigit():
                    w.configure(**{name: round(int(value) * factor)})
        if isinstance(w, (tk.Frame, tk.Canvas)):
            for name in ("width", "height"):
                value = w.cget(name)
                if isinstance(value, (int, str)) and str(value).lstrip("-").isdigit():
                    w.configure(**{name: round(int(value) * factor)})
        try:
            manager = w.winfo_manager()
            if manager == "pack":
                info = w.pack_info()
            elif manager == "grid":
                info = w.grid_info()
            else:
                continue
            changes = {name: _scale_spec(info[name], factor) for name in _SPACING + ("minsize",) if name in info}
            if changes:
                w.pack_configure(**changes) if manager == "pack" else w.grid_configure(**changes)
        except tk.TclError:
            pass
    # Point-sized named fonts remain driven by Tk's platform DPI. Monospace
    # metrics are kept separate from widget geometry and never hard-coded here.
