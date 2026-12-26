# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】可选依赖：COM（pywin32）与 MCP SDK
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Optional dependencies: COM (Windows only) and the MCP SDK
# --------------------------------------------------------------------------
try:
    import pythoncom
    import win32com.client
    from win32com.client import VARIANT, dynamic

    HAVE_COM = True
except ImportError:  # non-Windows or pywin32 missing: only --selftest works
    pythoncom = None
    win32com = None
    VARIANT = None
    dynamic = None
    HAVE_COM = False

MCPServerCls = None
MCPImage = None
SDK_FLAVOR = "none"
try:  # mcp >= 2.x
    from mcp.server.mcpserver import Image as MCPImage
    from mcp.server.mcpserver import MCPServer as MCPServerCls

    SDK_FLAVOR = "v2"
except Exception:
    try:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP as MCPServerCls
        from mcp.server.fastmcp import Image as MCPImage

        SDK_FLAVOR = "v1"
    except Exception:
        try:
            from mcp.server import MCPServer as MCPServerCls

            SDK_FLAVOR = "v2"
        except Exception:
            pass

log = logging.getLogger("sw_mcp")
