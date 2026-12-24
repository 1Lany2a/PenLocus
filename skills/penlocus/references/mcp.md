# 调用本地 MCP

使用已连接的 penlocus 服务，客户端通过 stdio 启动 penlocus-mcp.exe，并以 --workspace 指定文档目录。工具可能带客户端命名空间，按 tools/list 核对。服务不提供任意路径访问，目录中只放获准处理的文件。

- create_project 接收 pdf 和 output。open_project 接收 project，默认打开记忆页。get_document_info 查看 sizes_mm、origins 和 options。工具没有隐式当前工程，每次传文件名。页码从 1 开始。
- render_page 和 render_preview 不传 output 时直接返回 PNG 与尺寸。若客户端无法显示图片，可传新的 PNG 文件名，再用受许可的图片查看工具打开。
- list_fonts 和 check_glyphs 指定 project 可核对对应字库。list_blocks 返回块 ID。add_block 传 text、x_mm、y_mm、width_mm、height_mm。update_block 和 delete_block 按 block_id 定位。save_project 另存副本。所有写入都要传 output。
- validate_layout 查看每页结果。set_origin 使用页面坐标 x_mm、y_mm。export_ink_pdf、export_gcode 各处理一页。
- 响应中 isError 为真时检查原因，不切换输入工程。成功写出 PLX 后仍需检查 valid。

例如在第 1 页已有一个名称栏的情况下，缩小字号可这样调用 update_block。

```json
{"project":"filled.plx","block_id":"fill-001","font_size_mm":7.5,"output":"adjusted.plx"}
```

下一次用 adjusted.plx 做预览。
