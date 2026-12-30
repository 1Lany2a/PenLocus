# PenLocus feature guide

[Home](../README.en.md) · [简体中文](FEATURES.md) · [Automation](AUTOMATION.md)

This guide covers the current source build. For a quick trial, start with a blank page, draw a rectangle, add a text box inside it, and open **Pen path**. You can inspect every pen lift without connecting a machine.

[Files](#files-and-paper) · [Text](#edit-text) · [Drawing](#edit-strokes) · [Preview](#pen-path) · [Export](#export-and-first-run) · [Settings](#settings-and-automation)

## Files and paper

| File menu | When to use it |
| --- | --- |
| Import PDF | Place ink over an existing single or multi-page form. The original PDF stays unchanged. |
| Open project | Resume a `.plx` project with its page content, origins and export settings. Keep the matching PDF and fonts. |
| Blank page | Choose a paper size for drawing or practice. Saving creates a companion PDF. |
| New ink layer | Keep the background and clear text, drawings and origins across pages. Save a separate copy first if you need the previous work. |
| Import G-code | Extract ink from millimeter G0/G1 paths, G90/G91 positioning and separate Z moves. Confirm placement before adding the drawings. The importer never executes commands. Arcs, inches and combined XY/Z moves are unsupported. |

Choose an A, B, Letter or Legal preset, swap orientation or enter measured dimensions (6–2000 mm per side). Resizing stretches the background and keeps ink in millimeter coordinates. Move or shrink content that no longer fits. Set the page origin again after resizing.

Use thumbnails or the page field to navigate. Zoom at the pointer with the wheel, or zoom in, zoom out, reset to 100% or fit the sheet with the toolbar. Pan by dragging with the right or middle button, or hold Space and drag. Collapse either side panel independently.

## Edit text

![A single selected box with the text field above the formatting controls](screenshots/text-en.png)

1. In **Text**, clear the selection to set the font, size, spacing, alignment and simulation for new boxes in the current document.
2. Drag a box and type on the page or in the text field above the formatting tools. Leaving an empty new box cancels it. Double-click to resume editing. Drag the box to move it or its edges and corners to resize. Enter X, Y, width and height for precise placement.
3. Select characters to change only their font, size or tracking. Hover over a font to try it, then click to commit. Scroll over numeric fields for fine adjustments. A+ and A− change size by 0.5 mm. Alignment and line spacing apply to paragraphs.
4. The text field appears for a single box and closes in multi-select. Click empty space to clear the selection. The cards below show only text boxes on this page.

### Fonts and handwriting

Search the library by name. Type up to 16 characters below the list to compare paths and spot missing glyphs. Import individual stroke fonts (`.json`, `.json.gz`), a supported `graphics.txt`, TTF or OTF. Imported fonts stay on this computer. Outline fonts can produce hollow letters. Choose stroke fonts for single-line writing. Switching languages does not add glyphs. See [font notes](../FONTS.md).

Each unresolved glyph is marked in red in the editor only. Hover for its Unicode code point, font, paragraph and character position. Full-width spaces preserve indentation without requesting a font. Hover over a fallback option to preview it. Click to apply or move away or press Escape to cancel.

In **Settings → Font fallback**, automatic fallback starts on with a limit of three additional fonts (1–8). PenLocus tries the selected font first and then checks fallback fonts from left to right. It favors fonts covering more missing characters. Saving or locking a box keeps the matched fonts. Lowering the limit or disabling automatic matching preserves saved and manually chosen fonts. Unavailable candidates are skipped with a notice. Errors in required fonts still block layout. Each dropdown can be changed separately, even in manual mode. With multiple boxes selected, the longest chain is the template for changes. Each row holds up to three selectors. Red alerts indicate that the limit was reached, no suitable font was found or automatic fallback was turned off. When moving a project, only custom fonts need to be imported again.

- **Alternate glyph rate** appears for fonts with multiple forms. At 0% the first form is used throughout. At 100% each repetition switches to a different form within the box. New boxes start at 50%. Older projects retain the first form unless configured otherwise.
- **Stroke variation** controls overall strength, character height, width, slant, stroke offset, curvature and vertical shift. Moving the strength slider sets all six values.
- **Corrections** are off by default. A single draft stops halfway or uses a lookalike. Pairs may contain one lookalike or reverse the two characters. The plotter crosses out the draft and writes the original text. Strength adjusts correction rate and strike intensity together. Pair and swap probabilities, strike height and rewrite gap remain independent. Leave room for the rewrite. Both the strike and replacement appear in PDF and G-code.

Scroll over sliders to adjust them. Regenerate either effect separately. Save the project to reproduce the same strokes.

## Edit strokes

![Dashed outlines and parallel hatching on a rectangle, ellipse and triangle](screenshots/hatch-en.png)

- **Freehand** records one drawing per press and release. Smoothing in paper coordinates and path simplification reduce stair steps at low zoom. Zoom in for small details.
- **Select** supports marquee selection. Right-click to select a stroke, then right-click again for actions. Drag selected objects to move them. The optional grid has adjustable spacing and stays out of exports.
- **Eraser** removes parts of unlocked drawings within a 0.1–50 mm radius. Remaining pieces become one freehand drawing. Undo erasing to recover the original shape controls.
- **Shapes** include lines, polylines, rectangles, ellipses, triangles and arrows. Click each polyline vertex. Right-click, click outside the sheet or press Enter to finish. Esc cancels. Hold Shift for squares or circles.
- **Transforms** rotate a selection 90° in either direction or mirror it horizontally or vertically around the selection center. The whole edit is rejected if anything would leave the page.

### Dashes and hatching

Choose a tool to configure the next drawing or select existing strokes. Type a value, click the arrows or scroll over the number. Hover for units. A smaller pitch produces a denser pattern.

| Control | New settings | Default | What it does |
| --- | --- | --- | --- |
| Dash pitch | 2.5–20 mm | 5 mm | Each cycle is 60% ink and 40% travel. The shortest cycle draws 1.5 mm and lifts for 1 mm. |
| Hatch spacing | 1–15 mm | 3 mm | Center distance between parallel lines. Adjacent lines alternate direction to reduce travel. |
| Hatch angle | 0–180° | 45° | Counterclockwise from horizontal. 90° is vertical. |

Rectangles, ellipses and triangles support hatching. Dashes break up both the outline and the hatch lines. Turn either effect off independently. Older projects keep their existing geometry. With a 0.5 mm round tip, both minimum settings leave roughly 0.5 mm of clear space. Increase spacing if ink spreads. Dense hatching and short dashes can add many pen lifts.

### Selection in either mode

Each list covers its own item type. In multi-select, click a card or an item on the sheet to toggle it. Drag a selected item to move the group. Drawing temporarily switches to Select and restores the previous tool on exit. Select all applies only to the current mode. Click it again to deselect all. Click empty space or press Esc to exit.

Ctrl-click toggles an item, Shift-click selects a range and Ctrl+Shift-click adds a range. Copy and paste across pages or duplicate immediately. Locking prevents changes, movement, erasing and deletion. A locked item blocks deletion of the whole group. Undo and redo cover both modes.

## Pen path

![Light moves with the pen raised and dark strokes with the pen down](screenshots/route-en.png)

| Preview | What to check |
| --- | --- |
| Overlay | Look for text crossing printed lines and check alignment. |
| Ink only | Inspect the added strokes, corrections and hatching without the background. |
| Pen path | Dark lines show ink. Light lines connect strokes with the pen raised. Setting an origin adds the initial move and, if enabled, the return trip. |

Text comes first, followed by drawings in creation order. Alternating rows reverse the character order on every other line while preserving stroke order inside each character. Check reading order on multi-column forms. The preview shows XY geometry. Verify speed, pressure and Z travel separately.

## Export and first run

**Ink-only PDF** exports text and drawings separately for each selected page at its original size without the background, grid, selection frames or origin. It requires no calibration.

**Export PDF** flattens visible forms and annotations. It includes the background and ink in individual files or one PDF in page order. **Export G-code** prompts only for unconfirmed origins and saves one verified file per page.

1. Print at actual size. Align and secure the sheet. Pick a landmark visible on both the PDF and the print. Fine-tune with the magnifier, coordinates or arrow controls. One point compensates for translation only. Check rotation and print scale separately.
2. Review the pen-down Z distance (0.01–12 mm), alternating rows, return move and dot dwell (10–5000 ms). Isolated dots require dwell. Generate and verify, inspect stroke counts, end position, feed and replay results, then save the selected pages.
3. In the controller, check positive X to the right, positive Y down the sheet, Z0 raised and positive Z toward the paper. For a 3 mm pen-down setting, hold the tip 3 mm above the same landmark and set work zero. Check travel including the return move, dry-run clear of the sheet and test on scrap paper. PenLocus never connects to the machine.

## Settings and automation

Settings include Chinese and English, keyboard shortcuts, default paper, grid visibility and spacing, hover hints, three export defaults and a replayable tour. Theme is stored locally. The last window closed determines the next side-panel layout.

| Action | Defaults |
| --- | --- |
| Import PDF / open project / blank page | Ctrl+O / Ctrl+Shift+O / Ctrl+N |
| Save / preview / export | Ctrl+S / Ctrl+P / Ctrl+E |
| Switch modes / fit / set origin | Ctrl+M / Ctrl+0 / Ctrl+K |
| Copy / paste / duplicate / delete | Ctrl+C / Ctrl+V / Ctrl+D / Delete |
| Undo / redo / change page | Ctrl+Z / Ctrl+Y / Page Up or Page Down |
| Move 0.5 mm / 5 mm | Arrow / Shift+Arrow |

Each page supports 150 text boxes of up to 20,000 characters, 5,000 drawings and 150,000 drawing points. Limits are 160 MB per PDF or project, 48 MB per font and 12 MB per imported G-code file. Increase hatch spacing or dash pitch to reduce path counts.

The [CLI and MCP server](AUTOMATION.md) share tools for documents, text, fonts, drawings, layout checks, origins and export. The [Skill](../skills/penlocus/SKILL.md) describes the agent workflow. Use `add_drawing` and `transform_drawings` to configure dashes and hatching. Set `view` to `route` in `render_preview` to inspect pen travel.
