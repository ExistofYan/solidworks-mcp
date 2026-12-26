# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工程数据：公差配合、标准件尺寸表、渐开线齿轮】渐开线齿轮几何与齿形
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# ---- Involute gears ----
def gear_geometry(m, z, alpha_deg=20.0, x=0.0, ha=1.0, c=0.25) -> dict:
    if not (_num(m) and m > 0):
        raise ValueError("模数必须为正数")
    if not isinstance(z, int) or isinstance(z, bool) or z < 6:
        raise ValueError("齿数必须为 ≥6 的整数")
    if not (_num(alpha_deg) and 10 <= alpha_deg <= 35):
        raise ValueError("压力角应在 10°~35°")
    a = alpha_deg * DEG
    r = m * z / 2
    rb = r * math.cos(a)
    ra = r + m * (ha + x)
    rf = r - m * (ha + c - x)
    if rf <= 0:
        raise ValueError("齿根圆半径 ≤ 0，请增加齿数或减小模数")
    psi = m * (math.pi / 2 + 2 * x * math.tan(a)) / (2 * r)
    inv_a = math.tan(a) - a

    def phi(R):
        R = max(R, rb)
        aR = math.acos(min(1.0, rb / R))
        return psi + inv_a - (math.tan(aR) - aR)
    if phi(ra) <= 1e-6:
        raise ValueError("齿顶变尖：请减小变位系数或齿顶高系数")
    if math.pi / z - phi(max(rb, rf)) <= 0:
        raise ValueError("齿根处相邻齿重叠，参数不合理")
    return {"m": m, "z": z, "alpha": alpha_deg, "r": r, "rb": rb, "ra": ra, "rf": rf, "phi": phi,
            "undercut": z < 17 and x < (17 - z) / 17}


def gear_profile_prims(m, z, alpha_deg=20.0, x=0.0, ha=1.0, c=0.25, rot_deg=0.0, center=(0.0, 0.0), n=7):
    """Closed involute gear outline (2D, mm, CCW): radial line (if base circle > root circle) + involute spline +
    tip arc + involute spline + radial line + root arc, per tooth."""
    g = gear_geometry(m, z, alpha_deg, x, ha, c)
    rb, ra, rf, phi = g["rb"], g["ra"], g["rf"], g["phi"]
    R0 = max(rb, rf)
    Rs = [R0 + (ra - R0) * (1 - math.cos(math.pi / 2 * i / (n - 1))) for i in range(n)]
    Rs[-1] = ra
    cx, cy = center
    rot = rot_deg * DEG
    step = 2 * math.pi / z

    def P(R, ang):
        return (cx + R * math.cos(ang), cy + R * math.sin(ang))
    out = []
    for k in range(z):
        gk = rot + k * step
        if rb > rf:
            out.append(("line", P(rf, gk - phi(rb)), P(rb, gk - phi(rb))))
        out.append(("spline", tuple(P(R, gk - phi(R)) for R in Rs), False))
        out.append(("arc3", P(ra, gk - phi(ra)), P(ra, gk + phi(ra)), P(ra, gk)))
        out.append(("spline", tuple(P(R, gk + phi(R)) for R in reversed(Rs)), False))
        if rb > rf:
            out.append(("line", P(rb, gk + phi(rb)), P(rf, gk + phi(rb))))
        b0, b1 = gk + phi(R0), gk + step - phi(R0)
        out.append(("arc3", P(rf, b0), P(rf, b1), P(rf, (b0 + b1) / 2)))
    return out


def rack_profile_prims(m, length, height, alpha_deg=20.0, origin=(0.0, 0.0)):
    """Rack outline (2D, mm): pitch line at height - m (from the bottom), teeth along +a."""
    if not (_num(m) and m > 0 and _num(length) and _num(height)):
        raise ValueError("齿条参数必须为数字")
    p = math.pi * m
    yt = height                     # tooth tip line
    yp = height - m                 # pitch line
    yr = height - 2.25 * m          # root line
    if yr <= 0.5 * m:
        raise ValueError("齿条高度太小，应大于 2.75×模数")
    n = int(length // p)
    if n < 1:
        raise ValueError("齿条长度不足一个齿距")
    t = math.tan(alpha_deg * DEG)
    wt = p / 2 - 2 * m * t          # tooth top width
    wb = p / 2 + 2 * 1.25 * m * t   # tooth root width
    if wt <= 0:
        raise ValueError("压力角过大，齿顶变尖")
    ox, oy = origin
    x0 = (length - n * p) / 2
    pts = [(ox, oy), (ox, oy + yr)]
    for i in range(n):
        xc = x0 + p * (i + 0.5)
        pts += [(ox + xc - wb / 2, oy + yr), (ox + xc - wt / 2, oy + yt), (ox + xc + wt / 2, oy + yt),
                (ox + xc + wb / 2, oy + yr)]
    pts += [(ox + length, oy + yr), (ox + length, oy)]
    clean = [pts[0]]
    for q in pts[1:]:
        if abs(q[0] - clean[-1][0]) > 1e-9 or abs(q[1] - clean[-1][1]) > 1e-9:
            clean.append(q)
    _ = yp
    return _closed_poly(clean)
