# 让 AI 使用域笔PenLocus

PenLocus 1.2.0 的 Windows 版包含三个共用字库的程序。打开 `PenLocus.exe` 可以人工排版，终端脚本调用 `penlocus-cli.exe`，支持本地 stdio 的 Agent 客户端启动 `penlocus-mcp.exe`。无需开启端口。模型和识别表格的能力由客户端提供。

## 先试一份表格

在安装目录或便携版根目录打开 PowerShell。MSI 的默认目录是 `$env:LOCALAPPDATA\PenLocusApp`。在文档目录下准备一个单独的文件夹 PenLocusJob，将按实际大小打印的表格对应的 A4 PDF 放进去并命名为 form.pdf。以下尺寸对应[教程里的植物观察卡](GUIDE.md)，其他表格请先测量。

```powershell
$job = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PenLocusJob'
$cli = Join-Path $PWD 'penlocus-cli.exe'
& $cli --workspace $job create-project form.pdf --output draft.plx
& $cli --workspace $job render-page draft.plx --output page.png
& $cli --workspace $job check-glyphs --project draft.plx --text 银杏
& $cli --workspace $job add-block draft.plx --output filled.plx --text 银杏 --x-mm 69 --y-mm 64 --width-mm 106 --height-mm 14 --font-size-mm 8
& $cli --workspace $job set-origin filled.plx --output review.plx --x-mm 29 --y-mm 61
& $cli --workspace $job validate-layout review.plx
& $cli --workspace $job render-preview review.plx --output preview.png
```

在桌面版打开 review.plx，保留同目录的 form.pdf。原点标为「待确认」。查看叠加图，按 Ctrl+K 核对建议位置。桌面端和 Agent 通过保存后的工程交接，已打开的窗口不会自动刷新。重复试验请换输出名。

CLI 的标准输出为 UTF-8 JSON，成功时有 `ok` 和 `result`。调用失败返回非零退出码，参数用法错误显示帮助。命令成功只说明动作完成，`valid: false` 表示该页还有问题或没有有效文字。用 `--help` 查看命令及参数。源码运行可用 `python -m paperink.cli` 代替可执行文件。多页 G-code 已发布部分页后失败时，CLI 的失败 JSON 仍含 `error`，并增加结构化 `published`、`failed` 和 `not_attempted`，有清理警告时还含 `warnings`；MCP 的 `isError: true` 把同一结构放在 `structuredContent`，文本内容也是该 JSON。

## 安装配套 Skill

把 [skills/penlocus](../skills/penlocus/SKILL.md) 整个目录复制到客户端的技能目录，保留 agents、references 和 scripts。Codex 用户可放到 `~/.codex/skills/penlocus`，在新会话里调用 `$penlocus`。若已有同名技能，先核对版本再更新。

有 MCP 时，Skill 可直接使用连接的工具。只有终端时也可以运行 CLI。Windows 安装版可使用下面的可选脚本定位程序，便携版加上 `--install-dir` 和解压目录。脚本需要本机 Python，仅读取路径，不修改客户端设置。

```powershell
python skills/penlocus/scripts/detect_penlocus.py
```

## 接入 MCP

在客户端的本地 MCP 配置中注册名为 penlocus 的服务，传输类型选 stdio。下面的 PowerShell 会根据当前目录和上面的工作目录生成一份可复制的 JSON 配置，无需手写路径。仅复制客户端所需部分，保留原有配置。

```powershell
@{ mcpServers = @{ penlocus = @{
    command = (Resolve-Path .\penlocus-mcp.exe).Path
    args = @('--workspace', (Resolve-Path $job).Path)
} } } | ConvertTo-Json -Depth 5
```

使用 TOML 的客户端可将生成的 command 和 args 放在 `[mcp_servers.penlocus]` 下。源码模式使用虚拟环境的 Python，工作目录设为源码根目录，参数依次为 `-m`、`paperink.mcp`、`--workspace` 和底稿目录绝对路径。客户端负责启动和关闭服务，1.2.0 共提供 33 项工具。可把 [penlocus Skill](../skills/penlocus/SKILL.md) 所在目录放入客户端支持的技能目录。

可以用下面的请求测试连接。

> 请读取 form.pdf，先给我看第一页。把「银杏」写到植物名称栏，字号 8 mm。选表格左上交点作为建议原点，检查排版后交付新工程和预览，暂不出码。

## 接口约定

| 工具 | 作用 |
| --- | --- |
| create_project、open_project、save_project | 从 PDF 建档、检查已有工程、另存副本 |
| create_blank、set_paper_size | 新建配套空白 PDF 与 PLX，或调整指定页纸张并清除此页原点 |
| get_document_info、render_page | 读取页面尺寸和参数、查看底稿 |
| import_font、render_font | 导入指定的本地字体、查看最多 16 字的真实轨迹 PNG |
| list_fonts、check_glyphs | 查看字体键和可用字形，建议指定 project |
| list_blocks、add_block、update_block、delete_block | 读取与修改书写区，按 block_id 定位已有区域 |
| erase_drawings | 按毫米轨迹和半径局部擦除未锁定绘迹 |
| list_drawings、add_drawing、import_gcode | 读取绘迹、添加形状或自由笔、从 G-code 提取落笔轨迹 |
| move_drawings、copy_drawings、transform_drawings | 按同页整数 ID 批量移动、复制、旋转、翻转、切换虚实 |
| set_drawings_locked、delete_drawings | 批量锁定、解锁或删除绘迹 |
| format_selection、set_blocks_locked | 修改局部字符样式、批量锁定或解锁同页书写区 |
| render_preview、validate_layout | 查看叠加图、检查每个区域的缺字和溢出 |
| set_origin | 将建议原点写入新工程，保留人工确认环节 |
| set_export_options | 保存弓形书写、落笔 Z、回程或单点停留设置 |
| export_ink_pdf、export_gcode | 输出单页笔迹或经用户核对的单页指令 |

- 文件均为工作目录内的普通文件名，禁止嵌套路径和覆盖。每次显式指定输入工程，修改时传新的 output，下一次用新文件名。正文变化会清除该块局部格式。工作目录只放本次允许 Agent 读取的底稿、工程和待导入字体。客户端可能把文件内容和预览发给模型，请自行核对其数据政策。
- 工具名和参数用下划线，CLI 对应连字符。CLI 中必填的工程或底稿紧跟子命令，其余参数使用选项。页码从 1 开始，open_project 和 save_project 默认使用工程记忆页，其余分页工具默认第 1 页。表格位置单位为 mm，从页面左上角量起。图像换算示例见 Skill。
- MCP 渲染时不传 output 会直接返回 PNG 图片及尺寸，传入则保存 PNG。CLI 渲染必须指定 output。红框表示缺字或溢出，十字定位原点。预览不验证表格语义或实机位置。
- 调用 `update_block` 时可传入 `{"project":"review.plx","block_id":"fill-001","font_size_mm":7,"output":"small.plx"}`。支持字号、字间距、行距、对齐、字体键、随机笔迹及涂改参数。设置范围请查看工具定义。
- 导出指令前先在桌面端核对实际笔轴设置并保存，检查上位机和设备方向。执行 `export_gcode` 会重新排版、生成并虚拟回放，最后由 Windows 本机用户核对原点和出码参数。无法弹窗时请在桌面端完成导出。全程不连接设备。
- 多页 G-code 会先完成全部校对和本机确认，再逐页用受检 job 独占原子发布，不会把短写或中断的半成品留在正式 `.gcode` 名下。成功保留原有 `output`、`pages`、`outputs` 字段，并用 `published` 列出每个文件及其 `sha256`。部分失败时，`published` 的文件已经保留，`failed` 列出失败文件名和原因，`not_attempted` 列出尚未尝试的文件；外部已占用的文件不会被删除或覆盖。修正原因后重新校对并换用未占用文件名。
- G-code 发布成功后清理暂存文件失败，不会被倒报为发布失败：提交字节与受检 job 摘要一致、足量写入并同步且系统发布成功的页面仍进入 `published`，清理问题单列在 `warnings`。实际发布前在锁及已有目标检查内、紧邻 `link`/`rename`/`replace` 再次核对暂存路径仍是本次写入的普通文件而非链接，句柄身份、长度及实际内容均与预期字节一致；同长度换名或同一文件就地篡改会在覆盖旧文件前拒绝，清理失败不会掩盖原错误。清理前用打开句柄的 `fstat` 身份与 `lstat` 对比，只删除仍属于本次写入的暂存文件；暂存名被其他文件占用时保留新文件并附警告。每项警告含 `kind: cleanup`、页号 `page`、目标文件名 `target`、暂存文件基名 `staging` 和脱敏原因 `reason`，不泄露绝对路径。清理警告不阻断后续页；若后续页真实失败，之前的警告仍随失败回执返回。`rename`/`replace` 成功即视为发布，不再删除已改名或替换的暂存旧名，避免误删其他写入者后来新建的同名文件。
- 历史隐藏工程名（如 `.legacy.plx`）搭配旧隐藏底稿保存时，隐式迁移会从工程 stem 去掉前导点生成可见配套名（如 `legacy.pdf`）；结果为空或含非法字符时使用 `companion.pdf`。候选已占用时继续尝试 `.source.pdf`、`.source-2.pdf` 等，不覆盖、不接管已有或并发抢占的文件；显式指定的非法目标仍直接拒绝。
- 工程保存（新建、编辑另存、迁移）的清理警告不会丢失：成功保留原有 `name`/`fallbacks`/`companion`/`output` 等字段，仅在有警告时追加 `warnings`；每项含 `kind: cleanup`、`file_type: pdf|plx`、目标基名 `target`、暂存基名 `staging` 和脱敏 `reason`。桌面中英提示已保存、警告类型和文件基名，不提示重复写入；PDF 已发布但 PLX 真正失败时保留原故障、警告和未保存状态。

绘迹使用整数 ID，书写区使用字符串 ID。绘迹坐标、效果参数与导入限制见[绘迹与轨迹导入](../skills/penlocus/SKILL.md#绘迹与轨迹导入)。导入 G-code 只提取落笔轨迹，导出时先写文字再绘图。

## 虚线、填充和路径检查

沿用上文的工作目录和 draft.plx，输出到新文件。

```powershell
& $cli --workspace $job add-drawing draft.plx --kind rect --points-mm '[[30,40],[80,70]]' --dashed --dash-pitch 5 --hatch --hatch-pitch 3 --hatch-angle 45 --output shape.plx
& $cli --workspace $job render-preview shape.plx --view route --output route.png
```

MCP 的 `add_drawing` 使用同名下划线参数。虚线周期 `dash_pitch` 为 2.5–20 mm。矩形、三角形、椭圆可加填充，间距 `hatch_pitch` 为 1–15 mm，角度 `hatch_angle` 为 0–180°。先用 `list_drawings` 查 ID，再用 `transform_drawings` 的 `hatch`、`clear_hatch`、`hatch_dash` 添加填充、移除填充或同时开启填充与虚线。用 `pattern` 微调已开启的效果。

`render_preview` 的 `view` 默认 `overlay` 显示底稿与笔迹，`ink` 只看笔迹，`route` 以浅色显示空移、深色显示落笔。已确认原点才画起始连线，回程还需工程开启回到起点。预览不检查机器行程。

## 纸张、字体与书写顺序

- 纸张可用 preset 指定 A3、A4、A5、A6、B4、B5、B5-JIS、B6、Letter 或 Legal，也可传 6–2000 mm 的 width_mm 和 height_mm。修改尺寸会拉伸底稿，保留书写区毫米位置和字号。需要重新标定该页原点。
- Windows 桌面、CLI 和 MCP 共用当前用户的域笔字体库。import_font 会从工作目录读取指定字体，在本机字体库中持久保存副本。只导入你信任的文件。已运行的其他进程可重启后读取。字体库和工程分开保存，换电脑要导入同一份字体文件。list_fonts 可查看字体名、键、字数和 outline 标志。TTF 与 OTF 沿轮廓走笔。
- format_selection 的 start 和 end 按字符计数，从 0 开始，含起点不含终点。set_blocks_locked 接收 block_ids 数组和 locked 布尔值。锁定后不能改动、移动或删除书写区。
- 手写模拟参数见[定位与排版](../skills/penlocus/references/typography.md)。涂改默认关闭，会占用额外空间。set_export_options 可保存 serpentine，export_gcode 可单次覆盖书写顺序，保留人工确认。
- 参见 [CLI 命令示例](../skills/penlocus/references/cli.md) 和 [MCP 参数示例](../skills/penlocus/references/mcp.md)。

以下 PowerShell 命令假设 `$cli` 是 penlocus-cli.exe 完整路径，`$job` 是工作目录。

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

## MCP 参数示例

下列每行对应一次 tools/call 的 params。用 list_fonts 返回的键指定字体。

```jsonl
{"name":"check_glyphs","arguments":{"text":"中文 Hello，123！","auto_fallback":true,"fallback_limit":3}}
{"name":"render_preview","arguments":{"project":"filled.plx","page":1,"view":"route","serpentine":true,"output":"path.png"}}
{"name":"export_pdf","arguments":{"project":"filled.plx","pages":[3,1],"separate":false,"output":"pages.pdf"}}
```

检查 missing 和 skipped_fonts。新增书写区默认自动补充，更新时按需显式传 auto_fallback。用 fallback_fonts 数组控制优先顺序，传空数组并关闭自动补充可清空。vertical_shift 与 variant_rate 均为 0–100。
