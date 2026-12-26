# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】组装 Builder 类
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class Builder(_BuilderCore, _BuilderSketch, _BuilderExtrude, _BuilderGeneric, _BuilderAppearance,  # [模块化]
              _BuilderAdvanced):  # [模块化]
    """按 op 逐步执行配方：getattr(self, "op_" + 名称)。新操作可在 90_plugins 用 @builder_op 注册。"""  # [模块化]
