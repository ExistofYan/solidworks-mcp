# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】纯数学工具
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Pure math helpers (unit tested)
# --------------------------------------------------------------------------
def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def v_dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def v_sub(a, b):
    return [x - y for x, y in zip(a, b)]


def v_add(a, b):
    return [x + y for x, y in zip(a, b)]


def v_scale(a, s):
    return [x * s for x in a]


def v_len(a):
    return math.sqrt(v_dot(a, a))


def v_norm(a):
    n = v_len(a)
    if n < 1e-12:
        raise ValueError("零向量无法归一化")
    return [x / n for x in a]


def dominant_axis(n) -> int:
    return max(range(3), key=lambda i: abs(n[i]))


def map_point_to_model(pt_mm, origin_m, normal) -> list[float]:
    """Map a user point (mm) to a 3D model point on the sketch plane (m).

    2 elements: model coordinates of the two axes other than the plane's main
                normal axis, in X<Y<Z order (normal Z -> [X,Y]; Y -> [X,Z]; X -> [Y,Z]).
                The third coordinate is solved so the point lies on the plane.
    3 elements: a full model coordinate, projected onto the sketch plane.
    """
    n = v_norm(normal)
    if len(pt_mm) == 3:
        p = [v * MM for v in pt_mm]
        d = v_dot(v_sub(p, origin_m), n)
        return v_sub(p, v_scale(n, d))
    a, b = pt_mm
    k = dominant_axis(n)
    i, j = [ax for ax in range(3) if ax != k]
    p = [0.0, 0.0, 0.0]
    p[i] = a * MM
    p[j] = b * MM
    p[k] = origin_m[k] - (n[i] * (p[i] - origin_m[i]) + n[j] * (p[j] - origin_m[j])) / n[k]
    return p


def parse_axis(v) -> list[float]:
    """'+Y' / '-x' / 'Z' / [0,1,0] -> unit vector."""
    if isinstance(v, str):
        s = v.strip().upper()
        sign = -1.0 if s.startswith("-") else 1.0
        s = s.lstrip("+-")
        if s in AXES:
            n = [0.0, 0.0, 0.0]
            n[AXES[s]] = sign
            return n
        raise ValueError(f"无法识别的方向 {v!r}，应为 +X/-X/+Y/-Y/+Z/-Z 或 [x,y,z]")
    if isinstance(v, (list, tuple)) and len(v) == 3 and all(_num(x) for x in v):
        return v_norm([float(x) for x in v])
    raise ValueError(f"无法识别的方向 {v!r}")
