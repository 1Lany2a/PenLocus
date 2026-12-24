# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Own-window controls for reproducible per-block handwriting variation.

No hardware, no global random state, no mutation of the glyph catalogue.
Changing only the seed or strengths regenerates the same editable text;
neither original PDF nor saved project is auto-overwritten.
"""
from __future__ import annotations

import random
import tkinter as tk
from tkinter import ttk

from .core import DEFAULT_VARIATION_STRENGTH, VARIATION_STRENGTH_FIELDS
from .display import scale_window_metrics, ui_scale, work_area


LABELS = {
    "height": "字的高度（高矮）",
    "width": "字的宽度（宽窄）",
    "rotation": "整字倾斜角度",
    "stroke": "每笔伸缩 / 转动 / 偏移",
    "bend": "整字平滑弯曲",
}


class VariationDialog:
    def __init__(self, app):
        self.app = app
        self.doc = app.doc
        self.fill_id = app.selected_id
        item = self.doc.get_fill(self.fill_id)
        self.window = tk.Toplevel(app.root)
        self.window.ui_scale = getattr(app, "ui_scale", ui_scale(app.root))
        self.window._paperink_metrics = False
        self.window.title("随机手写变化 · 当前填写块")
        self.window.configure(bg="#f8f5ee")
        self.window.transient(app.root)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.geometry("590x515+%d+%d" % (
                max(16, min(app.root.winfo_rootx() + 360, self.window.winfo_screenwidth() - 620)),
                max(16, min(app.root.winfo_rooty() + 120, self.window.winfo_screenheight() - 550))))
        self.window.resizable(False, False)
        self.enabled = tk.BooleanVar(value=item.variation_enabled)
        self.percent = {k: tk.DoubleVar(value=getattr(item, "variation_" + k)) for k in LABELS}
        self.seed = tk.StringVar(value=str(item.variation_seed))
        self._busy = False

        outer = tk.Frame(self.window, bg="#f8f5ee")
        outer.pack(fill="both", expand=True, padx=22, pady=16)
        tk.Label(outer, text="随机手写变化", bg="#f8f5ee", fg="#21352f", font=("Microsoft YaHei UI", 16, "bold"), anchor="w").pack(fill="x")
        tk.Label(outer, text="本设置只改变当前填写块的新增笔迹，不改底稿、字体资产或手写字库。",
                 bg="#f8f5ee", fg="#68726a", font=("Microsoft YaHei UI", 9), anchor="w").pack(fill="x", pady=(2, 8))
        self.toggle = tk.Checkbutton(
            outer, text="启用：每次落字有独立形态，预览与导出保持同一次结果",
            variable=self.enabled, command=self.apply_switch, bg="#f8f5ee", fg="#21352f",
            selectcolor="#f0e4d1", activebackground="#f8f5ee", activeforeground="#21352f",
            font=("Microsoft YaHei UI", 10, "bold"), anchor="w", cursor="hand2")
        self.toggle.pack(fill="x")
        tk.Label(outer, text="50 是默认强度（原版范围的一半）；100 是各随机范围的原版尺度；0 关闭对应一层。",
                 bg="#f8f5ee", fg="#68726a", font=("Microsoft YaHei UI", 8), anchor="w", justify="left", wraplength=540).pack(fill="x", pady=(2, 8))

        body = tk.Frame(outer, bg="#f1ede3", padx=12, pady=10)
        body.pack(fill="x")
        body.columnconfigure(1, weight=1)
        self.scales, self.values = {}, {}
        for row, (key, label) in enumerate(LABELS.items()):
            tk.Label(body, text=label, bg="#f1ede3", fg="#21352f", font=("Microsoft YaHei UI", 9), anchor="w").grid(row=row, column=0, sticky="w", pady=4)
            scale = ttk.Scale(body, from_=0, to=100, orient="horizontal", variable=self.percent[key], command=lambda _v, k=key: self.apply_slider(k))
            scale.grid(row=row, column=1, sticky="ew", padx=10, pady=4)
            entry = tk.Entry(body, textvariable=self.percent[key], width=6, justify="right", bg="#fffcf5", fg="#21352f", relief="flat", font=("Microsoft YaHei UI", 10))
            entry.grid(row=row, column=2, sticky="e", pady=4, ipady=2)
            entry.bind("<Return>", lambda ev, k=key: self.apply_value(k))
            entry.bind("<FocusOut>", lambda ev, k=key: self.apply_value(k))
            tk.Label(body, text="%", bg="#f1ede3", fg="#68726a", font=("Microsoft YaHei UI", 9)).grid(row=row, column=3, padx=(3, 0))
            self.scales[key], self.values[key] = scale, entry
        details = {
            "height": "高度：整字竖向伸缩随机范围 ±4%（即 ±4 mm 每 100 mm 的手写骨高比例）；与宽度独立。",
            "width": "宽度：整字横向伸缩随机范围 ±4%；不会改编辑器里的固定字号、留白与框的尺寸。",
            "rotation": "整字：以字形中心旋转，基准范围 ±2°；正值向纸面右下倾斜。",
            "stroke": "每笔：独立在 ±4% 伸缩、±1° 旋转、±0.05 基准 mm 平移；100% 时同时解冻以上三项。",
            "bend": "弯曲：低复杂度平滑近似，按原版记录的约 0.5 mm 量级控制；不是原版 TPS 算法。",
        }
        self.detail = tk.Label(outer, text=details["height"], bg="#f8f5ee", fg="#68726a", font=("Microsoft YaHei UI", 9), anchor="w", justify="left", wraplength=540)
        self.detail.pack(fill="x", pady=(8, 3))
        for k, s in self.scales.items():
            s.bind("<Enter>", lambda _ev, key=k: self.detail.configure(text=details[key]))

        seedrow = tk.Frame(outer, bg="#f8f5ee")
        seedrow.pack(fill="x", pady=(7, 2))
        tk.Label(seedrow, text="姿势种子", bg="#f8f5ee", fg="#21352f", font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.seed_entry = tk.Entry(seedrow, textvariable=self.seed, width=14, justify="right", bg="#fffcf5", fg="#21352f", relief="flat", font=("Microsoft YaHei UI", 10))
        self.seed_entry.pack(side="left", padx=(8, 5), ipady=3)
        self.seed_entry.bind("<Return>", lambda _e: self.apply_seed())
        self.seed_entry.bind("<FocusOut>", lambda _e: self.apply_seed())
        self.roll_button = tk.Button(seedrow, text="换一个姿势", command=self.roll_seed, bg="#e4dfd3", fg="#21352f", relief="flat", activebackground="#d8d0c0", activeforeground="#21352f", font=("Microsoft YaHei UI", 9), padx=11, pady=4, cursor="hand2")
        self.roll_button.pack(side="left", padx=4)
        self.seed_note = tk.Label(seedrow, text="同一块正文同种子 → 同一份笔迹", bg="#f8f5ee", fg="#68726a", font=("Microsoft YaHei UI", 8))
        self.seed_note.pack(side="right")
        tk.Label(outer, text="每字按「填写块、序号、种子、字符、字体」分开取随机流；改字号或换纸原点不换姿势。改文字/参数或换种子会重算该块的预览，需重新生成文件。",
                 bg="#f8f5ee", fg="#68726a", font=("Microsoft YaHei UI", 8), anchor="w", justify="left", wraplength=540).pack(fill="x", pady=(4, 8))
        self.state = tk.Label(outer, text="", bg="#e6f0e8", fg="#236a53", font=("Microsoft YaHei UI", 9), anchor="w", padx=8, pady=6)
        self.state.pack(fill="x")
        bar = tk.Frame(outer, bg="#f8f5ee")
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="还原本块默认范围", command=self.reset, bg="#e4dfd3", fg="#21352f", relief="flat", font=("Microsoft YaHei UI", 9), padx=11, pady=5).pack(side="left")
        self.close_button = tk.Button(bar, text="完成", command=self.close, bg="#9d5938", fg="white", relief="flat", activebackground="#7f4328", activeforeground="white", font=("Microsoft YaHei UI", 9), padx=17, pady=5)
        self.close_button.pack(side="right")
        self.window.bind("<Escape>", lambda _e: self.close())
        self._update_control_state()
        self.report_state()
        scale_window_metrics(self.window, self.window.ui_scale)
        self.window._paperink_metrics = True
        self.window.update_idletasks()
        s = self.window.ui_scale
        width, height = max(round(590 * s), self.window.winfo_reqwidth()), max(round(515 * s), self.window.winfo_reqheight())
        area = work_area()
        if area:
            aleft, atop, aw, ah = area
            width, height = min(width, aw - 24), min(height, ah - 48)
            x = max(aleft + 12, min(app.root.winfo_rootx() + round(80 * s), aleft + aw - width - 16))
            y = max(atop + 12, min(app.root.winfo_rooty() + round(50 * s), atop + ah - height - 16))
        else:
            x, y = app.root.winfo_rootx() + 360, app.root.winfo_rooty() + 120
        self.window.geometry("%dx%d+%d+%d" % (width, height, x, y))

    def close(self):
        if getattr(self.app, "variation_dialog", None) is self:
            self.app.variation_dialog = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    def _update_control_state(self):
        enabled = self.enabled.get()
        for widget in list(self.scales.values()) + list(self.values.values()) + [self.seed_entry]:
            widget.configure(state=("normal" if enabled else "disabled"))
        for s in self.scales.values():
            s.state(["!disabled"] if enabled else ["disabled"])
        self.roll_button.configure(state=("normal" if enabled else "disabled"))

    def report_state(self, message=None):
        item = self.doc.get_fill(self.fill_id)
        if message is None:
            if not item.variation_enabled:
                message = "当前使用固定字形；启用后才改变高矮、宽窄或笔间变化。"
            elif item.layout_state == "valid":
                message = "已重新冻结：%d 个字是独立形态；预览、PDF 与 G-code 都读这份结果。" % len(item.layout["placements"])
            else:
                message = "当前排版未通过校验；没有可用的预览或出码。请处理缺字/溢出。"
        self.state.configure(text=message, bg="#e6f0e8" if item.layout_state == "valid" else "#f9e6e1",
                             fg="#236a53" if item.layout_state == "valid" else "#a3302c")

    def apply_switch(self):
        if self._busy:
            return
        self._busy = True
        try:
            self.apply(variation_enabled=self.enabled.get())
        finally:
            self._busy = False
        self._update_control_state()

    def apply(self, **changes):
        ok = self.app.on_variation_change(**changes)
        self.report_state()
        return ok

    def apply_slider(self, key, value=None):
        if self._busy or not self.enabled.get():
            return
        value = self.percent[key].get() if value is None else value
        # Tk's ttk.Scale can update variable asynchronously. Use actual widget
        # value, clamp to range, and debounce nothing: geometry changes only
        # when this callback runs, never on mouse position alone.
        try:
            value = max(0.0, min(100.0, float(value)))
        except (ValueError, tk.TclError):
            return
        if abs(getattr(self.doc.get_fill(self.fill_id), "variation_" + key) - value) < 1e-9:
            return
        self._busy = True
        try:
            ok = self.apply(**{"variation_" + key: round(value, 2)})
        finally:
            self._busy = False
        if ok is False:
            stored = getattr(self.doc.get_fill(self.fill_id), "variation_" + key)
            self.percent[key].set(stored)
            self.values[key].delete(0, "end")
            self.values[key].insert(0, str(stored))

    def apply_value(self, key):
        if self._busy or not self.enabled.get():
            return
        try:
            value = float(self.values[key].get())
            if not 0 <= value <= 100:
                raise ValueError("范围 0–100")
        except (ValueError, tk.TclError) as exc:
            self.state.configure(text="强度需为 0–100 的数字：%s" % exc, bg="#f9e6e1", fg="#a3302c")
            return
        self.percent[key].set(value)
        self._busy = True
        try:
            ok = self.apply(**{"variation_" + key: round(value, 2)})
        finally:
            self._busy = False
        if ok is False:
            stored = getattr(self.doc.get_fill(self.fill_id), "variation_" + key)
            self.percent[key].set(stored)
            self.values[key].delete(0, "end")
            self.values[key].insert(0, str(stored))

    def apply_seed(self):
        if self._busy or not self.enabled.get():
            return
        try:
            seed = int(self.seed.get())
            if not 0 <= seed <= 4294967295:
                raise ValueError("范围 0–4294967295")
        except (ValueError, tk.TclError) as exc:
            self.state.configure(text="姿势种子无效（0–4294967295 的整数）：%s" % exc, bg="#f9e6e1", fg="#a3302c")
            return
        self._busy = True
        try:
            self.apply(variation_seed=seed)
        finally:
            self._busy = False

    def roll_seed(self):
        if self._busy or not self.enabled.get():
            return
        # UI choice of another pose, not a handwriting transform; each block's
        # geometry is still drawn by its own stored stream seed.
        current = int(self.seed.get())
        fresh = random.SystemRandom().randrange(1, 4294967295)
        if fresh == current:
            fresh = (fresh + 1) % 4294967295 or 1
        self.seed.set(str(fresh))
        self.apply_seed()

    def reset(self):
        if self._busy:
            return
        self._busy = True
        try:
            for k in LABELS:
                self.percent[k].set(DEFAULT_VARIATION_STRENGTH)
            self.enabled.set(True)
            seed = self.doc.get_fill(self.fill_id).variation_seed
            self.seed.set(str(seed))
            self.apply(variation_enabled=True, variation_seed=seed,
                       **{key: DEFAULT_VARIATION_STRENGTH for key in VARIATION_STRENGTH_FIELDS})
        finally:
            self._busy = False
        self._update_control_state()
