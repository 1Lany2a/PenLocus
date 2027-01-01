# 域笔PenLocus contributors | AGPL-3.0-only
# See NOTICE for the attribution requirement under section 7(b).
"""Command line and newline-delimited MCP stdio adapter for PenLocus."""
import argparse
import base64
import json
from pathlib import Path
import sys

from . import __version__
from .agent import Workspace, TOOLS, schema
from .core import PaperInkError

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def failure(exc):
    if isinstance(exc, PaperInkError):
        return str(exc)[:220]
    if isinstance(exc, OSError):
        return "无法读写文件，请检查目录权限和文件名"
    return "无法处理输入，请检查参数、工程和底稿"


def failure_details(exc):
    receipt = getattr(exc, "receipt", None)
    if not isinstance(receipt, dict):
        return {}
    return {key: receipt[key] for key in ("published", "failed", "not_attempted", "warnings") if key in receipt}


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def tool_result(workspace, params):
    try:
        result = workspace.call(params["name"], params.get("arguments", {}))
        png = result.pop("png", None)
        content = [dict(type="text", text=encode(result))]
        if png:
            content.append(dict(type="image", mimeType="image/png",
                                data=base64.b64encode(png).decode("ascii")))
        return dict(content=content)
    except Exception as error:
        details = failure_details(error)
        if not details:
            return dict(isError=True, content=[dict(type="text", text=failure(error))])
        payload = dict(error=failure(error), **details)
        return dict(isError=True, content=[dict(type="text", text=encode(payload))],
                    structuredContent=payload)


def valid_request_id(value):
    # MCP accepts integers and strings. bool is an int subclass in Python.
    if type(value) is int:
        return True
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def response_bytes(packet):
    try:
        return (encode(packet) + "\n").encode("utf-8")
    except (ValueError, TypeError, RecursionError, OverflowError):
        # Only echo an already validated ID, never the failing result or exception.
        error = dict(code=-32603, message="Internal error")
        return (encode(dict(jsonrpc="2.0", id=packet["id"], error=error)) + "\n").encode("utf-8")


def serve(workspace):
    initialized = False
    for line in sys.stdin.buffer:
        packet = {"jsonrpc": "2.0", "id": None}
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
                packet["error"] = dict(code=-32600, message="Invalid request")
            elif "id" not in msg:
                continue
            elif not valid_request_id(msg["id"]):
                packet["error"] = dict(code=-32600, message="Invalid request id")
            else:
                packet["id"] = msg["id"]
                method = msg["method"]
                params = msg.get("params", {})
                if not isinstance(params, dict):
                    packet["error"] = dict(code=-32602, message="Invalid params")
                elif method == "initialize":
                    version = params.get("protocolVersion")
                    packet["result"] = dict(protocolVersion=version if version in VERSIONS else VERSIONS[0],
                                            capabilities={"tools": {"listChanged": False}},
                                            serverInfo=dict(name="penlocus", version=__version__),
                                            instructions="文件名相对工作目录。页码从 1 开始，单位 mm。文字块用字符串 ID，绘迹用 list_drawings 返回的整数 ID。每次编辑后使用返回的新工程。导入字体会持久写入本机字体库。修改纸张尺寸后需重新核对原点。")
                    initialized = True
                elif method == "ping":
                    packet["result"] = {}
                elif not initialized:
                    packet["error"] = dict(code=-32600, message="Initialize first")
                elif method == "tools/list":
                    packet["result"] = {"tools": [schema(k) for k in TOOLS]}
                elif method == "tools/call" and isinstance(params.get("name"), str) and params["name"] in TOOLS:
                    packet["result"] = tool_result(workspace, params)
                elif method == "tools/call":
                    packet["error"] = dict(code=-32602, message="Unknown tool")
                else:
                    packet["error"] = dict(code=-32601, message="Method not found")
        except (ValueError, RecursionError):
            packet["error"] = dict(code=-32700, message="Parse error")
        sys.stdout.buffer.write(response_bytes(packet))
        sys.stdout.buffer.flush()


def main(mcp=False):
    parser = argparse.ArgumentParser(prog="penlocus-mcp" if mcp else "penlocus-cli",
                                     description="域笔PenLocus · 本地 PDF 书写工具")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--workspace", required=mcp, default=".", help="底稿和工程所在文件夹")
    if not mcp:
        subs = parser.add_subparsers(dest="command", required=True)
        for name in TOOLS:
            desc = schema(name)
            sub = subs.add_parser(name.replace("_", "-"), help=desc["description"])
            spec = desc["inputSchema"]
            for key, rule in spec["properties"].items():
                required = key in spec["required"]
                if key in ("project", "pdf") and required:
                    sub.add_argument(key)
                    continue
                options = dict(required=required or (name.startswith("render_") and key == "output"),
                               default=argparse.SUPPRESS, help=rule.get("description", "").replace("%", "%%"))
                if key == "points_mm":
                    options["type"] = json.loads
                elif rule["type"] == "array":
                    options["nargs"] = "*" if key == "fallback_fonts" else "+"
                    if rule["items"]["type"] == "integer":
                        options["type"] = int
                elif rule["type"] == "boolean":
                    options["action"] = argparse.BooleanOptionalAction
                else:
                    options.update(type={"integer": int, "number": float, "string": str}[rule["type"]],
                                   choices=rule.get("enum"))
                sub.add_argument("--" + key.replace("_", "-"), **options)
    args = vars(parser.parse_args())
    try:
        workspace = Workspace(args.pop("workspace"))
        if mcp:
            serve(workspace)
            return 0
        result = workspace.call(args.pop("command").replace("-", "_"), args)
        data = dict(ok=True, result=result)
    except Exception as exc:
        data = dict(ok=False, error=failure(exc), **failure_details(exc))
    stream = sys.stderr if mcp else sys.stdout
    stream.buffer.write((encode(data) + "\n").encode("utf8"))
    return 0 if data["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
