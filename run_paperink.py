# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Launch PenLocus. Use --legacy to open the original Tk interface."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main():
    binary = Path(sys.executable).stem.lower()
    if getattr(sys, "frozen", False) and binary in ("penlocus-cli", "penlocus-mcp"):
        from paperink.cli import main as agent_main
        raise SystemExit(agent_main(mcp=binary == "penlocus-mcp"))
    try:
        if "--legacy" in sys.argv or sys.platform != "win32":
            from paperink.gui import launch
        else:
            from paperink.desktop import launch
        launch(ROOT)
    except Exception as exc:
        # Do not persist tracebacks or expose local paths in startup reports.
        if isinstance(exc, ImportError):
            detail = "请先安装项目依赖并检查 WebView2 运行时。可使用 --legacy 启动旧版。"
        else:
            detail = "请检查笔画文件和运行环境。错误类型为 %s。" % type(exc).__name__
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("域笔PenLocus 未能启动", detail)
            root.destroy()
        except Exception:
            print(detail, file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
