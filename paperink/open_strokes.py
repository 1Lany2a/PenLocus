# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Read the pinned Make Me a Hanzi graphics file locally, without outlines."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


OPEN_DATA = "graphics.txt"
REVISION = "bddc96d41bef78427ed0e034e9f7e31d71fd1b92"
URL = f"https://raw.githubusercontent.com/skishore/makemeahanzi/{REVISION}/{OPEN_DATA}"
SIZE = 30_778_076
SHA256 = "a28c478b5178e98f67f510b2d52fde08a69dc664654ef43498253b9b764d46ee"
EM_MM = 6.85


def _catalog(key, name, strokes, *, demo=False):
    variants = {
        char: [{"id": f"{key}-{ord(char)}", "advance_mm": EM_MM, "strokes": paths}]
        for char, paths in strokes
    }
    return {"schema": "paperink.original-glyphs/1", "kind": key, "complete_font": not demo,
            "fonts": [{"key": key, "name": name, "variants": variants}]}


def demo_catalog():
    """Four geometric exercises made from straight lines, independent of any font."""
    def bar(y):
        return [(1, y), (5.85, y)]

    return _catalog("line-demo", "横竖练习", [
        ("一", [bar(3.4)]), ("二", [bar(2), bar(5)]),
        ("三", [bar(1), bar(3.4), bar(5.8)]),
        ("十", [bar(3.4), [(3.4, 1), (3.4, 5.85)]]),
    ], demo=True)


def _verify(data):
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("graphics.txt 版本不匹配或下载不完整。请按 README 核对文件。")


def _strokes(lines):
    # Upstream canvas runs from (0, 900) to (1024, -124). Keep stroke order.
    scale = EM_MM / 1024
    for line in lines:
        item = json.loads(line)
        yield item["character"], [
            [(round(x * scale, 6), round((900 - y) * scale, 6)) for x, y in stroke]
            for stroke in item["medians"]
        ]


def read_medians(path):
    with path.open("rb") as stream:
        data = stream.read(SIZE + 1)
    return decode_medians(data)


def decode_medians(data):
    _verify(data)
    return SHA256, _catalog("make-me-a-hanzi", "文鼎楷体中线", _strokes(data.splitlines()))


def install(directory: Path):
    """An explicit CLI action. The desktop application never calls this."""
    from urllib.request import urlopen

    target = directory / OPEN_DATA
    if target.exists():
        with target.open("rb") as stream:
            _verify(stream.read(SIZE + 1))
        return
    with urlopen(URL, timeout=60) as response:
        data = response.read(SIZE + 1)
    _verify(data)
    directory.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as output:
        output.write(data)


if __name__ == "__main__":
    try:
        install(Path(__file__).resolve().parents[1] / "assets")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"笔画数据安装失败（{type(exc).__name__}）。请按 README 手动核对，已有文件不会被覆盖。")
    print("已核对 Make Me a Hanzi 笔画数据。请重启域笔PenLocus。")
