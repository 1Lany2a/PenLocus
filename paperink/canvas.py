# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""PaperInk's screen canvas.

A raster base and one transparent raster per ink block keep redraw and drag
work proportional to visible layers rather than to tens of thousands of
polylines. The document's frozen strokes remain authoritative: every layer is
derived from them, transient drag feedback never enters the document, and
release commits the final rectangle exactly once.
"""
from __future__ import annotations

import io
import math
import time
import tkinter as tk
from collections import OrderedDict

from PIL import Image, ImageDraw, ImageTk

from .core import PaperInkError

PAPER_COLOR = "#fffdf7"
INK_SELECTED = "#77442c"
INK_IDLE = "#7c4b32"
WASH_SELECTED = "#f3eede"
WASH_IDLE = "#f7f3ea"
WASH_ERROR = "#fae9e3"
MAX_LAYER_PIXELS = 12_000_000
ZOOM_FACTOR = 1.15
RESIZE_RASTER_OVERSAMPLE = 1.5
RESIZE_RASTER_STEPS = 32
CANVAS_BACKGROUND = "#dcd8ce"
WHEEL_PREVIEW_DPI = 173
WHEEL_SETTLE_MS = 140


class CanvasViewMixin:
    # ── Display scale and paper projection ───────────────────────────
    def _preferred_render_dpi(self):
        if self.startup_dpi is not None:
            return max(36, min(300, int(self.startup_dpi)))
        zoom = getattr(self, "zoom", 1.0)
        screen = getattr(self, "_actual_scale", 1.0) * 96.0
        return min(300, max(144, math.ceil(screen * 1.2), math.ceil(zoom * 25.4 * 1.15)))

    def page_size_px(self):
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        return wmm * self.zoom, hmm * self.zoom

    def mm_to_px(self, x, y, origin=None):
        ox, oy = self.origin if origin is None else origin
        return ox + x * self.zoom, oy + y * self.zoom

    def px_to_mm(self, x, y):
        return (x - self.origin[0]) / self.zoom, (y - self.origin[1]) / self.zoom

    def inside_page(self, px, py):
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        return 0 <= px - self.origin[0] <= wmm * self.zoom and 0 <= py - self.origin[1] <= hmm * self.zoom

    def _clamp_to_page(self, px, py):
        ox, oy = self.origin
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        return max(ox, min(ox + wmm * self.zoom, px)), max(oy, min(oy + hmm * self.zoom, py))

    def _zoom_percent(self):
        return self.zoom * 25.4 / (96.0 * self._actual_scale) * 100.0

    def _max_zoom(self):
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        return min(18.0, math.sqrt(MAX_LAYER_PIXELS / (wmm * hmm)))

    def _fit_zoom(self):
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 10 or ch < 10:
            cw, ch = round(960 * self.ui_scale), round(760 * self.ui_scale)
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        mx, my = 30 * self.ui_scale, 24 * self.ui_scale
        return max(0.3, min((cw - 2 * mx) / wmm, (ch - 2 * my) / hmm, self._max_zoom()))

    def _clamp_view_origin(self, center_fit=True):
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        pw, ph = self.page_size_px()
        for axis, (span, view) in enumerate(((pw, cw), (ph, ch))):
            if span <= view and center_fit:
                self.origin[axis] = (view - span) / 2.0
            elif span > view:
                self.origin[axis] = min(0.0, max(view - span, self.origin[axis]))

    def _fit_and_origin(self):
        if not self.doc:
            return
        if self._view_mode == "free" and self._view_page == self.page:
            # Keep an anchored zoom position when only one axis overflows.
            self._clamp_view_origin(center_fit=False)
            return
        self.zoom = self._fit_zoom()
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        pw, ph = self.page_size_px()
        self.origin = [(cw - pw) / 2.0, (ch - ph) / 2.0]
        self._view_mode, self._view_page = "fit", self.page

    def _update_view_label(self, pointer_mm=None):
        if not self.doc:
            return
        prefix = (("第 %d 页  ·  X %.1f / Y %.1f mm  ·  " % (self.page, *pointer_mm)) if pointer_mm is not None else "")
        heading = "整页适合" if self._view_mode == "fit" else "画布缩放"
        self.zoom_label.configure(text="%s%s %.1f%%  ·  滚轮缩放 / 右键平移" % (prefix, heading, self._zoom_percent()))

    def fit_canvas_view(self):
        if not self.doc or getattr(self, "_drag", None):
            return
        self._end_transform_preview()
        self._view_mode, self._view_page, self._pan = "fit", None, None
        self.draw()

    # ── Source PDF and preview ink rasters ────────────────────────────
    def _ensure_source(self):
        need = max(1, math.ceil(self.zoom * 25.4))
        current = self._source_dpi
        preferred = self._preferred_render_dpi()
        if current is None or self._source_key is None or self._source_key[0:2] != (self.doc.pdf_sha256, self.page):
            dpi = preferred
        elif current >= need and current <= max(preferred, need * 1.5):
            dpi = current
        else:
            dpi = preferred if need <= preferred else min(300, max(preferred, math.ceil(min(need, 300) * 1.25)))
        if self.startup_dpi is not None:
            dpi = self._preferred_render_dpi()
        key = (self.doc.pdf_sha256, self.page, dpi)
        if self._source_key == key and self._source_bitmap is not None:
            return self._source_bitmap
        raw = self.doc.render(self.page, dpi)
        self._source_bitmap = Image.open(io.BytesIO(raw)).convert("RGB")
        self._source_dpi = dpi
        self._source_key = key
        self.images[self.page] = raw
        self.render_dpi = dpi
        return self._source_bitmap

    def _preview_dpi_needed(self):
        if self.startup_dpi is not None:
            return max(36, min(300, int(self.startup_dpi)))
        current = getattr(self, "_preview_dpi", None)
        need = max(1, math.ceil(self.zoom * 25.4 * 1.1))
        if current is not None and current >= need and current <= max(180, min(300, need * 1.75)):
            return current
        return min(300, max(180, need))

    @staticmethod
    def _wheel_preview_dpi():
        # Wheel previews use one modest, cached page-resolution raster.  The
        # finished view can still ask for up to 300 DPI (see _ensure_source).
        return WHEEL_PREVIEW_DPI

    def render_preview(self, dpi=None):
        """Rasterise only authored ink from the same frozen pen-down paths."""
        if dpi is None:
            dpi = self._preview_dpi_needed()
        dpi = max(36, min(300, int(dpi)))
        width_mm, height_mm = self.doc.page_sizes_mm[self.page - 1]
        factor = dpi / 25.4
        w, h = max(1, round(width_mm * factor)), max(1, round(height_mm * factor))
        image = Image.new("RGB", (w, h), "#fffcf4")
        draw = ImageDraw.Draw(image)
        paths = self.doc.preview_paths(self.page)
        self._preview_paths_cache, self._preview_paths_page = paths, self.page
        for stroke in paths:
            pts = [(x * factor, y * factor) for x, y in stroke["points_mm"]]
            if len(pts) == 1:
                x, y = pts[0]
                r = 0.135 * factor
                draw.ellipse((x - r, y - r, x + r, y + r), fill="#122430")
            else:
                draw.line(pts, fill="#122430", width=max(1, round(0.43 * factor)), joint="curve")
                r = 0.19 * factor
                for x, y in (pts[0], pts[-1]):
                    draw.ellipse((x - r, y - r, x + r, y + r), fill="#122430")
        self.preview_image = image
        self._preview_dpi = dpi
        self._preview_page_key = (self.page, id(paths))
        self.render_dpi = dpi

    # ── Raster block layers (screen-only) ─────────────────────────────
    def _render_block_bitmap(self, item, width_px, height_px, selected=True, density=None):
        z = self.zoom if density is None else density
        # An opaque RGB ink-over-wash tile is much cheaper to resample in C
        # than blending RGBA onto Tk's canvas for every pointer event.
        image = Image.new("RGB", (max(1, width_px), max(1, height_px)), WASH_SELECTED if selected else WASH_IDLE)
        if not item.layout:
            return image
        draw = ImageDraw.Draw(image)
        left, top = item.x_mm, item.y_mm
        stroke_px = max(1, min(8, round((2 if z > 1.5 else 1) * self.ui_scale)))
        ink = INK_SELECTED if selected else INK_IDLE
        for glyph in item.layout.get("placements", []):
            for stroke in glyph["strokes_mm"]:
                pts = [((x - left) * z, (y - top) * z) for x, y in stroke]
                if len(pts) == 1:
                    x, y = pts[0]
                    r = max(1.0, stroke_px * 0.52)
                    draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)
                else:
                    draw.line(pts, fill=ink, width=stroke_px, joint="curve")
        return image

    def _block_layer_photo(self, item, selected=False):
        if not item.layout or item.layout_state != "valid":
            return None
        # Exact density: a native-size vector raster, not an enlarged bitmap.
        density = self.zoom
        width_px = max(1, round(item.width_mm * density))
        height_px = max(1, round(item.height_mm * density))
        key = (self.doc.pdf_sha256, self.page, item.id, item.layout_sha256, width_px, height_px, bool(selected))
        cached = self._block_bitmap_cache.get(key)
        if cached is not None:
            self._block_bitmap_cache.move_to_end(key)
            return cached[0]
        image = self._render_block_bitmap(item, width_px, height_px, selected)
        photo = ImageTk.PhotoImage(image, master=self.root)
        self._block_bitmap_cache[key] = (photo, max(1, width_px * height_px * 3), image)
        # Bound screen memory; keep references to recently used blocks only.
        while len(self._block_bitmap_cache) > 8 or sum(v[1] for v in self._block_bitmap_cache.values()) > 96_000_000:
            self._block_bitmap_cache.popitem(last=False)
        return photo

    def _resize_source_photo(self, item, width_px, height_px):
        """A screen-only, larger native-size RGB tile for smoother shrinking.

        Nearest-neighbour Tk subsampling looks more stair-stepped when it has
        to discard more than one pixel. Keeping a 1.5x vector-rendered source
        for the gesture gives regular subsampling, without changing any
        document, frozen stroke or export data.
        """
        oversized_w = max(1, round(width_px * RESIZE_RASTER_OVERSAMPLE))
        oversized_h = max(1, round(height_px * RESIZE_RASTER_OVERSAMPLE))
        if oversized_w * oversized_h > 3_000_000:
            return self._block_layer_photo(item, True)
        key = (self.doc.pdf_sha256, self.page, item.id, item.layout_sha256, width_px, height_px, "oversample", RESIZE_RASTER_OVERSAMPLE)
        cached = self._block_bitmap_cache.get(key)
        if cached is not None:
            self._block_bitmap_cache.move_to_end(key)
            return cached[0]
        from PIL import ImageDraw
        image = Image.new("RGB", (oversized_w, oversized_h), WASH_SELECTED)
        draw = ImageDraw.Draw(image)
        z = self.zoom * oversized_w / width_px
        stroke_px = max(1, min(12, round((2 if self.zoom > 1.5 else 1) * self.ui_scale * oversized_w / width_px)))
        for glyph in item.layout.get("placements", []):
            for stroke in glyph["strokes_mm"]:
                points = [((x - item.x_mm) * z, (y - item.y_mm) * z) for x, y in stroke]
                if len(points) == 1:
                    x, y = points[0]
                    radius = max(1.0, stroke_px * 0.52)
                    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=INK_SELECTED)
                else:
                    draw.line(points, fill=INK_SELECTED, width=stroke_px, joint="curve")
        photo = ImageTk.PhotoImage(image, master=self.root)
        self._block_bitmap_cache[key] = (photo, oversized_w * oversized_h * 3, image)
        while len(self._block_bitmap_cache) > 8 or sum(v[1] for v in self._block_bitmap_cache.values()) > 96_000_000:
            self._block_bitmap_cache.popitem(last=False)
        return photo

    # ── Drawing ──────────────────────────────────────────────────────
    def draw(self):
        if not self.doc or not self.canvas.winfo_exists():
            return
        if getattr(self, "_drag", None) and getattr(self, "_proxy", None):
            # Never rebuild layers underneath an active drag gesture.
            return
        if getattr(self, "_pan", None):
            return
        # A real redraw supersedes any transient wheel view.  This also makes
        # clicks, keyboard nudges, page changes and fit restore crisp layers
        # before they inspect or move canvas items.
        self._discard_wheel_preview()
        self._fit_and_origin()
        c = self.canvas
        self._drag_marker = None
        self._drag_size_item = None
        c.delete("all")
        self._block_layers = {}
        self._proxy = None
        ox, oy = self.origin
        z = self.zoom
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        pw, ph = wmm * z, hmm * z
        target = (max(1, round(pw)), max(1, round(ph)))
        s = self.ui_scale
        if self.preview_mode and self.preview_image is not None:
            dpi = self._preview_dpi_needed()
            if getattr(self, "_preview_dpi", None) != dpi or getattr(self, "_preview_paths_page", None) != self.page:
                self.render_preview(dpi)
            c.create_rectangle(ox + 3 * s, oy + 4 * s, ox + pw + 3 * s, oy + ph + 4 * s, fill="#c6c0b4", outline="", tags=("canvas_shadow",))
            key = (self.page, self._preview_dpi, id(self.preview_image), target)
            photo = self._photo_cache.get(key)
            if photo is None:
                photo = ImageTk.PhotoImage(self.preview_image.resize(target, Image.Resampling.LANCZOS), master=self.root)
                # Only keep the active preview and a few preceding zoom sizes.
                self._photo_cache.clear()
                self._photo_cache[key] = photo
            self.photo_preview = photo
            c.create_image(ox, oy, image=photo, anchor="nw", tags=("canvas_paper", "canvas_base"))
            c.create_rectangle(ox, oy, ox + pw, oy + ph, outline="#236a53", width=1, tags=("canvas_paper", "canvas_frame"))
            label_y = oy + ph + 12 * s if oy + ph + 18 * s < c.winfo_height() else oy + ph - 10 * s
            if oy <= label_y <= c.winfo_height():
                c.create_text(ox + pw * 0.5, label_y, text="只绘制新增层  /  空白不是原稿  /  不连接设备", fill="#236a53", font=("Microsoft YaHei UI", 8))
            self._applied_zoom, self._applied_origin = z, [ox, oy]
            self._update_view_label()
            return
        source = self._ensure_source()
        display_key = (self.doc.pdf_sha256, self.page, self._source_dpi, target)
        display = self._display_cache.get(display_key)
        if display is None:
            display = ImageTk.PhotoImage(source.resize(target, Image.Resampling.LANCZOS), master=self.root)
            self._display_cache.clear()
            self._display_cache[display_key] = display
        self.photo = display
        # restrained paper shadow; bitmap is opaque and crisp at native pixels
        c.create_rectangle(ox + 3 * s, oy + 4 * s, ox + pw + 3 * s, oy + ph + 4 * s, fill="#c6c0b4", outline="", tags=("canvas_shadow",))
        c.create_image(ox, oy, image=display, anchor="nw", tags=("canvas_paper", "canvas_base"))
        c.create_rectangle(ox, oy, ox + pw, oy + ph, outline="#a99e8a", width=1, tags=("canvas_paper", "canvas_frame"))
        for item in self.doc.fills(self.page):
            self._draw_block(item)
        self._draw_calibration()
        self._draw_selector()
        self._applied_zoom, self._applied_origin = z, [ox, oy]
        self._update_view_label()

    def _draw_selector(self):
        """Temporary PDF-anchor pick marker; never expressed as ink or saved."""
        state = getattr(self, "_calibration_picker", None)
        if not state or self.preview_mode:
            return
        try:
            ax, ay = float(state["x"].get()), float(state["y"].get())
        except ValueError:
            return
        wm, hm = self.doc.page_sizes_mm[self.page - 1]
        if not (math.isfinite(ax) and math.isfinite(ay) and 0 <= ax <= wm and 0 <= ay <= hm):
            return
        c, z, ox, oy = self.canvas, self.zoom, *self.origin
        x, y = ox + ax * z, oy + ay * z
        color, s = "#a04432", self.ui_scale
        c.delete("anchor_select_mark")
        c.create_line(x - 9 * s, y, x + 9 * s, y, fill=color, width=round(2 * s), tags=("anchor_select_mark",))
        c.create_line(x, y - 9 * s, x, y + 9 * s, fill=color, width=round(2 * s), tags=("anchor_select_mark",))
        c.create_oval(x - 6 * s, y - 6 * s, x + 6 * s, y + 6 * s, outline=color, width=max(1, round(1.5 * s)), tags=("anchor_select_mark",))

    def _draw_calibration(self):
        """Screen-only processor crosshair; not an added ink stroke or PDF mark."""
        cal = self.doc.calibration(self.page)
        if not cal.is_valid or self.preview_mode:
            return
        c, z, ox, oy = self.canvas, self.zoom, *self.origin
        ax, ay = ox + cal.origin_page_mm[0] * z, oy + cal.origin_page_mm[1] * z
        color, s = "#14686e", self.ui_scale
        r = 8 * s
        tags = ("calibration_overlay",)
        c.create_line(ax - r - 4 * s, ay, ax + r + 4 * s, ay, fill=color, width=round(2 * s), tags=tags)
        c.create_line(ax, ay - r - 4 * s, ax, ay + r + 4 * s, fill=color, width=round(2 * s), tags=tags)
        c.create_oval(ax - r, ay - r, ax + r, ay + r, outline=color, width=max(1, round(1.7 * s)), tags=tags)
        r2 = 2.3 * s
        c.create_oval(ax - r2, ay - r2, ax + r2, ay + r2, fill=color, outline="", tags=tags)
        c.create_line(ox - 12 * s, ay, ax - 10 * s, ay, fill=color, width=1, tags=tags)
        if ox > 105 * s:
            c.create_text(ox - 16 * s, ay, text="笔尖对位点", fill=color, font=("Microsoft YaHei UI", 8, "bold"), anchor="e", tags=tags)

    def _draw_block(self, item):
        c, z, ox, oy = self.canvas, self.zoom, *self.origin
        s = self.ui_scale
        bx, by = ox + item.x_mm * z, oy + item.y_mm * z
        bw, bh = item.width_mm * z, item.height_mm * z
        valid = item.layout_state == "valid"
        bad = item.layout_state in ("missing", "overflow")
        selected = item.id == self.selected_id
        tag = "fill_" + item.id
        wash_color = WASH_ERROR if bad else (WASH_SELECTED if selected else WASH_IDLE)
        wash = c.create_rectangle(bx, by, bx + bw, by + bh, fill=wash_color, outline="", tags=(tag, "canvas_fill", "block_wash"))
        ink_id = None
        if valid and item.layout:
            photo = self._block_layer_photo(item, selected)
            if photo is not None:
                ink_id = c.create_image(bx, by, image=photo, anchor="nw", tags=(tag, "block_ink"))
        elif bad and item.layout:
            for entry in item.layout.get("content", []):
                if entry["kind"] == "missing":
                    tx, ty = ox + entry["x_mm"] * z, oy + entry["baseline_mm"] * z
                    c.create_text(tx, ty, text="□", fill="#a3302c", font=("Microsoft YaHei UI", max(10, int(item.font_size_mm * z * 1.15))), anchor="sw", tags=(tag, "missing_mark"))
        if item.text.strip():
            outline = "#a3302c" if bad else ("#995b36" if selected else "#b8a68c")
        else:
            outline = "#9d5938" if selected else "#b9a58a"
        outline_id = c.create_rectangle(bx, by, bx + bw, by + bh, outline=outline, width=round((2 if selected else 1) * s), dash=() if selected else (5, 4), tags=(tag, "canvas_fill", "block_outline"))
        if self.zoom >= 0.7:
            tab_color = "#b76a69" if bad else ("#995b36" if selected else "#a69882")
            c.create_line(ox - 14 * s, by + 1 * s, ox - 14 * s, by + 24 * s, fill=tab_color, width=round(3 * s), tags=(tag, "block_tab"))
            c.create_line(ox - 14 * s, by + 12.5 * s, bx - 2 * s, by + 12.5 * s, fill=tab_color, width=1, tags=(tag, "block_tab"))
        handles, handle = [], None
        if selected:
            for hx, hy in ((bx, by), (bx + bw, by), (bx, by + bh), (bx + bw, by + bh)):
                handles.append(c.create_oval(hx - 3 * s, hy - 3 * s, hx + 3 * s, hy + 4 * s, fill="#fffaf0", outline="#9d5938", width=1, tags=(tag, "selection_handle")))
            handle = c.create_rectangle(bx + bw - 5 * s, by + bh - 5 * s, bx + bw + 3 * s, by + bh + 3 * s, fill="#9d5938", outline="white", tags=(tag, "resize_handle"))
        self._block_layers[item.id] = {"wash": wash, "ink": ink_id, "outline": outline_id, "handles": handles, "handle": handle}

    # ── Transient drag proxy; final rectangle commits on release ─────
    def _end_transform_preview(self):
        if getattr(self, "_proxy", None) is not None:
            self._proxy = None
        if getattr(self, "_drag", None) is not None and self._drag.get("kind") in ("move", "resize"):
            self._drag = None

    def _begin_proxy(self, action):
        started = time.perf_counter_ns()
        item = self.doc.get_fill(action["id"])
        self._proxy = {"id": item.id, "kind": action["kind"], "rect": list(action["start_rect"]), "origin_rect": list(action["start_rect"])}
        tag = "fill_" + item.id
        self.canvas.delete("proxy_mask")
        if action["kind"] == "resize":
            width_px = max(1, round(item.width_mm * self.zoom))
            height_px = max(1, round(item.height_mm * self.zoom))
            source = self._resize_source_photo(item, width_px, height_px)
            if source is None:
                return
            # Preallocate a visible native Tk photo once for the whole gesture.
            # Every later frame is one Tk copy/configure call, with no Pillow
            # resampling, Python image wrapper, or PhotoImage allocation.
            page_w, page_h = self.doc.page_sizes_mm[self.page - 1]
            max_w = max(width_px, min(round((page_w - item.x_mm) * self.zoom), self.canvas.winfo_width()))
            max_h = max(height_px, min(round((page_h - item.y_mm) * self.zoom), self.canvas.winfo_height()))
            target = tk.PhotoImage(master=self.root, width=max_w, height=max_h)
            original = self._block_layer_photo(item, True)
            css = {"source_tk": str(source), "native_photo": target,
                   "source_pixels": (source.width(), source.height()), "original_size": (width_px, height_px),
                   "original_photo": original, "using_original": True,
                   "last_pixels": (width_px, height_px), "last_ratio": (1, 1), "native_frames": 0,
                   "ready_ms": 0.0}
            self._proxy.update(css)
            # A delayed Configure/repaint during pointer capture must not tear
            # down the proxy. Keep draw dispatch behind this gesture gate.
            self._restore_draw = self.draw
            self.draw = self._during_gesture_draw
            view = self._block_layers[item.id]
            if view["ink"] is not None:
                self.canvas.itemconfigure(view["ink"], image=target)
        if action["kind"] == "resize":
            # One-off preparation is separate from the per-frame timer.
            self.root.update_idletasks()
            self._proxy["ready_ms"] = (time.perf_counter_ns() - started) / 1e6
        self.set_status("正在%s %s：松开鼠标后应用最终排版；Esc 取消。" % ("移动" if action["kind"] == "move" else "调整大小", item.id))

    def _during_gesture_draw(self):
        if getattr(self, "_drag", None) is None and getattr(self, "_proxy", None) is None:
            restore = getattr(self, "_restore_draw", None)
            if restore is not None:
                self.draw = restore
                self._restore_draw = None
            if restore is not None:
                restore()

    def _apply_proxy_rect(self, rect):
        proxy = self._proxy
        if proxy is None:
            return
        item = self.doc.get_fill(proxy["id"])
        view = self._block_layers[item.id]
        c, z = self.canvas, self.zoom
        tag = "fill_" + item.id
        ox, oy = self.origin
        px, py, pw, ph = rect
        old_px, old_py, orig_w, orig_h = proxy["origin_rect"]
        bx, by, bw, bh = ox + px * z, oy + py * z, pw * z, ph * z
        if proxy["kind"] == "move":
            dx, dy = (px - old_px) * z, (py - old_py) * z
            c.move("fill_" + item.id, dx, dy)
            # The left-hand page tab sits outside the frame and stays fixed
            # relative to the sheet, independently of the block's movement.
            for item_id in self.canvas.find_withtag("block_tab"):
                if tag in self.canvas.gettags(item_id):
                    self.canvas.move(item_id, -dx, -dy)
            proxy["rect"] = list(rect)
            self._sync_block_fields_values(rect)
            return
        # Resize preview: stretch the already-rendered ink tile in native C,
        # then update just the frame and handles. No layout, font lookup,
        # random transform, document mutation or Tk item rebuild per frame.
        c.coords(view["wash"], bx, by, bx + bw, by + bh)
        c.coords(view["outline"], bx, by, bx + bw, by + bh)
        target_pixels = max(1, round(bw)), max(1, round(bh))
        if "native_photo" in proxy and view["ink"] is not None and target_pixels != proxy["last_pixels"]:
            tw, th = target_pixels
            sw, sh = proxy["source_pixels"]
            # Keep a rational integer resample factor close to the requested
            # size; Tk crops to the exact displayed pixel box below. This
            # nearest-neighbour layer is transient feedback only. Release
            # draws the crisp native-zoom raster from the committed layout.
            if target_pixels == proxy["original_size"]:
                # Coming back to the original rectangle needs no resampling:
                # the cached crisp photo is already allocated and visible.
                if not proxy.get("using_original"):
                    c.itemconfigure(view["ink"], image=proxy["original_photo"])
                    proxy["using_original"] = True
                    proxy["last_pixels"] = target_pixels
                return self._finish_proxy_rect(proxy, view, rect, bx, by, bw, bh)
            else:
                # Round the common ratio up so the native output is at least
                # as large as the displayed box. Never tile an undersized
                # output into the unused right/bottom strip.
                ratio = max(tw / sw, th / sh)
                den = RESIZE_RASTER_STEPS
                num = max(1, math.ceil(ratio * den))
                common = math.gcd(num, den)
                z, s = num // common, den // common
            target = proxy["native_photo"]
            try:
                # Preallocated bounds cap the largest requested gesture area;
                # the exact cropped box is set with -to below and by the widget.
                target.tk.call(target.name, "copy", proxy["source_tk"], "-zoom", z, z, "-subsample", s, s,
                               "-to", 0, 0, tw, th, "-compositingrule", "set")
                target.tk.call(target.name, "configure", "-width", tw, "-height", th)
                if proxy.get("using_original"):
                    c.itemconfigure(view["ink"], image=target)
                    proxy["using_original"] = False
                proxy["last_ratio"] = (z, s)
                proxy["native_frames"] += 1
            except tk.TclError:
                # Fallback for a host without a compatible native photo copy.
                # (Normal Windows Tk 9 path never reaches this branch.)
                self._native_resize_fallback(proxy, view, target_pixels)
            proxy["last_pixels"] = target_pixels
        self._finish_proxy_rect(proxy, view, rect, bx, by, bw, bh)

    def _finish_proxy_rect(self, proxy, view, rect, bx, by, bw, bh):
        c = self.canvas
        handles = view["handles"]
        if handles:
            h = 3 * self.ui_scale
            for item_id, (hx, hy) in zip(handles, ((bx, by), (bx + bw, by), (bx, by + bh), (bx + bw, by + bh))):
                c.coords(item_id, hx - h, hy - h, hx + h, hy + h)
        if view["handle"] is not None:
            h = 5 * self.ui_scale
            c.coords(view["handle"], bx + bw - h, by + bh - h, bx + bw + 3 * self.ui_scale, by + bh + 3 * self.ui_scale)
        if view["outline"] is not None:
            c.tag_raise(view["outline"])
        for handle in handles:
            c.tag_raise(handle)
        if view["handle"] is not None:
            c.tag_raise(view["handle"])
        proxy["rect"] = list(rect)
        self._sync_block_fields_values(rect)

    def _native_resize_fallback(self, proxy, view, target_pixels):
        from PIL import ImageTk
        item = self.doc.get_fill(proxy["id"])
        key = (self.doc.pdf_sha256, self.page, item.id, item.layout_sha256, *proxy["source_pixels"], True)
        cached = self._block_bitmap_cache.get(key)
        img = cached[2] if cached is not None else self._render_block_bitmap(item, *proxy["source_pixels"], True)
        tile = img.resize(target_pixels, Image.Resampling.BILINEAR)
        proxy["fallback_photo"] = ImageTk.PhotoImage(tile, master=self.root)
        self.canvas.itemconfigure(view["ink"], image=proxy["fallback_photo"])

    def _sync_block_fields_values(self, rect):
        for key, value in zip(("x_mm", "y_mm", "width_mm", "height_mm"), rect):
            self.vars[key].set(("%.2f" % value).rstrip("0").rstrip("."))

    # ── Mouse interaction on canvas ───────────────────────────────────
    def _hit(self, px, py):
        """Return selected resize handle or innermost fill containing point."""
        mx, my = self.px_to_mm(px, py)
        selected = self.doc.get_fill(self.selected_id) if self.selected_id else None
        if selected and selected.page_number == self.page:
            z = self.zoom
            bx = self.origin[0] + (selected.x_mm + selected.width_mm) * z
            by = self.origin[1] + (selected.y_mm + selected.height_mm) * z
            tolerance = 10 * self.ui_scale
            if abs(px - bx) <= tolerance and abs(py - by) <= tolerance:
                return "resize", selected
            if selected.x_mm <= mx <= selected.x_mm + selected.width_mm and selected.y_mm <= my <= selected.y_mm + selected.height_mm:
                return "move", selected
        for item in reversed(self.doc.fills(self.page)):
            if item.x_mm <= mx <= item.x_mm + item.width_mm and item.y_mm <= my <= item.y_mm + item.height_mm:
                return "move", item
        return None, None

    def on_canvas_motion(self, event):
        if not self.doc or self.preview_mode or getattr(self, "_drag", None) or getattr(self, "_pan", None):
            return
        if getattr(self, "_calibration_picker", None):
            inside = self.inside_page(event.x, event.y)
            self.canvas.configure(cursor="tcross" if inside else "arrow")
            if inside:
                mmx, mmy = self.px_to_mm(event.x, event.y)
                self.zoom_label.configure(text="选参照点  ·  X %.2f / Y %.2f mm  ·  确认后笔尖停在这里" % (mmx, mmy))
            return
        action, item = self._hit(event.x, event.y)
        self.canvas.configure(cursor="fleur" if action == "move" else ("size_nw_se" if action == "resize" else "crosshair"))
        if self.inside_page(event.x, event.y):
            self._update_view_label(self.px_to_mm(event.x, event.y))
        else:
            self._update_view_label()

    def on_canvas_click(self, event):
        if not self.doc or self.preview_mode:
            return
        if self._wheel_preview_active:
            # A click is a deliberate edit gesture: finish the view first so
            # its hit target, handles and move proxy are visible and current.
            self._discard_wheel_preview()
            self.draw()
        self.canvas.focus_set()
        if not self.inside_page(event.x, event.y):
            self.clear_selection()
            return
        if getattr(self, "_calibration_picker", None):
            mx, my = self.px_to_mm(event.x, event.y)
            self._calibration_picker["x"].set("%.3f" % max(0.0, mx))
            self._calibration_picker["y"].set("%.3f" % max(0.0, my))
            self.picker_error.configure(text="")
            self.draw()
            self.set_status("已选页面参照点 (%.3f, %.3f) mm。下一步把真实笔尖停在这里；无需录入控制器坐标。" % (mx, my))
            return
        action, item = self._hit(event.x, event.y)
        if action in ("move", "resize"):
            if item.id != self.selected_id:
                self.select_fill(item.id)
                item = self.doc.get_fill(item.id)
            self._drag = {"kind": action, "id": item.id, "press_px": [event.x, event.y], "start_mm": list(self.px_to_mm(event.x, event.y)), "start_rect": [item.x_mm, item.y_mm, item.width_mm, item.height_mm]}
            self.canvas.configure(cursor="fleur" if action == "move" else "size_nw_se")
            return
        self._drag = {"kind": "new", "start_mm": list(self.px_to_mm(event.x, event.y)), "start_px": [event.x, event.y]}
        self._drag_marker = None
        self._drag_size_item = None

    def on_canvas_drag(self, event):
        action = getattr(self, "_drag", None)
        if not self.doc or self.preview_mode or not action:
            return
        z = self.zoom
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        if action["kind"] == "new":
            ox, oy = self.origin
            mx, my = self.px_to_mm(*self._clamp_to_page(event.x, event.y))
            x0, y0 = action["start_mm"]
            x, y = min(x0, mx), min(y0, my)
            width, height = abs(mx - x0), abs(my - y0)
            if self._drag_marker is None:
                self._drag_marker = self.canvas.create_rectangle(ox + x * z, oy + y * z, ox + (x + width) * z, oy + (y + height) * z, outline="#9d5938", width=2, dash=(5, 3))
                self._drag_size_item = self.canvas.create_text(ox + (x + width) * z, oy + (y + height) * z + 3, text="", anchor="ne", fill="#9d5938", font=("Microsoft YaHei UI", 9), tags=("drag_size",))
            else:
                self.canvas.coords(self._drag_marker, ox + x * z, oy + y * z, ox + (x + width) * z, oy + (y + height) * z)
                self.canvas.coords(self._drag_size_item, ox + (x + width) * z, oy + (y + height) * z + 3)
            self.canvas.itemconfigure(self._drag_size_item, text="%.1f × %.1f mm" % (width, height))
            return
        if self._proxy is None:
            self._begin_proxy(action)
        start = action["start_rect"]
        mx, my = self.px_to_mm(event.x, event.y)
        sx, sy = action["start_mm"]
        if action["kind"] == "move":
            dx = max(-start[0], min(wmm - start[0] - start[2], mx - sx))
            dy = max(-start[1], min(hmm - start[1] - start[3], my - sy))
            rect = [round(start[0] + dx, 2), round(start[1] + dy, 2), start[2], start[3]]
        else:
            width = max(4.0, start[2] + mx - sx)
            height = max(4.0, start[3] + my - sy)
            width = min(width, wmm - start[0])
            height = min(height, hmm - start[1])
            rect = [start[0], start[1], round(width, 2), round(height, 2)]
        if rect != self._proxy["rect"]:
            self._apply_proxy_rect(rect)

    def _commit_transform(self, action):
        proxy = self._proxy
        self._drag = None
        self._proxy = None
        self._proxy_masks = None
        if proxy is None:
            return
        rect = proxy["rect"]
        self.draw()
        if rect == action["start_rect"]:
            # A click without movement must leave no stale masks or formatting.
            return
        try:
            item = self.doc.update_fill(action["id"], x_mm=rect[0], y_mm=rect[1], width_mm=rect[2], height_mm=rect[3])
        except PaperInkError as exc:
            self.draw()
            self.state_label.configure(text=str(exc), bg="#f9e6e1", fg="#a3302c")
            self.set_status("未应用变换：%s" % exc)
            return
        self._after_fill_changed()
        self._sync_block_fields(item)
        self.refresh_editor_state()
        self.refresh_source()
        self.draw()
        self.refresh_sidebar()
        self._set_dock_state()
        self.set_status("%s %s 已更新（%.2f, %.2f mm；%.2f × %.2f mm）。%s" % (
            "已移动" if action["kind"] == "move" else "已调整大小", item.id, item.x_mm, item.y_mm, item.width_mm, item.height_mm,
            "松开后已按新区域重排；保存前都只是未保存修改。" if action["kind"] == "resize" else "G-code 未自动导出，需要时重新生成并核对。"))

    def on_canvas_release(self, event):
        action = getattr(self, "_drag", None)
        if not action or not self.doc:
            return
        if action["kind"] in ("move", "resize"):
            if getattr(event, "keysym", "") == "Escape":
                self.cancel_transform()
                return
            self._commit_transform(action)
            return
        self._drag = None
        if self._drag_marker is not None:
            self.canvas.delete(self._drag_marker)
            self._drag_marker = None
        if self._drag_size_item is not None:
            self.canvas.delete(self._drag_size_item)
            self._drag_size_item = None
        sx, sy = action["start_mm"]
        ex, ey = self.px_to_mm(*self._clamp_to_page(event.x, event.y))
        x, y, width, height = min(sx, ex), min(sy, ey), abs(ex - sx), abs(ey - sy)
        if width < 4.0 or height < 5.0:
            self.set_status("要新建填写区，请在纸面空白处按住鼠标拖动，至少 4 × 5 mm。")
            return
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        x, y = max(0.0, min(x, wmm - 4.0)), max(0.0, min(y, hmm - 5.0))
        width, height = min(width, wmm - x), min(height, hmm - y)
        try:
            chosen = self._resolved_font_key if self._resolved_font_key in self.catalog.fonts else self.catalog.font_choices()[0][0]
            item = self.doc.add_fill(self.page, round(x, 2), round(y, 2), round(width, 2), round(height, 2), font_key=chosen)
            self.doc.layout(self.page)
            self.dirty = True
            self._preview_paths_cache = None
            self.select_fill(item.id)
            self.text_edit.focus_set()
            self.set_status("已在第 %d 页新建 %s（%.1f × %.1f mm）。现在输入要新增的正文。" % (self.page, item.id, item.width_mm, item.height_mm))
            self.refresh_all()
        except PaperInkError as exc:
            self.error("无法新建填写区", exc)

    # ── Wheel zoom and right-button drag pan ─────────────────────────
    def _wheel_overview(self):
        """Flattened screen-only page for interpolating during a wheel gesture.

        The PDF and authored ink are read only. The modest-resolution result is
        cached until the page, selected block or frozen ink changes; it is not
        rebuilt for each wheel notch. Returns (PIL RGB image, page width mm,
        page height mm).
        """
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        if self.preview_mode:
            if self.preview_image is None:
                self.render_preview()
            return self.preview_image, wmm, hmm
        dpi = self._wheel_preview_dpi()
        selected = self.selected_id
        items = tuple((item.id, item.x_mm, item.y_mm, item.width_mm, item.height_mm,
                       item.layout_state, item.layout_sha256 if item.layout else None,
                       bool(item.layout), bool(item.text.strip()), item.id == selected)
                      for item in self.doc.fills(self.page))
        key = (self.doc.pdf_sha256, self.page, dpi, wmm, hmm, items)
        cached = getattr(self, "_wheel_overview_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1], wmm, hmm
        overview = self._wheel_base_bitmap(dpi).copy()
        density_x, density_y = overview.width / wmm, overview.height / hmm
        draw = None
        for item in self.doc.fills(self.page):
            left, top = round(item.x_mm * density_x), round(item.y_mm * density_y)
            right = min(overview.width, max(left + 1, round((item.x_mm + item.width_mm) * density_x)))
            bottom = min(overview.height, max(top + 1, round((item.y_mm + item.height_mm) * density_y)))
            if left < 0 or top < 0 or left >= overview.width or top >= overview.height or right <= left or bottom <= top:
                continue
            is_selected = item.id == selected
            if item.layout_state == "valid" and item.layout:
                tile = self._render_block_bitmap(item, right - left, bottom - top, is_selected, density=density_x)
                overview.paste(tile, (left, top))
            else:
                color = WASH_ERROR if item.layout_state in ("missing", "overflow") else (WASH_SELECTED if is_selected else WASH_IDLE)
                draw = draw or ImageDraw.Draw(overview)
                draw.rectangle((left, top, right - 1, bottom - 1), fill=color)
        self._wheel_overview_cache = (key, overview)
        return overview, wmm, hmm

    def _wheel_base_bitmap(self, dpi):
        """RGB PDF raster for previews, independent of the crisp zoom DPI."""
        key = (self.doc.pdf_sha256, self.page, dpi)
        current = getattr(self, "_wheel_base_cache", None)
        if current is not None and current[0] == key:
            return current[1]
        if self._source_bitmap is not None and self._source_key is not None and self._source_key[0:2] == key[0:2] and self._source_dpi == dpi:
            base = self._source_bitmap
        else:
            raw = self.doc.render(self.page, dpi)
            base = Image.open(io.BytesIO(raw)).convert("RGB")
            self.images[self.page] = raw
        self._wheel_base_cache = (key, base)
        return base

    def on_canvas_wheel(self, event):
        if not self.doc or not getattr(event, "delta", 0) or getattr(self, "_drag", None) or getattr(self, "_pan", None):
            return "break"
        self._end_transform_preview()
        old = self.zoom
        px, py = event.x, event.y
        mmx, mmy = self.px_to_mm(px, py)
        steps = int(event.delta) / 120.0
        fit = self._fit_zoom()
        target = max(fit * 0.25, min(self._max_zoom(), old * (ZOOM_FACTOR ** steps)))
        if abs(target - old) < 1e-9:
            if self._wheel_preview_active:
                self._keep_wheel_awake()
            return "break"
        self.zoom = target
        self._view_mode, self._view_page = "free", self.page
        self.origin = [px - mmx * target, py - mmy * target]
        # Zooming in keeps the pointer anchor even with extra margin on an
        # axis that still fits. Zooming back below fit recentres that axis.
        self._clamp_view_origin(center_fit=target < old)
        self._update_view_label()
        # All scroll input just updates the view state. One idle frame paints
        # the accumulated result, rather than replaying every wheel notch.
        if self._wheel_frame_pending is None:
            self._wheel_frame_pending = self.root.after_idle(self._wheel_frame)
        self._keep_wheel_awake()
        return "break"

    def _keep_wheel_awake(self):
        old = self._wheel_finish_pending
        if old is not None:
            try:
                self.root.after_cancel(old)
            except tk.TclError:
                pass
        self._wheel_preview_active = True
        self._wheel_finish_pending = self.root.after(WHEEL_SETTLE_MS, self._finish_wheel_preview)

    def _wheel_frame(self):
        self._wheel_frame_pending = None
        if not self._wheel_preview_active or not self.doc or not self.canvas.winfo_exists():
            return
        if getattr(self, "_drag", None):
            self._discard_wheel_preview()
            return
        try:
            self._render_wheel_preview()
        except (tk.TclError, ValueError, OSError):
            self._wheel_errors = getattr(self, "_wheel_errors", 0) + 1
            # Unusual page/display failures fall back to the normal exact draw.
            self._discard_wheel_preview()
            if self.doc and self.canvas.winfo_exists():
                self.draw()

    def _render_wheel_preview(self):
        """Paint the current view state into one persistent screen buffer.

        The overlay is transient and screen-only. Layout, frozen pen strokes,
        selection, save state and exported data never change here. On settle
        the normal draw replaces this interpolated preview with crisp native
        PDF/ink layers at the final scale.
        """
        c = self.canvas
        cw, ch = c.winfo_width(), c.winfo_height()
        if cw < 2 or ch < 2:
            return
        view = getattr(self, "_wheel_view", None)
        if view is None or view["size"] != (cw, ch):
            if view is not None:
                self._drop_wheel_view()
            c.create_rectangle(0, 0, cw, ch, fill=CANVAS_BACKGROUND, outline="", tags=("wheel_preview", "wheel_backing"))
            view = {"size": (cw, ch), "item": None}
            self._wheel_view = view
        ox, oy = self.origin
        z = self.zoom
        wmm, hmm = self.doc.page_sizes_mm[self.page - 1]
        # Visible part of the sheet, inset by half a pixel so a page starting
        # just outside the viewport still begins at the right screen pixel.
        ix0, iy0 = max(0, int(math.ceil(ox))), max(0, int(math.ceil(oy)))
        ix1, iy1 = min(cw, int(math.floor(ox + wmm * z))), min(ch, int(math.floor(oy + hmm * z)))
        # The opaque canvas rectangle beneath the overlay supplies clean matte
        # wherever the shrinking page no longer covers the viewport. Only the
        # visible page viewport is resampled and uploaded.
        photo = None
        if ix1 > ix0 and iy1 > iy0:
            overview, _, _ = self._wheel_overview()
            density_x, density_y = overview.width / wmm, overview.height / hmm
            box = ((ix0 - ox) / z * density_x, (iy0 - oy) / z * density_y,
                   (ix1 - ox) / z * density_x, (iy1 - oy) / z * density_y)
            box = (max(0.0, box[0]), max(0.0, box[1]), min(float(overview.width), box[2]), min(float(overview.height), box[3]))
            if box[2] > box[0] and box[3] > box[1]:
                # Nearest-neighbour at the exact viewport box is the fast
                # intermediate view; the settled native layers are crisp.
                piece = overview.resize((ix1 - ix0, iy1 - iy0), Image.Resampling.NEAREST, box=box)
                photo = ImageTk.PhotoImage(piece, master=self.root)
                if view["item"] is None:
                    view["item"] = c.create_image(ix0, iy0, image=photo, anchor="nw", tags=("wheel_preview", "wheel_picture"))
                else:
                    c.coords(view["item"], ix0, iy0)
                    c.itemconfigure(view["item"], image=photo, state="normal")
        elif view["item"] is not None:
            # If the pointer anchors zoom in the margin, the page can slide
            # completely off-screen. Do not leave last frame's picture shown.
            c.itemconfigure(view["item"], state="hidden")
        view["photo"] = photo
        self._wheel_frames_rendered = getattr(self, "_wheel_frames_rendered", 0) + 1

    def _finish_wheel_preview(self):
        self._wheel_finish_pending = None
        if not self._wheel_preview_active:
            return
        self._discard_wheel_preview()
        if self.doc and self.canvas.winfo_exists():
            self.draw()

    def _discard_wheel_preview(self):
        """Cancel lightweight wheel callbacks and remove their overlay."""
        active = bool(getattr(self, "_wheel_preview_active", False))
        for key in ("_wheel_frame_pending", "_wheel_finish_pending"):
            ticket = getattr(self, key, None)
            if ticket is not None:
                try:
                    self.root.after_cancel(ticket)
                except tk.TclError:
                    pass
                setattr(self, key, None)
        self._wheel_preview_active = False
        self._drop_wheel_view()
        return active

    def _drop_wheel_view(self):
        self._wheel_view = None
        canvas = getattr(self, "canvas", None)
        if canvas is not None:
            try:
                canvas.delete("wheel_preview")
            except tk.TclError:
                pass

    def on_canvas_pan_start(self, event):
        if not self.doc or getattr(self, "_drag", None):
            return "break"
        if self._wheel_preview_active:
            self._discard_wheel_preview()
            self.draw()
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        pw, ph = self.page_size_px()
        if pw <= cw + 0.5 and ph <= ch + 0.5:
            return "break"
        self._pan = {"px": [event.x, event.y], "origin": list(self.origin)}
        self.canvas.configure(cursor="fleur")
        return "break"

    def on_canvas_pan_drag(self, event):
        pan = getattr(self, "_pan", None)
        if not pan or not self.doc or getattr(self, "_drag", None):
            return "break"
        old = self.origin[:]
        self.origin = [pan["origin"][0] + event.x - pan["px"][0], pan["origin"][1] + event.y - pan["px"][1]]
        self._clamp_view_origin(center_fit=False)
        dx, dy = self.origin[0] - old[0], self.origin[1] - old[1]
        if dx or dy:
            self.canvas.move("all", dx, dy)
        return "break"

    def on_canvas_pan_end(self, event):
        if getattr(self, "_pan", None) is not None:
            self._pan = None
            self.canvas.configure(cursor="tcross" if getattr(self, "_calibration_picker", None) and not self.preview_mode else "arrow")
            self._update_view_label()
        return "break"

    def _on_escape(self, event=None):
        if getattr(self, "_drag", None) or getattr(self, "_proxy", None):
            return self.cancel_transform()
        self.clear_selection()
        return "break"

    def cancel_transform(self):
        """Escape or lost pointer capture restores the unchanged selected block."""
        if getattr(self, "_drag", None) or getattr(self, "_proxy", None):
            self._drag = None
            self._end_transform_preview()
        if self.doc:
            self.draw()
            self.refresh_sidebar()
            if self.selected_id:
                self._sync_block_fields(self.doc.get_fill(self.selected_id))
            self.set_status("已取消移动或调整大小，填写块保持在原位置。")
        return "break"
