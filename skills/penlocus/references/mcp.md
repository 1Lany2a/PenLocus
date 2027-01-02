# 调用本地 MCP

使用已连接的 penlocus 服务，客户端通过 stdio 启动 penlocus-mcp.exe，并以 --workspace 指定文档目录。工具可能带客户端命名空间，按 tools/list 核对。服务不提供任意路径访问，目录中只放获准处理的文件。

- create_project 接收 pdf 和 output。open_project 接收 project，默认打开记忆页。get_document_info 查看 sizes_mm、origins 和 options。工具没有隐式当前工程，每次传文件名。页码从 1 开始。
- render_page 和 render_preview 不传 output 时直接返回 PNG 与尺寸。若客户端无法显示图片，可传新的 PNG 文件名，再用受许可的图片查看工具打开。
- list_fonts 和 check_glyphs 指定 project 可核对对应字库。list_blocks 返回块 ID。add_block 传 text、x_mm、y_mm、width_mm、height_mm。update_block 和 delete_block 按 block_id 定位。save_project 另存副本。编辑工程要传 output，导入字体直接返回 font_key。
- validate_layout 查看每页结果。set_origin 使用页面坐标 x_mm、y_mm。export_ink_pdf、export_gcode 各处理一页。
- 响应中 isError 为真时检查原因，不切换输入工程。成功写出 PLX 后仍需检查 valid。G-code 导出成功保留 `output` 或 `pages`/`outputs`，并返回 `published`（每项含 `name`、`sha256`）；若有暂存清理警告，还返回 `warnings`（每项含 `kind: cleanup`、`page`、`target`、暂存基名 `staging` 和脱敏原因 `reason`）。部分页已发布后失败时 `isError` 为真，`structuredContent` 和文本 JSON 都含 `error`、`published`、`failed`（`name`、`error`）及 `not_attempted`，之前或本次的清理警告仍放在 `warnings`；已发布文件与外部文件保留，修正后重新校对并用新文件名导出。
- 工程创建、编辑或另存成功保留原有输出字段；仅当新底稿或 PLX 发布后清理暂存失败时追加 `warnings`（每项含 `kind: cleanup`、`file_type: pdf|plx`、`target`、暂存基名 `staging` 和脱敏原因 `reason`）。这类警告表示已经保存成功，不需要重复写入；若 PDF 已发布而 PLX 真正失败，`isError` 为真并保留原故障及警告，按错误修正后重试。

例如在第 1 页已有一个名称栏的情况下，缩小字号可这样调用 update_block。

```json
{"project":"filled.plx","block_id":"fill-001","font_size_mm":7.5,"output":"adjusted.plx"}
```

下一次用 adjusted.plx 做预览。

## 绘迹工具

折线使用 add_drawing 的 kind=polyline 和至少两个顶点。局部擦除调用 erase_drawings，传 project、output、points_mm 和 radius_mm。list_fonts 支持 query 搜索。set_export_options 的 serpentine、return_to_start、dot_dwell_ms 保存到工程，停留时间设 0 可关闭，不改桌面偏好。

用 list_drawings 核对已有绘迹。以下为 add_drawing 的参数。

```json
{"project":"blank.plx","page":1,"kind":"rect","points_mm":[[30,40],[90,75]],"dashed":true,"output":"outline.plx"}
```

若返回的 drawing_ids 为 [1]，则可用以下参数调用 transform_drawings 左右翻转选区。实际操作使用返回的数字 ID。

```json
{"project":"outline.plx","page":1,"drawing_ids":[1],"effect":"flip_x","output":"flipped.plx"}
```

同一组选区可用 move_drawings 移动、copy_drawings 复制、set_drawings_locked 锁定或 delete_drawings 删除。import_gcode 传 project、output、gcode_file 和可选页码。处理后用 render_preview 查看文字和绘迹的相对位置。

## 纸张与排版

- create_blank 传 output 会同时创建同名 PDF。set_paper_size 另传 project 和 page。两者可传 preset（如 A4、B5、B5-JIS），或一起传 width_mm 和 height_mm。横向用 landscape=true。
- import_font 只传 font_file。它会在用户的域笔字体库中保存副本，原文件保持不变。render_font 传 font_key，可选 text（最多 16 字）、project、output。省略 output 直接查看 PNG。
- format_selection 传 project、output、block_id、start、end 和要变更的 font_key、font_size_mm 或 letter_spacing_mm。按 Unicode 字符从 0 开始，含 start 不含 end。前两个字用 0 和 2。
- set_blocks_locked 传 project、output、同页 block_ids 数组及 locked 布尔值。锁定、修改和解锁各自独立。
- set_export_options 传 project、output 和需调整的参数。export_gcode 另可传 serpentine，仅改变本次导出。

例如在同一页把已核对的两个书写区一起锁定，可调用 set_blocks_locked。

```json
{"project":"adjusted.plx","block_ids":["fill-001","fill-002"],"locked":true,"output":"locked.plx"}
```

## MCP 参数示例

下列每行对应一次 tools/call 的 params。用 list_fonts 返回的键指定字体。

```jsonl
{"name":"check_glyphs","arguments":{"text":"中文 Hello，123！","auto_fallback":true,"fallback_limit":3}}
{"name":"render_preview","arguments":{"project":"filled.plx","page":1,"view":"route","serpentine":true,"output":"path.png"}}
{"name":"export_pdf","arguments":{"project":"filled.plx","pages":[3,1],"separate":false,"output":"pages.pdf"}}
```

检查 missing 和 skipped_fonts。新增书写区默认自动补充，更新时按需显式传 auto_fallback。用 fallback_fonts 数组控制优先顺序，传空数组并关闭自动补充可清空。vertical_shift 与 variant_rate 均为 0–100。
