# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【标准件与模板（基础件、齿轮/紧固件、减速机零件、整件物体）】整件物体：玩具车、杯子、桌子
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def _object_template(name: str, p: dict, s) -> list[dict]:
    """Whole-object templates (V2): rounded, colored, sensibly proportioned; decorative steps are optional."""
    def get(k, default):
        v = p.get(k, default)
        if not _num(v) or v <= 0:
            raise ValueError(f"{name}.{k} 必须是正数，收到 {v!r}")
        return float(v)

    def col(k, default):
        v = p.get(k, default)
        parse_color(v)
        return v

    r2 = lambda x: round(x, 3)  # noqa: E731
    if name == "toy_car":
        L = get("length", 200)
        W = get("width", 0.45 * L)
        H = get("height", 0.38 * L)
        D = get("wheel_diameter", 0.24 * L)
        r = D / 2
        yb = 0.5 * r
        yl = max(yb + 0.55 * (H - yb), 2 * r + 0.08 * H)
        if H - yl < 0.2 * H or D >= 0.4 * L:
            raise ValueError("车轮相对车身太大，请减小 wheel_diameter 或增大 height")
        hb = yl - yb
        k1, k2 = 0.18 * hb, 0.25 * hb
        xw = 0.32 * L
        arch = min(1.12 * r, yl - r - 0.05 * H)
        wd = 0.2 * W
        proud = max(0.4, 0.004 * L)
        cw = 0.8 * W
        xr, xf, tr, tf = -0.32 * L, 0.18 * L, -0.25 * L, 0.05 * L
        hc = H - yl
        e = 0.12 * hc
        g = 0.06 * hc
        xm = (xr + xf) / 2
        zl = W / 2 - 0.35 * wd
        ylamp = yb + k1 + 0.55 * (yl - k2 - yb - k1)
        rl = min(0.07 * W, 0.35 * (yl - k2 - yb - k1))
        P = lambda pts: [[r2(a), r2(b)] for a, b in pts]  # noqa: E731
        return [
            {"op": "sketch", "id": s("body_sk"), "on": "Front", "entities": [{"type": "polyline", "points": P([
                (-L / 2, yb + k1), (-L / 2 + k1, yb), (L / 2 - k1, yb), (L / 2, yb + k1), (L / 2, yl - k2),
                (L / 2 - 1.6 * k2, yl), (-L / 2 + k2, yl), (-L / 2, yl - 0.8 * k2)])}]},
            {"op": "extrude", "id": s("body"), "sketch": s("body_sk"), "end": "midplane", "depth": r2(W)},
            {"op": "sketch", "id": s("cabin_sk"), "on": "Front", "entities": [{"type": "polyline", "points": P([
                (xr, yl), (xf, yl), (tf, H), (tr, H)])}]},
            {"op": "extrude", "id": s("cabin"), "sketch": s("cabin_sk"), "end": "midplane", "depth": r2(cw)},
            {"op": "fillet", "radius": r2(0.025 * min(W, H)), "edges": "all", "optional": True},
            {"op": "sketch", "id": s("arch_sk"), "on": "Front", "entities": [
                {"type": "circle", "center": [r2(-xw), r2(r)], "radius": r2(arch)},
                {"type": "circle", "center": [r2(xw), r2(r)], "radius": r2(arch)}]},
            {"op": "cut", "id": s("arches"), "sketch": s("arch_sk"), "end": "through_all_both", "allow_edge": True},
            {"op": "sketch", "id": s("win_sk"), "on": "Front", "entities": [
                {"type": "polyline", "points": P([(xr + 1.6 * e, yl + e), (xm - g / 2, yl + e), (xm - g / 2, H - e),
                                                  (tr + 0.6 * e, H - e)])},
                {"type": "polyline", "points": P([(xm + g / 2, yl + e), (xf - 1.6 * e, yl + e), (tf - 0.6 * e, H - e),
                                                  (xm + g / 2, H - e)])}]},
            {"op": "extrude", "id": s("windows"), "sketch": s("win_sk"), "end": "midplane",
             "depth": r2(cw + 2 * proud), "merge": False},
            {"op": "plane", "id": s("wheel_p1"), "base": "Front", "offset": r2(zl)},
            {"op": "plane", "id": s("wheel_p2"), "base": "Front", "offset": r2(-zl)},
            {"op": "sketch", "id": s("wheel_sk1"), "on": s("wheel_p1"), "entities": [
                {"type": "circle", "center": [r2(-xw), r2(r)], "radius": r2(r)},
                {"type": "circle", "center": [r2(xw), r2(r)], "radius": r2(r)}]},
            {"op": "extrude", "id": s("wheels1"), "sketch": s("wheel_sk1"), "end": "midplane", "depth": r2(wd),
             "merge": False},
            {"op": "sketch", "id": s("wheel_sk2"), "on": s("wheel_p2"), "entities": [
                {"type": "circle", "center": [r2(-xw), r2(r)], "radius": r2(r)},
                {"type": "circle", "center": [r2(xw), r2(r)], "radius": r2(r)}]},
            {"op": "extrude", "id": s("wheels2"), "sketch": s("wheel_sk2"), "end": "midplane", "depth": r2(wd),
             "merge": False},
            {"op": "fillet", "radius": r2(0.12 * wd), "edges": {"type": "circle", "radius": r2(r)}, "optional": True},
            {"op": "sketch", "id": s("hub_sk1"), "on": {"face": "front"}, "entities": [
                {"type": "circle", "center": [r2(-xw), r2(r)], "radius": r2(0.45 * r)},
                {"type": "circle", "center": [r2(xw), r2(r)], "radius": r2(0.45 * r)}], "optional": True},
            {"op": "extrude", "id": s("hubs1"), "sketch": s("hub_sk1"), "depth": r2(proud * 1.5), "merge": False,
             "optional": True},
            {"op": "sketch", "id": s("hub_sk2"), "on": {"face": "back"}, "entities": [
                {"type": "circle", "center": [r2(-xw), r2(r)], "radius": r2(0.45 * r)},
                {"type": "circle", "center": [r2(xw), r2(r)], "radius": r2(0.45 * r)}], "optional": True},
            {"op": "extrude", "id": s("hubs2"), "sketch": s("hub_sk2"), "depth": r2(proud * 1.5), "merge": False,
             "optional": True},
            {"op": "sketch", "id": s("lamp_sk"), "on": {"face": "right"}, "entities": [
                {"type": "circle", "center": [r2(ylamp), r2(0.3 * W)], "radius": r2(rl)},
                {"type": "circle", "center": [r2(ylamp), r2(-0.3 * W)], "radius": r2(rl)}], "optional": True},
            {"op": "extrude", "id": s("lamps"), "sketch": s("lamp_sk"), "depth": r2(proud * 1.5), "merge": False,
             "optional": True},
            {"op": "sketch", "id": s("tail_sk"), "on": {"face": "left"}, "entities": [
                {"type": "rounded_rectangle", "center": [r2(ylamp), r2(0.3 * W)], "width": r2(1.4 * rl),
                 "height": r2(2.4 * rl), "radius": r2(0.3 * rl)},
                {"type": "rounded_rectangle", "center": [r2(ylamp), r2(-0.3 * W)], "width": r2(1.4 * rl),
                 "height": r2(2.4 * rl), "radius": r2(0.3 * rl)}], "optional": True},
            {"op": "extrude", "id": s("tails"), "sketch": s("tail_sk"), "depth": r2(proud * 1.5), "merge": False,
             "optional": True},
            {"op": "color", "color": col("body_color", "红"), "target": "part", "optional": True},
            {"op": "color", "color": col("window_color", "玻璃"), "target": {"feature": s("windows")}, "optional": True},
            {"op": "color", "color": col("wheel_color", "黑"),
             "target": {"feature": [s("wheels1"), s("wheels2")]}, "optional": True},
            {"op": "appearance", "name": "chrome", "target": {"feature": [s("hubs1"), s("hubs2")]}, "optional": True},
            {"op": "color", "color": "浅黄", "target": {"feature": s("lamps")}, "optional": True},
            {"op": "color", "color": "深红", "target": {"feature": s("tails")}, "optional": True},
        ]
    if name == "mug":
        D = get("diameter", 80)
        H = get("height", 95)
        t = get("wall", max(3.0, 0.05 * D))
        if t >= D / 4 or t >= H / 4:
            raise ValueError("mug.wall 太厚")
        b = 0.11 * D
        wo, ho = 0.42 * D, 0.55 * H
        x0 = D / 2 - t / 2
        cx, cy = x0 + wo / 2, 0.5 * H
        ro = 0.4 * min(wo, ho)
        wi, hi = wo - 2 * b, ho - 2 * b
        if wi <= 0 or hi <= 0:
            raise ValueError("杯子尺寸太小，无法生成把手")
        ri = min(max(ro - b, 0.5), 0.45 * min(wi, hi))
        return [
            {"op": "sketch", "id": s("cup_sk"), "on": "Front", "entities": [
                {"type": "polyline", "points": [[0, 0], [r2(D / 2), 0], [r2(D / 2), r2(H)], [r2(D / 2 - t), r2(H)],
                                                [r2(D / 2 - t), r2(t)], [0, r2(t)]]},
                {"type": "centerline", "from": [0, 0], "to": [0, r2(H)]}]},
            {"op": "revolve", "id": s("cup"), "sketch": s("cup_sk"), "angle": 360},
            {"op": "fillet", "radius": r2(0.45 * t), "edges": {"of_face": "top", "type": "circle"}, "optional": True},
            {"op": "fillet", "radius": r2(0.8 * t), "edges": {"of_face": "bottom", "type": "circle",
                                                            "radius": r2(D / 2)}, "optional": True},
            {"op": "sketch", "id": s("handle_sk"), "on": "Front", "entities": [
                {"type": "rounded_rectangle", "center": [r2(cx), r2(cy)], "width": r2(wo), "height": r2(ho),
                 "radius": r2(ro)},
                {"type": "rounded_rectangle", "center": [r2(cx), r2(cy)], "width": r2(wi), "height": r2(hi),
                 "radius": r2(ri)}]},
            {"op": "extrude", "id": s("handle"), "sketch": s("handle_sk"), "end": "midplane", "depth": r2(0.13 * D)},
            {"op": "fillet", "radius": r2(0.03 * D), "edges": [{"of_face": {"normal": "+Z"}},
                                                             {"of_face": {"normal": "-Z"}}], "optional": True},
            {"op": "color", "color": col("color", "白"), "target": "part", "optional": True},
        ]
    # table
    L = get("length", 1200)
    W = get("width", 700)
    H = get("height", 750)
    tt = get("top_thickness", 30)
    leg = get("leg_size", 50)
    if tt >= H / 3 or leg >= min(L, W) / 4:
        raise ValueError("table 的桌面厚度或桌腿尺寸不合理")
    inset = leg / 2 + 0.03 * min(L, W)
    lx, lz = L / 2 - inset, W / 2 - inset
    return [
        {"op": "sketch", "id": s("legs_sk"), "on": "Top", "entities": [
            {"type": "rounded_rectangle", "center": [r2(sx * lx), r2(sz * lz)], "width": r2(leg), "height": r2(leg),
             "radius": r2(0.15 * leg)} for sx in (-1, 1) for sz in (-1, 1)]},
        {"op": "extrude", "id": s("legs"), "sketch": s("legs_sk"), "depth": r2(H - tt)},
        {"op": "plane", "id": s("top_p"), "base": "Top", "offset": r2(H - tt)},
        {"op": "sketch", "id": s("top_sk"), "on": s("top_p"), "entities": [
            {"type": "rounded_rectangle", "center": [0, 0], "width": r2(L), "height": r2(W),
             "radius": r2(0.04 * min(L, W))}]},
        {"op": "extrude", "id": s("top"), "sketch": s("top_sk"), "depth": r2(tt)},
        {"op": "fillet", "radius": r2(0.3 * tt), "edges": {"of_face": "top"}, "optional": True},
        {"op": "color", "color": col("color", "木"), "target": "part", "optional": True},
    ]
