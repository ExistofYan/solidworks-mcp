# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【标准件与模板（基础件、齿轮/紧固件、减速机零件、整件物体）】齿轮、齿条、螺栓螺母垫圈、键、轴承
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def _industrial_template(name: str, p: dict, s) -> list[dict]:
    """V3 industrial templates: gears / fasteners / keys / bearings, sized from standard tables."""
    def get(k, default=None, positive=True):
        v = p.get(k, default)
        if v is None:
            raise ValueError(f"{name} 需要参数 {k}")
        if not _num(v) or (positive and v <= 0):
            raise ValueError(f"{name}.{k} 必须是{'正' if positive else ''}数，收到 {v!r}")
        return float(v)

    def color_ops(default):
        return _look_ops(p, default)
    r3 = lambda v: round(v, 4)  # noqa: E731

    if name in ("spur_gear", "helical_gear"):
        mn = get("module")
        z = p.get("teeth")
        b = get("face_width")
        alpha = get("pressure_angle", 20)
        xs = get("profile_shift", 0, positive=False)
        beta = get("helix_angle", 15) if name == "helical_gear" else 0.0
        if name == "helical_gear" and not 0 < beta < 45:
            raise ValueError("螺旋角应在 0°~45°")
        mt = mn / math.cos(beta * DEG)
        at = math.atan(math.tan(alpha * DEG) / math.cos(beta * DEG)) / DEG
        g = gear_geometry(mt, z, at, xs)
        prof = {"type": "gear_profile", "module": r3(mt), "teeth": z, "pressure_angle": r3(at), "profile_shift": xs}
        bore = p.get("bore")
        hub_d, hub_l = p.get("hub_diameter"), p.get("hub_length")
        ops: list[dict] = []
        prof["rotation"] = float(p.get("rotation", 0))
        if name == "spur_gear":
            ents = [prof] + ([{"type": "circle", "center": [0, 0], "diameter": float(bore)}] if bore else [])
            ops += [{"op": "sketch", "id": s("gear_sk"), "on": "Top", "entities": ents},
                    {"op": "extrude", "id": s("gear"), "sketch": s("gear_sk"), "depth": b}]
        else:
            twist = b * math.tan(beta * DEG) / g["r"] / DEG
            ops += [{"op": "plane", "id": s("top_p"), "base": "Top", "offset": b},
                    {"op": "sketch", "id": s("prof0"), "on": "Top", "entities": [prof]},
                    {"op": "sketch", "id": s("prof1"), "on": s("top_p"),
                     "entities": [dict(prof, rotation=r3(twist if p.get("hand", "right") == "right" else -twist))]},
                    {"op": "loft", "id": s("gear"), "profiles": [s("prof0"), s("prof1")]}]
            if bore:
                ops += [{"op": "sketch", "id": s("bore_sk"), "on": "Top",
                         "entities": [{"type": "circle", "center": [0, 0], "diameter": float(bore)}]},
                        {"op": "cut", "id": s("bore"), "sketch": s("bore_sk"), "end": "through_all_both"}]
        if bore:
            bore = float(bore)
            if bore >= 2 * g["rf"] - 2 * mn:
                raise ValueError(f"内孔 {bore} 太大，齿根圆直径只有 {2 * g['rf']:.2f}")
        if hub_d and hub_l:
            if not bore or not (bore < float(hub_d) < 2 * g["rf"]):
                raise ValueError("轮毂直径需满足 内孔 < 轮毂 < 齿根圆直径，且必须给出 bore")
            ops += [{"op": "sketch", "id": s("hub_sk"), "on": {"face": "top"},
                     "entities": [{"type": "circle", "center": [0, 0], "diameter": float(hub_d)},
                                  {"type": "circle", "center": [0, 0], "diameter": bore}]},
                    {"op": "extrude", "id": s("hub"), "sketch": s("hub_sk"), "depth": float(hub_l)}]
        if bore and p.get("keyway", True) and bore > 6:
            k = key_for_shaft(bore)
            top = bore / 2 + k["t2"]
            if top >= g["rf"] - 0.5 * mn:
                raise ValueError("键槽太深，会切穿齿根；请减小内孔或取消 keyway")
            ops += [{"op": "sketch", "id": s("key_sk"), "on": "Top", "entities": [
                {"type": "rectangle", "corner1": [-k["b"] / 2, 0], "corner2": [k["b"] / 2, r3(top)]}]},
                {"op": "cut", "id": s("keyway"), "sketch": s("key_sk"), "end": "through_all_both"}]
        ch = p.get("chamfer", True)                          # [V3.15] 可以写倒角大小；0 或 false 不倒
        if ch:
            ops.append({"op": "chamfer", "distance": r3(min(0.5 * mn, 1.0)) if ch is True else get("chamfer"),
                        "edges": [{"of_face": "top", "type": "circle"}, {"of_face": "bottom", "type": "circle"}],
                        "optional": True})
        return ops + color_ops("银")

    if name == "internal_gear":
        m = get("module")
        z = p.get("teeth")
        b = get("face_width")
        alpha = get("pressure_angle", 20)
        g = gear_geometry(m, z, alpha, 0.0, 1.25, -0.25)
        od = get("outer_diameter", round(2 * (g["ra"] + max(3 * m, 5)), 1))
        if od <= 2 * g["ra"] + 2 * m:
            raise ValueError(f"外径太小，至少要大于 {2 * g['ra'] + 2 * m:.1f}")
        return [{"op": "sketch", "id": s("ring_sk"), "on": "Top", "entities": [
            {"type": "circle", "center": [0, 0], "diameter": od},
            {"type": "gear_profile", "module": m, "teeth": z, "pressure_angle": alpha,
             "addendum": 1.25, "clearance": -0.25, "rotation": float(p.get("rotation", 0))}]},
            {"op": "extrude", "id": s("ring"), "sketch": s("ring_sk"), "depth": b}] + color_ops("银")

    if name == "gear_rack":
        m = get("module")
        L = get("length")
        b = get("face_width")
        H = get("height", round(2.25 * m + max(2 * m, 8), 2))
        return [{"op": "sketch", "id": s("rack_sk"), "on": "Front", "entities": [
            {"type": "rack_profile", "module": m, "length": L, "height": H,
             "pressure_angle": get("pressure_angle", 20), "origin": [r3(-L / 2), 0]}]},
            {"op": "extrude", "id": s("rack"), "sketch": s("rack_sk"), "end": "midplane", "depth": b}] + color_ops("银")

    if name in ("hex_bolt", "hex_nut", "flat_washer"):
        d = thread_size(p.get("size", "M12"))
        P, sf, k, mh, d1, d2, h = FASTENERS[d]
        if name == "hex_bolt":
            L = get("length", 4 * d)
            mode = screw_thread_mode(p.get("thread"))       # [V3.7] 默认带牙；ring 和螺杆一次旋转成形
            lt = min(float(p.get("thread_length") or (2 * d + 6 if L <= 125 else 2 * d + 12 if L <= 200 else 2 * d + 25)), L - 0.8 * P)
            if mode == "ring":
                n = max(int(lt / P + 1e-6), 1)
                prof = thread_zigzag(d / 2, P, 0, n * P) + [(d / 2, n * P + 0.4 * P), (d / 2, L), (0, L), (0, 0)]
                shank = rev_ops(s("shank"), prof)
            else:
                shank = rev_ops(s("shank"), [(0, 0), (d / 2, 0, r3(0.6 * P)), (d / 2, L), (0, L)])
            ops = shank + [
                {"op": "sketch", "id": s("head_sk"), "on": {"face": "top"},
                 "entities": [{"type": "polygon", "center": [0, 0], "sides": 6, "across_flats": sf}]},
                {"op": "extrude", "id": s("head"), "sketch": s("head_sk"), "depth": k},
                {"op": "chamfer", "distance": r3(0.1 * k), "edges": {"of_face": "top", "type": "line"}, "optional": True}]
            if mode == "helix":
                ops.append({"op": "thread_helix", "id": s("thread"), "diameter": float(d), "pitch": P, "y0": 0, "length": r3(lt)})
            elif mode == "cosmetic":
                ops.append({"op": "thread", "id": s("thread"), "size": thread_label(d, P), "mode": "cosmetic", "external": True, "axis": "Y",
                            "points": [[0, 0]], "at": 0, "depth": r3(lt), "optional": True})
            return ops + color_ops("银")
        if name == "hex_nut":
            minor, mode = d - 1.0825 * P, screw_thread_mode(p.get("thread"))
            n = max(int((mh - 0.3 * P) / P), 1)
            ops = [{"op": "sketch", "id": s("nut_sk"), "on": "Top", "entities": [
                {"type": "polygon", "center": [0, 0], "sides": 6, "across_flats": sf},
                {"type": "circle", "center": [0, 0], "diameter": r3(minor)}]},
                {"op": "extrude", "id": s("nut"), "sketch": s("nut_sk"), "depth": mh},
                {"op": "chamfer", "distance": r3(0.08 * mh), "edges": [{"of_face": "top", "type": "line"},
                                                                     {"of_face": "bottom", "type": "line"}], "optional": True}]
            if mode == "ring":
                ops += ring_cut_ops(s("thread"), d, P, (mh - n * P) / 2, n)
            elif mode == "helix":
                ops.append({"op": "thread_helix", "id": s("thread"), "internal": True, "diameter": float(d), "pitch": P, "drill": r3(minor),
                            "y0": -P, "length": mh + P})
            elif mode == "cosmetic":
                ops.append({"op": "thread", "id": s("thread"), "size": thread_label(d, P), "mode": "cosmetic", "external": False, "axis": "Y",
                            "points": [[0, 0]], "at": 0, "through": True, "optional": True})
            return ops + color_ops("银")
        return [{"op": "sketch", "id": s("washer_sk"), "on": "Top", "entities": [
            {"type": "circle", "center": [0, 0], "diameter": d2}, {"type": "circle", "center": [0, 0], "diameter": d1}]},
            {"op": "extrude", "id": s("washer"), "sketch": s("washer_sk"), "depth": h}] + color_ops("银")

    if name == "flat_key":
        if "shaft_diameter" in p:
            k = key_for_shaft(get("shaft_diameter"))
            b, h = k["b"], k["h"]
        else:
            b, h = get("width"), get("height")
        L = get("length")
        if L <= b:
            raise ValueError("键长必须大于键宽")
        return [{"op": "sketch", "id": s("key_sk"), "on": "Top", "entities": [
            {"type": "slot", "start": [r3(-(L - b) / 2), 0], "end": [r3((L - b) / 2), 0], "width": b}]},
            {"op": "extrude", "id": s("key"), "sketch": s("key_sk"), "depth": h},
            {"op": "chamfer", "distance": r3(min(0.4, 0.05 * h)), "edges": "all", "optional": True}] + color_ops("银")

    # ball_bearing
    if "code" in p:
        code = str(p["code"]).strip()
        if code not in BEARINGS:
            raise ValueError(f"暂无轴承 {code} 的数据，可用 {', '.join(BEARINGS)}")
        d, D, B = BEARINGS[code]
    else:
        d, D, B = get("d"), get("D"), get("B")
        if D <= d:
            raise ValueError("轴承外径 D 必须大于内径 d")
    gap = (D - d) / 2
    ri, ro = d / 2 + 0.25 * gap, D / 2 - 0.25 * gap
    rp, dw = (d + D) / 4, 0.46 * gap
    ch = r3(min(0.6, 0.05 * gap))
    return [
        {"op": "sketch", "id": s("rings_sk"), "on": "Front", "entities": [
            {"type": "rectangle", "corner1": [r3(d / 2), 0], "corner2": [r3(ri), B]},
            {"type": "rectangle", "corner1": [r3(ro), 0], "corner2": [r3(D / 2), B]},
            {"type": "centerline", "from": [0, 0], "to": [0, B]}]},
        {"op": "revolve", "id": s("rings"), "sketch": s("rings_sk"), "angle": 360},
        {"op": "chamfer", "distance": ch, "edges": {"type": "circle"}, "optional": True},
        {"op": "sketch", "id": s("balls_sk"), "on": "Front", "entities": [
            {"type": "circle", "center": [r3(rp), r3(B / 2)], "diameter": r3(dw)},
            {"type": "centerline", "from": [0, 0], "to": [0, B]}]},
        {"op": "revolve", "id": s("balls"), "sketch": s("balls_sk"), "angle": 360, "merge": False},
        {"op": "appearance", "name": "polished_steel", "target": "part", "optional": True},
        {"op": "appearance", "name": "chrome", "target": {"feature": s("balls")}, "optional": True},
    ]
