# PenLocus 1.2.0 · Windows 安装与升级

适用于 Windows 10/11 x64。桌面界面需要 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。两个包均包含 Python 运行环境、文鼎楷体中线、CLI、MCP 和 Skill。

## 选一个版本

| 文件 | 用法 |
| --- | --- |
| PenLocus-1.2.0-x64.msi | 双击安装到当前账户的 `%LOCALAPPDATA%\PenLocusApp`，从开始菜单启动。可在 Windows 已安装的应用中卸载。 |
| PenLocus-1.2.0-portable-x64.zip | 完整解压到新目录，再运行其中的 `PenLocus\PenLocus.exe`。保留同目录的依赖文件。 |

安装前在下载目录打开 PowerShell，执行以下命令，将结果与来自可信渠道的 SHA256SUMS 中同名文件逐一比对。构建未签名，校验值只能验证文件是否一致。来源不明或校验失败时不要运行。

```powershell
Get-FileHash -Algorithm SHA256 .\PenLocus-1.2.0-x64.msi
Get-FileHash -Algorithm SHA256 .\PenLocus-1.2.0-portable-x64.zip
```

## 从旧版升级

1. 保存并关闭桌面程序、CLI 任务和 MCP 服务。备份 PLX、配套的原始 PDF、自定义字体原件和用户数据目录 `%LOCALAPPDATA%\PenLocus`。不要把工程放在程序目录。
2. 原来使用 MSI 的用户可在同一账户运行新 MSI。便携版解压到单独的新目录，重新指定客户端中的程序路径。更新客户端中的整个 `skills/penlocus` 目录并重启客户端。
3. 用副本打开旧工程，逐页核对字体、换行、纸张和原点，再另存。需要回退时保留旧版备份，避免旧程序重写新版工程。
4. 首次验证可以新建一张空白纸，写入「一二三十」，检查纯笔迹和书写路径，导出 PDF 后重新打开核对。终端在程序目录运行 `.\penlocus-cli.exe --help`。MCP 配置见 [AI 接入](AUTOMATION.md)。

若启动后白屏，请检查 WebView2，并确认便携包已完整解压。缺少英文字母或标点时，按[图文教程](GUIDE.md)导入覆盖相应字符的字体。桌面和自动化程序共用本机字库，导入后重启已打开的其他进程。

## English quick start

On Windows 10/11 x64, install WebView2 and verify the downloaded file against a trusted SHA256SUMS. These builds are unsigned. Run the per-user MSI or extract the entire portable ZIP to a fresh folder and start PenLocus.exe. Back up projects with their PDFs and custom fonts before upgrading. Restart your MCP client after updating its executable path and Skill. See the [feature guide](FEATURES.en.md).
