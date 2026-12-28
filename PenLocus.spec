# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH)
icons = ("penlocus-black.ico", "penlocus-white.ico")
files = ("components.css", "editor.css", "locale.js", "components.js", "editor.js", "drawing.js", "workspace.js", "desktop.js",
         "tips.js", "index.html", "pen-logo-light.svg", "pen-logo-dark.svg", *icons)
assets = [(str(root / "paperink/ui" / f), "paperink/ui") for f in files]
assets.append((str(root / "assets/graphics.txt"), "assets"))

from PyInstaller.utils.hooks import collect_all
binaries, hidden = [], ["_cffi_backend"]
for package in ("pythonnet", "clr_loader"):
    data, libs, modules = collect_all(package)
    assets.extend(data)
    binaries.extend(libs)
    hidden.extend(modules)
analysis = Analysis([str(root / "run_paperink.py")], binaries=binaries, datas=assets,
                    hiddenimports=hidden)
pyz = PYZ(analysis.pure)
programs = [
    EXE(pyz, analysis.scripts, [], exclude_binaries=True, name=name,
        icon=str(root / "paperink/ui" / icons[0]), console=name != "PenLocus", upx=False)
    for name in ("PenLocus", "penlocus-cli", "penlocus-mcp")
]
bundle = COLLECT(*programs, analysis.binaries, analysis.datas, upx=False, name="PenLocus")
