# PenLocus 1.2.0 · 版本说明

## 桌面编辑与导出

- 导出面板可多选页面、全选和悬停查看缩略图。卡片分别统计文本、绘迹和原点状态。
- 仅笔迹 PDF 按页保存。含底稿 PDF 可按页码合并或分别保存。表单和批注按可见外观静态输出，无法可靠保留时停止导出。请保留原件，必要时使用打印为 PDF 的副本复核。
- G-code 逐页校对与保存。书写路径可预览弓形顺序，浅色为抬笔移动。程序不连接机器，回放不能替代实际行程检查。
- 自动补充字体可设置上限，也可手动指定顺序。新建书写区沿用主字体。锁定时等待当前排版完成，撤销和重做保留对应字体选择。
- 手写模拟增加上下浮动和单字多形频率。单字多形仅适用于有多个字形的笔画字体。发布包自带文鼎楷体中线，其他字体需自行导入。

## 自动化

CLI 和 MCP 共用 33 个工具，新增 `export_pdf`。多页导出使用 `pages`，单页调用仍可使用 `page`。补充字体与手写参数、弓形预览示例见 [AI 接入](AUTOMATION.md)。G-code 仍须由本机用户确认。

[安装与升级](INSTALL.md) · [图文教程](GUIDE.md) · [功能指南](FEATURES.md)

## English summary

Select multiple pages for merged or separate static PDFs, per-page ink PDFs or reviewed G-code. Preview serpentine travel and set ordered fallback fonts, vertical variation and alternate glyph frequency. Locking waits for the current layout. The 33 CLI and MCP tools share the same options. Keep the source PDF for interactive fields and annotations. Only the Arphic centerline font is included. See [installation](INSTALL.md) and [features](FEATURES.en.md).
