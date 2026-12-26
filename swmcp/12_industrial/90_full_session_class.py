# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】组装 SwSessionV3 类
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class SwSessionV3(_V3Documents, _V3Edit, _V3Properties, _V3Assembly, _V3Bom, _V3Drawing, _V3Reducers,  # [模块化]
                  _V3Batch, SwSession):  # [模块化]
    """工业场景会话。新方法可在 90_plugins 用 @session_method 注册。"""  # [模块化]
