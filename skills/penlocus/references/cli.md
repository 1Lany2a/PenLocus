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
