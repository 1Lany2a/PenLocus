# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Independent Tk desktop prototype: read-only PDF pages + authored ink layer."""

from __future__ import annotations

import base64
import copy
import io
import math
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from collections import OrderedDict
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from .core import (Document, GlyphCatalog, PaperInkError, POSITION_TOLERANCE_MM, digest_bytes, _atomic_write,
                   preferred_font_asset, FONTS_DEFAULT, DEFAULT_VARIATION_STRENGTH, VARIATION_STRENGTH_FIELDS)
from .project_io import load_document, read_project
from .preview import export_ink_pdf
from .calibration_ui import open_calibration_dialog
from .machine import (build_grbl_job, write_grbl_job, validate_pen_down_mm, validate_return_to_start,
                      validate_dot_dwell_ms, _number, DEFAULT_DOT_DWELL_PREVIEW_MS)
from .replay import replay_grbl, compare_grbl_job, ReplayError
from .variation import variation_summary
from .variation_ui import VariationDialog
from .display import enable_dpi_awareness, scale_window_metrics, ui_scale, work_area, fit_window
from .canvas import CanvasViewMixin


# Restrained paper-and-ink palette.  The app uses Tk's native controls so the
# small prototype has no dependency on the installed Qt/Python 3.8 runtime.
PALETTE = {
    "shell": "#ece9e2", "panel": "#f8f5ee", "paper": "#fffdf7", "line": "#d9d3c4",
    "ink": "#21352f", "muted": "#68726a", "accent": "#9d5938", "soft": "#e9ddcd",
    "error": "#a3302c", "errorbg": "#f9e6e1", "ok": "#236a53", "okbg": "#e6f0e8",
    "hint": "#9e6c28", "hintbg": "#fbefd9", "ghost": "#815139",
    "teal": "#14686e",
}
UI = "Microsoft YaHei UI"
MONO = "Cascadia Mono"
ZOOM_FACTOR = 1.15
MAX_ZOOM_PIXELS = 11_000_000
DPI_STATUS = enable_dpi_awareness()


def scaled(points, zoom, origin_x=0.0, origin_y=0.0):
    return [[origin_x + x * zoom, origin_y + y * zoom] for x, y in points]


class PaperInkApp(CanvasViewMixin):
    def __init__(self, root: tk.Tk, project_root: Path, initial_project=None, initial_page: int | None = None, startup_dpi=None, catalog: GlyphCatalog | None = None):
        self.root = root
        self.ui_scale = ui_scale(root)
        self._actual_scale = max(1.0, min(4.0, float(root.winfo_fpixels("1i")) / 96.0))
        self.root_dir = project_root
        examples = project_root / "examples"
        self.file_dir = examples if examples.is_dir() else Path.home()
        self._preferred_catalog = catalog or GlyphCatalog(preferred_font_asset(project_root))
        self.catalog = self._preferred_catalog
        self._legacy_catalog = None
        self._resolved_font_key = None
        self.doc = None
        self.last_error = ""
        self.last_grbl_job = None
        self.last_replay = None
        self.last_grbl_check = None
        self.page = 1
        self.current_project = None
        self.dirty = False
        self.images = {}
        self.startup_dpi = startup_dpi
        self.render_dpi = startup_dpi or self._preferred_render_dpi()
        self.photo = None
        self.zoom = 1.0
        self.origin = [0.0, 0.0]
        self._view_mode = "fit"
        self._view_page = None
        self._pan = None
        self._proxy = None
        self._block_layers = {}
        self._block_views = {}
        self._proxy_seq = 0
        self._frame_records = None
        self._preview_page_key = None
        self._preview_key = None
        self._last_hud_time = 0.0
        self._block_bitmap_cache = OrderedDict()
        self._preview_dpi = None
        self._preview_key = None
        self._background_display_image = None
        self._display_cache = {}
        self._source_bitmap = None
        self._source_dpi = None
        self._source_key = None
        # Screen-only wheel preview: cached page rasters and an optional
        # transient overlay. It is always discarded before a real redraw.
        self._wheel_preview_active = False
        self._wheel_frame_pending = None
        self._wheel_finish_pending = None
        self._wheel_view = None
        self._wheel_overview_cache = None
        self._wheel_base_cache = None
        self.selected_id = None
        self.editor_loaded_id = None
        self._editor_baseline = None
        self._editor_target = None
        self.preview_mode = False
        self.preview_page = None
        self.preview_image = None
        self.photo_preview = None
        self._photo_cache = {}
        self._syncing = False
        self._search_position = None
        self._preview_paths_cache = None
        self._preview_paths_page = None
        self._caption_items = []
        self.calibration_dialog = None
        self.variation_dialog = None
        self._drag = None
        self._background_is_preview = False
        self._drag_marker = None
        self._drag_size_item = None
        self._draw_pending = None
        self._draw_size_pending = None
        self._font = tkfont.Font(root=root, family=UI, size=10)
        self._mono = tkfont.Font(root=root, family=UI, size=9)
        self._build_ui()
        scale_window_metrics(root, self.ui_scale)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-o>", lambda e: self.open_pdf())
        self.root.bind("<Control-s>", lambda e: self.save_project(save_as=False))
        self.root.bind("<Control-Shift-s>", lambda e: self.save_project(save_as=True))
        self.root.bind("<Control-k>", lambda e: self.open_calibration())
        self.root.bind("<Prior>", self._on_prev_page)
        self.root.bind("<Next>", self._on_next_page)
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Control-Home>", self._on_first_page)
        self.root.bind("<Control-End>", self._on_last_page)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self._canvas_size = (0, 0)
        if initial_project:
            self.load_from_files(initial_project, page=initial_page)
        else:
            demo_pdf = self.root_dir / "examples" / "PenLocus_两页合成原稿.pdf"
            if demo_pdf.exists():
                self.load_pdf(demo_pdf)
            else:
                self._refresh_font_inventory()
                self.set_status("请点「新建/打开底稿」选择 PDF，或点「打开工程」继续编辑。")

    # ── UI creation ──────────────────────────────────────────────────
    def _build_ui(self):
        r = self.root
        r.title("域笔PenLocus")
        # Prefer enough height for the whole editing dock on a high-DPI
        # display, clamped above the taskbar with room for the title bar.
        # Fits above the taskbar and leaves room for the native title bar.
        r.geometry(fit_window(r, 1360, 1020))
        r.minsize(round(1120 * self.ui_scale), round(710 * self.ui_scale))
        r.configure(bg=PALETTE["shell"])
        self.style_button_common = dict(font=(UI, 10), relief="flat", bd=0, padx=12, pady=7, cursor="hand2")
        self._header()
        main = tk.Frame(r, bg=PALETTE["shell"])
        main.pack(fill="both", expand=True, padx=18, pady=(8, 0))
        main.columnconfigure(0, weight=1)
        # Point-sized CJK button/status text is wider than the original
        # 96-dpi estimate allowed for. Give the dock ~380 logical px so its
        # right-hand controls and random-handwriting button are never clipped.
        main.columnconfigure(1, minsize=round(380 * self.ui_scale))
        main.rowconfigure(0, weight=1)
        # Left: paper stage
        stage = tk.Frame(main, bg="#dcd8ce", highlightbackground="#cac5b9", highlightthickness=1)
        stage.grid(row=0, column=0, sticky="nsew")
        stage.rowconfigure(0, weight=1)
        stage.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(stage, bg="#dcd8ce", bd=0, highlightthickness=0, cursor="arrow", takefocus=True)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Motion>", self.on_canvas_motion)
        self.canvas.bind("<MouseWheel>", self.on_canvas_wheel)
        self.canvas.bind("<Button-3>", self.on_canvas_pan_start)
        self.canvas.bind("<B3-Motion>", self.on_canvas_pan_drag)
        self.canvas.bind("<ButtonRelease-3>", self.on_canvas_pan_end)
        self.canvas.bind("<Leave>", lambda e: self.canvas.configure(cursor="arrow"))
        self.canvas.bind("<Delete>", lambda e: self.delete_selected())
        for key, delta in (("<Alt-Left>", (-0.5, 0)), ("<Alt-Right>", (0.5, 0)), ("<Alt-Up>", (0, -0.5)), ("<Alt-Down>", (0, 0.5))):
            self.canvas.bind(key, lambda e, d=delta: self.on_picker_nudge(*d) if getattr(self, "_calibration_picker", None) and not self.preview_mode else None)
        for key, delta in (("<Left>", (-0.5, 0)), ("<Right>", (0.5, 0)), ("<Up>", (0, -0.5)), ("<Down>", (0, 0.5)),
                           ("<Shift-Left>", (-5, 0)), ("<Shift-Right>", (5, 0)), ("<Shift-Up>", (0, -5)), ("<Shift-Down>", (0, 5))):
            self.canvas.bind(key, lambda e, d=delta: self._nudge_selected(*d) if self.selected_id and not self.preview_mode else None)
        stagebar = tk.Frame(stage, bg="#efebe2")
        stagebar.grid(row=1, column=0, sticky="ew")
        self.stage_info = tk.Label(stagebar, text="尚未打开", bg="#efebe2", fg=PALETTE["ink"], font=(UI, 9), anchor="w")
        self.stage_info.pack(side="left", padx=14, pady=8)
        self.zoom_label = tk.Label(stagebar, text="适合窗口", bg="#efebe2", fg=PALETTE["muted"], font=(UI, 9))
        self.zoom_label.pack(side="right", padx=14, pady=8)
        self.fit_button = self._button(stagebar, "适合窗口", self.fit_canvas_view, quiet=True)
        self.fit_button.pack(side="right", padx=(0, 3), pady=3)
        self.fit_button.configure(padx=8, pady=4, font=(UI, 8))
        # Right: editing dock
        dock = tk.Frame(main, bg=PALETTE["panel"], highlightbackground="#d1cbbd", highlightthickness=1, width=380)
        dock.grid(row=0, column=1, sticky="ns", padx=(14, 0))
        dock.grid_propagate(False)
        dock.columnconfigure(0, weight=1)
        # status inside dock
        self._status_badge = tk.Label(dock, text="● 离线出码  ·  不连接写字机", bg=PALETTE["hintbg"], fg="#775020", font=(UI, 9), anchor="w", padx=12, pady=9)
        self._status_badge.grid(row=0, column=0, sticky="ew")
        self.dock_body = tk.Frame(dock, bg=PALETTE["panel"])
        self.dock_body.grid(row=1, column=0, sticky="nsew", padx=18, pady=(13, 0))
        dock.rowconfigure(1, weight=1)
        self.dock_body.columnconfigure(0, weight=1)
        self._build_no_selection()
        self._build_picker()
        self._build_editor()
        self._build_footer(dock)
        self._set_dock_state()

    def _button(self, parent, text, command, *, primary=False, quiet=False, **kw):
        colors = {"bg": PALETTE["accent"] if primary else ("#eee9de" if quiet else "#e4dfd3"), "fg": "white" if primary else PALETTE["ink"], "activebackground": "#7f4328" if primary else "#d8d0c0", "activeforeground": "white" if primary else PALETTE["ink"]}
        b = tk.Button(parent, text=text, command=command, font=(UI, 10), relief="flat", bd=0, padx=11, pady=6, cursor="hand2", **colors)
        return b

    def _header(self):
        header = tk.Frame(self.root, bg=PALETTE["shell"])
        header.pack(fill="x", padx=18, pady=(13, 2))
        brand = tk.Frame(header, bg=PALETTE["shell"])
        brand.pack(side="left")
        tk.Label(brand, text="纸 间", font=(UI, 20, "bold"), fg=PALETTE["ink"], bg=PALETTE["shell"]).pack(side="left")
        tk.Label(brand, text="  /  只写新增", font=(UI, 10), fg=PALETTE["muted"], bg=PALETTE["shell"]).pack(side="left", pady=(8, 0))
        self.head_note = tk.Label(header, text="预印文档  →  新增层  →  手写预览", font=(UI, 9), fg=PALETTE["muted"], bg=PALETTE["shell"])
        self.head_note.pack(side="left", padx=26, pady=(8, 0))
        self._button(header, "新建/打开底稿", self.open_pdf, quiet=True).pack(side="left", padx=(0, 6), pady=(3, 2))
        self._button(header, "打开工程", self.open_project, quiet=True).pack(side="left", padx=3, pady=(3, 2))
        self._button(header, "保存", lambda: self.save_project(False), primary=True).pack(side="right", padx=(4, 0), pady=(3, 2))
        # Navigation toolbar on its own strip
        nav = tk.Frame(self.root, bg=PALETTE["shell"])
        nav.pack(fill="x", padx=18, pady=(0, 3))
        self.navbar = nav
        self.page_label = tk.Label(nav, text="", bg=PALETTE["shell"], fg=PALETTE["ink"], font=(UI, 10, "bold"))
        self.page_label.pack(side="left", padx=(0, 12), pady=6)
        self._button(nav, "‹  上一页", lambda: self.go_relative(-1), quiet=True).pack(side="left", padx=(0, 6))
        self._button(nav, "下一页  ›", lambda: self.go_relative(1), quiet=True).pack(side="left")
        self.page_jump = tk.StringVar(value="1")
        self.page_spin = tk.Spinbox(nav, from_=1, to=1, textvariable=self.page_jump, width=4, font=(UI, 10), relief="flat", bg=PALETTE["panel"], fg=PALETTE["ink"], buttonbackground="#e4dfd3", justify="center", command=self.go_to_input)
        self.page_spin.pack(side="left", padx=(16, 5))
        self.page_spin.bind("<Return>", self._on_page_jump_key)
        self.page_spin.bind("<KP_Enter>", self._on_page_jump_key)
        self.page_spin.bind("<FocusOut>", self._on_page_jump_focus_out)
        tk.Label(nav, text="跳转页码", bg=PALETTE["shell"], fg=PALETTE["muted"], font=(UI, 9)).pack(side="left")
        self.source_label = tk.Label(nav, text="", bg=PALETTE["shell"], fg=PALETTE["muted"], font=(UI, 9))
        self.source_label.pack(side="right", pady=6)
        self.mode_seg = tk.Frame(nav, bg="#dbd5c8")
        self.mode_seg.pack(side="right", padx=(0, 18))
        self.btn_edit_mode = tk.Button(self.mode_seg, text="编辑新增层", font=(UI, 9), command=lambda: self.set_mode(False), relief="flat", bd=0, padx=13, pady=5, cursor="hand2")
        self.btn_edit_mode.pack(side="left", padx=(2, 3), pady=2)
        self.btn_preview_mode = tk.Button(self.mode_seg, text="预览新增笔迹", font=(UI, 9), command=lambda: self.set_mode(True), relief="flat", bd=0, padx=13, pady=5, cursor="hand2")
        self.btn_preview_mode.pack(side="left", padx=(3, 2), pady=2)
        self.btn_calibration = tk.Button(self.mode_seg, text="标定原点", font=(UI, 9), command=self.open_calibration, relief="flat", bd=0, padx=13, pady=5, cursor="hand2")
        self.btn_calibration.pack(side="left", padx=(3, 2), pady=2)
        self.status_line = tk.Label(self.root, text="", bg=PALETTE["shell"], fg=PALETTE["muted"], font=(UI, 9), anchor="w")
        self.status_line.pack(fill="x", padx=20, pady=(0, 9))

    def _build_no_selection(self):
        frame = self.sel_frame = tk.Frame(self.dock_body, bg=PALETTE["panel"])
        tk.Frame(frame, bg=PALETTE["line"], height=1).pack(fill="x", pady=(0, 8))
        tk.Label(frame, text="新增层", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 16, "bold")).pack(anchor="w")
        tk.Label(frame, text="点选已有块或拖出新区；块旁「删除」只删新增层。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 10), justify="left", pady=3, wraplength=320).pack(anchor="w")
        self.page_summary = tk.Label(frame, text="", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 11, "bold"), anchor="w")
        self.page_summary.pack(anchor="w", fill="x", pady=(8, 3))
        self.page_blocks = tk.Frame(frame, bg=PALETTE["panel"])
        self.page_blocks.pack(fill="x")
        self.no_fills = tk.Label(frame, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 10), anchor="w", justify="left", pady=4)
        self.no_fills.pack(fill="x")
        tk.Frame(frame, bg=PALETTE["line"], height=1).pack(fill="x", pady=(7, 6))
        self.font_inventory_title = tk.Label(frame, text="可用笔画", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 10, "bold"))
        self.font_inventory_title.pack(anchor="w")
        self.font_inventory_labels = []
        self.font_inventory_note = tk.Label(frame, text="", bg=PALETTE["soft"], fg=PALETTE["ink"], font=(UI, 9), justify="left", wraplength=286, padx=11, pady=6)
        self.font_inventory_note.pack(fill="x", pady=(7, 3))
        self._button(frame, "确认纸张原点 · 对准笔尖…", self.open_calibration, quiet=True).pack(anchor="w", pady=(4, 1))
        self.calib_note = tk.Label(frame, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), justify="left", anchor="w", wraplength=305)
        self.calib_note.pack(fill="x", pady=(3, 1))

    def _build_picker(self):
        frame = self.picker_frame = tk.Frame(self.dock_body, bg=PALETTE["panel"])
        self.picker_vars = {"x": tk.StringVar(value="25.000"), "y": tk.StringVar(value="70.000")}
        tk.Frame(frame, bg=PALETTE["line"], height=1).pack(fill="x", pady=(0, 9))
        tk.Label(frame, text="标定原点 · 第一步", bg=PALETTE["panel"], fg=PALETTE["teal"], font=(UI, 9, "bold"), anchor="w").pack(fill="x")
        tk.Label(frame, text="在纸上选参照点", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 15, "bold"), anchor="w").pack(fill="x", pady=(2, 4))
        tk.Label(frame, text="在左侧只读 PDF 上，点一个看得见的印刷特征（细线交点或字角）。程序只记录屏幕选点，不会往原稿加标记。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), justify="left", wraplength=306).pack(anchor="w", pady=(1, 7))
        state = self.picker_vars
        pick = tk.Frame(frame, bg="#eaf2ef", padx=11, pady=8)
        pick.pack(fill="x")
        tk.Label(pick, text="所选印刷参照点 · 从页面左上量的毫米", bg="#eaf2ef", fg=PALETTE["teal"], font=(UI, 9, "bold"), anchor="w").pack(fill="x")
        entries = tk.Frame(pick, bg="#eaf2ef")
        entries.pack(anchor="w", pady=(4, 2))
        for i, coord in enumerate(("x", "y")):
            tk.Label(entries, text=coord.upper(), bg="#eaf2ef", fg=PALETTE["muted"], font=(UI, 10)).grid(row=0, column=i * 2, padx=(0 if i == 0 else 10, 4))
            e = tk.Entry(entries, textvariable=state[coord], width=9, justify="right", font=(UI, 11), bg="#fffcf5", fg=PALETTE["ink"], insertbackground=PALETTE["ink"], relief="flat", highlightthickness=1, highlightbackground="#bfcfc8", highlightcolor=PALETTE["teal"])
            e.grid(row=0, column=i * 2 + 1, ipady=3)
            e.bind("<Return>", lambda ev: self.on_picker_confirmed())
        tk.Label(pick, text="可修正数值，或按 Alt+方向键微移 0.5 mm。", bg="#eaf2ef", fg=PALETTE["muted"], font=(UI, 8), anchor="w").pack(fill="x", pady=(0, 1))
        self.picker_error = tk.Label(frame, text="", bg=PALETTE["panel"], fg=PALETTE["error"], font=(UI, 8), anchor="w", justify="left", wraplength=306)
        self.picker_error.pack(fill="x", pady=(2, 2))
        self.picker_next_button = self._button(frame, "下一步：把笔尖停到参照点 →", self.on_picker_confirmed, primary=True)
        self.picker_next_button.pack(fill="x", pady=(2, 3))
        self._button(frame, "取消选点", lambda: self.clear_selection(), quiet=True).pack(fill="x", pady=(1, 6))
        info = "第二步  放好纸，手动把真实笔尖停在这个印刷点上。\n第三步  勾选确认并保存；那就是笔迹的 (0,0)。"
        tk.Label(frame, text=info, bg=PALETTE["soft"], fg=PALETTE["ink"], font=(UI, 9), justify="left", padx=10, pady=8).pack(fill="x", pady=(3, 0))
        tk.Label(frame, text="屏幕上十字只表示所选位置，不是笔迹。程序不读取也不驱动笔。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8), anchor="w", wraplength=306, justify="left").pack(fill="x", pady=(6, 0))

    def _build_editor(self):
        frame = tk.Frame(self.dock_body, bg=PALETTE["panel"])
        self.editor_frame = frame
        top = tk.Frame(frame, bg=PALETTE["panel"])
        top.pack(fill="x")
        tk.Label(top, text="正在编辑", bg=PALETTE["panel"], fg=PALETTE["accent"], font=(UI, 9, "bold")).pack(side="left")
        self.block_badge = tk.Label(top, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9))
        self.block_badge.pack(side="right")
        self.editor_title = tk.Label(frame, text="", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 14, "bold"), anchor="w")
        self.editor_title.pack(fill="x", pady=(2, 3))
        tk.Label(frame, text="新增正文  ·  支持换行、粘贴与滚动", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), anchor="w").pack(fill="x")
        text_bg = "#fffcf4"
        text_border = tk.Frame(frame, bg="#d4cbbb", padx=1, pady=1)
        text_border.pack(fill="x", pady=(3, 4))
        self.text_edit = tk.Text(text_border, wrap="char", undo=True, maxundo=-1, width=31, height=5, font=(UI, 10), bg=text_bg, fg="#1b2e29", insertbackground=PALETTE["accent"], selectbackground="#e8d3b8", selectforeground="#1b2e29", relief="flat", bd=0, padx=10, pady=6, spacing1=1, spacing3=2)
        self.text_edit.pack(side="left", fill="both", expand=True)
        text_scroll = tk.Scrollbar(text_border, orient="vertical", command=self.text_edit.yview, relief="flat", width=12)
        text_scroll.pack(side="right", fill="y")
        self.text_edit.configure(yscrollcommand=text_scroll.set)
        self.text_edit.bind("<<Modified>>", self.on_text_modified)
        self.text_edit.bind("<Tab>", self.on_tab)
        self.state_label = tk.Label(frame, text="", bg=PALETTE["okbg"], fg=PALETTE["ok"], font=(UI, 9), anchor="w", justify="left", padx=10, pady=7)
        self.state_label.pack(fill="x", pady=(0, 4))
        form = tk.Frame(frame, bg=PALETTE["panel"])
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)
        self.font_name = tk.StringVar(value=self.catalog.font_choices()[0][1])
        self.variation_enabled_var = tk.BooleanVar(value=True)
        self.variation_seed_var = tk.StringVar(value="1")
        self.variation_vars = {key: tk.DoubleVar(value=DEFAULT_VARIATION_STRENGTH) for key in ("height", "width", "rotation", "stroke", "bend")}
        self.vars = {
            "x_mm": tk.StringVar(), "y_mm": tk.StringVar(), "width_mm": tk.StringVar(), "height_mm": tk.StringVar(),
            "font_size_mm": tk.StringVar(), "line_height_mm": tk.StringVar(), "align": tk.StringVar(value="left"), "font_key": self.font_name,
        }
        tk.Label(form, text="手写字体", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9)).grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        self.font_combo = tk.OptionMenu(form, self.vars["font_key"], *[name for _, name in self.catalog.font_choices()], command=self.on_param_change)
        self.font_combo.configure(bg="#eee9dd", fg=PALETTE["ink"], activebackground=PALETTE["soft"], relief="flat", bd=0, highlightthickness=0, font=(UI, 9), padx=7, pady=2)
        self.font_combo["menu"].configure(bg="#fffaf0", fg=PALETTE["ink"], font=(UI, 10))
        self.font_combo.grid(row=0, column=1, columnspan=3, sticky="ew", pady=3)
        self.param_entries = {}
        def param(label, key, row, col):
            tk.Label(form, text=label, bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9)).grid(row=row, column=col, sticky="w", padx=(0 if col == 0 else 12, 5), pady=3)
            entry = tk.Entry(form, textvariable=self.vars[key], width=7, bg="#fffcf6", fg=PALETTE["ink"], insertbackground=PALETTE["ink"], relief="flat", highlightthickness=1, highlightbackground=PALETTE["line"], highlightcolor=PALETTE["accent"], font=(UI, 10), justify="right")
            entry.grid(row=row, column=col + 1, sticky="ew", pady=3, ipady=2)
            entry.bind("<Return>", self.on_param_change)
            entry.bind("<FocusOut>", self.on_param_change)
            self.param_entries[key] = entry
            return entry
        param("从左 X", "x_mm", 1, 0)
        param("从上 Y", "y_mm", 1, 2)
        param("书写宽", "width_mm", 2, 0)
        param("书写高", "height_mm", 2, 2)
        param("字高 mm", "font_size_mm", 3, 0)
        param("行距 mm", "line_height_mm", 3, 2)
        tk.Label(form, text="相对纸张左上，单位 mm", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8)).grid(row=1, column=1, sticky="w")
        variation_row = tk.Frame(frame, bg=PALETTE["panel"])
        variation_row.pack(fill="x", pady=(4, 1))
        self.variation_button = self._button(variation_row, "随机手写…", self.open_variation_dialog, quiet=True)
        self.variation_button.pack(side="left")
        self.variation_status = tk.Label(variation_row, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8), anchor="w", justify="left", wraplength=226)
        self.variation_status.pack(side="left", fill="x", expand=True, padx=(7, 0))
        info = tk.Frame(frame, bg=PALETTE["panel"])
        info.pack(fill="x", pady=(0, 1))
        self.block_stats = tk.Label(info, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), anchor="w", justify="left")
        self.block_stats.pack(side="left")
        actions = tk.Frame(frame, bg=PALETTE["panel"])
        actions.pack(fill="x", pady=(1, 0))
        tk.Label(actions, text="对齐", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9)).pack(side="left", padx=(0, 3))
        for value, label in (("left", "左"), ("center", "中"), ("right", "右")):
            tk.Radiobutton(actions, text=label, variable=self.vars["align"], value=value, command=lambda: self.on_param_change(None), bg=PALETTE["panel"], fg=PALETTE["ink"], selectcolor="#f0e4d1", activebackground=PALETTE["panel"], activeforeground=PALETTE["ink"], font=(UI, 9), bd=0, highlightthickness=0, cursor="hand2").pack(side="left", padx=(0, 1))
        self.delete_editor_button = self._button(actions, "删除此块", self.delete_selected, quiet=True)
        self.delete_editor_button.pack(side="right")
        self._button(actions, "应用排版", lambda: self.on_param_change(None), quiet=True).pack(side="right", padx=(0, 5))
        tk.Label(frame, text="Delete 删块；方向键微移 0.5 mm。\n拖块框移动，拖右下角调大小。\n滚轮缩放；放大后右键拖动查看。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8), anchor="w", wraplength=310, justify="left").pack(fill="x", pady=(2, 0))

    def _build_footer(self, dock):
        footer = tk.Frame(dock, bg=PALETTE["panel"])
        footer.grid(row=2, column=0, sticky="ew", padx=18, pady=(3, 5))
        tk.Frame(footer, bg=PALETTE["line"], height=1).pack(fill="x", pady=(0, 4))
        self.preview_button = self._button(footer, "预览整页新增笔迹 →", lambda: self.open_preview(False), primary=True)
        self.preview_button.pack(fill="x")
        self._button(footer, "导出此页笔迹预览 PDF", lambda: self.export_preview()).pack(fill="x", pady=(3, 0))
        self.coordinate_button = self._button(footer, "预览笔迹并生成 G-code（不上机）", lambda: self.invoke_codegen())
        self.coordinate_button.pack(fill="x", pady=(3, 0))
        self.execution_note = tk.Label(footer, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8), anchor="w")
        job_row = tk.Frame(footer, bg=PALETTE["panel"])
        job_row.pack(fill="x", pady=(4, 0))
        tk.Label(job_row, text="落笔 Z", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9)).pack(side="left")
        self.pen_down_var = tk.StringVar(master=self.root, value="3")
        self.pen_down_entry = tk.Entry(job_row, textvariable=self.pen_down_var, width=6, justify="right", bg="#fffcf5", fg=PALETTE["ink"], insertbackground=PALETTE["ink"], relief="flat", highlightthickness=1, highlightbackground=PALETTE["line"], highlightcolor=PALETTE["accent"], font=(UI, 9))
        self.pen_down_entry.pack(side="left", padx=(4, 2), ipady=1)
        tk.Label(job_row, text="mm", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8)).pack(side="left")
        self.return_var = tk.BooleanVar(master=self.root, value=True)
        self.return_check = tk.Checkbutton(job_row, text="写后抬笔回起点", variable=self.return_var, command=self.apply_export_options, bg=PALETTE["panel"], activebackground=PALETTE["panel"], fg=PALETTE["ink"], selectcolor="#f0e4d1", font=(UI, 9), bd=0, highlightthickness=0, cursor="hand2")
        self.return_check.pack(side="left", padx=(7, 0))
        self.pen_down_entry.bind("<Return>", lambda _e: self.apply_export_options())
        self.pen_down_entry.bind("<FocusOut>", lambda _e: self.apply_export_options())
        self.calib_footer = tk.Label(footer, text="", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), anchor="w")
        self.calib_footer.pack(fill="x", pady=(3, 0))

    # ── Loading, hashing and saving ──────────────────────────────────
    def _refresh_font_inventory(self):
        """Show the catalogue actually used by this document, never another."""
        if not hasattr(self, "font_inventory_labels"):
            return
        if hasattr(self, "font_combo"):
            # Legacy projects retain the old catalogue and its sample labels;
            # update the OptionMenu too when the active catalogue changes.
            menu = self.font_combo["menu"]
            menu.delete(0, "end")
            names = [name for _key, name in self.catalog.font_choices()]
            for name in names:
                menu.add_command(label=name, command=lambda value=name: self._choose_font_label(value))
            if self.vars["font_key"].get() not in names:
                self.vars["font_key"].set(names[0])
        for label in self.font_inventory_labels:
            label.destroy()
        self.font_inventory_labels = []
        choices = self.catalog.font_choices()
        keys = {name: key for key, name in choices}
        chosen = self._resolved_font_key
        if chosen not in self.catalog.fonts:
            chosen = keys.get(self.vars["font_key"].get(), choices[0][0])
        compact = len(choices) > 4
        shown = [(chosen, self.catalog.fonts[chosen]["name"])] if compact else choices
        for key, _name in shown:
            label = tk.Label(self.font_inventory_note.master, text="  " + self.catalog.coverage_summary(key), bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 10), anchor="w", justify="left", wraplength=305)
            label.pack(anchor="w", pady=2, before=self.font_inventory_note)
            self.font_inventory_labels.append(label)
        if self.catalog.kind == "line-demo":
            title = "内置线段演示"
            note = "可试写「一二三十」。更多汉字请按 README 安装开放笔画数据，再重启域笔PenLocus。"
        elif self.catalog.kind == "make-me-a-hanzi":
            title = "开放笔画 · Make Me a Hanzi"
            note = "仅含汉字中线，缺字会阻止输出。数据按文鼎公众授权书使用。"
        elif self.catalog.complete_font:
            if self.catalog._members and self.catalog.kind == "authentic-original-live-raw-library" and not self.catalog.synthetic_fixture:
                title = "当前使用的真实字库 · %d 款" % len(choices)
                note = "在「手写字体」选字 · 缺字或单点笔画不出码"
            else:
                title = "当前使用的扩充字库"
                note = "此文档使用已构建的字库；未收录字符或缺笔数据仍会阻止对应块输出。"
        else:
            title = "本次可用的样本字形"
            note = "冻结样本不是完整字库；缺字会阻止输出，\n不会用普通字体替代。"
        self.font_inventory_title.configure(text=title)
        self.font_inventory_note.configure(text=note)

    def _choose_font_label(self, name):
        self.vars["font_key"].set(name)
        applied = self.on_param_change()
        if not self.selected_id:
            self._resolved_font_key = next((key for key, label in self.catalog.font_choices() if label == name), None)
            self._refresh_font_inventory()
        return applied

    def _catalog_for_project(self, source):
        """Reuse a compatible frozen asset; new collections open old layouts losslessly.

        The preferred collection opens its verified predecessor projects while
        preserving all saved strokes. Unknown layouts are still refused by
        Document.load_project, never silently replaced.
        """
        recorded = source.catalog_digest
        if recorded == self._preferred_catalog.source_sha256:
            return self._preferred_catalog
        if self._preferred_catalog.source_path != FONTS_DEFAULT.resolve():
            if self._legacy_catalog is None:
                self._legacy_catalog = GlyphCatalog(FONTS_DEFAULT)
            if self._legacy_catalog.source_sha256 == recorded:
                return self._legacy_catalog
        # The preferred real collection can reopen the verified earlier
        # two-font catalog's projects without retypesetting frozen ink.
        # Other mismatches remain refused by Document.load_project.
        return self._preferred_catalog

    def ask_dirty(self):
        if not self.doc or not self.dirty:
            return True
        answer = messagebox.askyesnocancel("域笔PenLocus", "当前工程有尚未保存的修改，先保存吗？", parent=self.root)
        if answer is None:
            return False
        if answer:
            return self.save_project(False)
        return True

    def load_pdf(self, path, page=1):
        catalog = self._preferred_catalog
        doc = Document.open_pdf(Path(path), catalog)
        doc.export_options["return_to_start"] = True
        self.doc, self.page, self.dirty, self.current_project = doc, page, False, None
        self.catalog = catalog
        self._resolved_font_key = None
        self.vars["font_key"].set(catalog.font_choices()[0][1])
        self._reset_for_doc()
        self._refresh_font_inventory()
        self.render_page_images()
        self.refresh_all()

    def open_pdf(self):
        if not self.ask_dirty():
            return
        path = filedialog.askopenfilename(parent=self.root, title="选择定稿 PDF 作为只读底稿", initialdir=str(self.file_dir), filetypes=[("PDF 底稿", "*.pdf"), ("全部文件", "*.*")])
        if not path:
            return
        try:
            self.load_pdf(Path(path), 1)
            self.set_status("已打开 PDF 底稿。只读显示原稿；新增内容与它分开保存。")
        except Exception as exc:
            self.error("打开底稿失败", exc)

    def open_project(self):
        if not self.ask_dirty():
            return
        path = filedialog.askopenfilename(parent=self.root, title="打开域笔PenLocus 工程", initialdir=str(self.file_dir), filetypes=[("域笔PenLocus工程", "*.plx *.paperink"), ("全部文件", "*.*")])
        if path:
            self.load_from_files(Path(path))

    def load_from_files(self, project_path, pdf_path=None, page=None):
        try:
            project_path = Path(project_path).resolve()
            source = read_project(project_path)
            catalog = self._catalog_for_project(source)
            doc, saved_page = load_document(source, pdf_path, catalog)
            # This is an explicit choice for the next export in this window,
            # not a migration of the opened file or a modification to its Z.
            doc.export_options["return_to_start"] = True
            self.doc, self.page, self.current_project, self.dirty = doc, saved_page if page is None else page, project_path, False
            self.catalog = doc.catalog
            self._resolved_font_key = None
            self.vars["font_key"].set(doc.catalog.font_choices()[0][1])
            self._reset_for_doc()
            self._refresh_font_inventory()
            self.render_page_images()
            self.refresh_all()
            self._sync_export_options()
            if doc.catalog is self._preferred_catalog:
                recorded = source.catalog_digest
                asset_note = " · 原笔迹已保留，新字库已可选" if recorded != doc.catalog.source_sha256 else ""
            else:
                asset_note = " · 沿用该工程保存时的样本字库"
            self.set_status("已打开「%s」· 共 %d 页 · 回到第 %d 页%s" % (project_path.name, doc.page_count, self.page, asset_note))
            return True
        except Exception as exc:
            self.error("无法套用工程", exc)
            return False

    def save_project(self, save_as=False):
        if not self.doc:
            return False
        target = self.current_project
        if save_as or not target:
            default_name = self.doc.pdf_path.stem + "_补写.plx"
            initial = self.doc.pdf_path.parent
            target = filedialog.asksaveasfilename(parent=self.root, title="保存域笔PenLocus工程（不覆盖原稿）", initialdir=str(initial), initialfile=default_name, defaultextension=".plx", filetypes=[("域笔PenLocus工程", "*.plx")])
            if not target:
                return False
            target = Path(target)
        pdf_copy = None
        if target.parent.resolve() != self.doc.pdf_path.parent.resolve() or target.stem.rsplit("_补写", 1)[0] != self.doc.pdf_path.stem:
            candidate = target.with_name(target.stem.removesuffix("_补写") + ".pdf")
            if candidate.resolve() != self.doc.pdf_path.resolve():
                if not candidate.exists():
                    pdf_copy = candidate
                elif candidate.stat().st_size != self.doc.pdf_path.stat().st_size or digest_bytes(candidate.read_bytes()) != self.doc.pdf_sha256:
                    # Keep the original relative PDF filename if a different
                    # existing file occupies the derived location.
                    self.error("保存位置有同名但内容不同的底稿", PaperInkError("为避免覆盖已有 PDF，请使用其他工程名。"))
                    return False
                else:
                    # An identical copy can be reused as this project's
                    # relative input.  Record its basename, not the original
                    # PDF's name from a different directory.
                    pdf_copy = candidate
        try:
            create = save_as or not self.current_project
            warnings = []
            digest = self.doc.save_project(target, pdf_path=pdf_copy, current_page=self.page,
                                           create_only=create, expected_digest=None if create else self.doc.project_digest,
                                           warnings=warnings)
            self.doc.project_digest = digest
            if pdf_copy:
                self.doc.pdf_path = pdf_copy
            self.current_project, self.dirty = target.resolve(), False
            self.refresh_source()
            status = "已保存工程：%s · %s" % (target.name, self.doc.pdf_path.name)
            if warnings:
                status += " · %d 条暂存清理警告" % len(warnings)
            self.set_status(status)
            self.title_tick()
            return True
        except Exception as exc:
            self.error("保存失败", exc)
            return False

    def _reset_for_doc(self):
        self._cancel_scheduled_draw()
        self._end_transform_preview()
        self._discard_wheel_preview()
        self._wheel_overview_cache = None
        self._wheel_base_cache = None
        self.clear_selection(silent=True)
        self.photo = None
        self._background_bitmap = None
        self._background_display_mark = None
        self._background_display_image = None
        self._source_bitmap = None
        self._source_dpi = None
        self._source_key = None
        self._view_mode, self._view_page, self._pan = "fit", None, None
        self._proxy = None
        self._block_layers.clear()
        self._block_bitmap_cache.clear()
        self._photo_cache.clear()
        self._photo_cache.clear()
        self.images.clear()
        self.render_dpi = self._preferred_render_dpi()
        self.preview_image = None
        self.preview_mode = False
        self.preview_page = None
        self._drag = None
        self._drag_marker = None
        self._drag_size_item = None
        self._calibration_picker = None
        self._preview_paths_cache = None
        self._preview_paths_page = None
        self._preview_key = None
        self._preview_page_key = None
        self.canvas.delete("all")
        self.page_spin.configure(to=self.doc.page_count)

    def render_page_images(self):
        if not self.doc:
            return
        # Lazy: the paper is rendered only when shown, not all pages at open.
        self.images[self.page] = self.doc.render(self.page, self.render_dpi)
        self._photo_cache.clear()

    def _sync_export_options(self):
        """Show the current document's saved/requested export settings."""
        if not self.doc:
            return
        opts = self.doc.export_job_options()
        self.pen_down_var.set(_number(opts["pen_down_mm"]))
        self.return_var.set(opts["return_to_start"])

    def apply_export_options(self, *, quiet=False):
        """Commit only parameters that change G-code, never paper or ink."""
        if not self.doc or self._syncing:
            return False
        try:
            down = validate_pen_down_mm(float(self.pen_down_var.get().strip()))
            returned = validate_return_to_start(bool(self.return_var.get()))
            before = self.doc.export_job_options()
            opts = self.doc.set_export_options(pen_down_mm=down, return_to_start=returned)
        except (ValueError, PaperInkError) as exc:
            self._sync_export_options()
            if not quiet:
                self.set_status("出码参数未修改：%s" % exc)
            return False
        if opts != before:
            self.dirty = True
            self.refresh_source()
        self.pen_down_var.set(_number(opts["pen_down_mm"]))
        self.return_var.set(opts["return_to_start"])
        if not quiet:
            dot_note = "；单点停留打点 %d ms" % opts["dot_dwell_ms"] if opts.get("dot_dwell_ms") is not None else "；未启用单点停留打点"
            self.set_status("已设置出码：抬笔 Z0、落笔 Z%s mm，写后%s%s。不改笔迹或已有文件；重新生成并导出后生效，实机以试写为准。" % (_number(opts["pen_down_mm"]), "抬笔返回纸面起点" if opts["return_to_start"] else "停在末笔位置", dot_note))
        return True

    # ── Navigation and modes ─────────────────────────────────────────
    def go_relative(self, delta):
        if self.doc:
            self.go_to(self.page + delta)

    def go_to_input(self):
        try:
            raw = self.page_jump.get().strip()
            if not raw.isascii() or not raw.isdecimal():
                raise ValueError
            page = int(raw)
            if self.go_to(page) and self.page_spin.selection_present():
                self._finish_page_field()
            return self.page == page
        except ValueError:
            self._reject_page_jump("页码需要是整数数字，例如 14。")
            return False

    def go_to(self, page):
        if not self.doc:
            return False
        if isinstance(page, bool) or not isinstance(page, int):
            self._reject_page_jump("页码需要是整数数字。")
            return False
        if not 1 <= page <= self.doc.page_count:
            self._reject_page_jump("页码超出范围：请输入 1–%d。" % self.doc.page_count)
            return False
        if self.preview_mode:
            self._reject_page_jump("请先切回「编辑新增层」再跳页。")
            return False
        if page == self.page:
            self.page_jump.set(str(page))
            return True
        self._end_transform_preview()
        # Clear against the outgoing page before switching: calibration and
        # confirmation belong to a page, not to whichever editor survives.
        self._discard_wheel_preview()
        self.clear_selection(silent=True)
        self.page = page
        self._view_mode, self._view_page, self._pan = "fit", None, None
        self.render_dpi = self._preferred_render_dpi()
        self.refresh_all()
        return True

    def set_mode(self, preview):
        if not self.doc:
            return
        if getattr(self, "_drag", None):
            return
        if preview:
            self._close_variation_dialog()
        if preview:
            self.doc.layout(self.page)
            self.preview_page = self.page
            self.preview_mode = True
            self.render_preview()
        else:
            self.preview_mode = False
            self.preview_page = None
            self.preview_image = None
        self.draw()
        self.refresh_mode()

    def refresh_mode(self):
        on = {"bg": PALETTE["ink"], "fg": "#fffdf7"}
        off = {"bg": "#dbd5c8", "fg": PALETTE["muted"]}
        self.btn_preview_mode.configure(**(on if self.preview_mode else off))
        self.btn_edit_mode.configure(**(off if self.preview_mode else {"bg": "#fffaf0", "fg": PALETTE["ink"]}))
        self.btn_calibration.configure(**(on if self.preview_mode else ({"bg": "#bfe0d8", "fg": PALETTE["teal"]} if getattr(self, "_calibration_picker", None) else {"bg": "#dbd5c8", "fg": PALETTE["ink"]})))
        self.navbar_editable = not self.preview_mode
        self.canvas.configure(cursor="tcross" if getattr(self, "_calibration_picker", None) and not self.preview_mode else "arrow")


    def refresh_all(self):
        if not self.doc:
            return
        self.doc.layout(self.page)
        self.page_label.configure(text="第 %d 页  /  共 %d 页" % (self.page, self.doc.page_count))
        self.page_jump.set(str(self.page))
        self.refresh_source()
        self.refresh_sidebar()
        self._set_dock_state()
        self._refresh_font_inventory()
        self.refresh_mode()
        self.title_tick()
        self.schedule_draw()

    def refresh_source(self):
        if not self.doc:
            return
        name = self.current_project.name if self.current_project else "尚未保存工程"
        mark = " ●" if self.dirty else ""
        self.source_label.configure(text="%s%s    ·    底稿只读" % (name, mark))
        self.root.title("域笔PenLocus  ·  %s%s" % (self.doc.pdf_path.name, "  ·  有未保存修改" if self.dirty else ""))

    def _after_fill_changed(self):
        """Invalidate review artefacts after an edit without rebuilding the dock."""
        self.dirty = True
        self.last_replay = None
        self.last_grbl_check = None
        self._preview_paths_cache = None
        self._preview_paths_page = None
        self._preview_key = None

    def _sync_block_fields(self, item):
        for key in ("x_mm", "y_mm", "width_mm", "height_mm"):
            self.vars[key].set(("%.2f" % getattr(item, key)).rstrip("0").rstrip("."))

    def title_tick(self):
        self.refresh_source()

    # ── Navigation controls ───────────────────────────────────────────
    def _on_prev_page(self, event=None):
        self.go_relative(-1)
        return "break"

    def _on_next_page(self, event=None):
        self.go_relative(1)
        return "break"

    def _on_first_page(self, event=None):
        self.go_to(1)
        return "break"

    def _on_last_page(self, event=None):
        if self.doc:
            self.go_to(self.doc.page_count)
        return "break"

    def _finish_page_field(self):
        try:
            self.page_spin.selection_clear()
            self.page_spin.icursor("end")
            self.page_spin.xview_moveto(1.0)
        except tk.TclError:
            pass

    def _reject_page_jump(self, message):
        self.set_status(message)
        self.page_jump.set(str(self.page))
        self._finish_page_field()

    def _on_page_jump_key(self, event=None):
        self.go_to_input()
        return "break"

    def _on_page_jump_focus_out(self, event=None):
        if not self.doc:
            return
        self.page_jump.set(str(self.page))

    def refresh_sidebar(self):
        if not self.doc:
            return
        items = self.doc.fills(self.page)
        s = self._status_badge
        if not self.preview_mode:
            if self.doc.calibration(self.page).is_valid:
                plan, ready = self._flow_state()
                if ready or not self._dot_hold_needed(plan):
                    s.configure(text="● 本页已对位  ·  可生成 G-code  ·  不连接设备", bg=PALETTE["okbg"], fg=PALETTE["ok"])
                else:
                    s.configure(text="● 已对位 · 有单点笔画，需启用停留打点 · 不连设备", bg=PALETTE["hintbg"], fg=PALETTE["hint"])
            else:
                s.configure(text="● 离线原型  ·  不连接写字机", bg=PALETTE["hintbg"], fg="#775020")
        elif any(i.layout_state != "valid" for i in items if i.text.strip()):
            s.configure(text="预览未完整：重新排版或切回编辑查看原因", bg=PALETTE["errorbg"], fg=PALETTE["error"])
        else:
            s.configure(text="新增笔迹预览  ·  白底即独立填写层", bg=PALETTE["okbg"], fg=PALETTE["ok"])
        for w in self.page_blocks.winfo_children():
            w.destroy()
        self.page_summary.configure(text="本页填写块  %d 个" % len(items))
        for item in items:
            fill = "#f0e3d2" if item.id == self.selected_id else "#f0ede4"
            row = tk.Frame(self.page_blocks, bg=fill, height=38)
            row.pack(fill="x", pady=(0, 5))
            preview = item.text.strip().replace("\n", " / ") or "空白填写块"
            if len(preview) > 19:
                preview = preview[:18] + "…"
            state = {"valid": "可预览", "overflow": "超出区域", "missing": "有缺字", "unplanned": "未输入"}.get(item.layout_state, item.layout_state)
            btn = tk.Button(row, text="%s     %s" % (item.id, preview), anchor="w", bg=fill, fg=PALETTE["ink"], activebackground="#eadbc6", relief="flat", bd=0, font=(UI, 9), padx=9, pady=6, cursor="hand2", command=lambda k=item.id: self.select_fill(k))
            btn.pack(side="left", fill="x", expand=True)
            tk.Button(row, text="删除", command=lambda k=item.id: self.delete_fill(k), bg=fill, fg=PALETTE["muted"], activebackground="#eadbc6", activeforeground=PALETTE["error"], font=(UI, 8), relief="flat", bd=0, padx=7, pady=5, cursor="hand2").pack(side="right")
            tk.Label(row, text=state, bg=fill, fg=PALETTE["ok"] if state in ("可预览", "未输入") else PALETTE["error"], font=(UI, 8)).pack(side="right", padx=5)
        if not items:
            self.no_fills.configure(text="这一页还是空白的新增层。\n在纸上按住鼠标拖出一个书写区，再输入正文。")
        else:
            self.no_fills.configure(text="")
        cal = self.doc.calibration(self.page)
        if cal.is_valid:
            text = "已确认笔尖停在页面 (%.3f, %.3f) mm 的印刷参照点，\n那里就是书写原点 (0,0)，右/下为正。" % cal.origin_page_mm
            note_fg = PALETTE["ok"]
            foot, fg = "本页原点：已确认 · 可生成 G-code（不上机）", PALETTE["ok"]
            plan, ready = self._flow_state()
            if not ready and self._dot_hold_needed(plan):
                foot, fg = "本页原点：已确认 · 有单点笔画，启用停留打点后可出码", PALETTE["hint"]
        elif cal.legacy_registration:
            text = "旧版只登记名称，不算已对位。请重新选印刷参照点并手动对位。"
            note_fg, foot, fg = PALETTE["hint"], "本页原点：旧登记不算对位 · 请重新确认", PALETTE["hint"]
        else:
            text = "未对位。先选印刷参照点，放好纸并让笔尖停在那里，\n在弹窗勾选确认；不用输入机器坐标。"
            note_fg, foot, fg = PALETTE["muted"], "本页原点：待对位 · 仅影响 G-code 生成，不影响预览", PALETTE["muted"]
        self.calib_note.configure(text=text, fg=note_fg)
        self.calib_footer.configure(text=foot, fg=fg)
        invalid = [i.id for i in items if i.text.strip() and i.layout_state != "valid"]
        self.stage_info.configure(text="第 %d 页 · %d 个填写块%s" % (self.page, len(items), "  /  需处理的块：" + "、".join(invalid) if invalid else "  /  版面可预览"))
        self.refresh_mode()
        if not self.preview_mode:
            self.draw()
        self.update_stage_flow()

    def _dot_hold_needed(self, plan):
        """True only when valid output is waiting for an explicit dot choice."""
        return (bool(self.doc) and plan is not None and plan["status"] == "review_only"
                and self.doc.export_job_options()["dot_dwell_ms"] is None
                and any(len(stroke["work_points_mm"]) == 1 for stroke in plan["pen_down_strokes"]))

    def _flow_state(self):
        """Return UI-safe readiness without connecting to or querying hardware."""
        if not self.doc:
            return None, False
        plan = self.doc.machine_plan(self.page)
        waiting = self._dot_hold_needed(plan)
        ready = plan["status"] == "review_only" and len(plan["pen_down_strokes"]) > 0 and not waiting
        return plan, ready

    def update_stage_flow(self):
        if not self.doc:
            return
        plan, ready = self._flow_state()
        if ready:
            self.stage_info.configure(text="第 %d 页 · 笔迹和原点已核对 · 下一步生成 G-code →" % self.page)
            self.execution_note.configure(text="已对位。出码只保存文件；不连接 COM 口，不发送运动。", fg=PALETTE["muted"])
        elif plan and plan["status"] == "review_only" and len(plan["pen_down_strokes"]) > 0:
            count = sum(1 for stroke in plan["pen_down_strokes"] if len(stroke["work_points_mm"]) == 1)
            self.stage_info.configure(text="第 %d 页 · 有 %d 处单点笔画 · 下一步生成 G-code → 勾选「单点停留打点」" % (self.page, count))
            self.execution_note.configure(text="默认不出码；停留时间由你勾选并确认。只保存文件，不连接或发送运动。", fg=PALETTE["hint"])
        elif plan and plan["blockers"]:
            self.stage_info.configure(text="第 %d 页 · 尚未准备好出码：%s" % (self.page, "；".join(plan["blockers"])))

    # ── Selection and editing ────────────────────────────────────────
    def _set_dock_state(self):
        for frame in (self.sel_frame, self.editor_frame, self.picker_frame):
            frame.pack_forget()
        if getattr(self, "_calibration_picker", None) and self.doc:
            self.picker_frame.pack(fill="both", expand=True)
        elif self.selected_id and self.doc:
            self.editor_frame.pack(fill="both", expand=True)
            self._sync_variation_controls()
        else:
            self._close_variation_dialog()
            self.sel_frame.pack(fill="both", expand=True)

    def clear_selection(self, silent=False):
        if getattr(self, "_drag", None):
            return self.cancel_transform()
        self._close_variation_dialog()
        self.selected_id = None
        self.editor_loaded_id = None
        self._calibration_picker = None
        if not silent and self.doc:
            self.refresh_sidebar()
            self._set_dock_state()
            self.draw()

    def select_fill(self, fill_id, load_text=True):
        if self.preview_mode:
            return
        if self._draw_pending is not None:
            self.root.after_cancel(self._draw_pending)
            self._draw_pending = None
        try:
            item = self.doc.get_fill(fill_id)
            if item.page_number != self.page:
                return
        except PaperInkError:
            return
        # A block frozen by the verified older library keeps all its strokes
        # when merely selected, and its actual original font remains selected
        # for later size/text edits. Only the explicitly altered block rebuilds.
        model_item = self.doc.get_fill(fill_id)
        if model_item.font_key in self.catalog.fonts:
            active_key = model_item.font_key
        else:
            active_key = self._resolved_font_key if self._resolved_font_key in self.catalog.fonts else self.catalog.font_choices()[0][0]
        active_name = self.catalog.fonts[active_key]["name"]
        self.selected_id = fill_id
        self._close_variation_dialog()
        self._calibration_picker = None
        self._set_dock_state()
        self.editor_title.configure(text="填写块 %s" % fill_id)
        self.block_badge.configure(text="第 %d 页 · 新增层" % self.page)
        self._syncing = True
        try:
            self.font_name.set(active_name)
            self._resolved_font_key = active_key
            for key in ("x_mm", "y_mm", "width_mm", "height_mm", "font_size_mm", "line_height_mm"):
                self.vars[key].set(("%.2f" % getattr(item, key)).rstrip("0").rstrip("."))
            self.vars["align"].set(item.align)
            self.variation_enabled_var.set(item.variation_enabled)
            self.variation_seed_var.set(str(item.variation_seed))
            for key in ("height", "width", "rotation", "stroke", "bend"):
                self.variation_vars[key].set(getattr(item, "variation_" + key))
            if load_text or self.editor_loaded_id != fill_id:
                self.text_edit.delete("1.0", "end")
                self.text_edit.insert("1.0", item.text)
                self.text_edit.edit_modified(False)
                self.editor_loaded_id = fill_id
                self._editor_baseline = item.text
                self._editor_target = fill_id
        finally:
            self._syncing = False
        self.refresh_editor_state()
        self._refresh_font_inventory()
        self.refresh_sidebar()
        self.draw()

    def on_text_modified(self, event=None):
        if self._syncing or not self.selected_id or not self.doc:
            # Reset Tk's modified flag without touching the stored text.
            self.text_edit.edit_modified(False)
            return
        if not self.text_edit.edit_modified():
            return
        # <<Modified>> is queued by Tk and can arrive after a different fill
        # was loaded or after the edit was already committed. Compare against
        # the last confirmed text of this exact editor target rather than
        # trusting the asynchronous event as an edit of the new selection.
        current = self.text_edit.get("1.0", "end-1c")
        if self._editor_target != self.selected_id or current == self._editor_baseline:
            self.text_edit.edit_modified(False)
            return
        self.apply_text()

    def apply_text(self, live=True):
        if self.preview_mode or not self.selected_id or self._syncing or not self.doc:
            return
        value = self.text_edit.get("1.0", "end-1c")
        try:
            item = self.doc.update_fill(self.selected_id, text=value)
            self.dirty = True
            self.last_replay = None
            self._preview_paths_cache = None
        except PaperInkError as exc:
            self.state_label.configure(text=str(exc), bg=PALETTE["errorbg"], fg=PALETTE["error"])
            return
        self._editor_baseline = value
        self._editor_target = self.selected_id
        self.text_edit.edit_modified(False)
        self.refresh_editor_state()
        self._sync_variation_controls()
        self.refresh_source()
        self.stage_info.configure(text="第 %d 页 · 正在编辑 %s · 新增正文未写回底稿" % (self.page, self.selected_id))
        self.draw()

    def on_tab(self, event):
        # Keep Tab from unexpectedly moving focus away from the text area.
        self.text_edit.insert("insert", "    ")
        return "break"

    def refresh_editor_state(self):
        if not self.selected_id or not self.doc:
            return
        if self.doc.calibration(self.page).is_valid:
            # This page was already aligned; changing text or box geometry does
            # not physically move the nib. Keep the original anchor and make
            # the regenerated path start at its new origin-relative position.
            self.update_stage_flow()
        item = self.doc.get_fill(self.selected_id)
        placed = len(item.layout.get("placements", [])) if item.layout else 0
        missing = item.layout.get("missing", []) if item.layout else []
        if not item.text.strip():
            msg, bg, fg = "尚未输入文字。预览仅显示有效的新增笔迹。", PALETTE["soft"], PALETTE["muted"]
        elif item.layout_state == "valid":
            msg, bg, fg = "● 版面可预览  ·  已定位 %d 个字" % placed, PALETTE["okbg"], PALETTE["ok"]
        elif item.layout_state == "missing":
            msg, bg, fg = "！有缺字，已拦截预览：%s\n这些字符保留在正文，但没有对应手写字形。\n已有样本的字会应用随机手写变化，也不会补出缺失字。" % "  ".join(missing), PALETTE["errorbg"], PALETTE["error"]
        elif item.layout_state == "overflow":
            msg, bg, fg = "！正文超出填写区或纸张，已拦截预览。\n请加宽/加高、减小字高或行距，或删减文字。", PALETTE["errorbg"], PALETTE["error"]
        else:
            msg, bg, fg = "尚未排版，请点「应用排版」。", PALETTE["hintbg"], PALETTE["hint"]
        self.state_label.configure(text=msg, bg=bg, fg=fg)
        self.block_stats.configure(text="可定位 %d 字 · 原稿印刷体不参与手写预览" % placed)
        self.variation_status.configure(text=variation_summary(item), fg=PALETTE["teal"] if item.variation_enabled else PALETTE["muted"])
        self.variation_button.configure(state="normal" if item.text.strip() else "disabled")
        self.text_edit.configure(state="normal")
        # Keep fields in sync with canonical values when not currently typing.
        if self.root.focus_get() not in list(self.vars.values()):
            pass

    def on_param_change(self, event=None, key=None):
        if self._syncing or not self.selected_id or not self.doc or self.preview_mode or getattr(self, "_drag", None):
            # Focus moves to the canvas when a drag begins. The fields then
            # hold draft coordinates; their FocusOut must never commit that
            # draft over the real document during capture.
            return False
        try:
            changes = {}
            for k in ("x_mm", "y_mm", "width_mm", "height_mm", "font_size_mm", "line_height_mm"):
                changes[k] = float(self.vars[k].get())
            changes["align"] = self.vars["align"].get()
            font_label = self.vars["font_key"].get()
            keys = {name: key_ for key_, name in self.catalog.font_choices()}
            if font_label not in keys:
                raise PaperInkError("请选择有效的字形")
            changes["font_key"] = keys[font_label]
            self.doc.update_fill(self.selected_id, **changes)
            self._resolved_font_key = changes["font_key"]
            self.dirty = True
            self.last_replay = None
            self._preview_paths_cache = None
            self.refresh_editor_state()
            self.refresh_sidebar()
            self._sync_variation_controls()
            self.refresh_source()
            self.draw()
            self._refresh_font_inventory()
            return True
        except (ValueError, PaperInkError) as exc:
            self.state_label.configure(text="参数未应用：%s" % exc, bg=PALETTE["errorbg"], fg=PALETTE["error"])
            return False

    def _close_variation_dialog(self):
        dialog = getattr(self, "variation_dialog", None)
        self.variation_dialog = None
        if dialog is not None:
            try:
                dialog.window.destroy()
            except tk.TclError:
                pass

    def _sync_variation_controls(self):
        """Keep the open dialog tied to the selected block after every refresh."""
        dialog = getattr(self, "variation_dialog", None)
        if dialog is None or not self.selected_id or not self.doc:
            return
        if dialog.fill_id != self.selected_id:
            self._close_variation_dialog()
            return
        try:
            item = self.doc.get_fill(self.selected_id)
        except PaperInkError:
            self._close_variation_dialog()
            return
        dialog._busy = True
        try:
            dialog.enabled.set(item.variation_enabled)
            dialog.seed.set(str(item.variation_seed))
            for key in dialog.percent:
                dialog.percent[key].set(getattr(item, "variation_" + key))
            dialog._update_control_state()
            dialog.report_state()
        finally:
            dialog._busy = False

    def open_variation_dialog(self):
        if not self.selected_id or not self.doc or self.preview_mode:
            return None
        item = self.doc.get_fill(self.selected_id)
        if not item.text.strip():
            self.set_status("先在当前填写块输入文字，再调整该块的随机手写变化。")
            return None
        self._close_variation_dialog()
        dialog = VariationDialog(self)
        self.variation_dialog = dialog
        return dialog

    def on_variation_change(self, **changes):
        """Commit a variation setting to this block; geometry stays frozen."""
        if not self.selected_id or not self.doc or self.preview_mode or self._syncing:
            return False
        try:
            self.doc.update_fill(self.selected_id, **changes)
            item = self.doc.get_fill(self.selected_id)
            self.dirty = True
            self.last_replay = None
            self._preview_paths_cache = None
            if item.layout_state != "valid":
                msg = self.refresh_editor_state()
                # refresh_editor_state already explains missing/overflow.
                self.refresh_sidebar()
                self.refresh_source()
                self.draw()
                return True
            self.refresh_editor_state()
            self.refresh_sidebar()
            self.refresh_source()
            self.draw()
            return True
        except (ValueError, PaperInkError) as exc:
            self.state_label.configure(text="随机手写参数未应用：%s" % exc, bg=PALETTE["errorbg"], fg=PALETTE["error"])
            return False

    def _on_shortcut_delete(self, event=None):
        # Text fields keep their native deleting behavior. Only a focused
        # canvas/sidebar button/root may remove the selected fill block.
        try:
            focused = self.root.focus_get()
        except (KeyError, tk.TclError):
            return
        if focused is self.text_edit or isinstance(focused, (tk.Entry, tk.Spinbox, tk.Text, tk.Toplevel)):
            return
        if self.selected_id and not self.preview_mode:
            self.delete_selected()
            if event is not None:
                return "break"

    def delete_fill(self, fill_id):
        if self.preview_mode or not self.doc:
            return False
        try:
            item = self.doc.get_fill(fill_id)
        except PaperInkError as exc:
            self.error("不能删除", exc)
            return False
        if item.page_number != self.page:
            return False
        self.selected_id = fill_id
        return self.delete_selected()

    def delete_selected(self):
        if not self.selected_id or self.preview_mode or not self.doc:
            return
        try:
            item = self.doc.get_fill(self.selected_id)
        except PaperInkError:
            self.clear_selection()
            return False
        if item.page_number != self.page:
            self.clear_selection()
            return False
        if not messagebox.askyesno("域笔PenLocus", "从新增层删除 %s？\n只删这个填写块的文字和位置，原稿 PDF 不会改变。\n如需恢复，请不要保存并重新打开之前的工程。" % self.selected_id, parent=self.root):
            return False
        try:
            deleted_id = self.selected_id
            self.doc.remove_fill(deleted_id)
            self.dirty = True
            self.last_replay = None
            self._preview_paths_cache = None
            self._drag = None
            self.clear_selection()
            self.refresh_all()
            self.set_status("已从新增层删除 %s；原稿 PDF 未改。保存工程后删除才会保留。" % deleted_id)
            return True
        except PaperInkError as exc:
            self.error("不能删除", exc)
            return False

    def open_calibration(self):
        """Pick a PDF anchor first; the pen is never addressed by this flow."""
        if not self.doc or self.preview_mode:
            return
        existing = self.doc.calibration(self.page)
        if existing.is_valid or existing.legacy_registration:
            self._open_calibration_at(existing.origin_page_mm or (0.0, 0.0))
            return
        # Do not guess or silently reuse another page's anchor.  Start with an
        # actual click on the visible read-only PDF for the physical paper.
        self.selected_id = None
        self._calibration_picker = self.picker_vars
        self._set_dock_state()
        self.refresh_sidebar()
        self.set_status("对位第 1 步：在左侧只读 PDF 上点选印刷参照点。随后把真实笔尖停在那里，确认后它就是书写原点。")

    def _open_calibration_at(self, anchor_mm):
        self._calibration_picker = None
        self._set_dock_state()
        self.refresh_sidebar()
        open_calibration_dialog(self, anchor_mm)

    def calibration_changed(self):
        self.dirty = True
        self.last_replay = None
        self.doc.layout(self.page)
        self.refresh_sidebar()
        self.draw()
        self.refresh_source()

    def confirm_calibration(self, anchor_mm=None):
        """Open the real anchor workflow; never a text-only confirmation."""
        self.open_calibration()
        if anchor_mm is not None and self.doc and self._calibration_picker is not None:
            self._open_calibration_at(anchor_mm)


    # ── Canvas geometry and mouse mapping ────────────────────────────




    def schedule_draw(self):
        if self.doc and self._draw_pending is None:
            self._draw_pending = self.root.after_idle(self._idle_draw)

    def _idle_draw(self):
        self._draw_pending = None
        if getattr(self, "_drag", None):
            # Deferred layout/resize events must never reset an active draft.
            # The release handler always performs a complete refresh.
            return
        self.draw()

    def _cancel_scheduled_draw(self):
        for key, attr in (("_draw_pending", "_idle_draw"), ("_draw_size_pending", "_delayed_resize_draw")):
            ticket = getattr(self, key, None)
            if ticket is not None:
                try:
                    self.root.after_cancel(ticket)
                except tk.TclError:
                    pass
                setattr(self, key, None)

    def _delayed_resize_draw(self):
        self._draw_size_pending = None
        self.draw()

    def _on_canvas_configure(self, event):
        size = (event.width, event.height)
        if size != self._canvas_size:
            self._canvas_size = size
            if self.doc:
                if self._draw_size_pending is not None:
                    self.root.after_cancel(self._draw_size_pending)
                self._draw_size_pending = self.root.after(40, self._delayed_resize_draw)

        # hover/gesture hints on movement are drawn transiently by motion handler



    # ── Mouse interactions on the paper ──────────────────────────────







    def _nudge_selected(self, dx, dy):
        if not self.doc or not self.selected_id or self.preview_mode:
            return
        item = self.doc.get_fill(self.selected_id)
        try:
            self.doc.update_fill(item.id, x_mm=round(item.x_mm + dx, 2), y_mm=round(item.y_mm + dy, 2))
            self.dirty = True
            self.last_replay = None
            for k in ("x_mm", "y_mm"):
                self.vars[k].set(("%.2f" % getattr(item, k)).rstrip("0").rstrip("."))
            self.refresh_editor_state()
            self.refresh_source()
            self.draw()
        except PaperInkError as exc:
            self.state_label.configure(text=str(exc), bg=PALETTE["errorbg"], fg=PALETTE["error"])

    def on_picker_confirmed(self):
        state = getattr(self, "_calibration_picker", None)
        if not state or not self.doc:
            return
        try:
            ax, ay = float(state["x"].get()), float(state["y"].get())
            w, h = self.doc.page_sizes_mm[self.page - 1]
            if not (math.isfinite(ax) and math.isfinite(ay)):
                raise PaperInkError("页面原点必须是有限数值")
            if not (0 <= ax <= w and 0 <= ay <= h):
                raise PaperInkError("参照点必须在本页 PDF 范围内（X 0–%.1f，Y 0–%.1f mm）" % (w, h))
            self._open_calibration_at((round(ax, 3), round(ay, 3)))
        except (ValueError, PaperInkError) as exc:
            self.picker_error.configure(text="不能进入实物对位：%s" % exc)

    def on_picker_nudge(self, dx, dy):
        state = getattr(self, "_calibration_picker", None)
        if not state or not self.doc:
            return
        try:
            ax, ay = float(state["x"].get()), float(state["y"].get())
            w, h = self.doc.page_sizes_mm[self.page - 1]
            state["x"].set("%.3f" % max(0.0, min(w, ax + dx)))
            state["y"].set("%.3f" % max(0.0, min(h, ay + dy)))
            self.picker_error.configure(text="")
            self.draw()
            self.zoom_label.configure(text="参照点微调  ·  X %s / Y %s mm" % (state["x"].get(), state["y"].get()))
        except ValueError:
            self.picker_error.configure(text="当前坐标不能作为数字微调；请先点纸面或输入数值。")

    # ── Preview and exported paths ───────────────────────────────────
    def open_preview(self, standalone):
        if not self.doc:
            return
        self.doc.layout(self.page)
        bad = [i for i in self.doc.fills(self.page) if i.text.strip() and i.layout_state != "valid"]
        if bad:
            reasons = []
            for item in bad:
                reasons.append("%s：%s" % (item.id, "缺字 " + " ".join(item.layout.get("missing", [])) if item.layout_state == "missing" else "超出填写区或纸张"))
            self.error("还不能预览新增笔迹", PaperInkError("\n".join(reasons) + "\n\n请切回编辑新增层修改对应填写块。"))
            return
        self.set_mode(True)
        self.set_status("正在查看第 %d 页的新增笔迹。只含新增层笔画，不是原稿；仅供预览，不上机。" % self.page)

    def export_preview(self):
        if not self.doc:
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="导出新增笔迹预览 PDF（全新文件）", initialdir=str(self.doc.pdf_path.parent), initialfile="第%d页_新增笔迹预览.pdf" % self.page, defaultextension=".pdf", filetypes=[("PDF 预览", "*.pdf")])
        if not path:
            return
        try:
            dest = export_ink_pdf(self.doc, self.page, path)
            self.set_status("已导出纯新增笔迹预览：%s。没有写入原稿或打印。" % Path(dest).name)
        except Exception as exc:
            self.error("预览 PDF 未导出", exc)

    def invoke_codegen(self):
        """Button handler: open review and return the dialog object so it can be tested."""
        self.show_paths_dialog()
        return getattr(self, "paths_dialog", None)

    def show_paths_dialog(self):
        """Generate a real GRBL-relative file in RAM for review, never send it."""
        if not self.doc:
            return
        self.doc.layout(self.page)
        plan = self.doc.export_work_plan(self.page)
        job = None
        self.last_replay = None
        self.last_grbl_check = None
        self.last_error = ""
        # A valid new dialog exports exactly the values it showed and checked,
        # even if a later footer edit is still awaiting Return/FocusOut.
        self.apply_export_options(quiet=True)
        export_options = self.doc.export_job_options()
        dot_issue = False
        dot_strokes = sum(1 for stroke in plan["pen_down_strokes"] if len(stroke["work_points_mm"]) == 1)
        if plan["status"] == "review_only":
            if dot_strokes and export_options["dot_dwell_ms"] is None:
                # Offer an explicit, unchecked-by-default option inside the
                # review window; do not pop a blocking error over its controls.
                dot_issue = True
                self.last_error = "未启用单点停留打点"
                self.set_status("本页含 %d 条单点笔画，默认不出码。请在 G-code 校对窗勾选「单点停留打点」并确认毫秒。" % dot_strokes)
            else:
                try:
                    job = build_grbl_job(self.doc, self.page, pen_down_mm=export_options["pen_down_mm"], return_to_start=export_options["return_to_start"], dot_dwell_ms=export_options["dot_dwell_ms"])
                except Exception as exc:
                    self.last_error = str(exc)
                    self.error("不能生成 G-code", exc)
        self.last_grbl_job, self.last_coordinate_plan = job, plan
        dialog = tk.Toplevel(self.root)
        dialog.ui_scale = self.ui_scale
        dialog.protocol("WM_DELETE_WINDOW", lambda: self._close_paths_dialog())
        dialog.title("待写 G-code 校对 · 不上机")
        dialog.configure(bg=PALETTE["panel"])
        dialog.transient(self.root)
        # Fit the action row and the rendered review content to the actual
        # screen/DPI.  Scaling the bottom row out of the window makes every
        # G-code export appear to fail even after a valid alignment.
        dialog.geometry(fit_window(dialog, 690, 565))
        width, height = round(690 * self.ui_scale), round(565 * self.ui_scale)
        dialog.minsize(min(560, width), min(420, height))
        self.paths_dialog = dialog
        shell = tk.Frame(dialog, bg=PALETTE["panel"])
        shell.pack(fill="both", expand=True)
        top = tk.Frame(shell, bg=PALETTE["panel"])
        top.pack(fill="x", padx=24, pady=(17, 4))
        tk.Label(top, text="待写 G-code 校对", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 16, "bold"), anchor="w").pack(side="left")
        tk.Label(top, text="GRBL 相对位移  ·  仅导出文件  ·  不下发", bg=PALETTE["teal"], fg="#fffdf7", font=(UI, 8, "bold"), padx=8, pady=4).pack(side="right")
        row = tk.Frame(shell, bg=PALETTE["panel"])
        row.pack(side="bottom", fill="x", padx=24, pady=(7, 14))
        scroller_area = tk.Frame(shell, bg=PALETTE["panel"])
        scroller_area.pack(fill="both", expand=True, padx=(24, 8))
        scroller = tk.Canvas(scroller_area, bg=PALETTE["panel"], highlightthickness=0, bd=0, height=410)
        bar = tk.Scrollbar(scroller_area, orient="vertical", command=scroller.yview, width=13, relief="flat")
        scroller.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        scroller.pack(side="left", fill="both", expand=True)
        holder = tk.Frame(scroller, bg=PALETTE["panel"])
        holder_id = scroller.create_window((0, 0), window=holder, anchor="nw", width=605)
        def keep_width(event):
            scroller.itemconfigure(holder_id, width=max(180, event.width))
        scroller.bind("<Configure>", keep_width)
        holder.bind("<Configure>", lambda e: scroller.configure(scrollregion=scroller.bbox("all")))
        self.coordinate_scroller, self.coordinate_content = scroller, holder
        def wheel(event):
            if scroller.winfo_exists():
                scroller.yview_scroll(max(-3, min(3, -1 if event.delta > 0 else 1)) * 3, "units")
        dialog.bind("<MouseWheel>", wheel)
        scroller.bind("<MouseWheel>", wheel)
        tk.Label(holder, text="第 %d 页  ·  实际笔尖停点是零点，输出相对移动和抬落笔指令" % self.page, bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), anchor="w", justify="left").pack(fill="x", pady=(0, 7))
        cal = self.doc.calibration(self.page)
        if cal.is_valid and job is not None:
            tk.Label(holder, text="本文件笔轴：Z0 抬笔，Z%s mm 落笔；写完后：%s。改下方参数并确认后，会重新生成校对。" % (_number(job["pen_down_mm"]), "先抬起，再相对返回出发的纸面起点；不执行控制器归零" if job["returns_to_start"] else "停在末笔位置，不自动返回起点"), bg="#e0efea", fg=PALETTE["ink"], font=(UI, 9), justify="left", anchor="w", padx=10, pady=6, wraplength=580).pack(fill="x", pady=(5, 0))
        review_controls = tk.Frame(holder, bg=PALETTE["panel"])
        review_controls.pack(fill="x", pady=(7, 3))
        tk.Label(review_controls, text="落笔 Z（mm，从 0.01 到 12）", bg=PALETTE["panel"], fg=PALETTE["ink"], font=(UI, 9)).pack(side="left")
        self.review_pen_down_var = tk.StringVar(master=dialog, value=_number(export_options["pen_down_mm"]))
        self.review_pen_down_entry = tk.Entry(review_controls, textvariable=self.review_pen_down_var, width=6, justify="right", bg="#fffcf5", fg=PALETTE["ink"], relief="flat", highlightthickness=1, highlightbackground=PALETTE["line"], font=(UI, 9))
        self.review_pen_down_entry.pack(side="left", padx=(4, 3), ipady=1)
        self.review_return_var = tk.BooleanVar(master=dialog, value=export_options["return_to_start"])
        self.review_return_check = tk.Checkbutton(review_controls, text="最后一笔抬起后，返回纸面起点", variable=self.review_return_var, bg=PALETTE["panel"], activebackground=PALETTE["panel"], fg=PALETTE["ink"], selectcolor="#f0e4d1", font=(UI, 9), bd=0, highlightthickness=0)
        self.review_return_check.pack(side="left", padx=(7, 0))
        self.review_dot_ms_var = tk.StringVar(master=dialog, value=str(export_options["dot_dwell_ms"] if export_options["dot_dwell_ms"] is not None else DEFAULT_DOT_DWELL_PREVIEW_MS))
        self.review_dot_check_var = tk.BooleanVar(master=dialog, value=export_options["dot_dwell_ms"] is not None)
        self.review_dot_check = None
        self.review_dot_entry = None
        if dot_strokes:
            dot_controls = tk.Frame(holder, bg=PALETTE["hintbg"])
            dot_controls.pack(fill="x", pady=(3, 1))
            self.review_dot_check = tk.Checkbutton(dot_controls, text="单点停留打点（G4）", variable=self.review_dot_check_var, bg=PALETTE["hintbg"], activebackground=PALETTE["hintbg"], fg=PALETTE["ink"], selectcolor="#f0e4d1", font=(UI, 9, "bold"), bd=0, highlightthickness=0)
            self.review_dot_check.pack(side="left", padx=(6, 3))
            tk.Label(dot_controls, text="每处停留", bg=PALETTE["hintbg"], fg=PALETTE["ink"], font=(UI, 9)).pack(side="left", padx=(4, 3))
            self.review_dot_entry = tk.Entry(dot_controls, textvariable=self.review_dot_ms_var, width=6, justify="right", bg="#fffcf5", fg=PALETTE["ink"], relief="flat", highlightthickness=1, highlightbackground=PALETTE["line"], font=(UI, 9))
            self.review_dot_entry.pack(side="left", padx=(0, 3), ipady=1)
            tk.Label(dot_controls, text="ms", bg=PALETTE["hintbg"], fg=PALETTE["ink"], font=(UI, 9)).pack(side="left")
            tk.Label(holder, text="本页有 %d 条单点笔画：默认不勾选、不出码。勾选后只让这些点在落笔高度原地停留，不加线、不假装成线段；从 10–5000 ms 选值，先在废纸试写看墨点。" % dot_strokes, bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 8), anchor="w", justify="left", wraplength=585).pack(fill="x", pady=(0, 2))
        review = {"ticket": None, "token": None, "dialog": dialog, "syncing": False, "pending": False}
        self._review_generation = review
        self.last_review_error = ""
        def cancel_review():
            ticket = review.get("ticket")
            if ticket:
                self.root.after_cancel(ticket)
            review["ticket"] = None
            review["token"] = None
        def mark_rebuild(*_trace_args):
            # Only mark this review as pending. Last valid job and already
            # exported files are untouched; old parameters cannot be exported.
            if review["syncing"]:
                return None
            self.last_review_error = "待重新生成核对"
            self.last_grbl_check = None
            self.last_replay = None
            self.coordinate_export_button.configure(state="disabled")
            return None
        def regenerate(token):
            if review.get("token") is not token or self.paths_dialog is not dialog or not dialog.winfo_exists():
                return
            review["ticket"] = None
            review["token"] = None
            try:
                down = validate_pen_down_mm(float(self.review_pen_down_var.get().strip()))
                returned = validate_return_to_start(bool(self.review_return_var.get()))
                dwell = self.doc.export_job_options()["dot_dwell_ms"]
                if dot_strokes:
                    dwell = None
                    if self.review_dot_check_var.get():
                        raw_dwell = self.review_dot_ms_var.get().strip()
                        if not raw_dwell.isascii() or not raw_dwell.isdecimal():
                            raise PaperInkError("单点停留时间须输入整数毫秒，例如 50")
                        dwell = validate_dot_dwell_ms(int(raw_dwell))
                self.doc.set_export_options(pen_down_mm=down, return_to_start=returned, dot_dwell_ms=dwell)
            except (ValueError, PaperInkError) as exc:
                review["syncing"] = True
                try:
                    saved_options = self.doc.export_job_options()
                    self.review_pen_down_var.set(_number(saved_options["pen_down_mm"]))
                    self.review_return_var.set(saved_options["return_to_start"])
                    if dot_strokes:
                        self.review_dot_check_var.set(saved_options["dot_dwell_ms"] is not None)
                        self.review_dot_ms_var.set(str(saved_options["dot_dwell_ms"] if saved_options["dot_dwell_ms"] is not None else DEFAULT_DOT_DWELL_PREVIEW_MS))
                finally:
                    review["syncing"] = False
                message = "出码参数未修改：%s" % exc
                self.last_review_error = message
                self.set_status(message)
                self.coordinate_export_button.configure(state="disabled")
                return
            self._review_generation = {}
            cancel_review()
            # The verified values were just committed to doc. Mirror them to
            # the footer. Do not parse the older footer strings here: doing so
            # would silently overwrite a just-submitted review value with the
            # previous default and produce a file at the wrong Z.
            self._sync_export_options()
            self.dirty = True
            self.refresh_source()
            self.last_review_error = ""
            dot_note = "；单点停留打点 %d ms" % dwell if dwell is not None else "；未启用单点停留打点"
            self.set_status("已设置出码：抬笔 Z0、落笔 Z%s mm，写后%s%s。只改出纸指令，不改笔迹；已重新生成校对，请导出新文件。" % (_number(down), "抬笔返回纸面起点" if returned else "停在末笔位置", dot_note))
            self._close_paths_dialog()
            self.show_paths_dialog()
        def regeneration_requested(event=None):
            if review.get("dialog") is not dialog:
                return "break"
            mark_rebuild()
            if review.get("ticket"):
                self.root.after_cancel(review["ticket"])
                review["ticket"] = None
            token = object()
            review["token"] = token
            review["ticket"] = self.root.after(120, lambda: regenerate(token))
            return "break"
        dialog.bind("<Destroy>", lambda event: cancel_review() if event.widget is dialog else None, add="+")
        self.review_pen_down_var.trace_add("write", mark_rebuild)
        self.review_return_var.trace_add("write", mark_rebuild)
        self.review_pen_down_entry.bind("<Return>", regeneration_requested)
        self.review_pen_down_entry.bind("<FocusOut>", regeneration_requested)
        self.review_return_check.configure(command=regeneration_requested)
        if dot_strokes:
            self.review_dot_check_var.trace_add("write", mark_rebuild)
            self.review_dot_ms_var.trace_add("write", mark_rebuild)
            self.review_dot_check.configure(command=regeneration_requested)
            self.review_dot_entry.bind("<Return>", regeneration_requested)
            self.review_dot_entry.bind("<FocusOut>", regeneration_requested)
        cal = self.doc.calibration(self.page)
        if cal.is_valid:
            ox, oy = cal.origin_page_mm
            anchor = "原点  页面 (%.3f, %.3f) mm  ≡  笔尖位置 / 输出位移 (0, 0) mm" % (ox, oy)
            note = "输出位移 = 页面坐标 − 所选原点；向页面右、下移动为正。\n控制器不用归零，也不要求读回本软件输入的数。"
        else:
            anchor = "本页尚未确认笔尖对位，不能生成 G-code。"
            note = "请先在只读 PDF 上选参照点，把真实笔尖停在那里并勾选确认；无需填工作坐标或轴方向。"
        tk.Label(holder, text=anchor + "\n" + note, bg="#e0efea", fg=PALETTE["ink"], font=(UI, 9), justify="left", anchor="w", padx=10, pady=8, wraplength=580).pack(fill="x")
        if job is not None:
            tk.Label(holder, text="手写形态已经冻结：本文件使用页面所见的新增笔迹。每次改正文、排版、随机参数或改种子，原笔迹会按新快照重算；仅改换纸张原点则只平移输出。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), justify="left", anchor="w", wraplength=580).pack(fill="x", pady=(5, 0))
        if not cal.is_valid:
            status, fg = "还不能出码。\n" + "\n".join("· " + x for x in plan["blockers"]), PALETTE["error"]
            body = plan["frames"]["page"] + "\n旧版登记不会自动当作已对位。"
        elif job is None and dot_issue:
            status, fg = "本页有 %d 条单点笔画，尚未启用打点方式，未生成文件。" % dot_strokes, PALETTE["hint"]
            body = "默认没有 G-code、没有可导出文件，也没有发送任何运动。\n在下方主动勾选「单点停留打点（G4）」并确认毫秒（默认显示 50 ms，需回车或移开焦点），原笔迹不变，只重新核对。\n不想停留打点：关闭本窗，换不含单点笔画的字或另一款字体。"
        elif job is None:
            status, fg = "不能生成指令：" + str(getattr(self, "last_error", "请检查行程及参数")) + "\n可在下面修改落笔 Z、单点停留打点或取消回程，再重新生成核对。", PALETTE["error"]
            body = "页面与原点已经有效；这不是确认了对位或机械参数。请在下方调整出码参数；原笔迹、记录和已导出文件不会自动改变。"
        else:
            status, fg = "已生成可以交给 GRBL 发送软件的 G-code 文件（尚未发送）。", PALETTE["ok"]
            sample = "\n".join(job["gcode"].splitlines()[:8])
            try:
                checked = replay_grbl(job["gcode"])
                audit = compare_grbl_job(job, checked)
                if audit["passed"]:
                    self.last_replay = checked
                    self.last_grbl_check = audit
                    ns, np_ = "通过", ("%d 个落笔点均符合 0.001 mm 指令取整目标（相对原计划最大 %.6f mm），抬落笔次数一致" % (audit["points_compared"], audit["max_xy_target_error_mm"]))
                    if audit["single_point_strokes"]:
                        np_ += "；%d 处单点按 %d ms 停留指令核对" % (audit["single_point_strokes"], audit["requested_dwell_ms"])
                    np_ += "；" + ("先抬笔后回到纸面起点，末尾保持抬起" if job["returns_to_start"] else "末尾已抬笔，不自动回程")
                else:
                    ns, np_ = "不一致", "请关闭此窗，不要发送该文件；" + "；".join(audit["issues"][:3])
                check_text = "虚拟 GRBL 回放：%s（%s）。只检查文本指令，不等于真机验证。" % (ns, np_)
            except ReplayError as exc:
                self.last_replay = None
                ns = "未通过"
                check_text = "虚拟回放未通过：%s；不要发送该文件。" % exc
            body = "G90 绝对 Z  ·  G91 相对 XY  ·  Z0 抬笔 / Z%s 落笔 / F%s mm/min\n本页 %d 个落笔笔画 / %d 个落笔点 / %d 行指令，不包含原稿印刷字。\n" % (_number(job["pen_down_mm"]), job["feed_mm_min"], job["strokes"], job["pen_down_points"], job["command_lines"])
            if dot_strokes:
                body += "单点打点：%s。停留是纸面动作时间，未实测墨点清晰度；普通笔画没有停留。\n" % ("%d 处均落笔 G4 P%s（秒）" % (job["single_point_dwell_count"], format(Decimal(job["dot_dwell_ms"]) / 1000, "f")) if job["dot_dwell_ms"] is not None else "未启用，不出码")
            body += "未实测可达范围：先保持抬笔，用小样核对右、下方向及行程，再落墨。\n不执行归零或坐标偏置改写。各笔结束时抬笔；%s\n文件尾：\n%s" % ("最后一笔抬到 Z0 后再返回纸面起点。" if job["returns_to_start"] else "写完保持在末笔位置。", "\n".join(job["gcode"].splitlines()[-7:]))
        self.review_status_label = tk.Label(holder, text=status, bg=PALETTE["panel"], fg=fg, font=(UI, 10), anchor="w", justify="left", wraplength=574)
        self.review_status_label.pack(fill="x", pady=(8, 4))
        if job is not None:
            self.replay_status_label = tk.Label(holder, text=check_text, bg=PALETTE["okbg"] if ns == "通过" else PALETTE["errorbg"], fg=PALETTE["ok"] if ns == "通过" else PALETTE["error"], font=(UI, 9), justify="left", anchor="w", padx=8, pady=5, wraplength=570)
            self.replay_status_label.pack(fill="x", pady=(0, 5))
        tk.Label(holder, text=body, bg="#f0ede4", fg=PALETTE["ink"], font=(UI, 10), justify="left", anchor="w", wraplength=555, padx=11, pady=10).pack(fill="x", pady=(1, 5))
        if job is not None:
            tk.Label(holder, text="手写形态已经冻结：本文件使用页面所见的新增笔迹。改正文、排版、随机参数或种子会重算笔迹；仅改纸张原点则只平移输出。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), justify="left", anchor="w", wraplength=580).pack(fill="x", pady=(5, 0))
        tk.Label(holder, text="发送软件须支持 GRBL 行指令与应答；当前域笔PenLocus不负责串口流控、进度、暂停、报警或断电恢复。打印旋转/缩放和笔轴偏置不会自动纠正。", bg=PALETTE["panel"], fg=PALETTE["muted"], font=(UI, 9), justify="left", anchor="w", wraplength=570).pack(fill="x", pady=(1, 5))
        def save_plan():
            if self.last_review_error or self.coordinate_export_button.cget("state") == "disabled":
                self.set_status("先重新生成有效的出码参数（输入小数后回车）；未导出旧参数对应的文件。")
                return
            name = filedialog.asksaveasfilename(parent=dialog, title="另存新的 GRBL 指令文件（不上机）", initialdir=str(self.doc.pdf_path.parent), initialfile="第%d页_新增手写.gcode" % self.page, defaultextension=".gcode", filetypes=[("GRBL G-code", "*.gcode"), ("NC 指令", "*.nc")])
            if not name:
                return
            dest = Path(name).resolve()
            try:
                if job is None or not getattr(self, "last_grbl_check", None) or not self.last_grbl_check["passed"]:
                    raise PaperInkError("虚拟回放尚未通过；未导出该文件。")
                frozen = build_grbl_job(self.doc, self.page, pen_down_mm=job["pen_down_mm"], return_to_start=job["returns_to_start"], dot_dwell_ms=job["dot_dwell_ms"])
                reread = replay_grbl(frozen["gcode"])
                if not compare_grbl_job(frozen, reread)["passed"]:
                    raise PaperInkError("保存前的再次核对未通过；未写出文件。")
                if frozen["sha256"] != job["sha256"]:
                    raise PaperInkError("页面内容已变化，请关闭后重新生成校对。")
                warnings = []
                write_grbl_job(frozen, dest, warnings=warnings)
                self.last_grbl_job = frozen
                self.last_coordinate_export = str(dest)
                status = "已保存 GRBL 文件：%s。它用于兼容发送软件；域笔PenLocus未连接或发送至写字机。" % dest.name
                if warnings:
                    status += " 另有 %d 条暂存清理警告，请检查输出目录。" % len(warnings)
                self.set_status(status)
                self._close_paths_dialog()
            except Exception as exc:
                self.error("G-code 未导出", exc)
        export_text = "导出此页 G-code（不上机）"
        self._button(row, export_text, save_plan, primary=True).pack(side="right")
        self._button(row, "关闭", self._close_paths_dialog, quiet=True).pack(side="right", padx=(0, 8))
        self.coordinate_export_button = [w for w in row.winfo_children() if isinstance(w, tk.Button) and str(w.cget("text")) == export_text][0]
        self.coordinate_close_button = [w for w in row.winfo_children() if isinstance(w, tk.Button) and w is not self.coordinate_export_button][0]
        self.coordinate_export_button.configure(state="normal" if (cal.is_valid and plan["status"] == "review_only" and job is not None and self.last_grbl_check and self.last_grbl_check["passed"]) else "disabled")
        scale_window_metrics(dialog, self.ui_scale)
        dialog.update_idletasks()
        s = self.ui_scale
        row_height = max(row.winfo_reqheight(), self.coordinate_export_button.winfo_reqheight() + round(21 * s), self.coordinate_close_button.winfo_reqheight() + round(21 * s))
        area = work_area()
        if area:
            aleft, atop, aw, ah = area
            width = max(round(690 * s), dialog.winfo_reqwidth())
            height = max(round(565 * s), min(dialog.winfo_reqheight(), ah - 112), row_height + round(470 * s))
            width, height = min(width, aw - 24), min(height, ah - 88)
            x = max(aleft + 12, min(self.root.winfo_rootx() + round(90 * s), aleft + aw - width - 16))
            y = max(atop + 12, min(self.root.winfo_rooty() + round(40 * s), atop + ah - height - 56))
            dialog.geometry("%dx%d+%d+%d" % (width, height, x, y))
        else:
            height = max(height, row_height + round(470 * s))
            dialog.geometry("%dx%d" % (width, height))
        self.coordinate_row = row
        dialog.bind("<Escape>", lambda e: self._close_paths_dialog())

    # ── Diagnostics ──────────────────────────────────────────────────
    def _close_paths_dialog(self):
        ticket = getattr(getattr(self, "_review_generation", None), "get", lambda *_: None)("ticket")
        if ticket:
            self.root.after_cancel(self._review_generation["ticket"])
            self._review_generation["ticket"] = None
        self._review_generation = {}
        dialog = getattr(self, "paths_dialog", None)
        self.paths_dialog = None
        if dialog is not None:
            try:
                dialog.destroy()
            except tk.TclError:
                pass

    def set_status(self, message):
        self.status_line.configure(text=message)

    def error(self, title, exc):
        self.last_error = "%s：%s" % (title, exc)
        self.set_status(self.last_error)
        if getattr(self, "_testing", False):
            return
        messagebox.showerror(title, str(exc), parent=self.root)

    def on_close(self):
        if self.ask_dirty():
            self.root.destroy()


def launch(project_root):
    root = tk.Tk()
    sample = project_root / "examples" / "PenLocus_补写示例.paperink"
    # The historical demo is frozen to the original small catalogue. When a
    # built expanded catalogue exists, start with a fresh document on the
    # demo PDF instead; the old project remains available and openable.
    expanded = preferred_font_asset(project_root) != FONTS_DEFAULT
    app = PaperInkApp(root, project_root, initial_project=sample if sample.exists() and not expanded else None)
    def settle():
        if app.doc:
            app.draw()
        root.focus_force()
    root.after(220, settle)
    root.after(1100, app.draw)
    root.mainloop()


if __name__ == "__main__":
    launch(Path(__file__).resolve().parents[1])
