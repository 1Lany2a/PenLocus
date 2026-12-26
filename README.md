# 域笔PenLocus

**让写字机把字写进纸上指定的格子。** 在 PDF 底稿上框出要填的地方，输入文字，选好书写原点，再把域笔生成的 G-code 导入写字机上位机。

> [!IMPORTANT]
> **请先核对实物尺寸。** v1.1.0 安装包只适配 A4 纸（210 × 297 mm）。当前源码版可逐页选择 A4、B5 等预设或输入实际宽高。建议使用与纸质表格尺寸一致的 PDF，按「实际大小」或 100% 打印，关闭「适合页面」。

![域笔PenLocus 在 A4 植物观察卡上排版三个书写区](docs/screenshots/edit.png)

[图文教程](docs/GUIDE.md) · [AI 接入](docs/AUTOMATION.md) · [字库和许可](FONTS.md) · [第三方组件](THIRD_PARTY.md)

## 纸每次都放在不同的位置，机器怎么知道往哪儿写？

**只要在屏幕和纸上认准同一个点。** 比如上图中，选「植物名称」这一行左上角的表格交点，作为书写原点。

1. **在屏幕上**，点画布左上方的准星图标，选中这个交点。假设第一笔在交点右边 41 mm、下方 9 mm，域笔就把这段距离写进指令。
2. **在写字机上**，把纸摆正、固定好，用上位机把抬起的笔尖移到纸上同一个交点的正上方。机器从这里出发，向右 41 mm、向下 9 mm，就能找到第一笔。后面每一笔的位置也都算好了。

换一张相同的表格，哪怕纸比上次靠右一点，也只需重新对准这个交点。你不用挨个量格子，也不用把纸角卡在机器的某个固定位置。**书写原点由你在纸上选，机器回零的位置不用改。**

一个点只能解决整张纸一起挪动的问题。纸放歪了，或者打印时表格变小了，越远的格子就可能偏得越多。试写前先检查纸张方向、打印比例和机器行程。

## 安装与试写

从 [Releases](https://github.com/1Lany2a/PenLocus/releases) 选择 Windows 10/11 x64 版本。安装版运行下载的 `.msi`，从桌面或开始菜单启动。便携版请完整解压 ZIP，再运行 `PenLocus.exe`。两者均需要 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)，无需安装 Python。

1. 导入与纸张内容、尺寸一致的 PDF。想先熟悉操作，可以直接在空白 A4 上左键拖出书写区，输入「银杏」。
2. 双击改字，在右侧调字号和行距。滚轮缩放画布，按住右键拖动画布。点「预览」检查文字有没有压线。
3. 点准星图标或按 Ctrl+K 选择表格交点。保存 `.plx` 工程时保留配套 PDF。深浅主题会随当前 Windows 用户保存。
4. 点「导出 → G-code 校对」，复核原点、笔轴和回程设置，通过虚拟回放后保存本页的 `.gcode`。
5. 在上位机检查轨迹和行程，固定纸张并对准笔尖，先空跑，再用废纸试写。域笔离线工作，不连接机器。**虚拟回放无法验证真实行程或笔压。**

源码版可在「书写属性」中锁定书写区，或在「本页书写区」中多选卡片批量锁定。保存了锁定或纸张尺寸调整的工程需要用新版打开。

Windows 版内置可商用的文鼎楷体中线，含 9,574 个汉字。缺字会阻止导出，尤其要留意数字、字母和标点。内置字体沿笔画中线走笔，实际线宽取决于笔尖。新版源码可在「字体库」预览并导入本地字体，TTF、OTF 沿轮廓走笔，可能写出空心字。另可导出本页墨迹 PDF，原始底稿保持不变。

## AI 与自动化

CLI、MCP 和 Skill 自 1.1.0 起提供。1.2.0 源码版共有 23 个工具，可预览和导入字体、设置纸张尺寸、调整局部文字和手写模拟、批量锁定书写区，并选择弓形书写。使用 [CLI 与 MCP 接入指南](docs/AUTOMATION.md) 让 Agent 查看 PDF、排版、核对预览并交付可编辑工程。[配套 Skill](skills/penlocus/SKILL.md) 说明了坐标换算、缺字处理与纸面对位。每次编辑保留原件，导出 G-code 需要本机用户确认。

## 从源码运行

使用 Windows x64 和 Python 3.14。源码仓库不提交字库，以下命令从固定版本下载开放笔画并校验 SHA-256。跳过下载时只能试写「一二三十」。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m paperink.open_strokes
.venv/Scripts/python.exe run_paperink.py
.venv/Scripts/python.exe -m unittest discover -s tests
```

以后可双击 `start.cmd`。如下载受阻，可将[上游原始文件](https://raw.githubusercontent.com/skishore/makemeahanzi/bddc96d41bef78427ed0e034e9f7e31d71fd1b92/graphics.txt)保存为 `assets/graphics.txt`，再执行笔画安装命令校验。

## 构建 Windows 版

在干净的源码目录中完成上述安装。解压 [WiX 3.14.1 binaries](https://github.com/wixtoolset/wix3/releases/tag/wix3141rtm) 至相邻的 `wix` 文件夹，确保其中有 candle.exe 和 light.exe。输出目录须为新路径。

```powershell
.venv/Scripts/python.exe -m pip install pyinstaller==6.22.3
.venv/Scripts/python.exe build_windows.py ../wix ../output
```

发布时将同版本源码、构建脚本、第三方源码获取说明、校验值和二进制包放在同一 Release。反馈问题请使用合成示例，避免上传真实文档、工程、字库和机器任务。

## 许可证

原创软件采用 [AGPL-3.0-only](LICENSE)，允许免费使用和商业使用。分发软件或修改版时须保留 [域笔PenLocus 署名](NOTICE) 并按协议提供对应源码。仅内部运行和普通输出文档、指令无需额外署名。修改后通过网络提供交互服务时请遵守第 13 条。独立字库保留[文鼎公众授权书](ARPHICPL.TXT)。
