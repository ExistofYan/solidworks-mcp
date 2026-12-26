# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.14 MRV（RV）减速机设计引擎】行星齿轮 + 摆线针轮两级：设计 → 校核 → 每个零件的配方 → 装配位置
# 本文件全部是纯计算，不碰 SolidWorks，可以离线测试。入口：harmonic_engineer / harmonic_run 的 params 写 topology="rv"。
#
# 结构（和产品构成图一致）：针齿壳固定；输入齿轮 → 三个行星齿轮 → 三根曲柄轴（两段偏心，相差 180°）→ 两片摆线轮 → 针齿销；
# 输出轴（带三个立柱）和支撑法兰从两侧夹住摆线轮，用六个螺钉连成一体，由两个主轴承支承在针齿壳里。
# 速比（针齿壳固定、输出轴输出）i = 1 + 行星齿数 / 输入齿数 × 针齿数。
#
# 坐标：轴线 = Y 轴；Y=0 是输出轴端面；+Y 是输入端（行星齿轮露出来的一面）。第一根曲柄轴在 +Z 方向。
# 两片摆线轮是同一个零件：第二片绕 Z 轴翻 180°。齿形和孔都对 Z 轴对称，所以翻过来正好和相差 180° 的偏心段对上；这要求针齿数是偶数。

RV_CRANKS = (90.0, 210.0, 330.0)
RV_PILLARS = (30.0, 150.0, 270.0)
RV_RELIEF = 0.02            # 摆线轮齿面单边让开的量（等距修形），mm
RV_BALL_ANGLE = 40.0        # 主轴承接触角
RV_FLIP_Z = [-1.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, 1.0]
RV_MODULES = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.125, 1.25, 1.375, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0]
RV_LABELS = {"housing_od": "针齿壳外径", "pin_circle_diameter": "针齿中心圆直径", "pin_diameter": "针齿销直径", "pin_count": "针齿数", "eccentricity": "偏心距", "crank_pcd": "曲柄轴分布圆直径",
             "center_bore": "中心孔直径", "ratio": "速比", "main_bearing_id": "主轴承内径", "main_bearing_od": "主轴承外径", "housing_width": "针齿壳总宽"}


def rv_gears(ratio, N, a0, z1=None, z2=None, m=None, a=None) -> dict:
    """第一级齿轮配齿：速比、三个行星轮同相装配（齿数和是 3 的倍数）、相邻行星轮不碰、中心距接近 a0（给了 a 就必须等于 a）。"""
    best, m0 = None, 2 * a0 / 88
    for n in ([N] if N else [40, 36, 44, 38, 42, 34, 46, 32, 48, 30, 50, 52, 28, 56, 60]):
        for s in ([z1] if z1 else range(12, 61)):
            t0 = (ratio - 1) * s / n
            for p in ([z2] if z2 else {math.floor(t0), math.ceil(t0)}):
                if p < 17 or (s + p) % 3:
                    continue
                err = abs(1 + n * p / s - ratio) / ratio
                if err > 0.01 and not (z1 and z2):
                    continue
                for mm in ([m] if m else [2 * a / (s + p)] if a else RV_MODULES):
                    c = mm * (s + p) / 2
                    if (a and abs(c - a) > 0.005) or not 0.9 <= c / a0 <= 1.1 and not a or mm * (p + 2) + 0.8 > c * math.sqrt(3):
                        continue
                    odd = 0 if any(abs(mm - q) < 1e-6 for q in RV_MODULES) else 0.6
                    q = 60 * err + 6 * abs(c / a0 - 1) + 0.6 * abs(math.log(mm / m0)) + 0.02 * abs(n - 40) + odd
                    if best is None or q < best[0]:
                        best = (q, {"N": n, "z1": s, "z2": p, "m": mm, "a": c, "ratio": 1 + n * p / s})
    if best is None:
        raise ValueError(f"第一级齿轮配不出速比 {ratio:g}：要同时满足齿数和是 3 的倍数、三个行星齿轮互不相碰、中心距约 {a or a0:.1f} mm。"
                         "可以换 ratio、pins、crank_pcd，或直接给 sun_teeth、planet_teeth、gear_module")
    return best[1]


def _rounded(points, r) -> list[dict]:
    """凸多边形（逆时针）四角倒圆 → 直线 + 圆弧草图实体。"""
    n, seg, out = len(points), [], []
    for i, p in enumerate(points):
        a, b = points[i - 1], points[(i + 1) % n]
        u, v = v_norm((a[0] - p[0], a[1] - p[1], 0)), v_norm((b[0] - p[0], b[1] - p[1], 0))
        half = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))) / 2
        t = min(r / math.tan(half), 0.42 * math.dist(p, a), 0.42 * math.dist(p, b))
        rr = t * math.tan(half)
        w = v_norm((u[0] + v[0], u[1] + v[1], 0))
        k = rr / math.sin(half) - rr
        seg.append(([p[0] + u[0] * t, p[1] + u[1] * t], [p[0] + w[0] * k, p[1] + w[1] * k], [p[0] + v[0] * t, p[1] + v[1] * t]))
    r5 = lambda q: [round(q[0], 5), round(q[1], 5)]  # noqa: E731
    for i, (s0, mid, s1) in enumerate(seg):
        out.append({"type": "arc", "start": r5(s0), "end": r5(s1), "mid": r5(mid)})
        out.append({"type": "line", "from": r5(s1), "to": r5(seg[(i + 1) % n][0])})
    return out


def _sector(r1, r2, half_deg, off, center_deg) -> list:
    """立柱窗口的五边形：里侧直边到中心的距离是 r1，外侧顶点在半径 r2 上，两侧沿径向。off>0 时四周平行向里收（立柱用）。返回逆时针点。"""
    h = half_deg * DEG
    P = [(r1, -r1 * math.tan(h)), (r2 * math.cos(h), -r2 * math.sin(h)), (r2, 0.0), (r2 * math.cos(h), r2 * math.sin(h)), (r1, r1 * math.tan(h))]
    if off:
        lines = []                                          # 每条边向里平移 off 后的直线 n·x = c
        for a, b in zip(P, P[1:] + P[:1]):
            d = math.dist(a, b)
            nx, ny = -(b[1] - a[1]) / d, (b[0] - a[0]) / d
            lines.append((nx, ny, nx * a[0] + ny * a[1] + off))
        P = []
        for (a1, b1, c1), (a2, b2, c2) in zip(lines[-1:] + lines[:-1], lines):
            det = a1 * b2 - a2 * b1
            P.append(((c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det))
    c, s_ = math.cos(center_deg * DEG), math.sin(center_deg * DEG)
    return [(x * c - y * s_, x * s_ + y * c) for x, y in P]


def T_even(angles) -> bool:
    """这些角度是不是一圈均布。"""
    q = sorted(v % 360 for v in angles)
    return len(q) > 1 and all(abs((b - a) % 360 - 360 / len(q)) < 1e-6 for a, b in zip(q, q[1:] + q[:1]))


def _polar(r, deg) -> list:
    return [round(r * math.cos(deg * DEG), 5), round(r * math.sin(deg * DEG), 5)]


def _rv_hole_group(T, key, label, size, r, angles, extra=(), avoid=False) -> dict:
    """一圈孔。默认按图上的分组排列；给了 <key>_count 就改成均布，<key>_angles 直接给角度。"""
    d = screw_size(T.opt(key + "_size", f"M{size:g}", label + "规格", ""))
    pcd = T.opt(key + "_pcd", 2.0 * r, label + "分布圆")
    n = T.given.get(key + "_count")
    ang = T.given.get(key + "_angles")
    if ang is not None:
        if not isinstance(ang, list) or not ang or not all(_num(v) for v in ang):
            raise ValueError(f"{key}_angles 写角度列表，如 [0, 45, 90]（0° 在 +X，90° 是第一根曲柄轴方向）")
        T(key + "_angles", None, "user", label + "角度", "°")
        if n is not None and n != len(ang):
            raise ValueError(f"{key}_count={n} 和 {key}_angles 的个数 {len(ang)} 不一致")
        angles, extra = [float(v) for v in ang], ()
    if n is not None:
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ValueError(f"{key}_count 应为正整数")
        T(key + "_count", n, "user", label + "数量", "")
        if ang is None:
            p0 = 90.0 + (180.0 / n if avoid and min(abs((90.0 + 360.0 * i / n - q + 180) % 360 - 180) for i in range(n) for q in RV_CRANKS) < 90.0 / n else 0.0)
            angles, extra = [p0 + 360.0 * i / n for i in range(n)], ()          # avoid：均布孔错开半格，躲开曲柄轴孔
    else:
        T.optional[key + "_count"] = {"label": label + "数量", "value": len(angles) + len(extra), "unit": ""}
    return {"size": d, "r": pcd / 2, "angles": [*angles, *extra], "label": label, "key": key, "given": n is not None or ang is not None}


def rv_engineer(raw: dict) -> dict:
    """MRV 减速机完整设计，返回格式和 harmonic_engineer_py 相同。"""
    limit = raw.get("max_od")
    if limit is not None and raw.get("pin_circle_diameter") is None:
        if not _num(limit) or limit < 70:
            raise ValueError("max_od 应为外径上限（mm），MRV 最小约 70")
        return _rv_solve(raw, float(limit), "max_od")
    if raw.get("housing_od") is not None and raw.get("pin_circle_diameter") is None:
        od = split_sources({"v": raw["housing_od"]})[0]["v"]
        if not _num(od) or od < 70:
            raise ValueError("housing_od 应为针齿壳外径（mm），MRV 最小约 70")
        return _rv_solve(raw, float(od), "housing_od")
    return _rv_design(raw)


def _rv_solve(raw, limit, why) -> dict:
    """从大到小试针齿中心圆，取外径放得下、校核能通过的最大一个。"""
    base = {k: v for k, v in raw.items() if k != "max_od"}
    last, first = None, round(min(0.80 * limit, 300.0))
    for dz in range(first, max(int(0.5 * limit), 44), -1):
        try:
            res = _rv_design({**base, "pin_circle_diameter": float(dz)}, solved=True)
        except ValueError as e:
            last = last or str(e)
            continue
        bad = [c for c in res["checks"] if not c["ok"]]
        if res["dims"]["r_od"] * 2 <= limit + 1e-6 and not bad:
            res["notes"].insert(0, f"按{'最大外径' if why == 'max_od' else '针齿壳外径'} Φ{limit:g} 反算：针齿中心圆 Φ{dz}，实际外径 Φ{2 * res['dims']['r_od']:g}")
            res["params"]["pin_circle_diameter"].update(source="calc", label=RV_LABELS["pin_circle_diameter"] + "（按外径反算）")
            res["input"] = raw
            return finish_design(None, res["dims"], res, raw)
        last = "；".join(f"{c['name']} 只有 {c['value']:g}（要 ≥{c['min']:g}）" for c in bad[:3]) or last or f"外径要 Φ{2 * res['dims']['r_od']:g}"
    raise ValueError(f"外径 Φ{limit:g} 放不下：{last}。放宽外径，或去掉互相冲突的指定尺寸")


def _rv_design(raw: dict, solved: bool = False) -> dict:
    prm, src = split_sources({k: v for k, v in raw.items() if k not in ("topology", "targets", "max_od", "flexspline_type")})
    level, purpose, thread = str(prm.pop("level", "L2")).upper(), prm.pop("purpose", "assembly"), prm.pop("thread", "auto")
    with_input = bool(prm.pop("input_gear", False))
    if level not in MODEL_LEVELS:
        raise ValueError(f"level 应为 {sorted(MODEL_LEVELS)}")
    if purpose not in ("static", "assembly", "manufacture"):
        raise ValueError("MRV 目前做静态结构和装配，不加运动配合；purpose 用 static 或 assembly" if purpose == "motion" else f"purpose 应为 {sorted(MODEL_PURPOSES)}")
    thread_mode(thread)
    T = ParamTable(prm)
    want = float(T("ratio", 121.0, "assumed", "速比（针齿壳固定，输出轴输出）", ""))
    if not 30 <= want <= 300:
        raise ValueError("MRV 的 ratio 应在 30~300")
    Dz = T("pin_circle_diameter", 128.0, "assumed", RV_LABELS["pin_circle_diameter"])
    if not 44 <= Dz <= 300:
        raise ValueError(f"针齿中心圆 {Dz:g} 超出本引擎范围 44~300 mm")
    R = Dz / 2
    wall = round(max(0.045 * R, 1.6), 2)                     # 一般孔边壁厚
    # ---- 配齿 ----
    N0 = prm.get("pins")
    if N0 is not None and (not isinstance(N0, int) or isinstance(N0, bool) or not 12 <= N0 <= 80 or N0 % 2):
        raise ValueError("pins（针齿数）应为 12~80 的偶数：两片摆线轮是同一个零件翻面用，奇数对不上齿")
    a_given = prm.get("crank_pcd")
    g_ = rv_gears(want, N0, 0.64 * R, prm.get("sun_teeth"), prm.get("planet_teeth"), prm.get("gear_module"), a_given / 2 if a_given else None)
    N, z1, z2 = T("pins", g_["N"], "assumed", "针齿数", ""), T("sun_teeth", g_["z1"], "calc", "输入齿轮齿数", ""), T("planet_teeth", g_["z2"], "calc", "行星齿轮齿数", "")
    m = T("gear_module", float(g_["m"]), "calc", "第一级齿轮模数")
    a = T("crank_pcd", 2.0 * g_["a"], "calc", RV_LABELS["crank_pcd"]) / 2
    ratio = 1 + N * z2 / z1
    # ---- 摆线 ----
    dp = T("pin_diameter", max(1.0, round(R * math.sin(math.pi / N), 1)), "assumed", RV_LABELS["pin_diameter"])
    e = T("eccentricity", round(0.8 * R / N, 2), "assumed", RV_LABELS["eccentricity"])
    chk = cycloid_check(N, R, dp / 2 + RV_RELIEF, e)
    P = cycloid_points(N, R, dp / 2 + RV_RELIEF, e, 40)
    root, reach = min(math.hypot(*q) for q in P), max(math.hypot(q[0] + e, q[1]) for q in P)
    clear = min(math.hypot(x + e - R * math.cos(2 * math.pi * k / N), y - R * math.sin(2 * math.pi * k / N)) for k in range(N) for x, y in P) - dp / 2
    b = T("disc_width", round(0.2 * R * 2) / 2, "assumed", "单片摆线轮厚")
    # ---- 曲柄轴和滚针 ----
    dn = T("needle_diameter", max(1.5, round(0.055 * R * 2) / 2), "assumed", "滚针直径")
    de = T("eccentric_diameter", float(math.floor(min(2 * (root - a - wall), 0.46 * R) - 2 * dn)), "assumed", "曲柄轴偏心段直径")
    dj = T("journal_diameter", float(math.floor(de - 2 * e - 0.4)), "assumed", "曲柄轴支承段直径")
    De, Db = de + 2 * dn, dj + 2 * dn
    # ---- 主轴承 ----
    mb = prm.get("main_bearing")
    if mb is not None:
        if not isinstance(mb, dict) or set(mb) - {"id", "od", "width", "ball", "pitch"} or any(k not in mb for k in ("id", "od", "width")) or not all(_num(v) and v > 0 for v in mb.values()):
            raise ValueError("MRV 的 main_bearing 写尺寸 {\"id\":内径,\"od\":外径,\"width\":宽,\"ball\":球径,\"pitch\":球心圆直径}（id、od、width 必填）")
        T("main_bearing", None, "user", "主轴承尺寸", "")
        r_bi, r_bo, B = mb["id"] / 2, mb["od"] / 2, float(mb["width"])
    else:
        r_bi = math.ceil(2 * (a + Db / 2 + wall)) / 2
        r_bo = math.ceil(2 * max(r_bi + 0.15 * R, R + dp / 2 + 0.6)) / 2
        B = round(1.2 * (r_bo - r_bi) * 2) / 2
        T.optional["main_bearing"] = {"label": "主轴承尺寸", "value": {"id": 2 * r_bi, "od": 2 * r_bo, "width": B}, "unit": "mm"}
    H = r_bo - r_bi
    if H < 3:
        raise ValueError(f"主轴承内外圈之间只有 {H:.1f} mm，放不下钢球")
    mb = mb or {}
    dw = float(mb.get("ball") or round(0.6 * min(H, 0.95 * B), 2))
    rm = float(mb.get("pitch") or r_bi + r_bo) / 2
    r_sh = round(rm - 0.2 * dw - 0.4, 3)                     # 输出轴、支撑法兰的轴肩外圆（同时是油封轴颈）
    # ---- 轴向 ----
    t1 = T("output_flange_thickness", round(max(0.14 * R, 5.0) * 2) / 2, "assumed", "输出轴法兰盘厚（主轴承以外）")
    tl = T("support_flange_lip", round(max(0.07 * R, 3.0) * 2) / 2, "assumed", "支撑法兰轴肩厚")
    s_, g = 0.6, round(max(1.0, 0.016 * R), 1)
    y1 = t1 + B
    y2 = round(y1 + 2 * b + g + 2 * s_, 4)
    y3 = y2 + B + tl
    Lj = T("journal_needle_length", round(min(B + tl - max(2.0, 0.05 * R), 0.26 * R) * 2) / 2, "assumed", "支承滚针长")
    # ---- 立柱、螺钉、窗口 ----
    r_cb = T("center_bore", 2.0 * math.floor(2 * (a - Db / 2 - wall - 0.5)) / 2, "calc", RV_LABELS["center_bore"]) / 2
    r_dc = max(round(min(a - De / 2 - wall, r_cb + e + 0.5), 2), 1.0)      # 摆线轮中心孔
    win_o, win_i = root - 1.2 * wall, max(r_dc + wall, r_cb + 1.0)
    half = 60 - math.degrees(math.asin(min(1.0, (De / 2 + wall) / a)))
    pc = e + 0.6                                              # 立柱四周到窗口的距离：偏心摆动量 + 间隙
    bs = screw_size(T("clamp_screw", f"M{nearest_screw(0.125 * R):g}", "assumed", "支撑法兰螺钉规格", ""))
    cb, cbd = SOCKET_SCREWS[bs][6], cbore_depth(bs)
    r_s = T.opt("clamp_screw_pcd", 2.0 * round(min(r_bi - cb / 2 - 1.0, win_o - pc - bs / 2 - 1.6), 2), "支撑法兰螺钉分布圆") / 2
    lim = [math.degrees(math.asin(min(1.0, (cb / 2 + 0.5) / r_s))), half - math.degrees(math.asin(min(1.0, (pc + bs / 2 + 1.6) / r_s)))]
    ds_ = round((lim[0] + max(lim)) / 2, 2)
    grip = B + tl - cbd
    Ls = _screw_len(grip + 1.3 * bs)
    # ---- 行星齿轮 ----
    ga = gear_geometry(m, z2)["ra"]
    bg = T("gear_width", round(max(0.12 * R, 4.0) * 2) / 2, "assumed", "行星齿轮厚")
    y_g = round(y3 + max(0.8, 0.015 * R), 2)
    rings = [d for d in CIRCLIPS if d <= dj - 1.0]
    if not rings:
        raise ValueError(f"曲柄轴支承段直径 {dj:g} 太小（花键端至少 Φ8），加大针齿中心圆")
    d_sp = max(rings)
    ms = min([0.5, 0.8, 1.0, 1.25, 1.5, 2.0], key=lambda q: (abs(d_sp / q - round(d_sp / q)) > 1e-6, abs(d_sp / q - 1 - 16)))
    zs = int(round(d_sp / ms)) - 1
    ct, cd2, cm, cw = CIRCLIPS[d_sp]
    rec = round(cm + 0.9 + 0.02 * d_sp, 2)
    r_rec = round(max(0.42 * ga, cd2 / 2 + cw + 0.6), 2)
    # ---- 针齿壳 ----
    yh0, yh1 = 1.0, round(y2 + B + 0.6 * tl, 3)
    Hh = yh1 - yh0
    r_h = r_bo + round(max(0.09 * R, 3.0), 1)                # 两端凸台外圆
    bm = nearest_screw(0.1 * R)
    r_m = r_h + SOCKET_SCREWS[screw_size(prm.get("mount_hole_size") or f"M{bm:g}")][5] / 2 + 1.2
    mnt = _rv_hole_group(T, "mount_hole", "针齿壳安装孔", bm, r_m, [22.5 * i for i in range(16)], (80.0, 100.0, 260.0, 280.0))
    mnt["dia"] = T.opt("mount_hole_diameter", float(SOCKET_SCREWS[mnt["size"]][5]), "针齿壳安装孔孔径")
    r_od = T("housing_od", 2.0 * math.ceil(2 * (mnt["r"] + mnt["dia"] / 2 + 0.9 * wall)) / 2, "calc", RV_LABELS["housing_od"]) / 2
    if prm.get("housing_od") and not prm.get("mount_hole_pcd"):          # 外径指定时安装孔放在凸台和外圆中间
        mnt["r"] = round((r_h + r_od) / 2, 2)
        T.optional["mount_hole_pcd"] = {"label": "针齿壳安装孔分布圆", "value": 2 * mnt["r"], "unit": "mm"}
    yf0, yf1 = round(yh0 + 0.25 * Hh, 2), round(yh1 - 0.14 * Hh, 2)
    r_in = round(max(R, reach + 0.2), 3)                     # 针齿壳内孔
    # ---- 输出端面螺纹孔 ----
    bo = nearest_screw(0.09 * R)
    bo_ = screw_size(prm.get("output_hole_size") or f"M{bo:g}")
    ro1 = round(r_sh - bo_ / 2 - max(2.0, 0.6 * wall), 2)
    dep = round(min(2 * bo_, t1 + B - 3), 1)
    blind = t1 + B - Lj - 0.2                                 # 输出端面到支承滚针孔底的厚度

    def free(x):
        r_hole = Db / 2 if dep > blind - 0.8 else dj / 2 + 0.75
        return min(math.dist(x, _polar(a, q)) for q in RV_CRANKS) - r_hole - bo_ / 2 >= 1.4 and math.hypot(*x) - bo_ / 2 - r_cb >= 1.4
    rows = []
    for ro, k in ((ro1, 5), (ro1 - 2.0 * bo_, 4)):
        st = max(2.0 * bo_ / max(ro, 1) / DEG, 8.0)
        rows += [(ro, round(c + round((i - (k - 1) / 2) * st, 2), 2)) for c in RV_PILLARS for i in range(k) if ro > 0 and free(_polar(ro, c + (i - (k - 1) / 2) * st))]
    out = _rv_hole_group(T, "output_hole", "输出端面螺纹孔", bo, ro1, [q for r, q in rows if r == ro1], avoid=True)
    out["inner"] = [] if out["given"] or "output_hole_pcd" in prm else [(r, q) for r, q in rows if r != ro1]
    T.used.add("output_hole_inner")
    inner = T.given.get("output_hole_inner")                  # [V3.15] 里圈孔也能由工程师指定；false 是没有里圈
    if inner:
        if not isinstance(inner, dict) or not _num(inner.get("pcd")) or not isinstance(inner.get("angles"), list) or not inner["angles"] or not all(_num(q) for q in inner["angles"]):
            raise ValueError('output_hole_inner 写成 {"pcd":分布圆,"angles":[角度,…]}，没有里圈写 false')
        out["inner"] = [(inner["pcd"] / 2, float(q)) for q in inner["angles"]]
    elif inner is not None:
        out["inner"] = []
    if not out["given"]:
        T.optional["output_hole_count"]["value"] = len(out["angles"]) + len(out["inner"])
    out["depth"] = dep
    T.leftovers(("topology", "max_od", "input_gear", "targets", "output_hole_inner"))
    _mark_sources(T, src)
    T.rows["ratio"].update(value=round(ratio, 4), **({"requested": want} if abs(ratio - want) > 1e-6 else {}))
    D = dict(topology="rv", level=level, thread=thread, rows=T.rows, input_type="rv", R=R, N=N, dp=dp, e=e, b=b, g=g, s=s_, wall=wall, root=root, reach=reach, clear=clear, K1=chk["K1"], ratio=ratio, z1=z1, z2=z2, m=m, a=a,
             dn=dn, de=de, dj=dj, De=De, Db=Db, r_bi=r_bi, r_bo=r_bo, B=B, dw=dw, rm=rm, r_sh=r_sh, t1=t1, tl=tl, y1=y1, y2=y2, y3=y3, Lj=Lj, r_cb=r_cb, r_dc=r_dc, win_o=win_o, win_i=win_i, half=half, pc=pc,
             bs=bs, cb=cb, cbd=cbd, r_s=r_s, ds=ds_, Ls=Ls, grip=grip, ga=ga, bg=bg, y_g=y_g, d_sp=d_sp, ms=ms, zs=zs, circlip=(ct, cd2, cm, cw), rec=rec, r_rec=r_rec, yh0=yh0, yh1=yh1, r_h=r_h,
             r_od=r_od, r_in=r_in, yf0=yf0, yf1=yf1, mnt=mnt, out=out, blind=blind, with_input=with_input, sw=round(min(t1 - yh0 - 0.6, 0.09 * R), 2))
    D["balls"] = int(2 * math.pi * rm / (1.16 * dw))
    checks = rv_checks(D)
    notes = [f"两级传动：第一级 {z1}/{z2}（{'含' if with_input else '不含'}输入齿轮），第二级针齿 {N}、摆线轮 {N - 1} 齿；速比 = 1 + {z2}/{z1}×{N} = {ratio:g}（针齿壳固定，输出轴和输入齿轮同向）",
             "没有给的尺寸只有按比例算的参考值，不是厂家数据；都列在 questions 里，请工程师填"]
    if abs(ratio - want) > 1e-6:
        notes.append(f"配不出正好 {want:g} 的速比，取最近的 {ratio:.3f}")
    if not with_input:
        notes.append("输入齿轮通常由使用方配，没有放进装配；要的话 input_gear=true")
    res = {"input": raw, "level": level, "purpose": purpose, "params": T.rows, "checks": checks, "ok": all(c["ok"] for c in checks), "dims": D, "notes": notes,
           "pending": [{"key": k, "label": v["label"], "value": v["value"], "unit": v["unit"]} for k, v in T.rows.items() if v["source"] == "assumed"]}
    res["more_params"] = {k: [v["value"], v["label"]] for k, v in T.optional.items()}
    return res if solved else finish_design(T, D, res, raw)


def rv_checks(D) -> list[dict]:
    out = []

    def ck(name, value, minimum, unit="mm"):
        out.append({"name": name, "value": round(value, 4), "min": minimum, "unit": unit, "ok": value >= minimum - 1e-9})
    w, a, bs, cb = 0.6 * D["wall"], D["a"], D["bs"], D["cb"]
    ck("摆线轮和针齿销的最小间隙（负数=齿形干涉）", D["clear"], 0.0)
    ck("短幅系数 K1 下限", D["K1"], 0.4, "")
    ck("短幅系数 K1 上限余量（0.92 - K1）", 0.92 - D["K1"], 0.0, "")
    ck("针齿销在针齿壳里的包容深度", D["R"] + 0.35 * D["dp"] / 2 - D["r_in"], 0.0)
    ck("相邻针齿销之间的间隙", 2 * D["R"] * math.sin(math.pi / D["N"]) - D["dp"], 0.4)
    ck("摆线轮曲柄孔到齿根壁厚", D["root"] - a - D["De"] / 2, w)
    ck("摆线轮曲柄孔到中心孔壁厚", a - D["De"] / 2 - D["r_dc"], w)
    ck("曲柄轴偏心段比支承段高出（最低处）", D["de"] / 2 - D["e"] - D["dj"] / 2, 0.1)
    ck("支承滚针孔到主轴承内圈座壁厚", D["r_bi"] - a - D["Db"] / 2, w)
    ck("支承滚针孔到中心孔壁厚", a - D["Db"] / 2 - D["r_cb"], w)
    ck("输出轴上支承滚针孔底厚", D["blind"], 1.5)
    ck("支撑法兰上支承滚针孔底厚", D["B"] + D["tl"] - D["Lj"] - 0.2, 1.2)
    ck("主轴承钢球到内外圈边的套圈厚度", min(D["rm"] - D["r_bi"], D["r_bo"] - D["rm"]) - D["dw"] / 2, 0.12 * D["dw"])
    ck("主轴承钢球到端面", D["B"] / 2 - 0.68 * D["dw"], 0.2)
    ck("主轴承外圈挡住针齿销端面", D["R"] + D["dp"] / 2 - (D["rm"] + 0.2 * D["dw"]), 0.5)
    ck("主轴承座孔大于针齿槽", D["r_bo"] - D["R"] - D["dp"] / 2, 0.3)
    ck("立柱径向厚度", D["win_o"] - D["win_i"] - 2 * D["pc"], 2.0 * bs * 0.8)
    r1 = D["r_s"]
    ck("支撑法兰螺钉到立柱侧面壁厚", r1 * math.sin((D["half"] - D["ds"]) * DEG) - D["pc"] - bs / 2, 1.0)
    ck("支撑法兰螺钉到立柱外侧壁厚", (D["win_o"] - D["pc"]) * math.cos(D["half"] / 2 * DEG) / math.cos(min(D["ds"], D["half"] / 2) * DEG) - r1 - bs / 2, 0.6)
    ck("支撑法兰螺钉到立柱内侧壁厚", r1 * math.cos(D["ds"] * DEG) - (D["win_i"] + D["pc"]) - bs / 2, 1.0)
    ck("同一立柱两个沉孔间壁厚", 2 * r1 * math.sin(D["ds"] * DEG) - cb, 0.5)
    ck("螺钉沉孔到主轴承内圈座壁厚", D["r_bi"] - r1 - cb / 2, 0.6)
    ck("螺钉沉孔到支承滚针孔壁厚", min(math.dist(_polar(r1, p + s * D["ds"]), _polar(a, q)) for p in RV_PILLARS for s in (-1, 1) for q in RV_CRANKS) - cb / 2 - D["Db"] / 2, 0.8)
    ck("支撑法兰沉孔下厚度", D["B"] + D["tl"] - D["cbd"], 0.6 * bs)
    ck("支撑法兰螺钉旋入长度 / 直径", (D["Ls"] - D["grip"]) / bs, 1.2, "")
    ck("支撑法兰螺钉孔底到输出轴端面", D["y3"] - D["cbd"] - D["Ls"] - 2 - D["out"]["depth"], 1.0)
    ck("相邻行星齿轮间隙", a * math.sqrt(3) - 2 * D["ga"], 0.4)
    ck("行星齿轮到针齿壳端面轴向间隙", D["y_g"] - D["yh1"], 0.5)
    ck("行星齿轮花键处厚度", D["bg"] - D["rec"], 1.5)
    ck("行星齿轮凹台到齿根壁厚", D["ga"] - 2.25 * D["m"] - D["r_rec"], 1.0)
    ck("油封宽度", D["sw"], 1.5)
    mn, o = D["mnt"], D["out"]
    ck("针齿壳安装孔到外圆壁厚", D["r_od"] - mn["r"] - mn["dia"] / 2, 0.8)
    ck("针齿壳安装孔到凸台外圆", mn["r"] - mn["dia"] / 2 - D["r_h"], 0.2)

    def gap(pts, dia, what, least):
        if len(pts) > 1:
            ck(f"相邻孔间壁厚（{what}）", min(math.dist(p, q) for i, p in enumerate(pts) for q in pts[:i]) - dia, least)
    gap([_polar(mn["r"], q) for q in mn["angles"]], mn["dia"], "针齿壳安装孔", 0.8)
    pts = [_polar(o["r"], q) for q in o["angles"]] + [_polar(r, q) for r, q in o["inner"]]
    if not pts:
        ck("输出端面螺纹孔数量", 0, 1, "")
        return out
    gap(pts, o["size"], "输出端面螺纹孔", 0.8)
    r_hole = D["Db"] / 2 if o["depth"] > D["blind"] - 0.8 else D["dj"] / 2 + 0.75
    ck("输出端面螺纹孔到曲柄孔壁厚", min(math.dist(p, _polar(a, q)) for p in pts for q in RV_CRANKS) - r_hole - o["size"] / 2, 0.8)
    ck("输出端面螺纹孔到油封轴颈壁厚", D["r_sh"] - max(math.hypot(*p) for p in pts) - o["size"] / 2, 0.8)
    ck("输出端面螺纹孔到中心孔壁厚", min(math.hypot(*p) for p in pts) - o["size"] / 2 - D["r_cb"], 0.8)
    return out


RV_FIXES = (("齿形干涉", "eccentricity 或 pin_diameter（减小）"), ("K1 下限", "eccentricity 或 pins（加大）"), ("K1 上限", "eccentricity 或 pins（减小）"), ("包容深度", "eccentricity（减小）或 pin_diameter（加大）"),
            ("相邻针齿销", "pin_diameter 或 pins（减小）"), ("摆线轮曲柄孔到齿根", "crank_pcd、eccentric_diameter 或 needle_diameter（减小）"), ("摆线轮曲柄孔到中心孔", "crank_pcd（加大）或 eccentric_diameter（减小）"),
            ("偏心段比支承段", "journal_diameter（减小）或 eccentric_diameter（加大）"), ("支承滚针孔到主轴承", "crank_pcd、journal_diameter（减小）或 main_bearing 的 id（加大）"), ("支承滚针孔到中心孔", "center_bore（减小）"),
            ("滚针孔底", "journal_needle_length（减小）或 output_flange_thickness、support_flange_lip（加大）"), ("钢球", "main_bearing 的 ball、width"), ("外圈挡住", "main_bearing 的 od、pitch（减小）"), ("座孔大于", "main_bearing 的 od（加大）"),
            ("沉孔下厚度", "support_flange_lip（加大）或 clamp_screw（减小）"), ("旋入", "clamp_screw（减小）"), ("立柱", "clamp_screw（减小）、clamp_screw_pcd 或 center_bore（减小）"), ("沉孔", "clamp_screw（减小）或 clamp_screw_pcd"),
            ("螺钉孔底", "clamp_screw（减小）或 disc_width（加大）"), ("相邻行星齿轮", "planet_teeth（减小）或 crank_pcd（加大）"), ("行星齿轮", "gear_width、support_flange_lip 或 gear_module"), ("油封", "output_flange_thickness（加大）"),
            ("安装孔到外圆", "housing_od（加大）或 mount_hole_pcd（减小）"), ("安装孔到凸台", "mount_hole_pcd（加大）、mount_hole_size 或 main_bearing 的 od（减小）"), ("针齿壳安装孔", "mount_hole_count、mount_hole_size（减小）"),
            ("输出端面", "output_hole_pcd、output_hole_count、output_hole_size"))


def rv_measures(D) -> dict:
    top = D["y_g"] + D["bg"]
    r = {"max_od": 2 * D["r_od"], "housing_od": 2 * D["r_od"], "total_length": top, "body_length": D["y3"], "housing_width": D["yh1"] - D["yh0"], "pin_circle_diameter": 2 * D["R"], "pin_diameter": D["dp"],
         "pin_count": D["N"], "eccentricity": D["e"], "crank_pcd": 2 * D["a"], "center_bore": 2 * D["r_cb"], "ratio": D["ratio"], "main_bearing_id": 2 * D["r_bi"], "main_bearing_od": 2 * D["r_bo"], "bearing_pitch": 2 * D["rm"],
         "mount_hole_pcd": 2 * D["mnt"]["r"], "mount_hole_count": len(D["mnt"]["angles"]), "mount_hole_diameter": D["mnt"]["dia"],
         "output_hole_pcd": 2 * D["out"]["r"], "output_hole_count": len(D["out"]["angles"]) + len(D["out"]["inner"]), "output_hole_diameter": D["out"]["size"]}
    return {k: round(v, 4) for k, v in r.items()}


# ================= 零件 =================
def _needle_cage_ops(d_in, dn, L) -> tuple[list[dict], int, float]:
    """滚针和保持架组件：先做保持架并开兜孔，再放滚针（各自独立实体）。Y=0 是下端面。"""
    rc = d_in / 2 + dn / 2
    n = max(6, int(2 * math.pi * rc / (1.35 * dn)))
    end = round(max(0.6, 0.35 * dn), 2)
    ln = round(L - 2 * end - 0.2, 3)
    ring = [{"type": "circle_pattern", "center": [0, 0], "pcd": round(2 * rc, 5), "count": n, "diameter": round(dn + 0.08, 4)}]
    ops = rev_ops("保持架", [(rc - 0.3 * dn, 0), (rc + 0.3 * dn, 0), (rc + 0.3 * dn, L), (rc - 0.3 * dn, L)])
    ops += [{"op": "plane", "id": "兜孔面", "base": "Top", "offset": round(L - end, 3)}, {"op": "sketch", "id": "兜孔草图", "on": "兜孔面", "entities": ring, "allow_edge": True, "allow_overlap": True},
            {"op": "cut", "id": "兜孔", "sketch": "兜孔草图", "depth": round(ln + 0.2, 3), "thread": "none"},
            {"op": "plane", "id": "滚针面", "base": "Top", "offset": round(end + 0.1, 3)},
            {"op": "sketch", "id": "滚针草图", "on": "滚针面", "entities": [{**ring[0], "diameter": round(dn - 0.01, 4)}]},
            {"op": "extrude", "id": "滚针", "sketch": "滚针草图", "depth": ln, "merge": False}]
    return ops, n, 2 * (rc + dn / 2) - 0.01


def _angular_bearing_ops(D) -> list[dict]:
    """角接触球轴承：保持架（冠形，先做并开兜孔）、内圈、外圈、钢球。Y=0 端是内圈的高挡边，装在外侧。"""
    B, dw, rm, yc = D["B"], D["dw"], D["rm"], D["B"] / 2
    ca, sa, rg = math.cos(RV_BALL_ANGLE * DEG), math.sin(RV_BALL_ANGLE * DEG), 0.52 * dw
    dl, c = rg - dw / 2 - 0.005, round(min(0.6, 0.06 * (D["r_bo"] - D["r_bi"])), 3)
    y0, yt = round(yc - 0.63 * dw - 0.05, 4), round(yc + 0.34 * dw, 4)
    ops = rev_ops("保持架", [(rm - 0.13 * dw, y0), (rm + 0.13 * dw, y0), (rm + 0.13 * dw, yt), (rm - 0.13 * dw, yt)])
    ops += [{"op": "plane", "id": "兜孔面", "base": "Top", "offset": yt},
            {"op": "sketch", "id": "兜孔草图", "on": "兜孔面", "allow_edge": True, "allow_overlap": True,
             "entities": [{"type": "circle_pattern", "center": [0, 0], "pcd": round(2 * rm, 5), "count": D["balls"], "diameter": round(dw + 0.12, 4)}]},
            {"op": "cut", "id": "兜孔", "sketch": "兜孔草图", "depth": round(yt - (yc - dw / 2 - 0.06), 4), "thread": "none"}]
    r5 = lambda *q: [round(v, 5) for v in q]  # noqa: E731
    for name, sg, back in (("内圈", 1, D["r_bi"]), ("外圈", -1, D["r_bo"])):       # sg=1：接触点在下方内侧；外圈对称
        cx, cy = rm + sg * dl * ca, yc + sg * dl * sa
        hi, lo = rm - sg * 0.2 * dw, rm - sg * 0.4 * dw
        yh, yl = cy - sg * math.sqrt(rg ** 2 - (hi - cx) ** 2), cy + sg * math.sqrt(rg ** 2 - (lo - cx) ** 2)
        e_hi, e_lo = (0, B) if sg > 0 else (B, 0)
        body = [r5(hi, yh), r5(hi, e_hi), r5(back + sg * c, e_hi), r5(back, e_hi + sg * c), r5(back, e_lo - sg * c), r5(back + sg * c, e_lo), r5(lo, e_lo), r5(lo, yl)]
        ops += [{"op": "sketch", "id": name + "_截面", "on": "Front", "entities": [
            {"type": "polyline", "closed": False, "points": body}, {"type": "arc", "start": r5(lo, yl), "end": r5(hi, yh), "mid": r5(cx - sg * rg * ca, cy - sg * rg * sa)},
            {"type": "centerline", "from": [0, 0], "to": [0, B]}]}, {"op": "revolve", "id": name, "sketch": name + "_截面", "angle": 360, "merge": False}]
    return ops + [{"op": "balls", "id": "钢球", "y": yc, "diameter": dw, "pcd": 2 * rm, "count": D["balls"]}]


def rv_parts(res: dict) -> list[dict]:
    D, simple, parts = res["dims"], res["dims"]["level"] == "L1", []
    r5 = lambda v: round(v, 5)  # noqa: E731
    a, e, b, B, y1, y2, y3, t1 = D["a"], D["e"], D["b"], D["B"], D["y1"], D["y2"], D["y3"], D["t1"]
    cranks = [_polar(a, q) for q in RV_CRANKS]

    def add(pid, name, material, look, ops, datums=None, size=None, structure="", bodies=1, colors=()):
        parts.append({"id": pid, "name": name, "kind": "custom", "material": material, "structure": structure,
                      "expect": {"size_mm": [round(v, 3) for v in size] if size else None, "bodies": bodies}, "datums": datums or {},
                      "ops": [{"op": "material", "name": material, "optional": True}] + ops + datum_ops(datums)
                      + [{"op": "appearance", "name": look, "target": "part", "optional": True}]
                      + [{"op": "appearance", "name": q, "target": {"feature": f}, "optional": True} for f, q in colors]})

    def circles(pts, dia):
        return [{"type": "circle", "center": list(p), "diameter": r5(dia)} for p in pts]

    # ---- 针齿壳 ----
    mn, r_bo, c = D["mnt"], D["r_bo"], 0.8
    y0, yt = D["yh0"], D["yh1"]
    ops = rev_ops("本体", [(r_bo, y0, 0.5), (D["r_h"], y0, c), (D["r_h"], D["yf0"]), (D["r_od"], D["yf0"], c), (D["r_od"], D["yf1"], c), (D["r_h"], D["yf1"]), (D["r_h"], yt, c), (r_bo, yt, 0.5),
                         (r_bo, y2), (D["r_in"], y2), (D["r_in"], y1), (r_bo, y1)])
    ops += hole_ops("针齿槽", type="plain", diameter=r5(D["dp"] + 0.01), y=r5(yt), pcd=2 * D["R"], count=D["N"], start_angle=0, through=True, allow_edge=True, allow_overlap=True)
    ops += hole_ops("安装孔", type="plain", diameter=mn["dia"], y=r5(D["yf1"]), points=[_polar(mn["r"], q) for q in mn["angles"]], through=True)
    add("PH", "针齿壳", "合金钢", "机加工钢", ops, {"输出侧轴承座面": y1, "输入侧轴承座面": y2, "法兰面": D["yf1"]}, [2 * D["r_od"], yt - y0, 2 * D["r_od"]], "针齿槽、两端主轴承座、安装法兰、安装孔")
    # ---- 主轴承、油封 ----
    add("MB", "主轴承", "合金钢", "抛光钢", _angular_bearing_ops(D), {"顶面": B}, [2 * r_bo, B, 2 * r_bo], "内圈、外圈、钢球、保持架（40° 角接触）", 3 + D["balls"], [("保持架", "抛光紫铜")])
    sw, rs = D["sw"], r_bo - 0.02
    add("SL", "油封", "橡胶", "橡胶", rev_ops("本体", [(D["r_sh"] + 0.03, 0, 0.12), (rs, 0, 0.2), (rs, sw), (D["r_sh"] + 0.8, sw), (D["r_sh"] + 0.8, 0.6 * sw), (D["r_sh"] + 0.03, 0.4 * sw)]),
        None, [2 * rs, sw, 2 * rs], "唇口、外圆")
    # ---- 输出轴 ----
    o = D["out"]
    ops = rev_ops("本体", [(D["r_cb"], 0, 0.5), (D["r_sh"], 0, 0.8), (D["r_sh"], t1), (D["r_bi"], t1), (D["r_bi"], y1, 0.4), (D["r_cb"], y1)])
    ops += [{"op": "plane", "id": "立柱面", "base": "Top", "offset": y1}]
    ops += [{"op": "sketch", "id": "立柱草图", "on": "立柱面", "entities": [q for p in RV_PILLARS for q in _rounded(_sector(D["win_i"], D["win_o"], D["half"], D["pc"], p), max(1.0, 1.4 * D["wall"] - D["pc"]))]},
            {"op": "extrude", "id": "立柱", "sketch": "立柱草图", "depth": r5(y2 - y1)}]
    ops += hole_ops("支承滚针孔", type="plain", diameter=r5(D["Db"]), y=r5(y1), points=cranks, depth=r5(D["Lj"] + 0.2), axes="曲柄孔轴")
    ops += hole_ops("曲柄轴端孔", type="plain", diameter=r5(D["dj"] + 1.5), y=0, points=cranks, through=True)
    tap = r5(D["Ls"] - D["grip"] + 2)
    ops += hole_ops("立柱螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{D['bs']:g}", y=r5(y2), points=[_polar(D["r_s"], p + s * D["ds"]) for p in RV_PILLARS for s in (-1, 1)], depth=tap)
    thr = dict(type="tapped", size=f"M{o['size']:g}", y=0, depth=o["depth"])
    holes = [(o["r"], v) for v in o["angles"]] + o["inner"]
    even = not o["inner"] and T_even(o["angles"])
    spots = {(round(r, 3), round(q % 360, 2) % 360) for r, q in holes}
    if not (o["given"] and even) and spots == {(r, round((q + 120) % 360, 2) % 360) for r, q in spots}:
        # 三组一样的孔：每个位置按 120° 阵列 3 个，牙可以阵列，不用逐个切
        slots = sorted({(r, round(q, 5)) for r, q in holes if abs((q - RV_PILLARS[0] + 180) % 360 - 180) < 59.9}, reverse=True)
        for k, (r, q) in enumerate(slots, 1):
            ops += hole_ops(f"输出螺纹孔{k}", pcd=r5(2 * r), count=3, start_angle=q, **thr)
    elif even:
        ops += hole_ops("输出螺纹孔", pcd=r5(2 * o["r"]), count=len(o["angles"]), start_angle=r5(o["angles"][0]), **thr)
    else:
        ops += hole_ops("输出螺纹孔", points=[_polar(r, q) for r, q in holes], **thr)
    add("OF", "输出轴", "合金钢", "机加工钢", ops, {"轴承座面": t1, "内端面": y1, "立柱端面": y2}, [2 * D["r_sh"], y2, 2 * D["r_sh"]], "法兰盘、主轴承座、三个立柱、曲柄轴支承孔、安装螺纹孔、中心孔")
    # ---- 支撑法兰（零件 Y=0 是贴立柱的一面） ----
    h = B + D["tl"]
    ops = rev_ops("本体", [(D["r_cb"], 0), (D["r_bi"], 0, 0.4), (D["r_bi"], B), (D["r_sh"], B), (D["r_sh"], h, 0.6), (D["r_cb"], h, 0.5)])
    ops += hole_ops("支承滚针孔", type="plain", diameter=r5(D["Db"]), y=0, points=cranks, depth=r5(D["Lj"] + 0.2))
    ops += hole_ops("曲柄轴孔", type="plain", diameter=r5(D["dj"] + 1.0), y=r5(h), points=cranks, through=True)
    ops += hole_ops("螺钉沉孔", type="counterbore", size=f"M{D['bs']:g}", y=r5(h), points=[_polar(D["r_s"], p + s * D["ds"]) for p in RV_PILLARS for s in (-1, 1)], through=True)
    add("SF", "支撑法兰", "合金钢", "机加工钢", ops, {"轴承座面": B, "外端面": h}, [2 * D["r_sh"], h, 2 * D["r_sh"]], "主轴承座、曲柄轴支承孔、螺钉沉孔、中心孔")
    # ---- 摆线轮 ----
    prof = {"type": "circle", "center": [0, 0], "diameter": r5(2 * D["root"])} if simple else {
        "type": "cycloid_profile", "pins": D["N"], "pin_circle_diameter": 2 * D["R"], "pin_diameter": r5(D["dp"] + 2 * RV_RELIEF), "eccentricity": e, "points_per_lobe": 16}
    win = [q for p in RV_PILLARS for q in _rounded(_sector(D["win_i"], D["win_o"], D["half"], 0.0, p), 1.4 * D["wall"])]
    ops = [{"op": "sketch", "id": "摆线轮草图", "on": "Top", "entities": [prof, {"type": "circle", "center": [0, 0], "diameter": r5(2 * D["r_dc"])}, *circles(cranks, D["De"]), *win]},
           {"op": "extrude", "id": "摆线轮体", "sketch": "摆线轮草图", "depth": b}, {"op": "hole_axes", "id": "曲柄孔轴", "radius": r5(D["De"] / 2), "points": cranks}]
    add("CD", "摆线轮", "合金钢", "拉丝金", ops, {"顶面": b}, None, "摆线齿形、三个曲柄轴孔、三个立柱窗口、中心孔")
    # ---- 曲柄轴（零件 Y=0 是输出轴内端面的位置） ----
    lo, ym, hi, top = -D["Lj"] - 1.6, r5((y2 - y1) / 2), r5(y2 - y1 - 0.3), r5(D["y_g"] + D["bg"] - y1)
    sh = r5(D["y_g"] - y1)
    ct, cd2, cm, _cw = D["circlip"]
    fl = r5(top - D["rec"])
    spl = {"type": "circle", "center": [0, 0], "diameter": D["d_sp"]} if simple else {
        "type": "gear_profile", "module": D["ms"], "teeth": D["zs"], "pressure_angle": 30, "addendum": 0.5, "clearance": 0.25}
    ops = rev_ops("支承段", [(0, lo), (D["dj"] / 2, lo, 0.6), (D["dj"] / 2, sh, 0.3), (0, sh)])
    ops += [{"op": "plane", "id": "偏心面1", "base": "Top", "offset": 0.3}, {"op": "sketch", "id": "偏心草图1", "on": "偏心面1", "entities": circles([(e, 0)], D["de"])},
            {"op": "extrude", "id": "偏心段1", "sketch": "偏心草图1", "depth": r5(ym - 0.3)},
            {"op": "plane", "id": "偏心面2", "base": "Top", "offset": ym}, {"op": "sketch", "id": "偏心草图2", "on": "偏心面2", "entities": circles([(-e, 0)], D["de"])},
            {"op": "extrude", "id": "偏心段2", "sketch": "偏心草图2", "depth": r5(hi - ym)},
            {"op": "plane", "id": "花键面", "base": "Top", "offset": sh}, {"op": "sketch", "id": "花键草图", "on": "花键面", "entities": [spl]},
            {"op": "extrude", "id": "花键", "sketch": "花键草图", "depth": r5(top - sh)}]
    cut = rev_ops("挡圈槽", [(cd2 / 2, fl), (D["d_sp"] / 2 + 1, fl), (D["d_sp"] / 2 + 1, fl + cm), (cd2 / 2, fl + cm)])
    cut[-1]["cut"] = True
    ops += cut + [{"op": "hole_axes", "id": "偏心轴", "radius": r5(D["de"] / 2), "points": [[e, 0], [-e, 0]]}]
    add("CK", "曲柄轴", "合金钢", "抛光钢", ops, {"齿轮安装面": sh}, [2 * e + D["de"], top - lo, max(D["de"], D["dj"])], "两段支承、两段相差 180° 的偏心、花键、挡圈槽")
    # ---- 滚针 ----
    for pid, name, d_in, L in (("NE", "偏心滚针组件", D["de"], b - 0.4), ("NJ", "支承滚针组件", D["dj"], D["Lj"])):
        ops, n, od = _needle_cage_ops(d_in, D["dn"], L)
        add(pid, name, "合金钢", "抛光钢", ops, None, [od, L, od], "滚针、保持架", n + 1, [("保持架", "阳极氧化")])
    # ---- 行星齿轮 ----
    ext = {"type": "circle", "center": [0, 0], "diameter": r5(2 * D["ga"])} if simple else {"type": "gear_profile", "module": D["m"], "teeth": D["z2"], "profile_shift": -0.03}
    bore = {"type": "circle", "center": [0, 0], "diameter": r5(D["d_sp"] + 0.04)} if simple else {**spl, "addendum": 0.6, "clearance": -0.05, "profile_shift": 0.03}
    ops = [{"op": "sketch", "id": "齿轮草图", "on": "Top", "entities": [ext, bore]}, {"op": "extrude", "id": "齿轮体", "sketch": "齿轮草图", "depth": D["bg"]},
           {"op": "plane", "id": "凹台面", "base": "Top", "offset": D["bg"]}, {"op": "sketch", "id": "凹台草图", "on": "凹台面", "entities": circles([(0, 0)], 2 * D["r_rec"])},
           {"op": "cut", "id": "凹台", "sketch": "凹台草图", "depth": D["rec"], "thread": "none"}]
    add("PG", "行星齿轮", "合金钢", "机加工钢", ops, {"顶面": D["bg"]}, None, "渐开线外齿、花键孔、挡圈凹台")
    if D["with_input"]:
        g1 = gear_geometry(D["m"], D["z1"])
        rot = (((D["z1"] + D["z2"]) * 90.0 + 180.0 * D["z2"] - 180.0) / D["z1"]) % (360.0 / D["z1"])
        ent = {"type": "circle", "center": [0, 0], "diameter": r5(2 * g1["ra"])} if simple else {"type": "gear_profile", "module": D["m"], "teeth": D["z1"], "profile_shift": -0.03, "rotation": r5(rot)}
        rsh = math.floor(2 * (g1["rf"] - 0.5)) / 2
        ops = [{"op": "sketch", "id": "齿轮草图", "on": "Top", "entities": [ent]}, {"op": "extrude", "id": "齿轮体", "sketch": "齿轮草图", "depth": D["bg"]},
               {"op": "sketch", "id": "轴草图", "on": "Top", "entities": circles([(0, 0)], 2 * rsh)}, {"op": "extrude", "id": "输入轴段", "sketch": "轴草图", "depth": 3 * D["bg"]}]
        add("IG", "输入齿轮", "合金钢", "抛光钢", ops, None, None, "渐开线外齿、轴段")

    # ---- 针齿销、标准件 ----
    L = r5(y2 - y1 - 0.1)
    add("PN", "针齿销", "合金钢", "拉丝金", rev_ops("本体", [(0, 0), (D["dp"] / 2, 0, 0.2), (D["dp"] / 2, L, 0.2), (0, L)]), None, [D["dp"], L, D["dp"]], "圆柱销")
    parts.append({"id": "SB", "name": "支撑法兰螺钉", "kind": "library", "library_kind": "socket_screw", "params": {"size": f"M{D['bs']:g}", "length": D["Ls"], "thread": D["thread"]}, "expect": {}, "structure": ""})
    parts.append({"id": "CL", "name": "行星齿轮挡圈", "kind": "library", "library_kind": "circlip", "params": {"shaft_diameter": D["d_sp"]}, "expect": {}, "structure": ""})
    return parts


# ================= 装配布局 =================
def rv_layout(res: dict) -> list[dict]:
    D, out = res["dims"], []
    e, b, y1, y2, y3 = D["e"], D["b"], D["y1"], D["y2"], D["y3"]

    def put(part, pos, group, mate=None, host=None, rot=None, inst=None):
        out.append({"part": part, "inst": inst or part, "rot": rot or IDENT, "pos": [round(v, 5) for v in pos], "group": group, "host": host, "mate": mate})

    def on(to, to_datum="Top", datum="Top", dist=0.0, **kw):
        q = {"to": to, "to_datum": to_datum, "datum": datum, **kw}
        if abs(dist) > 1e-9:
            q["distance"] = round(abs(dist), 5)
        return q
    put("PH", [0, 0, 0], "fixed")
    put("MB", [0, D["t1"], 0], "fixed", on("PH", "输出侧轴承座面", "顶面"), inst="MB#1")
    put("MB", [0, y2 + D["B"], 0], "fixed", on("PH", "输入侧轴承座面", "顶面"), rot=FLIP_X, inst="MB#2")
    put("OF", [0, 0, 0], "output", on("PH"))
    put("SF", [0, y2, 0], "output", on("OF", "立柱端面"))
    put("SL", [0, D["yh0"] + 0.2, 0], "fixed", on("PH", dist=D["yh0"] + 0.2))
    for k, q in enumerate(RV_CRANKS, 1):
        x, z = _polar(D["a"], q)
        put("CK", [x, y1, z], "crank", on("OF", "内端面", to_axis=f"曲柄孔轴_{k}"), inst=f"CK#{k}")
    yd = (y1 + D["s"], y1 + D["s"] + b + D["g"])
    put("CD", [e, yd[0], 0], "disc", on("CK#1", dist=D["s"], to_axis="偏心轴_1", axis_name="曲柄孔轴_1"), inst="CD#1")
    put("CD", [-e, yd[1] + b, 0], "disc", on("CK#1", dist=yd[1] + b - y1, to_axis="偏心轴_2", axis_name="曲柄孔轴_1"), rot=RV_FLIP_Z, inst="CD#2")
    for k, q in enumerate(RV_CRANKS, 1):
        x, z = _polar(D["a"], q)
        ck = f"CK#{k}"
        put("PG", [x, D["y_g"], z], "crank", on(ck, "齿轮安装面"), inst=f"PG#{k}")
        put("CL", [x, D["y_g"] + D["bg"] - D["rec"] + 0.02, z], "crank", host=ck, inst=f"CL#{k}")
        put("NJ", [x, y1 - D["Lj"], z], "crank", host=ck, inst=f"NJ#{2 * k - 1}")
        put("NJ", [x, y2, z], "crank", host=ck, inst=f"NJ#{2 * k}")
        put("NE", [x + e, yd[0] + 0.2, z], "crank", host=ck, inst=f"NE#{2 * k - 1}")
        put("NE", [x - e, yd[1] + 0.2, z], "crank", host=ck, inst=f"NE#{2 * k}")
    if D["with_input"]:
        put("IG", [0, D["y_g"], 0], "input", on("PH", dist=D["y_g"]))
    for k in range(D["N"]):
        x, z = _polar(D["R"], 360.0 * k / D["N"])
        put("PN", [x, y1 + 0.05, z], "fixed", host="PH", inst=f"PN#{k + 1}")
    k = 0
    for p in RV_PILLARS:
        for s in (-1, 1):
            k += 1
            x, z = _polar(D["r_s"], p + s * D["ds"])
            put("SB", [x, y3 - D["cbd"], z], "output", host="SF", inst=f"SB#{k}")
    return out


def rv_key_distances(res: dict) -> list[dict]:
    D = res["dims"]
    b, B = D["b"], D["B"]
    rows = [("两片摆线轮之间的间隙", "CD#1", b, "CD#2", b), ("输出轴内端面 → 第一片摆线轮", "OF", D["y1"], "CD#1", 0), ("第二片摆线轮 → 支撑法兰", "CD#2", 0, "SF", 0),
            ("两个主轴承中面距离", "MB#1", B / 2, "MB#2", B / 2), ("支撑法兰外端面 → 行星齿轮", "SF", B + D["tl"], "PG#1", 0), ("针齿壳输入端 → 行星齿轮", "PH", D["yh1"], "PG#1", 0)]
    lay = {q["inst"]: q for q in rv_layout(res)}

    def at(i, y):
        return lay[i]["pos"][1] + lay[i]["rot"][4] * y
    return [{"name": n, "a": [p, round(ya, 5)], "b": [q, round(yb, 5)], "expect": round(at(q, yb) - at(p, ya), 4), "tol": 0.02} for n, p, ya, q, yb in rows]
