# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Paper-origin alignment dialog. No machine coordinates or hardware access.

The page feature is chosen on the read-only PDF. The operator physically puts
the nib there, then confirms. The point is the zero of page-relative motion.
This program never moves a motor or reads a controller.

All coordinates shown here are millimetres measured from the PDF top-left;
the output G-code uses incremental XY from the manually aligned stationary nib.
"""

from __future__ import annotations

import io
import math
import tkinter as tk

from PIL import Image, ImageTk

from .core import PaperInkError
from .display import scale_window_metrics, ui_scale, work_area


UI = "Microsoft YaHei UI"
P = {
    "panel": "#f8f5ee", "paper": "#fffcf5", "line": "#d7d0c1",
    "ink": "#21352f", "muted": "#68726a", "teal": "#12636a", "tealpale": "#e6f1ee",
    "soft": "#ece8dd", "button": "#e4dfd3", "error": "#a3302c", "errbg": "#f9e6e1",
    "accent": "#9d5938", "hint": "#775020", "hintbg": "#fbefd9",
}


class CalibrationDialog:
    """A modal dialog for one printed page. Only the explicit save commits."""

    INSET_DPI = 300
    INSET_W, INSET_H = 538, 184

    def __init__(self, app, anchor_mm, existing=None):
        self.app = app
        self.doc = app.doc
        self.page = app.page
        self.saved = False
        self._inset_photo = None
        self._anchor_px = None
        self._inset_raster = None
        self._inset_raster_key = None
        self._inset_size = None
        self.window = tk.Toplevel(app.root)
        self.window.ui_scale = getattr(app, "ui_scale", ui_scale(app.root))
        self.window._paperink_metrics = False
        self.window.title("纸张原点 · 实物对位 · 域笔PenLocus")
        self.window.configure(bg=P["panel"])
        self.window.transient(app.root)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        self.window.bind("<Escape>", lambda e: self.cancel())
        existing_valid = existing if existing is not None and existing.is_valid else None
        self.anchor_x = tk.StringVar(value="%.3f" % (existing_valid.origin_page_mm[0] if existing_valid else anchor_mm[0]))
        self.anchor_y = tk.StringVar(value="%.3f" % (existing_valid.origin_page_mm[1] if existing_valid else anchor_mm[1]))
        self.pen_ready = tk.BooleanVar(value=False)

        # Reserve the action row before the explanatory body.  A font or DPI
        # change must never push the only save action outside the window.
        buttons = tk.Frame(self.window, bg=P["panel"])
        buttons.pack(side="bottom", fill="x", padx=25, pady=(3, 15))
        self.commit_status = tk.Label(self.window, text="", bg=P["hintbg"], fg=P["hint"],
                                      font=(UI, 9), anchor="w", justify="left", padx=10, pady=5)
        self.commit_status.pack(side="bottom", fill="x", padx=25, pady=(2, 3))

        body = tk.Frame(self.window, bg=P["panel"])
        body.pack(fill="both", expand=True, padx=25, pady=(17, 4))
        tk.Label(body, text="把笔尖对准纸上的原点", bg=P["panel"], fg=P["ink"], font=(UI, 17, "bold")).pack(anchor="w")
        tk.Label(body, text="第 %d 页 / 共 %d 页   ·   这里只记录对位，不读取控制器" % (self.page, self.doc.page_count), bg=P["panel"], fg=P["teal"], font=(UI, 10)).pack(anchor="w", pady=(2, 8))
        tk.Label(
            body, justify="left", anchor="w", bg=P["panel"], fg=P["muted"], font=(UI, 9), wraplength=550,
            text="① 在只读 PDF 上选一个看得见的印刷参照点（下面可放大核对）。\n② 放好纸，手动把真实笔尖停在这个点上，抬笔准备书写。\n③ 勾选后，点下方「确认原点」；回到主窗再点「保存」。此处就是笔迹 (0,0)；右、下均为正方向。",
        ).pack(anchor="w", fill="x")
        tk.Label(body, text="只读底稿局部放大  ·  300 DPI  ·  点击图中的目标印刷特征可微调", bg=P["panel"], fg=P["muted"], font=(UI, 9), anchor="w").pack(fill="x", pady=(8, 3))
        self.inset = tk.Canvas(body, width=self.INSET_W, height=self.INSET_H, bg="#e1ddd3", highlightbackground=P["line"], highlightthickness=1, cursor="crosshair", takefocus=True)
        self.inset.pack(anchor="w")
        self.inset.bind("<Button-1>", self.on_inset_click)
        anchor_row = tk.Frame(body, bg=P["panel"])
        anchor_row.pack(fill="x", pady=(7, 2))
        tk.Label(anchor_row, text="所选点在页面上的位置（mm）", bg=P["panel"], fg=P["ink"], font=(UI, 9)).pack(side="left", padx=(0, 8))
        self.anchor_x_entry = self._entry(anchor_row, self.anchor_x, 8, "所选原点在页面上的 X，单位毫米")
        tk.Label(anchor_row, text="X", bg=P["panel"], fg=P["muted"], font=(UI, 9)).pack(side="left", padx=(3, 3))
        self.anchor_y_entry = self._entry(anchor_row, self.anchor_y, 8, "所选原点在页面上的 Y，单位毫米")
        tk.Label(anchor_row, text="Y", bg=P["panel"], fg=P["muted"], font=(UI, 9)).pack(side="left", padx=(3, 11))
        self._button(anchor_row, "刷新放大图", self.refresh_inset_from_fields, quiet=True, small=True).pack(side="left")
        tk.Label(body, text="PDF 从哪里量：页面左上角起，向右 X、向下 Y。这里不是机器表头上的数。", bg=P["panel"], fg=P["muted"], font=(UI, 8), anchor="w").pack(fill="x", pady=(1, 0))

        tickbox = tk.Frame(body, bg=P["tealpale"], padx=13, pady=12)
        tickbox.pack(fill="x", pady=(10, 8))
        self.confirm_check = tk.Checkbutton(tickbox, text="我的真实笔尖已经停在这个印刷点上", variable=self.pen_ready,
                                            bg=P["tealpale"], fg=P["ink"], selectcolor="#d9ece5", activebackground=P["tealpale"],
                                            activeforeground=P["ink"], font=(UI, 10, "bold"), anchor="w", cursor="hand2", bd=0, highlightthickness=0)
        self.confirm_check.pack(anchor="w", fill="x")
        tk.Label(tickbox, text="以后机器从你停的这个位置开始，按纸面右、下的毫米位移书写；\n无需把控制器归零，也无需抄写 X/Y 或选择轴反向。", bg=P["tealpale"], fg=P["ink"], font=(UI, 9), justify="left", anchor="w").pack(fill="x", pady=(5, 0))
        self.formula_label = tk.Label(body, bg=P["soft"], fg=P["ink"], font=(UI, 9), justify="left", anchor="w", padx=11, pady=9)
        self.formula_label.pack(fill="x", pady=(3, 3))
        self.error_label = tk.Label(body, text="", bg=P["panel"], fg=P["error"], font=(UI, 9), anchor="w", justify="left", wraplength=550)
        self.error_label.pack(fill="x", pady=(2, 2))
        if existing is not None and (existing.is_valid or existing.legacy_registration):
            self._button(buttons, "清除本页原点", self.clear_existing, quiet=True).pack(side="left")
        self.save_button = self._button(buttons, "确认原点", self.save, primary=True)
        self.save_button.pack(side="right")
        self._button(buttons, "取消", self.cancel, quiet=True).pack(side="right", padx=7)

        self.pen_ready.trace_add("write", lambda *_args: self.refresh_formula())
        for var in (self.anchor_x, self.anchor_y):
            var.trace_add("write", lambda *_args: self._origin_edited())
        self.anchor_x_entry.bind("<Return>", lambda e: self.refresh_inset_from_fields())
        self.anchor_y_entry.bind("<Return>", lambda e: self.refresh_inset_from_fields())
        self.refresh_formula()
        scale_window_metrics(self.window, self.window.ui_scale)
        self.window._paperink_metrics = True
        # Lay out the enlarged canvas before choosing the crop.  The source
        # raster must cover the full physical widget, not just its unscaled
        # logical size.  A later resize can re-crop through the Configure event.
        self.inset.bind("<Configure>", self._on_inset_configure)
        self.refresh_inset_from_fields(show_error=False)
        self.window.update_idletasks()
        # Size to the fonts actually used on this display.  The old fixed
        # 650-pixel height was smaller than the requested layout here and
        # silently hid the confirmation buttons.
        natural_w, natural_h = self.window.winfo_reqwidth(), self.window.winfo_reqheight()
        s = self.window.ui_scale
        width = max(round(606 * s), natural_w)
        height = max(round(650 * s), natural_h)
        self.window.minsize(min(round(606 * s), width), min(round(650 * s), height))
        area = work_area()
        if area:
            left, top, avail_w, avail_h = area
            width, height = min(width, avail_w - 24), min(height, avail_h - 88)
            x = max(left + 16, min(app.root.winfo_rootx() + round(300 * s), left + avail_w - width - 16))
            y = max(top + 12, min(app.root.winfo_rooty() + round(30 * s), top + avail_h - height - 16))
        else:
            x, y = app.root.winfo_rootx() + round(300 * s), app.root.winfo_rooty() + round(30 * s)
        self.window.geometry("%dx%d+%d+%d" % (
            width, height, x, y,
        ))
        self.window.update_idletasks()
        self.window.grab_set()
        self.confirm_check.focus_set()

    def _origin_edited(self):
        if getattr(self, "pen_ready", None) is not None:
            self.pen_ready.set(False)
            self.refresh_formula()

    def _entry(self, parent, variable, width, accessible):
        entry = tk.Entry(parent, textvariable=variable, width=width, bg=P["paper"], fg=P["ink"], insertbackground=P["ink"], relief="flat", highlightthickness=1, highlightbackground=P["line"], highlightcolor=P["teal"], font=(UI, 10), justify="right")
        entry.pack(side="left", ipady=4)
        entry._paperink_label = accessible
        return entry

    def _button(self, parent, text, command, primary=False, quiet=False, small=False):
        return tk.Button(parent, text=text, command=command, font=(UI, 9 if small else 10), relief="flat", bd=0, padx=9 if small else 13, pady=4 if small else 7, cursor="hand2",
                         bg=P["teal"] if primary else (P["soft"] if quiet else P["button"]), fg="#fffdf7" if primary else P["ink"],
                         activebackground="#0f5257" if primary else "#d8d0c0", activeforeground="#ffffff" if primary else P["ink"])

    def _origin(self):
        try:
            ax, ay = float(self.anchor_x.get().strip()), float(self.anchor_y.get().strip())
            wm, hm = self.doc.page_sizes_mm[self.page - 1]
            if not (math.isfinite(ax) and math.isfinite(ay) and 0 <= ax <= wm and 0 <= ay <= hm):
                return None
            return ax, ay
        except (ValueError, AttributeError):
            return None

    def refresh_formula(self):
        if self.pen_ready.get():
            self.commit_status.configure(
                text="已勾选，但原点尚未保存。\n请点下方「确认原点」，回到主窗后再点「保存」。",
                bg="#fbe9c9", fg=P["hint"])
        else:
            self.commit_status.configure(
                text="停好笔尖后勾选上方确认框。\n勾选不等于保存，还需点下方「确认原点」。",
                bg=P["hintbg"], fg=P["hint"])
        origin = self._origin()
        if origin is None:
            self.formula_label.configure(text="输出规则（单位 mm）\n笔迹位置 = 页面位置 − 所选印刷原点     X向右增大，Y向下增大")
            return
        ax, ay = origin
        self.formula_label.configure(
            text="这个点 (%.3f, %.3f) 是页面位置；对到笔尖后就是笔迹原点 (0, 0)。\n从笔尖向右 10 mm、向下 10 mm，对应页面 (%.3f, %.3f)。\n输出指令只写相对笔尖起点的位移；不是控制器的绝对坐标数。"
            % (ax, ay, ax + 10.0, ay + 10.0)
        )

    def _inset_pixels(self):
        """Interior pixels available for the PDF close-up, excluding its border."""
        c = self.inset
        border = 2 * int(c.cget("highlightthickness"))
        width, height = c.winfo_width(), c.winfo_height()
        # Before the window is mapped winfo_width is 1.  The configured canvas
        # width/height is the interior size (Tk adds the highlight separately).
        if width <= 1:
            width = int(c.cget("width"))
        else:
            width -= border
        if height <= 1:
            height = int(c.cget("height"))
        else:
            height -= border
        return max(1, width), max(1, height)

    def _on_inset_configure(self, event):
        border = 2 * int(self.inset.cget("highlightthickness"))
        size = (max(1, event.width - border), max(1, event.height - border))
        if size != self._inset_size:
            self.refresh_inset_from_fields(show_error=False)

    def refresh_inset_from_fields(self, show_error=True):
        origin = self._origin()
        if origin is None:
            if show_error:
                self.error_label.configure(text="放大图需要位于本页内的有效原点 X / Y。")
            width, height = self._inset_pixels()
            self._inset_size = (width, height)
            self.inset.delete("all")
            self.inset.create_text(width // 2, height // 2, text="请点左侧 PDF 选择一个页面内参照点", fill=P["muted"], font=(UI, 10))
            self._inset_photo = None
            self._anchor_px = None
            return
        ax, ay = origin
        self.error_label.configure(text="")
        ratio = self.INSET_DPI / 25.4
        source_key = (self.doc.pdf_sha256, self.page, self.INSET_DPI)
        if self._inset_raster_key != source_key or self._inset_raster is None:
            self._inset_raster = Image.open(io.BytesIO(self.doc.render(self.page, self.INSET_DPI))).convert("RGB")
            self._inset_raster_key = source_key
        source = self._inset_raster
        page_px_w, page_px_h = source.size
        width, height = self._inset_pixels()
        self._inset_size = (width, height)
        ax_px, ay_px = ax * ratio, ay * ratio
        left, top = int(round(ax_px - width / 2)), int(round(ay_px - height / 2))
        # Crop the actual interior pixel box at native 300 DPI.  Near a page
        # edge the missing part is explicitly matte, never a cropped-off strip
        # or a stretched preview.  No upscaling is applied.
        view = Image.new("RGB", (width, height), "#e1ddd3")
        source_left, source_top = max(0, left), max(0, top)
        source_right, source_bottom = min(page_px_w, left + width), min(page_px_h, top + height)
        if source_right > source_left and source_bottom > source_top:
            crop = source.crop((source_left, source_top, source_right, source_bottom))
            view.paste(crop, (source_left - left, source_top - top))
        self._inset_photo = ImageTk.PhotoImage(view, master=self.window)
        self.inset.delete("all")
        self.inset.create_image(0, 0, image=self._inset_photo, anchor="nw")
        self._anchor_px = (ax_px - left, ay_px - top)
        cx, cy = self._anchor_px
        self.inset.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=P["teal"], width=1)
        for a, b in ((cx - 20, cy - 7), (cx + 7, cy + 20)):
            self.inset.create_line(a, cy, b, cy, fill=P["teal"], width=1)
        for a, b in ((cy - 20, cy - 7), (cy + 7, cy + 20)):
            self.inset.create_line(cx, a, cx, b, fill=P["teal"], width=1)
        self.inset.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=P["teal"], outline="#fffdf7")
        self.inset.configure(cursor="crosshair")

    def on_inset_click(self, event):
        origin = self._origin()
        if self._anchor_px is None or origin is None:
            return
        ax, ay = origin
        ratio = self.INSET_DPI / 25.4
        wm, hm = self.doc.page_sizes_mm[self.page - 1]
        nx = round(max(0.0, min(wm, ax + (event.x - self._anchor_px[0]) / ratio)), 3)
        ny = round(max(0.0, min(hm, ay + (event.y - self._anchor_px[1]) / ratio)), 3)
        self.anchor_x.set("%.3f" % nx)
        self.anchor_y.set("%.3f" % ny)
        self.pen_ready.set(False)  # Move the reticle -> operator must re-align nib.
        self.refresh_inset_from_fields()

    def save(self):
        origin = self._origin()
        if origin is None:
            self.error_label.configure(text="请选择一个位于本页范围内的有限页面坐标。")
            return
        if self.pen_ready.get() is not True:
            self.error_label.configure(text="请先手动把真实笔尖停在所选印刷点上，再勾选确认；程序不会替你移动笔。")
            return
        try:
            self.doc.set_calibration(self.page, origin_page_mm=origin, pen_at_origin=True)
        except PaperInkError as exc:
            self.error_label.configure(text=str(exc))
            return
        self.saved = True
        self.app.calibration_changed()
        self.app.set_status("第 %d 页已确认纸张原点 (%.3f, %.3f) mm。请点主窗「保存」把对位写入工程；向右/下为正，未发送任何指令。" % (self.page, *origin))
        self.window.destroy()

    def clear_existing(self):
        self.doc.clear_calibration(self.page)
        self.saved = True
        self.app.calibration_changed()
        self.app.set_status("已清除第 %d 页的纸张原点，文字和墨迹预览保留；重新确认前不能出码。" % self.page)
        self.window.destroy()

    def cancel(self):
        self.window.destroy()


def open_calibration_dialog(app, anchor_mm):
    dialog = CalibrationDialog(app, anchor_mm, existing=app.doc.calibration(app.page))
    app.calibration_dialog = dialog
    try:
        app.root.wait_window(dialog.window)
    finally:
        if getattr(app, "calibration_dialog", None) is dialog:
            app.calibration_dialog = None
    return dialog.saved
