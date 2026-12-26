# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【标准件与模板（基础件、齿轮/紧固件、减速机零件、整件物体）】减速机零件：柔轮、刚轮、波发生器、行星架、摆线轮、针齿壳、交叉滚子轴承
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def _reducer_template(name: str, p: dict, s) -> list[dict]:
    """V3.1 robot-joint reducer parts."""
    def get(k, default=None):
        v = p.get(k, default)
        if v is None:
            raise ValueError(f"{name} 需要参数 {k}")
        if not _num(v) or v <= 0:
            raise ValueError(f"{name}.{k} 必须是正数，收到 {v!r}")
        return float(v)

    def col(default):
        return _look_ops(p, default)
    r4 = lambda v: round(v, 4)  # noqa: E731

    if name == "flexspline":
        m, z = get("module"), p.get("teeth")
        g = gear_geometry(m, z, get("pressure_angle", 20))
        d = m * z
        wall = get("wall", max(0.012 * d, 0.3))
        L = get("cup_length", 0.8 * d)
        b = get("tooth_width", 0.15 * d)
        tb = get("bottom_thickness", 2 * wall + 0.5)
        r_body, r_in = g["rf"], g["rf"] - wall
        r_hub = get("hub_bore", 0.3 * d) / 2
        if not r_hub < r_in - 1:
            raise ValueError("杯底中心孔太大")
        if b >= L - tb:
            raise ValueError("齿宽必须小于杯长减杯底厚")
        ops = [{"op": "sketch", "id": s("cup_sk"), "on": "Front", "entities": [
            {"type": "polyline", "points": [[r4(r_hub), 0], [r4(r_body), 0], [r4(r_body), r4(L)], [r4(r_in), r4(L)],
                                            [r4(r_in), r4(tb)], [r4(r_hub), r4(tb)]]},
            {"type": "centerline", "from": [0, 0], "to": [0, r4(L)]}]},
            {"op": "revolve", "id": s("cup"), "sketch": s("cup_sk"), "angle": 360},
            {"op": "plane", "id": s("teeth_p"), "base": "Top", "offset": r4(L - b)},
            {"op": "sketch", "id": s("teeth_sk"), "on": s("teeth_p"), "entities": [
                {"type": "gear_profile", "module": m, "teeth": z, "pressure_angle": get("pressure_angle", 20),
                 "rotation": float(p.get("rotation", 0))},
                {"type": "circle", "center": [0, 0], "diameter": r4(2 * r_in)}]},
            {"op": "extrude", "id": s("teeth"), "sketch": s("teeth_sk"), "depth": r4(b)}]
        n = p.get("bolt_count", 8)
        if n:
            bd = get("bolt_diameter", max(2.5, round(0.06 * d, 1)))
            pcd = get("bolt_pcd", (2 * r_hub + 2 * r_in) / 2)
            if pcd / 2 + bd / 2 >= r_in - 0.5 or pcd / 2 - bd / 2 <= r_hub + 0.5:
                raise ValueError("杯底螺栓孔超出杯底范围，调整 bolt_pcd / bolt_diameter")
            ops += [{"op": "sketch", "id": s("bolt_sk"), "on": {"face": "bottom"}, "entities": [
                {"type": "circle_pattern", "center": [0, 0], "pcd": r4(pcd), "count": int(n), "diameter": bd}]},
                {"op": "cut", "id": s("bolts"), "sketch": s("bolt_sk"), "end": "through_all"}]
        return ops + col("浅灰")

    if name == "circular_spline":
        m, z = get("module"), p.get("teeth")
        b = get("face_width")
        g = gear_geometry(m, z, get("pressure_angle", 20), 0.0, 1.25, -0.25)
        od = get("outer_diameter", round(2 * g["ra"] + max(0.25 * m * z, 10), 1))
        if od <= 2 * g["ra"] + 2 * m:
            raise ValueError(f"外径太小，至少大于 {2 * g['ra'] + 2 * m:.2f}")
        ops = [{"op": "sketch", "id": s("cs_sk"), "on": "Top", "entities": [
            {"type": "circle", "center": [0, 0], "diameter": od},
            {"type": "gear_profile", "module": m, "teeth": z, "pressure_angle": get("pressure_angle", 20),
             "addendum": 1.25, "clearance": -0.25, "rotation": float(p.get("rotation", 0))}]},
            {"op": "extrude", "id": s("cs"), "sketch": s("cs_sk"), "depth": b}]
        n = p.get("bolt_count", 8)
        if n:
            bd = get("bolt_diameter", max(3.4, round(0.04 * od, 1)))
            pcd = get("bolt_pcd", (2 * g["ra"] + od) / 2)
            if pcd / 2 - bd / 2 <= g["ra"] + 0.5 or pcd / 2 + bd / 2 >= od / 2 - 0.5:
                raise ValueError("刚轮螺栓孔与齿圈或外圆干涉，调整 bolt_pcd / bolt_diameter / outer_diameter")
            ops += [{"op": "sketch", "id": s("bolt_sk"), "on": {"face": "top"}, "entities": [
                {"type": "circle_pattern", "center": [0, 0], "pcd": r4(pcd), "count": int(n), "diameter": bd}]},
                {"op": "cut", "id": s("bolts"), "sketch": s("bolt_sk"), "end": "through_all"}]
        return ops + col("深灰")

    if name == "wave_generator":
        if "major_axis" in p and "minor_axis" in p:
            A, B = get("major_axis"), get("minor_axis")
        else:
            r0, w0 = get("nominal_diameter") / 2, get("deformation")
            A, B = 2 * (r0 + w0), 2 * (r0 - w0)
        if A <= B:
            raise ValueError("长轴必须大于短轴")
        t = get("thickness")
        bore = p.get("bore")
        ents = [{"type": "ellipse", "center": [0, 0], "major": r4(A), "minor": r4(B)}]
        if bore:
            if bore >= B - 2:
                raise ValueError("凸轮内孔太大")
            ents.append({"type": "circle", "center": [0, 0], "diameter": float(bore)})
        ops = [{"op": "sketch", "id": s("cam_sk"), "on": "Top", "entities": ents},
               {"op": "extrude", "id": s("cam"), "sketch": s("cam_sk"), "depth": t}]
        if bore and p.get("keyway", True) and bore > 6:
            k = key_for_shaft(float(bore))
            ops += [{"op": "sketch", "id": s("key_sk"), "on": "Top", "entities": [
                {"type": "rectangle", "corner1": [-k["b"] / 2, 0], "corner2": [k["b"] / 2, r4(bore / 2 + k["t2"])]}]},
                {"op": "cut", "id": s("keyway"), "sketch": s("key_sk"), "end": "through_all_both"}]
        return ops + col("银")

    if name == "planet_carrier":
        a, n = get("center_distance"), int(p.get("planets", 3))
        hole = get("pin_hole_diameter")
        od = get("outer_diameter", round(2 * a + 2.2 * hole, 1))
        t = get("thickness")
        bore = get("center_bore", round(0.5 * (a - hole), 1))
        if a + hole / 2 >= od / 2 - 1 or bore / 2 >= a - hole / 2 - 1:
            raise ValueError("行星轴孔与外圆或中心孔干涉")
        ops = [{"op": "sketch", "id": s("plate_sk"), "on": "Top", "entities": [
            {"type": "circle", "center": [0, 0], "diameter": od}, {"type": "circle", "center": [0, 0], "diameter": bore}]},
            {"op": "extrude", "id": s("plate"), "sketch": s("plate_sk"), "depth": t}]
        if p.get("pin_length"):
            ops += [{"op": "sketch", "id": s("pins_sk"), "on": {"face": "top"}, "entities": [
                {"type": "circle_pattern", "center": [0, 0], "pcd": r4(2 * a), "count": n, "diameter": hole}]},
                {"op": "extrude", "id": s("pins"), "sketch": s("pins_sk"), "depth": get("pin_length")}]
        else:
            ops += [{"op": "sketch", "id": s("holes_sk"), "on": {"face": "top"}, "entities": [
                {"type": "circle_pattern", "center": [0, 0], "pcd": r4(2 * a), "count": n, "diameter": hole}]},
                {"op": "cut", "id": s("holes"), "sketch": s("holes_sk"), "end": "through_all"}]
        return ops + col("灰")

    if name == "cycloid_disc":
        N = p.get("pins")
        pcd, pin_d, e = get("pin_circle_diameter"), get("pin_diameter"), get("eccentricity")
        cycloid_check(N, pcd / 2, pin_d / 2, e)
        root = min(math.hypot(*q) for q in cycloid_points(N, pcd / 2, pin_d / 2, e, 20))
        t = get("thickness", max(0.06 * pcd, 4))
        bore = get("center_bore", round(0.35 * root, 2))
        ents = [{"type": "cycloid_profile", "pins": N, "pin_circle_diameter": pcd, "pin_diameter": pin_d,
                 "eccentricity": e, "rotation": float(p.get("rotation", 0))},
                {"type": "circle", "center": [0, 0], "diameter": bore}]
        oh = int(p.get("output_holes", 6 if N < 30 else 8))
        if oh:
            opcd = get("output_pcd", round(root * 0.9, 2))
            opin = get("output_pin_diameter", round(min(0.7 * (opcd / 2) * math.sin(math.pi / oh), 0.25 * root), 2))
            hd = opin + 2 * e
            if opcd / 2 + hd / 2 >= root - 1 or opcd / 2 - hd / 2 <= bore / 2 + 1:
                raise ValueError("输出销孔与齿根或中心孔干涉，调整 output_pcd / output_pin_diameter / center_bore")
            ents.append({"type": "circle_pattern", "center": [0, 0], "pcd": opcd, "count": oh, "diameter": r4(hd),
                         "start_angle": 0})
        return [{"op": "sketch", "id": s("disc_sk"), "on": "Top", "entities": ents},
                {"op": "extrude", "id": s("disc"), "sketch": s("disc_sk"), "depth": t}] + col("银")

    if name == "pin_housing":
        N = p.get("pins")
        pcd, pin_d = get("pin_circle_diameter"), get("pin_diameter")
        if not isinstance(N, int) or N < 6:
            raise ValueError("针齿数应为 ≥6 的整数")
        od = get("outer_diameter", round(pcd + max(0.3 * pcd, 24), 1))
        t = get("thickness")
        if od <= pcd + pin_d + 4:
            raise ValueError("针齿壳外径太小")
        return [{"op": "sketch", "id": s("ring_sk"), "on": "Top", "entities": [
            {"type": "circle", "center": [0, 0], "diameter": od}, {"type": "circle", "center": [0, 0], "diameter": pcd}]},
            {"op": "extrude", "id": s("ring"), "sketch": s("ring_sk"), "depth": t},
            {"op": "sketch", "id": s("groove_sk"), "on": {"face": "top"}, "entities": [
                {"type": "circle_pattern", "center": [0, 0], "pcd": pcd, "count": N, "diameter": pin_d}]},
            {"op": "cut", "id": s("grooves"), "sketch": s("groove_sk"), "end": "through_all", "allow_overlap": True}] + col("深灰")

    # crossed_roller_bearing (simplified: inner/outer ring + square roller ring)
    d, D, B = get("d"), get("D"), get("B")
    if D <= d + 6:
        raise ValueError("交叉滚子轴承外径必须比内径大 6 mm 以上")
    gap = (D - d) / 2
    ri, ro = d / 2 + 0.35 * gap, D / 2 - 0.35 * gap
    rr = (ro - ri) * 0.42
    rm = (ri + ro) / 2
    return [{"op": "sketch", "id": s("rings_sk"), "on": "Front", "entities": [
        {"type": "rectangle", "corner1": [r4(d / 2), 0], "corner2": [r4(ri), B]},
        {"type": "rectangle", "corner1": [r4(ro), 0], "corner2": [r4(D / 2), B]},
        {"type": "centerline", "from": [0, 0], "to": [0, B]}]},
        {"op": "revolve", "id": s("rings"), "sketch": s("rings_sk"), "angle": 360},
        {"op": "sketch", "id": s("roll_sk"), "on": "Front", "entities": [
            {"type": "rectangle", "center": [r4(rm), r4(B / 2)], "width": r4(rr), "height": r4(min(rr, 0.8 * B))},
            {"type": "centerline", "from": [0, 0], "to": [0, B]}]},
        {"op": "revolve", "id": s("rollers"), "sketch": s("roll_sk"), "angle": 360, "merge": False},
        {"op": "appearance", "name": "polished_steel", "target": "part", "optional": True},
        {"op": "appearance", "name": "chrome", "target": {"feature": s("rollers")}, "optional": True}]
