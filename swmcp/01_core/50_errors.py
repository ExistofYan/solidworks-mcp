# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】错误类型与错误码
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
class SwError(Exception):
    """Business error: carries code/hint/extra and is returned to the AI as-is."""

    def __init__(self, message: str, code: str = "COM_ERROR", hint: str = "", **extra):
        super().__init__(message)
        self.code = code
        self.hint = hint
        self.extra = extra

    def to_dict(self) -> dict:
        d = {"success": False, "code": self.code, "error": str(self), "hint": self.hint}
        d.update(_jsonable(self.extra))
        return d


class RecipeError(SwError):
    def __init__(self, problems: list[str]):
        super().__init__(
            "配方校验未通过：" + "；".join(problems[:6]) + ("……" if len(problems) > 6 else ""),
            "INVALID_RECIPE",
            "按 problems 逐条修正后重试；可先用 dry_run=true 只做校验。语法见 get_recipe_reference。",
            problems=problems,
        )


def err_text(e: BaseException) -> str:
    """Readable text for a COM exception (pywintypes.com_error args = (hr, msg, excepinfo, argerr))."""
    try:
        if e.__class__.__name__ == "com_error" and len(e.args) >= 3:
            hr, msg, exc = e.args[0], e.args[1], e.args[2]
            detail = ""
            if exc and len(exc) > 2 and exc[2]:
                detail = f" / {exc[2]}"
            return f"COM 错误 {hr}: {msg}{detail}"
    except Exception:
        pass
    return f"{e.__class__.__name__}: {e}"


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, float):
        return round(obj, 6) if math.isfinite(obj) else None
    if isinstance(obj, (str, int, bool)) or obj is None:
        return obj
    if isinstance(obj, Path):
        return str(obj)
    return str(obj)
