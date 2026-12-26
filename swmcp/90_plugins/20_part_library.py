# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.4 机械零件模板库】参数化回转件 + 标准件（螺钉、轴承、油封、挡圈、隔套）+ 库文件复用
#
# 思路：一个零件尽量只用 1~3 个特征。回转件把台阶、倒角、螺纹环槽都写进同一个旋转截面，
# 比“拉伸 + 多次倒角”快，也不会因为倒角选边失败而中断。所有零件轴线 = Y 轴，安装端面在 Y=0。

def chamfered(points) -> list:
    """[(r, y) 或 (r, y, c), …] → 带倒角的多边形点；c 为该角的倒角距离（沿两条边各量 c）。"""
    n, out = len(points), []
    for i, p in enumerate(points):
        c = p[2] if len(p) > 2 else 0
        if not c:
            out.append([round(p[0], 5), round(p[1], 5)])
            continue
        for q in (points[i - 1], points[(i + 1) % n]):
            L = math.hypot(q[0] - p[0], q[1] - p[1])
            if L <= c:
                raise ValueError(f"倒角 {c} 大于边长 {L:.3f}（点 {p[:2]}）")
            out.append([round(p[0] + (q[0] - p[0]) * c / L, 5), round(p[1] + (q[1] - p[1]) * c / L, 5)])
    return out


def check_profile(name: str, pts) -> None:
    """[V3.14] 旋转截面不能自己和自己相交，否则 SolidWorks 只会报“重建失败 错误 1”。这里先查出来并说清楚在哪。"""
    P = [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-6]
    n = len(P)

    def side(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-9 else 1 if v > 0 else -1

    def on(a, b, c):
        return side(a, b, c) == 0 and min(a[0], b[0]) - 1e-9 <= c[0] <= max(a[0], b[0]) + 1e-9 and min(a[1], b[1]) - 1e-9 <= c[1] <= max(a[1], b[1]) + 1e-9
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        for j in range(i + 1, n):
            c, d = P[j], P[(j + 1) % n]
            near = j == i + 1 or (i == 0 and j == n - 1)
            if near:
                q, far = (b, d) if j == i + 1 else (a, c)
                o = a if j == i + 1 else b
                bad = side(o, q, far) == 0 and (o[0] - q[0]) * (far[0] - q[0]) + (o[1] - q[1]) * (far[1] - q[1]) > 0      # 折回来压在同一条线上
            else:
                bad = (side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0) or on(a, b, c) or on(a, b, d) or on(c, d, a) or on(c, d, b)
            if bad:
                raise ValueError(f"{name} 的截面自相交：({a[0]:.2f},{a[1]:.2f})→({b[0]:.2f},{b[1]:.2f}) 和 ({c[0]:.2f},{c[1]:.2f})→({d[0]:.2f},{d[1]:.2f})（半径,高度）。相关的直径、台阶或倒角互相冲突")


def rev_ops(oid: str, points, merge: bool = True) -> list[dict]:
    """闭合截面绕 Y 轴旋转一周。"""
    pts = chamfered(points)
    if min(q[0] for q in pts) < -1e-9:
        raise ValueError("旋转截面不能越过轴线")
    check_profile(oid, pts)
    ys = [q[1] for q in pts]
    op = {"op": "revolve", "id": oid, "sketch": oid + "_截面", "angle": 360}
    if not merge:
        op["merge"] = False
    return [{"op": "sketch", "id": oid + "_截面", "on": "Front", "entities": [
        {"type": "polyline", "closed": True, "points": pts},
        {"type": "centerline", "from": [0, min(ys)], "to": [0, max(ys)]}]}, op]


def hole_ops(oid: str, **kw) -> list[dict]:
    return [{"op": "template", "name": "hole_pattern", "id": oid, **kw}]


def datum_ops(extra: dict | None = None) -> list[dict]:
    """每个零件都带的装配基准：主轴线、原点坐标系，以及命名的安装面基准（距 Y=0 的高度）。"""
    ops = [{"op": "axis", "id": "主轴线", "planes": ["Front", "Right"], "optional": True},
           {"op": "coordsys", "id": "原点坐标系", "optional": True}]
    for name, y in (extra or {}).items():
        if abs(y) > 1e-9:
            ops.append({"op": "plane", "id": name, "base": "Top", "offset": round(y, 5)})
    return ops


def thread_zigzag(r, pitch, y0, y1) -> list:
    """环槽外观螺纹的外轮廓点（从 y0 到 y1）。牙顶留 P/8 平台，牙深 0.6134P。看起来是螺纹，但没有螺旋升角。"""
    h, n = 0.6134 * pitch, int((y1 - y0) / pitch + 1e-6)
    pts = [(r - h, y0)]
    for i in range(n):
        a = y0 + i * pitch
        pts += [(r, a + 0.4375 * pitch), (r, a + 0.5625 * pitch), (r - h, a + pitch)]
    return pts


@template("socket_screw")
def _tpl_socket_screw(p, s):
    """内六角圆柱头螺钉（GB/T 70.1）：size, length, thread=ring|helix|cosmetic|none。
    Y=0 是头下支承面，螺杆朝 −Y，头朝 +Y。默认 ring：一次旋转成形，外观有牙，速度最快。"""
    d = screw_size(p.get("size"))
    P, dk, k, sw, t = SOCKET_SCREWS[d][:5]
    L = _posnum(p, "length")
    mode = screw_thread_mode(p.get("thread"))
    r = d / 2
    lt = min(L - 0.5 * P, 2 * d + 12)                      # 螺纹长度 b≈2d+12，短螺钉为全螺纹
    if mode == "ring":
        lt = int(lt / P) * P
        shank = [(0, -L)] + thread_zigzag(r, P, -L, -L + lt) + [(r, -L + lt + 0.4 * P)]
    else:
        shank = [(0, -L), (r, -L, round(0.6 * P, 3))]
    ops = rev_ops(s("本体"), shank + [(r, 0), (dk / 2, 0), (dk / 2, k, round(0.08 * d, 3)), (0, k)])
    ops += [{"op": "plane", "id": s("头顶面"), "base": "Top", "offset": k},
            {"op": "sketch", "id": s("六角草图"), "on": s("头顶面"), "entities": [
                {"type": "polygon", "center": [0, 0], "sides": 6, "across_flats": sw}]},
            {"op": "cut", "id": s("内六角"), "sketch": s("六角草图"), "depth": t}]
    if mode == "helix":
        ops.append({"op": "thread_helix", "diameter": float(d), "pitch": P, "y0": -L, "length": lt})
    elif mode == "cosmetic":
        ops.append({"op": "thread", "size": f"M{d:g}", "mode": "cosmetic", "external": True, "axis": "Y", "points": [[0, 0]], "at": -L,
                    "depth": lt, "optional": True})
    return ops + _look_ops(p, "深灰")


@template("ball_bearing_real")
def _tpl_ball_bearing_real(p, s):
    """深沟球轴承，带沟道和真实钢球：code（如 6002）或 d/D/B。底面 Y=0。"""
    if "code" in p:
        code = str(p["code"]).strip()
        if code not in BEARINGS:
            raise ValueError(f"暂无轴承 {code} 的数据，可用 {', '.join(BEARINGS)}")
        d, D, B = BEARINGS[code]
    else:
        d, D, B = _posnum(p, "d"), _posnum(p, "D"), _posnum(p, "B")
    H = (D - d) / 2
    if H <= 2:
        raise ValueError("轴承内外径差太小")
    dw = round(0.6 * H, 3)
    rm, yc = (d + D) / 4, B / 2
    ri, ro = d / 2 + 0.3 * H, D / 2 - 0.3 * H               # 挡边直径
    rg = 0.52 * dw                                          # 沟道曲率半径
    c = round(min(0.6, 0.06 * H), 3)
    if p.get("solid"):                                      # [V3.15] 一整块实体
        return rev_ops(s("整体"), [(d / 2, 0, c), (D / 2, 0, c), (D / 2, B, c), (d / 2, B, c)]) + _look_ops(p, "银")

    def ring(oid, r_out, r_edge, sign):
        """sign=+1 内圈（沟道朝外），−1 外圈。沟道是圆弧。"""
        cx = rm + sign * (rg - dw / 2 - 0.005)              # 沟底与钢球留 0.005 间隙
        w = math.sqrt(rg ** 2 - (r_edge - cx) ** 2)
        body = chamfered([(r_edge, 0), (r_out, 0, c), (r_out, B, c), (r_edge, B)])
        pts = [[r_edge, yc - w]] + body + [[r_edge, yc + w]]
        return [{"op": "sketch", "id": oid + "_截面", "on": "Front", "entities": [
            {"type": "polyline", "closed": False, "points": [[round(a, 5), round(b, 5)] for a, b in pts]},
            {"type": "arc", "start": [round(r_edge, 5), round(yc - w, 5)], "end": [round(r_edge, 5), round(yc + w, 5)],
             "mid": [round(cx - sign * rg, 5), yc]},
            {"type": "centerline", "from": [0, 0], "to": [0, B]}]},
            {"op": "revolve", "id": oid, "sketch": oid + "_截面", "angle": 360, "merge": False}]
    n = int(p.get("balls") or max(7, min(14, int(math.pi * 2 * rm / (1.45 * dw)))))
    return (ring(s("内圈"), d / 2, ri, 1) + ring(s("外圈"), D / 2, ro, -1)
            + [{"op": "balls", "id": s("钢球"), "y": yc, "diameter": dw, "pcd": 2 * rm, "count": n},
               {"op": "appearance", "name": "polished_steel", "target": "part", "optional": True}])


# 交叉滚子轴承公开样本尺寸：型号 → (d, D, 滚子节圆 dp, B)。来源：THK 样本 A18-24（tech.thk.com en_a18_022.pdf）
CROSSED_ROLLER = {
    "RB2008": (20, 36, 27, 8), "RB2508": (25, 41, 32, 8), "RB3010": (30, 55, 41.5, 10), "RB3510": (35, 60, 46.5, 10),
    "RB4010": (40, 65, 51.5, 10), "RB4510": (45, 70, 56.5, 10), "RB5013": (50, 80, 64, 13), "RB6013": (60, 90, 74, 13),
    "RB7013": (70, 100, 84, 13), "RB8016": (80, 120, 98, 16), "RB9016": (90, 130, 108, 16),
    "RB10020": (100, 150, 123, 20), "RB11020": (110, 160, 133, 20), "RB12025": (120, 180, 148.7, 25)}


def crossed_roller_geometry(d, D, dp, B, roller=None) -> dict:
    """内部结构（滚子直径、数量、V 形滚道）样本不公布，这里按截面比例推算。"""
    H = (D - d) / 2
    a = round(min(0.38 * H, 0.52 * B, 1.2 * (dp - d) / 2 * 0.7, 1.2 * (D - dp) / 2 * 0.7), 2)
    if roller:                                              # [V3.14] 滚子直径由样本给定
        q = roller / math.sqrt(2) + 0.02
        if q > min((dp - d) / 2, (D - dp) / 2) - 0.8 or q > B / 2 - 0.4:
            raise ValueError(f"滚子直径 {roller:g} 太大：滚道会切穿套圈（套圈径向 {min(dp - d, D - dp) / 2:.1f}，宽 {B:g}）")
        a = float(roller)
    n = int(math.pi * dp / (1.22 * a))
    n -= (n - 2) % 4
    g = round(max(0.04 * H, 0.25), 3)
    q = a / math.sqrt(2) + 0.02
    bow = (a / 2) ** 2 / dp                                  # 平端面在圆锥滚道上的弓高
    return {"roller": a, "roller_length": round(a - 2 * bow - 0.04, 3), "count": n, "gap": g, "q": q,
            "inner_ring_od": round(dp - 2 * g, 3), "outer_ring_id": round(dp + 2 * g, 3)}


@template("crossed_roller_real")
def _tpl_crossed_roller_real(p, s):
    """交叉滚子轴承，带 V 形滚道和 ±45° 交替的真实滚子：code（如 RB5013）或 d/D/dp/B。底面 Y=0。"""
    if "code" in p:
        code = str(p["code"]).strip().upper()
        if code not in CROSSED_ROLLER:
            raise ValueError(f"暂无 {code} 的数据，可用 {', '.join(CROSSED_ROLLER)}")
        d, D, dp, B = CROSSED_ROLLER[code]
    else:
        d, D, B = _posnum(p, "d"), _posnum(p, "D"), _posnum(p, "B")
        dp = float(p.get("dp") or (d + D) / 2)
    g = crossed_roller_geometry(d, D, dp, B, p.get("roller"))
    rm, yc, q, gp = dp / 2, B / 2, g["q"], g["gap"]
    c = round(min(0.6, 0.04 * (D - d) / 2), 3)
    if p.get("solid"):                                      # [V3.15] 一整块实体
        return rev_ops(s("整体"), [(d / 2, 0, c), (D / 2, 0, c), (D / 2, B, c), (d / 2, B, c)]) + _look_ops(p, "银")

    def ring(oid, r_out, sg):
        re = rm - sg * gp
        return rev_ops(oid, [(re, 0), (r_out, 0, c), (r_out, B, c), (re, B), (re, yc + q - gp), (rm - sg * q, yc),
                             (re, yc - q + gp)], merge=False)
    return ring(s("内圈"), d / 2, 1) + ring(s("外圈"), D / 2, -1) + [
        {"op": "crossed_rollers", "id": s("滚子"), "y": yc, "pcd": float(dp), "count": g["count"],
         "diameter": g["roller"], "length": g["roller_length"]},
        {"op": "appearance", "name": "polished_steel", "target": "part", "optional": True}]


# 旋转轴唇形密封圈常用规格：轴径 → (外径, 宽)。常见规格，选型以供应商样本为准
OIL_SEALS = {8: (22, 7), 10: (22, 7), 12: (24, 7), 15: (26, 7), 17: (30, 7), 20: (35, 7), 25: (40, 7), 30: (47, 7)}
# 轴用弹性挡圈（DIN 471，与 GB/T 894 尺寸系列相同）：轴径 → (厚 s, 沟槽直径 d2, 沟槽宽 m, 径向宽 b)
CIRCLIPS = {8: (0.8, 7.6, 0.9, 1.5), 10: (1.0, 9.6, 1.1, 1.8), 12: (1.0, 11.5, 1.1, 1.8), 15: (1.0, 14.3, 1.1, 2.2),
            17: (1.0, 16.2, 1.1, 2.3), 20: (1.2, 19.0, 1.3, 2.6), 25: (1.2, 23.9, 1.3, 3.0), 30: (1.5, 28.6, 1.6, 3.5),
            35: (1.5, 33.0, 1.6, 3.9), 40: (1.75, 37.5, 1.85, 4.4)}


@template("oil_seal")
def _tpl_oil_seal(p, s):
    """骨架油封（简化截面，唇口按装入后的状态画）：shaft_diameter [outer_diameter width]。唇口朝 −Y，底面 Y=0。"""
    d = _posnum(p, "shaft_diameter")
    D0, b0 = OIL_SEALS.get(int(d) if d == int(d) else d, (None, None))
    D, b = float(p.get("outer_diameter") or D0 or 0), float(p.get("width") or b0 or 0)
    if not D or not b or D <= d + 6:
        raise ValueError(f"油封轴径 {d:g} 不在常用表中，请给 outer_diameter 和 width")
    r, R, t = d / 2, D / 2, round(0.13 * (D - d), 3)
    lip = r + 0.02
    return rev_ops(s("油封"), [(R - t, 0), (R, 0, 0.3), (R, b, 0.3), (r + 0.4 * t + 0.3, b), (r + 0.4 * t + 0.3, b - t),
                              (lip, 0.45 * b), (r + 0.5 * t, 0.12 * b), (r + 1.2 * t, 0.12 * b), (r + 1.6 * t, b - t),
                              (R - t, b - t)]) + _look_ops(p, "黑")


@template("circlip")
def _tpl_circlip(p, s):
    """轴用弹性挡圈（按装入沟槽后的状态）：shaft_diameter。底面 Y=0，开口朝 −Z。"""
    d = _posnum(p, "shaft_diameter")
    if d not in CIRCLIPS:
        raise ValueError(f"暂无轴径 {d:g} 的挡圈，可用 {sorted(CIRCLIPS)}")
    t, d2, _m, b = CIRCLIPS[d]
    ri, ro, half = d2 / 2, d2 / 2 + b, math.radians(16)
    a0, a1 = -math.pi / 2 + half, 1.5 * math.pi - half

    def P(r, a):
        return [round(r * math.cos(a), 5), round(r * math.sin(a), 5)]
    ears = [{"type": "circle", "center": P((ri + ro) / 2, a), "diameter": round(0.45 * b, 3)}
            for a in (a0 + 0.55 * b / ri, a1 - 0.55 * b / ri)]
    return [{"op": "sketch", "id": s("挡圈草图"), "on": "Top", "entities": [
        {"type": "arc", "start": P(ri, a0), "end": P(ri, a1), "mid": P(ri, math.pi / 2)},
        {"type": "arc", "start": P(ro, a0), "end": P(ro, a1), "mid": P(ro, math.pi / 2)},
        {"type": "line", "from": P(ri, a0), "to": P(ro, a0)}, {"type": "line", "from": P(ri, a1), "to": P(ro, a1)},
        *ears]}, {"op": "extrude", "id": s("挡圈"), "sketch": s("挡圈草图"), "depth": t}] + _look_ops(p, "深灰")


@template("shaft_coupling")
def _tpl_shaft_coupling(p, s):
    """套筒联轴器（带键槽和两个紧定螺钉孔）：shaft_diameter outer_diameter length set_screw set_screw_at。底面 Y=0。"""
    d = _posnum(p, "shaft_diameter")
    D, L = float(p.get("outer_diameter") or round(1.8 * d, 1)), float(p.get("length") or round(3.0 * d, 1))
    k = key_for_shaft(d)
    if D / 2 - d / 2 - k["t2"] < 2:
        raise ValueError("联轴器外径太小，键槽处壁厚不足 2 mm")
    ms = screw_size(p["set_screw"]) if p.get("set_screw") else nearest_screw(0.3 * d)
    at = p.get("set_screw_at") or [round(L * f, 3) for f in (0.25, 0.75)]
    if not isinstance(at, (list, tuple)) or not at or not all(_num(y) and 0 < y < L for y in at):
        raise ValueError(f"set_screw_at 写每个紧定螺钉离左端的距离，都在 0~{L:g} 之间")
    hole = SOCKET_SCREWS[ms][7]
    return rev_ops(s("套筒"), [(d / 2, 0, 0.5), (D / 2, 0, 1.0), (D / 2, L, 1.0), (d / 2, L, 0.5)]) + [
        {"op": "sketch", "id": s("键槽草图"), "on": "Top", "entities": [
            {"type": "rectangle", "corner1": [-k["b"] / 2, 0], "corner2": [k["b"] / 2, round(d / 2 + k["t2"], 4)]}]},
        {"op": "cut", "id": s("键槽"), "sketch": s("键槽草图"), "end": "through_all_both"},
        {"op": "sketch", "id": s("紧定孔草图"), "on": "Front", "entities": [
            {"type": "circle", "center": [0, float(y)], "diameter": hole} for y in at]},
        {"op": "cut", "id": s("紧定螺纹孔"), "sketch": s("紧定孔草图"), "depth": D, "thread": f"M{ms:g}"}] + _look_ops(p, "银")


@template("revolved_part")
def _tpl_revolved_part(p, s):
    """通用回转件：profile=[[r,y] 或 [r,y,倒角], …]（闭合，绕 Y 轴），可选 holes=[hole_pattern 参数, …]、datums={名称: 高度}。
    轴、法兰、端盖、壳体、隔套都可以一次做完。"""
    prof = p.get("profile")
    if not isinstance(prof, list) or len(prof) < 3 or not all(
            isinstance(q, (list, tuple)) and len(q) in (2, 3) and all(_num(x) for x in q) for q in prof):
        raise ValueError("revolved_part.profile 应为 [[r,y] 或 [r,y,倒角], …]，至少 3 点")
    ops = rev_ops(s("本体"), [tuple(q) for q in prof])
    for i, h in enumerate(p.get("holes") or []):
        ops += expand_template("hole_pattern", dict(h), s(f"孔组{i + 1}_"))
    for name, y in (p.get("datums") or {}).items():
        ops.append({"op": "plane", "id": s(str(name)), "base": "Top", "offset": float(y)})
    return ops + _look_ops(p, "银")


# ---------------- 库文件：同规格只建一次 ----------------
LIB_KINDS = {
    "socket_screw": ("Fasteners/Screws", "合金钢", lambda p: f"内六角螺钉_M{screw_size(p.get('size')):g}x{p.get('length'):g}_{screw_thread_mode(p.get('thread'))}"),
    "hex_bolt": ("Fasteners/Bolts", "合金钢", lambda p: f"六角螺栓_{p.get('size')}x{p.get('length', 'std')}_{screw_thread_mode(p.get('thread'))}"),
    "hex_nut": ("Fasteners/Nuts", "合金钢", lambda p: f"六角螺母_{p.get('size')}_{screw_thread_mode(p.get('thread'))}"),
    "flat_washer": ("Fasteners/Washers", "普通碳钢", lambda p: f"平垫圈_{p.get('size')}"),
    "flat_key": ("Fasteners/Keys", "普通碳钢", lambda p: f"平键_轴径{p.get('shaft_diameter', '')}_L{p.get('length')}"),
    "circlip": ("Fasteners/Circlips", "普通碳钢", lambda p: f"轴用挡圈_{p.get('shaft_diameter'):g}"),
    "ball_bearing_real": ("Bearings/Deep_Groove", "合金钢", lambda p: f"深沟球轴承_{p.get('code') or '自定义'}{'_整块' if p.get('solid') else ''}"),
    "crossed_roller_real": ("Bearings/Crossed_Roller", "合金钢", lambda p: f"交叉滚子轴承_{p.get('code') or '自定义'}{'_整块' if p.get('solid') else ''}"),
    "oil_seal": ("Seals", "橡胶", lambda p: f"油封_{p.get('shaft_diameter'):g}"),
    "shaft_coupling": ("Couplings", "普通碳钢", lambda p: f"套筒联轴器_轴径{p.get('shaft_diameter'):g}"),
    "revolved_part": ("Shafts", "合金钢", lambda p: str(p.get("name") or "回转件")),
    "spur_gear": ("Gears", "合金钢", lambda p: f"直齿轮_m{p.get('module')}_z{p.get('teeth')}"),
    "internal_gear": ("Gears", "合金钢", lambda p: f"内齿圈_m{p.get('module')}_z{p.get('teeth')}"),
    "flange": ("Flanges", "普通碳钢", lambda p: f"法兰_D{p.get('outer_diameter')}")}


def ops_hash(ops) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(ops, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def library_dir() -> Path:
    return CFG.output_dir / "Mechanical_Library"


def library_target(kind: str, params: dict) -> tuple[Path, list[dict], str]:
    """库文件路径（文件名里带参数指纹，不同尺寸不会互相覆盖）、配方、材料。"""
    if kind not in LIB_KINDS:
        raise ValueError(f"库零件类型应为 {', '.join(LIB_KINDS)}")
    sub, mat, namer = LIB_KINDS[kind]
    params = {k: v for k, v in params.items() if k != "name" or kind == "revolved_part"}
    tpl = {k: v for k, v in params.items() if k != "name"}
    ops = [{"op": "material", "name": mat, "optional": True}] + expand_template(kind, tpl, "") + datum_ops()
    normalize_ops(ops)                                      # 参数有问题在碰 SolidWorks 之前就报出来
    return library_dir() / sub / f"{safe_name(namer(params))}_{ops_hash(ops)[:6]}.SLDPRT", ops, mat


def library_search_py(query: str = "", limit: int = 200) -> list[dict]:
    root, out = library_dir(), []
    words = [w.lower() for w in re.split(r"[\s,，;；]+", query or "") if w]
    for f in sorted(root.rglob("*")) if root.is_dir() else []:
        if f.suffix.lower() not in (".sldprt", ".sldasm", ".step", ".stp") or f.name.startswith("~$"):
            continue
        rel = f.relative_to(root).as_posix()
        if all(w in rel.lower() for w in words):
            out.append({"path": str(f), "category": f.parent.relative_to(root).as_posix(), "name": f.stem})
        if len(out) >= limit:
            break
    return out
