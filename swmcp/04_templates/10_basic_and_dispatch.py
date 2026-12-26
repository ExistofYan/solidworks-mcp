# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【标准件与模板（基础件、齿轮/紧固件、减速机零件、整件物体）】模板列表、外观默认、基础件与总分发 expand_template
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Standard part templates -> plain recipe ops (pure functions, unit tested)
# --------------------------------------------------------------------------
TEMPLATE_NAMES = ["box", "cylinder", "tube", "plate_with_holes", "flange",
                  "stepped_shaft", "l_bracket", "hex_prism", "toy_car", "mug", "table",
                  "spur_gear", "helical_gear", "internal_gear", "gear_rack",
                  "hex_bolt", "hex_nut", "flat_washer", "flat_key", "ball_bearing"]
V3_TEMPLATES = {"spur_gear", "helical_gear", "internal_gear", "gear_rack", "hex_bolt", "hex_nut", "flat_washer",
                "flat_key", "ball_bearing"}
REDUCER_TEMPLATES = {"flexspline", "circular_spline", "wave_generator", "planet_carrier", "cycloid_disc",
                     "pin_housing", "crossed_roller_bearing"}
TEMPLATE_NAMES += sorted(REDUCER_TEMPLATES)


def _look_ops(p: dict, default) -> list[dict]:
    """Template finish: explicit appearance > explicit colour > metal default → realistic appearance from material."""
    if p.get("appearance"):
        a = p["appearance"]
        spec = a if isinstance(a, dict) else {"name": a}
        return [{"op": "appearance", "target": "part", "optional": True, **spec}]
    if p.get("color") is not None or default not in ("银", "silver"):
        c = p.get("color", default)
        parse_color(c)
        return [{"op": "color", "color": c, "target": "part", "optional": True}]
    return [{"op": "appearance", "name": "auto", "fallback": "satin_steel", "target": "part", "optional": True}]


def expand_template(name: str, p: dict, prefix: str = "") -> list[dict]:
    def need(k):
        return _posnum(p, k, f"{name}.{k}")

    def opt(k):
        v = p.get(k)
        if v is None or v == 0:
            return None
        if not _num(v) or v < 0:
            raise ValueError(f"{name}.{k} 必须是非负数")
        return float(v)

    s = lambda x: f"{prefix}{x}"  # noqa: E731
    if name == "box":
        L, W, H = need("length"), need("width"), need("height")
        ops = [{"op": "sketch", "id": s("base"), "on": "Top",
                "entities": [{"type": "rectangle", "center": [0, 0], "width": L, "height": W}]},
               {"op": "extrude", "id": s("body"), "sketch": s("base"), "depth": H}]
        f = opt("fillet")
        if f:
            if f >= min(L, W, H) / 2:
                raise ValueError("box.fillet 必须小于最短边的一半")
            ops.append({"op": "fillet", "radius": f, "edges": "all"})
        return ops
    if name == "cylinder":
        if "diameter" in p:
            D = need("diameter")
        elif "radius" in p:
            D = need("radius") * 2
        elif "length" in p and "width" in p:
            D, W2 = need("length"), need("width")
            if abs(D - W2) > 1e-6:
                raise ValueError("cylinder 的 length 必须等于 width（或直接给 diameter）")
        else:
            raise ValueError("cylinder 需要 diameter")
        H = need("height")
        return [{"op": "sketch", "id": s("base"), "on": "Top",
                 "entities": [{"type": "circle", "center": [0, 0], "diameter": D}]},
                {"op": "extrude", "id": s("body"), "sketch": s("base"), "depth": H}]
    if name == "tube":
        Do, Di, H = need("outer_diameter"), need("inner_diameter"), need("height")
        if Di >= Do:
            raise ValueError("tube.inner_diameter 必须小于 outer_diameter")
        return [{"op": "sketch", "id": s("base"), "on": "Top",
                 "entities": [{"type": "circle", "center": [0, 0], "diameter": Do},
                              {"type": "circle", "center": [0, 0], "diameter": Di}]},
                {"op": "extrude", "id": s("body"), "sketch": s("base"), "depth": H}]
    if name == "plate_with_holes":
        th = p.get("thread")                                # [V3.7] 写 "M6" 就是四个 M6 螺纹孔
        L, W, T, hd = need("length"), need("width"), need("thickness"), tap_drill(*thread_spec(th)) if th else need("hole_diameter")
        if "holes" in p:
            holes = [_pt(h, "holes[]", False) for h in p["holes"]]
        else:
            m = float(p.get("hole_margin", 10))
            if m <= hd / 2:
                raise ValueError("hole_margin 必须大于孔半径")
            holes = [(sx * (L / 2 - m), sz * (W / 2 - m)) for sx in (-1, 1) for sz in (-1, 1)]
        for h in holes:
            if abs(h[0]) + hd / 2 >= L / 2 or abs(h[1]) + hd / 2 >= W / 2:
                raise ValueError(f"孔 {list(h)} 超出板边")
        ops = [{"op": "sketch", "id": s("base"), "on": "Top",
                "entities": [{"type": "rectangle", "center": [0, 0], "width": L, "height": W}]},
               {"op": "extrude", "id": s("body"), "sketch": s("base"), "depth": T}]
        cr = opt("corner_radius")
        if cr:
            if cr >= min(L, W) / 2:
                raise ValueError("corner_radius 过大")
            ops.append({"op": "fillet", "radius": cr, "edges": {"type": "line", "parallel": "Y"}})
        if holes:
            ops += [{"op": "sketch", "id": s("holes"), "on": {"face": "top"},
                     "entities": [{"type": "circle", "center": list(h), "diameter": hd} for h in holes]},
                    {"op": "cut", "id": s("holes_cut"), "sketch": s("holes"), "end": "through_all", **({"thread": th} if th else {})}]
        return ops
    if name == "flange":
        D, T, bore = need("outer_diameter"), need("thickness"), need("bore_diameter")
        th = p.get("thread")                                # [V3.7] 写 "M10" 就是一圈 M10 螺纹孔；不写是螺栓通孔
        pcd, n, bd = need("pcd"), p.get("bolt_count"), tap_drill(*thread_spec(th)) if th else need("bolt_diameter")
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ValueError("flange.bolt_count 必须是 ≥1 的整数")
        if not (bore < pcd - bd and pcd + bd < D):
            raise ValueError("尺寸不协调：需满足 内孔 < PCD − 螺栓孔径 且 PCD + 螺栓孔径 < 外径")
        ops = [{"op": "sketch", "id": s("base"), "on": "Top",
                "entities": [{"type": "circle", "center": [0, 0], "diameter": D},
                             {"type": "circle", "center": [0, 0], "diameter": bore}]},
               {"op": "extrude", "id": s("disk"), "sketch": s("base"), "depth": T},
               {"op": "sketch", "id": s("bolts"), "on": {"face": "top"},
                "entities": [{"type": "circle_pattern", "center": [0, 0], "pcd": pcd, "count": n,
                              "diameter": bd, "start_angle": float(p.get("start_angle", 0))}]},
               {"op": "cut", "id": s("bolt_holes"), "sketch": s("bolts"), "end": "through_all", **({"thread": th} if th else {})}]
        hub_d, hub_h = opt("hub_diameter"), opt("hub_height")
        if hub_d and hub_h:
            if not (bore < hub_d < pcd - bd):
                raise ValueError("凸台直径需满足 内孔 < 凸台 < PCD − 螺栓孔径")
            ops += [{"op": "sketch", "id": s("hub_sk"), "on": {"face": "top"},
                     "entities": [{"type": "circle", "center": [0, 0], "diameter": hub_d},
                                  {"type": "circle", "center": [0, 0], "diameter": bore}]},
                    {"op": "extrude", "id": s("hub"), "sketch": s("hub_sk"), "depth": hub_h}]
        return ops
    if name == "stepped_shaft":
        segs = p.get("segments")
        if not isinstance(segs, list) or not segs:
            raise ValueError("stepped_shaft.segments 需要 [{diameter, length}, ...]")
        pts, x = [(0.0, 0.0)], 0.0
        rmin = float("inf")
        for k, sg in enumerate(segs):
            if not isinstance(sg, dict):
                raise ValueError(f"segments[{k}] 必须是对象")
            r = _posnum(sg, "diameter", f"segments[{k}].diameter") / 2
            ln = _posnum(sg, "length", f"segments[{k}].length")
            rmin = min(rmin, r)
            pts += [(x, r), (x + ln, r)]
            x += ln
        pts.append((x, 0.0))
        clean = []  # drop duplicate points and collinear middle points
        for q in pts:
            if clean and q == clean[-1]:
                continue
            if len(clean) >= 2:
                a, b = clean[-2], clean[-1]
                if abs((b[0] - a[0]) * (q[1] - b[1]) - (b[1] - a[1]) * (q[0] - b[0])) < 1e-12:
                    clean[-1] = q
                    continue
            clean.append(q)
        ops = [{"op": "sketch", "id": s("profile"), "on": "Front",
                "entities": [{"type": "polyline", "points": [list(q) for q in clean], "closed": True},
                             {"type": "centerline", "from": [0, 0], "to": [x, 0]}]},
               {"op": "revolve", "id": s("shaft"), "sketch": s("profile"), "angle": 360}]
        c = opt("chamfer")
        if c:
            r_first = segs[0]["diameter"] / 2
            r_last = segs[-1]["diameter"] / 2
            if c >= min(r_first, r_last):
                raise ValueError("chamfer 必须小于端部半径")
            ops += [{"op": "chamfer", "distance": c, "edges": {"of_face": "left", "type": "circle"}},
                    {"op": "chamfer", "distance": c, "edges": {"of_face": "right", "type": "circle"}}]
        return ops
    if name == "l_bracket":
        L, H, W, t = need("length"), need("height"), need("width"), need("thickness")
        if t >= min(L, H):
            raise ValueError("l_bracket.thickness 必须小于两边长度")
        return [{"op": "sketch", "id": s("profile"), "on": "Front",
                 "entities": [{"type": "polyline", "closed": True,
                               "points": [[0, 0], [L, 0], [L, t], [t, t], [t, H], [0, H]]}]},
                {"op": "extrude", "id": s("body"), "sketch": s("profile"), "depth": W}]
    if name == "hex_prism":
        af, H = need("across_flats"), need("height")
        ents = [{"type": "polygon", "center": [0, 0], "sides": 6, "across_flats": af}]
        bore = opt("bore_diameter")
        if bore:
            if bore >= af:
                raise ValueError("bore_diameter 必须小于 across_flats")
            ents.append({"type": "circle", "center": [0, 0], "diameter": bore})
        return [{"op": "sketch", "id": s("base"), "on": "Top", "entities": ents},
                {"op": "extrude", "id": s("body"), "sketch": s("base"), "depth": H}]
    if name in ("toy_car", "mug", "table"):
        return _object_template(name, p, s)
    if name in V3_TEMPLATES:
        return _industrial_template(name, p, s)
    if name in REDUCER_TEMPLATES:
        return _reducer_template(name, p, s)
    if name in TEMPLATE_PLUGINS:  # [插件钩子]
        return TEMPLATE_PLUGINS[name](p, s)  # [插件钩子]
    raise ValueError(f"未知模板 {name!r}，可用：{', '.join(TEMPLATE_NAMES)}")
