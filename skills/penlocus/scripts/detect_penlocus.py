# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Locate installed PenLocus tools without executing discovered programs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys


def locate(directory=None):
    if directory is not None:
        candidates = [Path(directory)]
    else:
        candidates = [Path(__file__).resolve().parents[3]]
        if os.environ.get("LOCALAPPDATA"):
            candidates.append(Path(os.environ["LOCALAPPDATA"]) / "PenLocusApp")
        found = shutil.which("penlocus-cli.exe")
        if found:
            candidates.append(Path(found).parent)
    for root in candidates:
        paths = {name: root / f"penlocus-{name}.exe" for name in ("cli", "mcp")}
        if paths["cli"].is_file():
            return {name: str(path.resolve()) for name, path in paths.items() if path.is_file()}
    return {}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-dir", type=Path)
    tools = locate(parser.parse_args().install_dir)
    print(json.dumps(tools))
    sys.exit(0 if tools else 1)
