# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】插件接口（新增功能用）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
#
# 新增功能时用下面几个装饰器登记，写在任何文件夹的任何 .py 里都可以（推荐 90_plugins）：
#   @mcp_tool                      新增一个 MCP 工具（客户端 AI 能直接调用）
#   @builder_op("名称", check=函数)  新增一个配方操作 {"op": "名称", ...}；check(op, sketches, planes, ids) 做事前校验
#   @template("名称")               新增一个标准件模板，函数签名 (p: dict, s) -> list[dict]，s(x) 给特征 id 加前缀
#   @sketch_entity("名称")          新增一种草图实体 {"type": "名称", ...}（V3.4）
#   @selftest_case                 新增一段离线自测（V3.4）
#   @session_method                给 SolidWorks 会话加一个方法（只在 COM 工作线程里调用，即在工具里用 _job 包起来）
# 登记只做记录；全部文件加载完后由入口调用 _finalize_plugins() 统一生效，所以文件先后顺序不影响登记。

OP_CHECKS: dict = {}            # 插件操作的事前校验（05_recipe 里的 _check_op 会调用）
TEMPLATE_PLUGINS: dict = {}     # 插件模板（04_templates 里的 expand_template 会调用）
ENTITY_PLUGINS: dict = {}       # 插件草图实体（03_sketch 里的 expand_entity 会调用）
SELFTEST_CASES: list = []       # 插件自测（16_server 的 selftest 末尾会调用）
_PLUGIN_TOOLS: list = []
_PLUGIN_OPS: list = []
_PLUGIN_TEMPLATES: list = []
_PLUGIN_SESSION_METHODS: list = []
PLUGIN_REPORT: dict = {"tools": [], "ops": [], "templates": [], "session_methods": []}


def mcp_tool(fn):
    """新增 MCP 工具：async def 工具名(参数...) -> dict，函数文档字符串就是给 AI 看的说明。"""
    _PLUGIN_TOOLS.append(fn)
    return fn


def builder_op(name: str, check=None):
    """新增配方操作：被装饰的函数签名为 (self, op)，self 是 Builder（可用 self.model / self.log / self.warnings）。"""
    def deco(fn):
        _PLUGIN_OPS.append((name, fn, check))
        return fn
    return deco


def template(name: str):
    """新增标准件模板：函数 (p, s) 返回配方操作列表（和 expand_template 内置模板写法一样）。"""
    def deco(fn):
        _PLUGIN_TEMPLATES.append((name, fn))
        return fn
    return deco


def sketch_entity(name: str):
    """[V3.4] 新增草图实体类型：函数 (e: dict) -> 图元列表（格式见 03_sketch/10_entities.py 开头），参数有误抛 ValueError。"""
    def deco(fn):
        ENTITY_PLUGINS[name] = fn
        return fn
    return deco


def selftest_case(fn):
    """[V3.4] 登记插件自测：函数签名 (check)，check(名称, 条件)。运行 --selftest 时一起执行，不需要 SolidWorks。"""
    SELFTEST_CASES.append(fn)
    return fn


def session_method(fn):
    """给会话（SwSessionV3）加方法，方法名即函数名；签名 (self, ...)。"""
    _PLUGIN_SESSION_METHODS.append(fn)
    return fn


def _finalize_plugins():
    """入口在全部文件加载后调用：把登记的插件挂到对应位置。重复调用无副作用。"""
    g = globals()
    for fn in _PLUGIN_TOOLS:
        if fn not in g["TOOLS"]:
            g["TOOLS"].append(fn)
            PLUGIN_REPORT["tools"].append(fn.__name__)
    for name, fn, check in _PLUGIN_OPS:
        if name not in g["OP_NAMES"]:
            g["OP_NAMES"].add(name)
            PLUGIN_REPORT["ops"].append(name)
        setattr(g["Builder"], "op_" + name, fn)
        if check is not None:
            OP_CHECKS[name] = check
    for name, fn in _PLUGIN_TEMPLATES:
        TEMPLATE_PLUGINS[name] = fn
        if name not in g["TEMPLATE_NAMES"]:
            g["TEMPLATE_NAMES"].append(name)
            PLUGIN_REPORT["templates"].append(name)
    for fn in _PLUGIN_SESSION_METHODS:
        setattr(g["SwSessionV3"], fn.__name__, fn)
        if fn.__name__ not in PLUGIN_REPORT["session_methods"]:
            PLUGIN_REPORT["session_methods"].append(fn.__name__)
