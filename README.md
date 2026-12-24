# 域笔PenLocus

**让写字机把字写进纸上指定的格子。** 在 PDF 底稿上框选书写区，输入文字，再选一个纸面上能找到的交点作为书写原点。域笔按毫米计算笔迹相对原点的位移，生成 GRBL G-code。将文件导入上位机，把笔尖对准纸上的同一个点，就可以按排好的位置试写。

![域笔PenLocus 在植物观察卡上排版三个书写区](docs/screenshots/edit.png)

[跟着植物观察卡完成第一次补写](docs/GUIDE.md) · [字库和许可](FONTS.md) · [第三方组件](THIRD_PARTY.md)

## 安装与试写

从本仓库的 **Releases** 选择 Windows 10/11 x64 版本。安装版运行 `PenLocus-1.0.0-x64.msi`，从桌面或开始菜单启动。便携版请完整解压 ZIP，再运行 `PenLocus.exe`。两者均需要 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)，无需安装 Python。

1. 导入与纸张内容、尺寸一致的 PDF。想先熟悉操作，可以直接在空白 A4 上左键拖出书写区，输入「银杏」。
2. 双击改字，在右侧调字号和行距。滚轮缩放画布，按住右键拖动画布。点「预览」检查文字有没有压线。
3. 点「原点标定」选择表格交点。保存 `.plx` 工程时保留配套 PDF。深浅主题会随当前 Windows 用户保存。
4. 点「导出 → G-code 校对」，复核原点、笔轴和回程设置，通过虚拟回放后保存本页的 `.gcode`。
5. 在上位机检查轨迹和行程，固定纸张并对准笔尖，先空跑，再用废纸试写。域笔离线工作，不连接机器。**虚拟回放无法验证真实行程或笔压。**

Windows 版内置可商用的文鼎楷体中线，含 9,574 个汉字。缺字会阻止导出，尤其要留意数字、字母和标点。程序只沿笔画中线走笔，实际线宽取决于笔尖。另可导出本页墨迹 PDF，原始底稿保持不变。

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
