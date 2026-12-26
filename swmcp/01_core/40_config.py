# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】运行配置 CFG
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
class Config:
    output_dir: Path = Path.home() / "Documents" / "SW_MCP_Output"
    template: str | None = None
    job_timeout: float = 300.0
    allow_any_path: bool = False    # True: also allow system folders and \\\\server paths
    output_dir_only: bool = False   # True: refuse every folder outside output_dir
    transport: str = "streamable-http"
    fast_mode: bool = True          # disable graphics/feature-tree refresh while modeling
    dialog_guard: bool = True       # auto-handle whitelisted SolidWorks startup / new-document dialogs
    sheet_format_dir: str | None = None   # company sheet-format (.slddrt) directory, searched first
    extra_dismiss: list = []
    preview_size: tuple = (800, 600)
    appearance_dirs: list = []      # extra appearance (.p2m) / scene (.p2s) library folders, searched first
    auto_appearance: bool = True    # recipe with a material but no colour → matching realistic appearance
    full_results: bool = False      # True: build results keep per-step logs and full feature list
    thread_style: str = "auto"      # auto: visible ring grooves + cosmetic threads; ring / cosmetic / none
    preview_quality: str | None = "normal"  # tessellation quality + RealView applied once per document before preview


CFG = Config()
