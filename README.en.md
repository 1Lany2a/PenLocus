# PenLocus 1.2.0

[简体中文](README.md) · **English** · [Full feature guide](docs/FEATURES.en.md) · [中文功能指南](docs/FEATURES.md) · [Illustrated guide](docs/GUIDE.md) · [Automation](docs/AUTOMATION.md) · [Fonts](FONTS.md) · [Third-party notices](THIRD_PARTY.md)

PenLocus helps a pen plotter write in the right boxes on a printed form. Open the matching PDF, place text and drawings over it, mark a reference point, then export GRBL G-code. Load the file in your plotter's controller software. PenLocus works offline and never drives the machine.

> Check the physical dimensions on each page. Print at 100% and disable automatic scaling.

![Placing three text boxes on a plant observation sheet in the Chinese interface](docs/screenshots/edit.png)

Keep the [B5 sample](docs/samples/B5.plx) beside its [blank PDF](docs/samples/B5.pdf). Labels and borders are plotted with the bundled font and drawing tools. Ctrl+S saves changes. Ctrl+Shift+S saves and switches to a copy. New project discards unsaved changes.

## Install and switch languages

For Windows 10 or 11 x64, choose an MSI or portable ZIP from [Releases](https://github.com/1Lany2a/PenLocus/releases). Run the installer, or extract the entire archive before opening `PenLocus.exe`. Both require [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Packaged builds include Python.

Open **设置 → 界面语言**, choose **English** and click **保存设置**. The change takes effect immediately and persists for the current Windows user. To switch back, choose **Settings → Language → 简体中文 → Save settings**. This changes the desktop interface only. Your text, font names and project coordinates stay intact.

## New in 1.2.0

Select pages in **Export**. Save a static PDF with the visible background, fields and ink in page order or as separate files. Interactive form fields and annotation objects are flattened. Ink-only PDF and G-code create one file per page.

![Page selection and three export options](docs/screenshots/export-en.png)

- Fallback fonts fill gaps from left to right. Locking or saving keeps matched fonts even if you lower the limit later. New boxes inherit the primary font.
- Vary vertical position and choose how often to alternate glyph forms when available.
- In the path preview, use the serpentine icon to compare line directions without changing export settings.

[Installation and verification](docs/INSTALL.md) · [Release notes](docs/RELEASE.md)

## Why the origin matters

Imagine the name field on a paper form. Its top-left corner is easy to spot on both the PDF and the printed copy. Click that corner in PenLocus. If the first stroke starts 8 mm to the right and 4 mm below it, the plotter can reach it from the same corner on the real sheet.

![Setting the origin at a printed intersection with the magnifier](docs/screenshots/origin.png)

When the next copy sits slightly farther to the right, align the pen over the same landmark again. The offsets still work. One point compensates for translation only. A tilted sheet or a scaled print can cause increasing errors farther from the origin.

## First test

1. Choose **File → Import PDF**. Check each page against the paper. For a practice run, choose **New project**.
2. In **Text**, drag a box and type. Double-click to edit, drag an edge to resize, or select a few characters to change their formatting. In **Draw**, add a line or a shape.
3. Use **Preview → Overlay** to check alignment or **Ink only** to inspect the new strokes. Resolve missing glyphs and overflow before export.
4. Press **Ctrl+K** and mark a clear intersection. Fine-tune the point in the magnifier. Save the `.plx` project and keep its companion PDF beside it.
5. Choose **Export → Export G-code**. Check the pen-down distance, writing order, return move and dot dwell. Run **Generate and verify**, then save the file.
6. Inspect travel in the controller software. Secure the paper and align the tip directly above the chosen origin. For a 3 mm pen-down setting, start 3 mm above the sheet and set work Z to zero there. Check that your machine uses the expected axis directions and Z convention before running anything. Test with the pen clear of the sheet first, then use scrap paper.

**Simulation checks the generated paths. It cannot measure travel limits, pen pressure, clearance or physical alignment.**

## Features

### Documents and editing

- Import a multi-page PDF or start with a blank sheet. Change the current page to A4, B5 or another preset, enter custom dimensions in millimeters or swap width and height. Resizing centers and scales the background and ink together and resets the origin. With Fit ink to paper off, the PDF fills the sheet and ink retains its millimeter positions.
- Use **Clear all ink** to remove text and drawings while retaining the background and origins. Reopen a project with the matching PDF and fonts. If the source moved, locate the original file.
- Browse thumbnails, zoom at the pointer with the wheel, right-drag to pan and fit the page with **Ctrl+0**. Hide either side panel. Theme, language and panel preferences are kept locally.
- **Edit text** and **Edit strokes** list their own items. In multi-select, click cards or objects on the page to toggle them. Exiting restores your previous drawing tool. Shift-click a range or Ctrl-click individual items. Select all, deselect all, move, copy, duplicate, lock or delete. Locked items are protected from editing and deletion. Undo and redo cover both text and drawings.

### Text and fonts

- Set defaults before drawing a box. The text field slides open for a single box. Multi-select supports batch formatting.
- Adjust font, size, tracking, line spacing, alignment and box dimensions. Hover over a font to try it before applying. Change selected characters independently and clear local formatting.
- Search **Fonts** by name. Type up to 16 sample characters below the list to compare actual pen paths and check missing characters.
- Import PenLocus stroke fonts, supported `graphics.txt`, TTF or OTF files. Outline fonts may produce hollow letters. Use stroke fonts for single-line writing. Check that the selected font covers your alphabet. Switching the interface to English does not add Latin glyphs.
- Vary character height, width, slant, stroke offset and curvature. Simulate occasional corrections with a strike-through and rewrite. Adjust intensity, correction frequency and detailed parameters, or regenerate either effect independently.

![Font comparison and custom samples](docs/screenshots/fonts.png)
![Handwriting and correction controls](docs/screenshots/simulation.png)

### Drawing

- Draw freehand, lines, rectangles, ellipses, triangles, arrows and polylines. Click to confirm each polyline vertex. Right-click, click outside the page or press Enter to finish. Esc cancels. Changing pages finishes confirmed segments on their original sheet.
- Right-click to select and right-click the selection for actions. Drag a marquee with **Select**. Rotate groups by 90°, mirror them or apply dashes. Erase locally with a radius in millimeters. Scroll over the radius field to adjust it. The alignment grid stays out of exports.

- Freehand smoothing works in paper coordinates. Hatch rectangles, ellipses and triangles, with optional dashes on both outlines and fill. Adjust dash pitch (2.5–20 mm), hatch spacing (1–15 mm) and angle (0–180°) with the wheel, arrows or keyboard.

[![Combining dashes and hatching](docs/screenshots/hatch-en.png)](docs/FEATURES.en.md#dashes-and-hatching)

### Preview and export

- Use **Overlay** to check alignment, **Ink only** to isolate added marks and **Pen path** to see raised travel in light blue and writing in dark blue.

[![Raised travel and writing in Pen path](docs/screenshots/route-en.png)](docs/FEATURES.en.md#pen-path)


- Export **Ink-only PDF** without the background, grid, selection frames or origin. No calibration is required for PDF export.
- GRBL export writes text first, then drawings in creation order. Optional alternating rows reverse character order on every other line while preserving strokes inside each character. Leave this off when column order matters.
- XY uses G91 relative moves with positive X right and positive Y down. Z uses G90 absolute positions with Z0 up and positive Z down (0.01–12 mm). Optional dot dwell is 10–5,000 ms. A return move raises the pen before traveling back to the starting point.
- Choose defaults for alternating rows, return travel and dot dwell in **Settings**. Review the simulated stroke count, points, feed rate, Z and final position before saving.

![Checking overlay alignment](docs/screenshots/preview.png)
![Reviewing the origin, Z and writing order](docs/screenshots/settings.png)

### Shortcuts and limits

| Task | Default |
| --- | --- |
| Import PDF / open project / new project | Ctrl+O / Ctrl+Shift+O / Ctrl+N |
| Save / preview / export | Ctrl+S / Ctrl+P / Ctrl+E |
| Text or draw / duplicate | Ctrl+M / Ctrl+D |
| Set origin / fit page | Ctrl+K / Ctrl+0 |
| Undo / redo / copy / paste | Ctrl+Z / Ctrl+Y / Ctrl+C / Ctrl+V |
| Move 0.5 mm / 5 mm | Arrow / Shift+Arrow |
| Previous / next page | Page Up / Page Down |

Use **Settings → Keyboard shortcuts** to customize common actions. Replay the guided tour from Settings.

Desktop limits include 160 MB per PDF or project, 48 MB per font including decompressed stroke data, and 12 MB per imported G-code file. Each page supports up to 150 text boxes of 20,000 characters each, 5,000 drawings and 150,000 drawing points.

## AI and automation

The CLI returns UTF-8 JSON. The local MCP server uses standard input and output and can return preview images. The [PenLocus skill](skills/penlocus/SKILL.md) explains placement, millimeter conversion and verification. See the [automation guide](docs/AUTOMATION.md) for setup and examples.

The CLI and MCP server share 33 tools. Use hyphens in CLI commands in place of MCP underscores. Edits create new files in the chosen workspace. Font imports persist locally. An agent can propose an origin. G-code export still requires local human confirmation.

| Task | MCP tools |
| --- | --- |
| Create, open and save | `create_project`, `create_blank`, `open_project`, `save_project` |
| Inspect pages and paper | `get_document_info`, `render_page`, `set_paper_size` |
| Fonts and coverage | `list_fonts`, `import_font`, `render_font`, `check_glyphs` |
| Text boxes | `list_blocks`, `add_block`, `update_block`, `delete_block` |
| Drawing and import | `list_drawings`, `add_drawing`, `erase_drawings`, `import_gcode` |
| Batch drawing actions | `move_drawings`, `copy_drawings`, `transform_drawings`, `set_drawings_locked`, `delete_drawings` |
| Format and protect | `format_selection`, `set_blocks_locked` |
| Validate and preview | `validate_layout`, `render_preview`, `set_origin` |
| Export | `set_export_options`, `export_pdf`, `export_ink_pdf`, `export_gcode` |

## Run from source

Use Windows x64 and Python 3.14. The stroke installer downloads pinned data and verifies its SHA-256 digest. Without it, the default practice set contains only 一二三十.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m paperink.open_strokes
.venv/Scripts/python.exe run_paperink.py
.venv/Scripts/python.exe -m unittest discover -s tests
```

You can also launch with `start.cmd`. The legacy Tk interface uses `--legacy`. The language selector belongs to the WebView2 desktop app. If downloading fails, save the [pinned source file](https://raw.githubusercontent.com/skishore/makemeahanzi/bddc96d41bef78427ed0e034e9f7e31d71fd1b92/graphics.txt) as `assets/graphics.txt` and rerun the stroke installer.

## Build for Windows

Start with a clean source tree and complete the setup above. Extract [WiX 3.14.1 binaries](https://github.com/wixtoolset/wix3/releases/tag/wix3141rtm) into a sibling `wix` directory containing `candle.exe` and `light.exe`. Choose a new output directory.

```powershell
.venv/Scripts/python.exe -m pip install pyinstaller==6.22.3
.venv/Scripts/python.exe build_windows.py ../wix ../output
```

Publish matching source, build scripts, third-party source instructions and checksums with the binaries. Use synthetic examples for bug reports. Keep personal forms, projects, fonts and machine jobs private.

## License

PenLocus is licensed under [AGPL-3.0-only](LICENSE). Free and commercial use are allowed. When distributing the software or a modified version, retain the [PenLocus attribution](NOTICE) and provide corresponding source under the license. Internal use and ordinary output documents and commands require no extra credit. Section 13 covers modified versions offered for remote interaction over a network. The Arphic stroke data retains its [Arphic Public License](ARPHICPL.TXT).
