# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Build from a clean public source tree with PyInstaller and WiX 3.14.1."""
import hashlib
import importlib.metadata as md
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import UUID, uuid5
from xml.etree.ElementTree import Element, SubElement as node, ElementTree
from zipfile import ZipFile, ZIP_DEFLATED

from paperink import __version__ as VERSION
from paperink.open_strokes import install

ROOT = Path(__file__).resolve().parent
ID = UUID("398714ba-8b3a-435c-9a41-ec1c1f64147d")
NAME = "域笔PenLocus"


def installer(app, wix, target):
    xml = Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
    product = node(xml, "Product", Name=NAME, Id="*", Version=VERSION, UpgradeCode=str(ID),
                   Manufacturer=NAME, Language="2052", Codepage="936")
    node(product, "Package", InstallerVersion="500", Compressed="yes", InstallScope="perUser",
         InstallPrivileges="limited", SummaryCodepage="936")
    node(product, "MajorUpgrade", DowngradeErrorMessage="已安装更高版本的域笔PenLocus。")
    node(product, "MediaTemplate", EmbedCab="yes", CompressionLevel="high")
    node(product, "Icon", Id="Logo.ico", SourceFile="paperink/ui/penlocus-black.ico")
    node(product, "Property", Id="ARPPRODUCTICON", Value="Logo.ico")
    node(product, "UIRef", Id="WixUI_Minimal")
    license_path = target / "license.rtf"
    with license_path.open("x", encoding="ascii") as f:
        f.write(r"{\rtf1\ansi\fs18 PenLocus - AGPL-3.0-only\par " +
                Path("LICENSE").read_text("utf8").replace("\n", r"\par" + "\n") + "}")
    node(product, "WixVariable", Id="WixUILicenseRtf", Value=str(license_path))
    feature = node(product, "Feature", Id="Main", Level="1", Title=NAME)
    root = node(product, "Directory", Id="TARGETDIR", Name="SourceDir")
    for folder in ("DesktopFolder", "ProgramMenuFolder"):
        node(root, "Directory", Id=folder)
    local = node(root, "Directory", Id="LocalAppDataFolder")
    dirs = {app: node(local, "Directory", Id="INSTALLDIR", Name="PenLocusApp")}
    for index, path in enumerate(sorted(app.rglob("*"))):
        if path.is_dir():
            dirs[path] = node(dirs[path.parent], "Directory", Id=f"D{index}", Name=path.name)
            continue
        key = str(uuid5(ID, path.relative_to(app).as_posix()))
        comp = node(dirs[path.parent], "Component", Id=f"C{index}", Guid=key, Win64="yes")
        node(comp, "File", Id=f"F{index}", Source=str(path), Name=path.name)
        node(comp, "RegistryValue", Root="HKCU", Key=r"Software\PenLocus\Files",
             Name=key, Type="integer", Value="1", KeyPath="yes")
        node(feature, "ComponentRef", Id=f"C{index}")
        if path == app / "PenLocus.exe":
            for folder in ("DesktopFolder", "ProgramMenuFolder"):
                node(comp, "Shortcut", Id="Link"+folder, Name=NAME, Directory=folder,
                     Target="[INSTALLDIR]PenLocus.exe", WorkingDirectory="INSTALLDIR", Icon="Logo.ico")
    for i, folder in enumerate(dirs.values()):
        node(comp, "RemoveFolder", Id=f"Clean{i}", Directory=folder.get("Id"), On="uninstall")
    src = target / "setup.wxs"
    ElementTree(xml).write(src, encoding="utf-8", xml_declaration=True)
    obj = target / "setup.wixobj"
    subprocess.run([wix / "candle.exe", "-arch", "x64", "-out", obj, src], check=True)
    subprocess.run([wix / "light.exe", "-sval", "-ext", "WixUIExtension", "-cultures:zh-cn",
                    "-out", target / f"PenLocus-{VERSION}-x64.msi", obj], check=True)


def main():
    wix, target = [Path(a).resolve() for a in sys.argv[1:]]
    os.chdir(ROOT)
    target.mkdir(parents=True, exist_ok=False)
    install(ROOT / "assets")
    cmd = [sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx",
           "--name", "PenLocus", "--icon", str(ROOT / "paperink/ui/penlocus-black.ico"),
           "--add-data", str(ROOT / "assets/graphics.txt") + ":assets", "--hidden-import", "_cffi_backend",
           "--collect-all", "pythonnet", "--collect-all", "clr_loader",
           "--distpath", target / "dist", "--workpath", target / "work", "--specpath", target]
    for asset in ("components.css", "editor.css", "components.js", "editor.js", "desktop.js",
                  "tips.js", "index.html", "pen-logo-light.svg", "pen-logo-dark.svg",
                  "penlocus-black.ico", "penlocus-white.ico"):
        cmd.extend(["--add-data", str(ROOT / "paperink/ui" / asset) + ":paperink/ui"])
    subprocess.run([*cmd, "run_paperink.py"], check=True)
    app = target / "dist/PenLocus"
    for name in ("WebView2-LICENSE.txt", "WebView2-NOTICE.txt", "LICENSE", "NOTICE", "README.md", "ARPHICPL.TXT", "FONTS.md", "THIRD_PARTY.md", "docs/GUIDE.md"):
        (app / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(name, app / name)
    shutil.copytree("docs/screenshots", app / "docs/screenshots")
    licenses = app / "licenses"
    licenses.mkdir()
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
    for lib in ("Pillow", "pywebview", "pythonnet", "clr_loader", "typing_extensions",
                "cffi", "pycparser", "bottle", "setuptools", "packaging"):
        pkg = md.distribution(lib)
        for f in pkg.files:
            if f.name.startswith("LICENSE") and ".dist-info" in f.parts[0]:
                shutil.copyfile(pkg.locate_file(f), licenses / (lib + "-" + f.name + ".txt"))
    with ZipFile(target / f"PenLocus-{VERSION}-portable-x64.zip", "x", ZIP_DEFLATED) as archive:
        for f in sorted(app.rglob("*")):
            if f.is_file():
                archive.write(f, f.relative_to(app.parent))
    installer(app, wix, target)
    with (target / "SHA256SUMS").open("x", encoding="ascii") as sums:
        for f in sorted(target.glob("PenLocus-*")):
            if f.suffix in (".zip", ".msi"):
                sums.write(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n")


if __name__ == "__main__":
    main()
