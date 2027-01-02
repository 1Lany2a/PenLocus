# 仅使用 CLI

Windows 版与桌面程序同目录有 penlocus-cli.exe。优先使用用户指定的安装目录。也可在技能目录运行 `python scripts/detect_penlocus.py`，便携版可加 `--install-dir` 指向解压目录。脚本只查找程序，不执行它。无 Python 时可直接使用安装目录的 EXE。源码环境从项目根目录运行 `python -m paperink.cli`。

下例在安装目录的 PowerShell 中运行，$job 是获准处理的工作目录。坐标仅演示参数格式，实际操作先查看 page.png 和尺寸。

```powershell
$cli = Join-Path $PWD 'penlocus-cli.exe'
& $cli --workspace $job create-project form.pdf --output draft.plx
& $cli --workspace $job render-page draft.plx --page 1 --output page.png
& $cli --workspace $job add-block draft.plx --text 银杏 --x-mm 51 --y-mm 42 --width-mm 109 --height-mm 13 --font-size-mm 8 --output filled.plx
& $cli --workspace $job validate-layout filled.plx
& $cli --workspace $job render-preview filled.plx --output check.png
```

按顺序检查 UTF-8 JSON 的 ok 和 result，命令失败后先处理错误。用 `--help` 查看参数。工具名和参数的下划线换成连字符，必填的输入文件直接写在子命令后，check-glyphs 和 list-fonts 的工程用 --project 指定。用 --no-random-handwriting 关闭随机手写。CLI 渲染时必须给出新的 PNG 文件名。

G-code 导出成功保留 `output` 或 `pages`/`outputs`，并返回 `published`（每项含 `name`、`sha256`）；若有暂存清理警告，还返回 `warnings`（每项含 `kind: cleanup`、`page`、`target`、暂存基名 `staging` 和脱敏原因 `reason`）。部分页已写出后失败仍返回非零退出码和 `ok: false`，同时给出 `published`、`failed`（每项含 `name`、`error`）与 `not_attempted`，之前或本次的清理警告仍放在 `warnings`。不要删除已发布的成功文件或重试覆盖外部占用文件；处理失败原因后重新校对，再用新文件名导出。

工程创建、编辑或另存成功保留原有输出字段；仅当新底稿或 PLX 发布后清理暂存失败时追加 `warnings`（每项含 `kind: cleanup`、`file_type: pdf|plx`、`target`、暂存基名 `staging` 和脱敏原因 `reason`）。这类警告表示已经保存成功，不需要重复写入；若 PDF 已发布而 PLX 真正失败，命令仍失败并保留原故障及警告，按错误修正后重试。

## 纸张与排版

例中使用空白 B5，已有表格时继续使用它的 PDF。字体文件需已获准导入并放在工作目录中。只需预览已有字体时，先运行 list-fonts，使用返回的 key 即可。

```powershell
& $cli --workspace $job create-blank --preset B5 --output blank.plx
& $cli --workspace $job set-paper-size blank.plx --width-mm 176 --height-mm 250 --output paper.plx
$face = & $cli --workspace $job import-font --font-file strokes.json | ConvertFrom-Json
if (-not $face.ok) { throw $face.error }
$key = $face.result.font_key
& $cli --workspace $job render-font --font-key $key --text 银杏 --output font.png
& $cli --workspace $job check-glyphs --font-key $key --text 银杏
```

核对字形后再排版。下面以新工程的第一个书写区为例，实际 ID 取自返回的 block_id。

```powershell
& $cli --workspace $job add-block paper.plx --font-key $key --text 银杏 --x-mm 20 --y-mm 30 --width-mm 100 --height-mm 26 --output text.plx
& $cli --workspace $job format-selection text.plx --block-id fill-001 --start 0 --end 1 --font-size-mm 8 --output styled.plx
& $cli --workspace $job set-blocks-locked styled.plx --block-ids fill-001 --locked --output locked.plx
& $cli --workspace $job set-export-options locked.plx --serpentine --output final.plx
```

折线和局部擦除示例

```powershell
& $cli --workspace $job list-fonts --query 楷
& $cli --workspace $job add-drawing blank.plx --kind polyline --points-mm '[[20,30],[80,30],[80,70]]' --output poly.plx
& $cli --workspace $job erase-drawings poly.plx --points-mm '[[50,30]]' --radius-mm 2 --output cut.plx
```

多个 ID 用空格分开。解锁用 --no-locked，关闭弓形书写用 --no-serpentine。手写参数见[定位与排版](typography.md)，例如 --variation-seed 42、--random-correction、--correction-rate 5。未获授权不要导入字体、解锁、改设备设置或出码。

## 图形与绘迹

`--points-mm` 是一个 JSON 参数，`--drawing-ids` 后面跟一个或多个用空格分隔的整数。以下示例在已有的 blank.plx 上画一根箭头，再复制并旋转副本。

```powershell
$arrow = & $cli --workspace $job add-drawing blank.plx --kind arrow --points-mm '[[35,60],[75,80]]' --output arrow.plx | ConvertFrom-Json
if (-not $arrow.ok) { throw $arrow.error }
$copy = & $cli --workspace $job copy-drawings arrow.plx --drawing-ids $arrow.result.drawing_ids[0] --dx-mm 0 --dy-mm 45 --output pair.plx | ConvertFrom-Json
if (-not $copy.ok) { throw $copy.error }
& $cli --workspace $job transform-drawings pair.plx --drawing-ids $copy.result.drawing_ids[0] --effect right --output rotated.plx
& $cli --workspace $job list-drawings rotated.plx
& $cli --workspace $job render-preview rotated.plx --output drawing-check.png
```

导入用户指定的指令文件时用 `import-gcode blank.plx --gcode-file sketch.gcode --output imported.plx`。指定文件零点时同时传 `--origin-x-mm` 和 `--origin-y-mm`。

## 多页导出与路径预览

以下示例使用已排版的三页工程。先核对每一页的排版和缺字，输出文件名须未占用。

```powershell
& $cli --workspace $job check-glyphs --text '中文 Hello，123！' --fallback-limit 3
& $cli --workspace $job render-preview filled.plx --page 1 --view route --serpentine --output route.png
& $cli --workspace $job export-pdf filled.plx --pages 1 3 --output combined.pdf
& $cli --workspace $job export-pdf filled.plx --pages 1 3 --separate --output sheets.pdf
& $cli --workspace $job export-ink-pdf filled.plx --pages 1 3 --output strokes.pdf
```

`--page` 和 `--pages` 二选一，页码从 1 开始。合并按页码升序，分别保存得到 sheets-1.pdf、sheets-3.pdf。G-code 多页导出前逐页校准并让用户确认。
