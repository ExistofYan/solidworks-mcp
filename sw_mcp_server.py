# -*- coding: utf-8 -*-
"""
sw_mcp_server.py  -  SolidWorks natural-language modeling MCP server (modular layout)

This entry file is all you start; commands and options are exactly the same as the single-file version:
    python sw_mcp_server.py --transport stdio
    python sw_mcp_server.py --lan-test
    python sw_mcp_server.py --selftest
    python sw_mcp_server.py --list-modules      (extra: show which module files and plugins were loaded)

The code lives in the folder swmcp/ next to this file, one folder per function area (01_core, 03_sketch,
10_builder, 15_tools, ...). Every .py in it is loaded in the order "folder number -> file name" into ONE
shared namespace, exactly as if it were one file. Files or folders whose name starts with "_" or "." are
skipped (rename a plugin to _xxx.py to switch it off). New features go into swmcp/90_plugins (see README).

Dependencies: Windows + SolidWorks 2024 (2020+ should work), Python 3.10+,
              pip install "mcp[cli]" pywin32
"""
import __future__
import sys
from pathlib import Path as _Path

# Static imports so that PyInstaller bundles what the module files use (they are loaded dynamically).
import argparse, asyncio, concurrent.futures, contextlib, copy, csv, fnmatch, hmac, ipaddress  # noqa: E401,F401
import json, logging, logging.handlers, math, os, queue, re, shutil, socket, struct  # noqa: E401,F401
import subprocess, threading, time, traceback, typing, zlib  # noqa: E401,F401

try:  # Windows only
    import pythoncom, winreg, win32com.client, win32gui, win32con, win32api  # noqa: E401,F401
except ImportError:
    pass
try:
    import mcp.server  # noqa: F401
except ImportError:
    pass

_SWMCP_LOADED: list = []


def _swmcp_root() -> _Path:
    """swmcp/ next to this file (or next to the exe), else the copy bundled inside the exe."""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(_Path(sys.executable).resolve().parent / "swmcp")
        cands.append(_Path(getattr(sys, "_MEIPASS", ".")) / "swmcp")
    cands.append(_Path(__file__).resolve().parent / "swmcp")
    for c in cands:
        if c.is_dir():
            return c
    raise SystemExit("找不到 swmcp 文件夹：它必须和 sw_mcp_server.py（或 exe）放在同一个目录下。\n已查找：\n  "
                     + "\n  ".join(str(c) for c in cands))


def _swmcp_files(root: _Path) -> list:
    def skipped(p: _Path) -> bool:
        return any(part.startswith(("_", ".")) for part in p.relative_to(root).parts)
    return sorted((p for p in root.rglob("*.py") if not skipped(p)),
                  key=lambda p: [part.lower() for part in p.relative_to(root).parts])


def _swmcp_read(p: _Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "gbk"):   # tolerate files re-saved by Notepad (BOM / ANSI)
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法读取 {p}：请用 UTF-8 编码保存")


def _swmcp_load(ns: dict) -> None:
    root = _swmcp_root()
    flags = __future__.annotations.compiler_flag
    for p in _swmcp_files(root):
        rel = p.relative_to(root).as_posix()
        try:
            code = compile(_swmcp_read(p), str(p), "exec", flags=flags, dont_inherit=True)
            exec(code, ns)  # noqa: S102 - our own module files, one shared namespace like the single-file version
        except SystemExit:
            raise
        except BaseException:
            sys.stderr.write(f"\n[sw_mcp] 加载模块文件失败：swmcp/{rel}\n")
            raise
        _SWMCP_LOADED.append(rel)
    ns["_finalize_plugins"]()


_swmcp_load(globals())


def _list_modules() -> None:
    print(f"sw_mcp_server {__version__}（模块化）  目录：{_swmcp_root()}")  # noqa: F821
    for rel in _SWMCP_LOADED:
        print("  " + rel)
    rep = PLUGIN_REPORT  # noqa: F821
    print(f"共 {len(_SWMCP_LOADED)} 个文件；MCP 工具 {len(TOOLS)} 个"  # noqa: F821
          f"（插件新增 {len(rep['tools'])}：{', '.join(rep['tools']) or '无'}）")
    print(f"插件操作：{', '.join(rep['ops']) or '无'}；插件模板：{', '.join(rep['templates']) or '无'}；"
          f"插件会话方法：{', '.join(rep['session_methods']) or '无'}")


if __name__ == "__main__":
    if "--list-modules" in sys.argv[1:]:
        _list_modules()
    else:
        main()  # noqa: F821
