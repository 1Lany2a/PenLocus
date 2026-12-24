# 第三方组件与源码

Windows x64 版本使用以下上游组件。对应版本的源码可在各项目的源代码仓库或 PyPI 的 Source Distribution 中获取。再分发二进制版本时，应确保对应源码持续可下载，并保留各组件版权与许可。

- [PyMuPDF 1.28.2](https://pypi.org/project/PyMuPDF/1.28.2/#files) 和 [MuPDF 1.28.2](https://mupdf.com/releases/) 采用 AGPLv3，见 [LICENSE](LICENSE)。具体 MuPDF 版本以 PyMuPDF 对应源码包的构建配置为准。
- [Make Me a Hanzi](FONTS.md) 的 graphics.txt 按 [Arphic Public License](ARPHICPL.TXT) 原样附带。没有捆绑词典和用户本地字库。
- [CPython 3.14.7](https://www.python.org/downloads/source/) 和 [Pillow 12.3.0](https://pypi.org/project/pillow/12.3.0/#files) 使用各自许可。Python 及其附带库的说明见安装目录 licenses。
- [pywebview 6.2.1](https://pypi.org/project/pywebview/6.2.1/#files) 使用 BSD 三条款许可。WebView2 SDK 的[许可](WebView2-LICENSE.txt)和[声明](WebView2-NOTICE.txt)随包附带。WebView2 运行时由系统提供。
- Python.NET 3.2.1、clr-loader 0.3.1、cffi 2.1.1、pycparser 3.12、Bottle 0.13.5、typing-extensions 4.16.0 等依赖的许可文本见 Windows 包内 licenses 目录。[proxy-tools 0.1.0](https://pypi.org/project/proxy-tools/0.1.0/) 标注为 MIT。
- [PyInstaller](https://pyinstaller.org/) 和 [WiX](https://github.com/wixtoolset/wix3) 用于构建。打包脚本位于同版本源码包根目录的 `build_windows.py`。
