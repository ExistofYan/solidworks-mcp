# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.4 谐波减速机设计引擎】输入速比 + 尺寸 → 参数表（带来源）→ 校核 → 每个零件的配方 → 装配位置与配合
# 本文件全部是纯计算，不碰 SolidWorks，可以离线测试。
#
# 整机坐标系：轴线 = Y 轴；Y=0 是柔轮杯底的安装面；+Y 是输入端，−Y 是输出端。
# 每个零件自己的坐标系：轴线 = Y 轴，Y=0 是它的安装端面；所以装配时只差一个轴向高度（螺钉等再加翻转/旋转）。

# 齿形比例（相对模数）。标准 20° 全齿高渐开线在 45° 附近会互相切入，所以用短齿 + 25° 直齿廓；
# 这组比例在速比 30~160 上逐齿检查过，静态位置两轮不相交，最小间隙约 0.08 倍模数。
HARMONIC_TOOTH = {"ha_f": 0.8, "hf_f": 1.0, "ha_c": 0.8, "hf_c": 1.0, "angle": 25.0, "s_f": 1.45, "e_c": 1.65}
DYNAMIC_SPACE = 2.0         # 同齿数刚轮的齿槽宽（模数）：柔轮变形时齿会切向摆动半个模数，槽窄了会卡

# 柔性轴承公开样本（3E/1000 系列，lyprc.com/pro/15.html）：型号 → (外径 D, 内径 d, 宽 B, 球径 Dw, 球数 Z)
FLEX_BEARINGS = {"3E904KAT2": (25, 18.8, 4, 2.381, 21), "3E905KAT2": (32, 24, 5, 3.175, 21),
                 "3E806KAT2": (40, 30, 6, 3.5, 23), "1000907AKIT2": (48.2, 35.8, 8, 4.5, 23),
                 "3E907KAT2": (50, 37, 8, 4.763, 23), "3E809KAT2": (60, 45, 9, 5.556, 23),
                 "1000912AKT2": (80, 60, 12, 7.144, 23)}
SHAFT_SERIES = [8, 10, 12, 15, 17, 20, 25, 30]
TOPOLOGIES_TEXT = {"housed_cup": "带壳体的杯形整机：有壳体、端盖、油封、主轴承。input_bore 给了就是空心孔输入，不给是实心带键轴输入",
                   "housed_hat": "帽形整机：刚轮和波发生器露在外面，柔轮带外翻法兰，主轴承内外圈直接带安装孔，输入是带键槽的孔。手册上的薄型整机多是这种",
                   "component_set": "三件组件：刚轮、柔轮、波发生器，没有壳体和轴承；flexspline_type=cup 杯形 | hat 帽形",
                   "flat_set": "扁平形组件：环形柔轮和两个刚轮，轴向最短", "rv": "MRV（RV）减速机：行星齿轮加摆线针轮两级，不是谐波"}
MODEL_LEVELS = {"L1": "外观模型：看起来像，齿和螺纹省略", "L2": "工程结构模型：真实零件结构、齿形、紧固件和装配关系",
                "L3": "制造级模型：尺寸、公差、材料、工艺都经过验证"}
MODEL_PURPOSES = {"static": "静态结构展示", "assembly": "装配关系验证", "motion": "运动仿真", "manufacture": "工程制造"}


def flex_curve(m, zf, w0, phi):
    """柔轮中线变形：未变形极角 phi 处的点 → (变形后极角, 半径, 法线方向角)。椭圆长轴在 0°。"""
    r = m * zf / 2
    th = phi - w0 / (2 * r) * math.sin(2 * phi)             # 中线不伸长条件下的切向位移
    return th, r + w0 * math.cos(2 * th), th + 2 * w0 / r * math.sin(2 * th)


def _tooth_corners(half_at, u0, u1):
    return [(u0, -half_at(u0)), (u1, -half_at(u1)), (u1, half_at(u1)), (u0, half_at(u0))]


def harmonic_teeth_points(role: str, m: float, zf: int, w0: float) -> list:
    k = HARMONIC_TOOTH
    t = math.tan(k["angle"] * DEG)
    pts = []
    if role == "flexspline":
        prof = _tooth_corners(lambda u: k["s_f"] / 2 - u * t, -k["hf_f"], k["ha_f"])
        for i in range(zf):
            th, R, al = flex_curve(m, zf, w0, 2 * math.pi * i / zf)
            for u, b in prof:
                pts.append((R * math.cos(th) + m * (u * math.cos(al) - b * math.sin(al)),
                            R * math.sin(th) + m * (u * math.sin(al) + b * math.cos(al))))
    elif role in ("circular", "dynamic"):                    # dynamic：扁平形里和柔轮同齿数的那个刚轮，齿槽要宽一点
        r, n = m * (zf + 2) / 2, zf + 2 if role == "circular" else zf
        prof = _tooth_corners(lambda u: (k["e_c"] if role == "circular" else DYNAMIC_SPACE) / 2 - u * t, -k["ha_c"], k["hf_c"])
        for i in range(n):
            a = 2 * math.pi * i / n
            for u, b in prof:
                pts.append(((r + m * u) * math.cos(a) - m * b * math.sin(a), (r + m * u) * math.sin(a) + m * b * math.cos(a)))
    else:
        raise ValueError("harmonic_teeth.role 应为 flexspline、circular 或 dynamic")
    return pts


def harmonic_mesh_check(m: float, zf: int, w0: float, role: str = "circular") -> dict:
    """静态啮合检查：每个齿顶角点到对方齿面的最小间隙（负数 = 干涉），以及长轴处的啮合深度和啮入齿数。"""
    k, zc = HARMONIC_TOOTH, zf + 2 if role == "circular" else zf
    if role != "circular":
        k = {**k, "e_c": DYNAMIC_SPACE}
    rc, t = m * (zf + 2) / 2, math.tan(k["angle"] * DEG)
    cosa = math.cos(k["angle"] * DEG)
    worst, engaged = 1e9, 0
    P = harmonic_teeth_points("flexspline", m, zf, w0)
    for i in range(zf):
        deep = False
        for x, y in (P[4 * i + 1], P[4 * i + 2]):            # 柔轮齿顶两角 → 应落在刚轮齿槽里
            R, a = math.hypot(x, y), math.atan2(y, x)
            u = (R - rc) / m
            if u <= -k["ha_c"]:
                continue
            deep = True
            da = _wrap(a, 2 * math.pi / zc) * R / m
            worst = min(worst, (k["e_c"] / 2 - u * t - abs(da)) * cosa, k["hf_c"] - u)
        engaged += deep
    Q = harmonic_teeth_points(role, m, zf, w0)
    frames = []
    for i in range(zf):
        th, R, al = flex_curve(m, zf, w0, 2 * math.pi * i / zf)
        frames.append((R * math.cos(th), R * math.sin(th), math.cos(al), math.sin(al)))
    for j in range(zc):                                      # 刚轮齿顶角点 → 不能进入柔轮齿体
        for x, y in (Q[4 * j], Q[4 * j + 3]):
            i0 = round((math.atan2(y, x) % (2 * math.pi)) / (2 * math.pi) * zf)
            for i in (i0 - 1, i0, i0 + 1):
                cx, cy, c, s_ = frames[i % zf]
                u, b = ((x - cx) * c + (y - cy) * s_) / m, (-(x - cx) * s_ + (y - cy) * c) / m
                if -k["hf_f"] <= u <= k["ha_f"]:
                    worst = min(worst, (abs(b) - (k["s_f"] / 2 - u * t)) * cosa)
    return {"min_clearance": round(worst * m, 5), "teeth_overlapping": engaged,
            "depth_at_major_axis": round((k["ha_f"] + k["ha_c"]) * m + (w0 - m), 4)}


@sketch_entity("harmonic_teeth")
def _ent_harmonic_teeth(e):
    """{"type":"harmonic_teeth","role":"flexspline"|"circular","module":m,"teeth":柔轮齿数,"w0":径向变形量}"""
    z = e.get("teeth")
    if not isinstance(z, int) or z < 40:
        raise ValueError("harmonic_teeth.teeth（柔轮齿数）应为 ≥40 的整数")
    pts = harmonic_teeth_points(e.get("role"), _posnum(e, "module"), z, float(e.get("w0", 0)))
    if e.get("relief"):                                     # [V3.5] DETAIL：齿顶两角各倒一刀（单位：模数）
        pts = _relieve_tips(pts, float(e["relief"]) * e["module"], e["role"])
    return _closed_poly(pts)


def _relieve_tips(pts, c, role) -> list:
    """每个齿 4 个点里，柔轮的齿顶是第 1、2 点，刚轮（齿槽描述）的齿顶是第 0、3 点。倒角只会减少材料，不影响间隙校核。"""
    n, out = len(pts), []
    tips = (1, 2) if role == "flexspline" else (0, 3)
    for i, p in enumerate(pts):
        if i % 4 not in tips:
            out.append(p)
            continue
        for q in (pts[i - 1], pts[(i + 1) % n]):
            L = math.hypot(q[0] - p[0], q[1] - p[1])
            t = min(c / L, 0.4)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


# ================= 设计 =================
class ParamTable:
    """参数表：记录每个数的来源。user=用户给定 standard=标准/公开样本 calc=几何计算 assumed=经验假设（待确认）。"""

    def __init__(self, given: dict):
        self.given, self.used, self.rows, self.optional = dict(given), set(), {}, {}

    def __call__(self, key, value, source, label, unit="mm"):
        if key in self.given and self.given[key] is not None:
            v = self.given[key]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if not _num(v) or v <= 0:
                    raise ValueError(f"{key} 必须是正数，收到 {v!r}")
                v = type(value)(v) if isinstance(value, int) else float(v)
            self.used.add(key)
            value, source = v, "user"
        elif isinstance(value, float):
            value = round(value, 4)
        self.rows[key] = {"label": label, "value": value, "unit": unit, "source": source}
        return value

    def opt(self, key, value, label, unit="mm"):
        """[V3.14] 平时由公式算、需要时可以指定的数（螺钉数量、分布圆……）。没指定就不占参数表，只列在 more_params 里。"""
        if self.given.get(key) is not None:
            return self(key, value, "calc", label, unit)
        v = round(value, 4) if isinstance(value, float) else value
        self.optional[key] = {"label": label, "value": v, "unit": unit}
        return value

    def leftovers(self, extra=()):
        unknown = sorted(set(self.given) - self.used)
        if unknown:
            raise ValueError(f"未识别的参数 {unknown}；可用：level, purpose, thread, {', '.join([*extra, *self.rows, *self.optional])}")


def _pick(series, target):
    return min(series, key=lambda x: (abs(x - target), x))


def _screw_len(minimum, maximum=None):
    for L in SCREW_LENGTHS:
        if L >= minimum - 1e-9 and (maximum is None or L <= maximum + 1e-9):
            return L
    raise ValueError(f"没有合适的螺钉长度（需要 {minimum:.1f}~{maximum if maximum else '∞'}）")


def split_sources(params: dict) -> tuple[dict, dict]:
    """[V3.14] 每个参数可以写成 {"value": 110, "source": "手册 第12页"}。返回 (纯数值参数, {参数: 出处})。"""
    prm, src = {}, {}
    for k, v in (params or {}).items():
        if isinstance(v, dict) and "value" in v:
            extra = set(v) - {"value", "source", "tolerance"}
            if extra:
                raise ValueError(f"{k} 写成 {{\"value\":…,\"source\":\"手册第几页\"}}，多了 {sorted(extra)}")
            src[k] = str(v.get("source") or "图纸/手册")
            v = v["value"]
        prm[k] = v
    return prm, src


def _mark_sources(T, src: dict) -> None:
    for k, s_ in src.items():
        if k in T.rows and k in T.used:
            T.rows[k].update(source="drawing", **{"from": s_})


FLEX_KEYS = ("id", "od", "width", "ball", "balls")


def _flex_bearing_given(T, prm) -> dict:
    """柔性轴承：型号（公开尺寸表）、{"od","id","width","ball","balls"}，或只给 flex_bearing_od。"""
    v = prm.get("flex_bearing")
    if v is None:
        od = prm.get("flex_bearing_od")
        if od is not None:
            T("flex_bearing_od", float(od), "user", "柔性轴承外径")
        return {"od": float(od)} if od is not None else {}
    T("flex_bearing", None, "user", "柔性轴承型号或尺寸", "")
    if isinstance(v, str):
        if v.strip().upper() not in FLEX_BEARINGS:
            raise ValueError(f"flex_bearing 型号可选 {', '.join(FLEX_BEARINGS)}；别的型号写尺寸 {{\"od\":…,\"id\":…,\"width\":…,\"ball\":…,\"balls\":…}}")
        return dict(zip(("od", "id", "width", "ball", "balls"), FLEX_BEARINGS[v.strip().upper()]))
    if not isinstance(v, dict) or set(v) - set(FLEX_KEYS) or not v.get("od") or not all(_num(x) and x > 0 for x in v.values()):
        raise ValueError("flex_bearing 写型号，或 {\"od\":外径,\"id\":内径,\"width\":宽,\"ball\":球径,\"balls\":球数}（至少给 od）")
    return dict(v)


BEARING_KEYS = ("id", "od", "pitch", "width", "roller")


def main_bearing_spec(v) -> tuple[tuple, dict, str]:
    """[V3.14] 交叉滚子轴承：RB 型号，或自定义尺寸 {"id","od","pitch","width","roller"}。返回 ((d, D, dp, B), 模板参数, 显示名)。"""
    if isinstance(v, dict):
        if set(v) - set(BEARING_KEYS) or not all(_num(x) and x > 0 for x in v.values()) or any(k not in v for k in ("id", "od", "width")):
            raise ValueError("main_bearing 写型号，或 {\"id\":内径,\"od\":外径,\"pitch\":滚子节圆,\"width\":宽,\"roller\":滚子直径}（id、od、width 必填）")
        d, D, B = float(v["id"]), float(v["od"]), float(v["width"])
        dp = float(v.get("pitch") or (d + D) / 2)
        if not d + 4 < dp < D - 4:
            raise ValueError(f"主轴承滚子节圆 {dp:g} 要在内径 {d:g} 和外径 {D:g} 之间，两边各留 2 mm 以上")
        return (d, D, dp, B), {"d": d, "D": D, "dp": dp, "B": B, **({"roller": float(v["roller"])} if v.get("roller") else {})}, f"自定义 {d:g}×{D:g}×{B:g}，节圆 {dp:g}"
    code = str(v).strip().upper()
    if code not in CROSSED_ROLLER:
        raise ValueError(f"main_bearing 可选 {', '.join(CROSSED_ROLLER)}，或写尺寸 {{\"id\":…,\"od\":…,\"pitch\":…,\"width\":…}}")
    return CROSSED_ROLLER[code], {"code": code}, code


def _harmonic_core(T, prm, length):
    """各种整机类型共用的部分：齿数、模数、柔轮壁厚、柔性轴承。length(d) 返回柔轮长度。"""
    ratio = T("ratio", 100.0, "assumed", "速比", "")
    if abs(2 * ratio - round(2 * ratio)) > 1e-9 or not 30 <= ratio <= 160:
        raise ValueError("ratio 应在 30~160，且 2×ratio 为整数（双波：柔轮齿数 = 2×速比）")
    zf = int(round(2 * ratio))
    zc = zf + 2
    if "module" in prm:
        m = T("module", 0.3, "user", "模数")
        d = m * zf
        T("pitch_diameter", d, "calc", "柔轮分度圆直径")
        if "pitch_diameter" in prm and abs(prm["pitch_diameter"] - d) > 0.01:
            raise ValueError(f"module 与 pitch_diameter 矛盾：{m}×{zf} = {d:g}")
    else:
        want = float(prm.get("pitch_diameter") or 60.0)
        T("pitch_diameter", 60.0, "assumed", "柔轮分度圆直径（目标值）")
        m = T("module", nearest_module(want / zf, series2=True), "calc", "模数（取 GB/T 1357 系列最近值）")
        d = m * zf
        T.rows["pitch_diameter"].update(value=round(d, 4), requested=want)
        T.used.add("pitch_diameter")
    if not 28 <= d <= 125:
        raise ValueError(f"分度圆直径 {d:.1f} 超出本引擎范围 28~125 mm")
    k = HARMONIC_TOOTH
    w0 = m * T("deformation_factor", 1.0, "assumed", "径向变形系数 w0/m（一般 0.9~1.1）", "")

    # ---- 柔轮 ----
    fbc = _flex_bearing_given(T, prm)
    if fbc.get("od"):                                       # [V3.14] 柔性轴承外径是图纸值：齿圈壁厚反过来由它决定
        want = m * zf / 2 - k["hf_f"] * m - fbc["od"] / 2
        if not 0.006 * d <= want <= 0.045 * d:
            raise ValueError(f"柔性轴承外径 {fbc['od']:g} 和柔轮对不上：齿根圆 {m * zf - 2 * k['hf_f'] * m:.2f}，齿圈壁厚会是 {want:.2f}（应在 {0.006 * d:.2f}~{0.045 * d:.2f}）。"
                             f"外径应在 {m * zf - 2 * m - 0.09 * d:.2f}~{m * zf - 2 * m - 0.012 * d:.2f}，或改 module / pitch_diameter")
        if "flexspline_wall" in prm and abs(prm["flexspline_wall"] - want) > 0.005:
            raise ValueError(f"flex_bearing_od 与 flexspline_wall 矛盾：外径 {fbc['od']:g} 对应壁厚 {want:.3f}")
        wall = T("flexspline_wall", want, "calc", "柔轮齿圈壁厚（由柔性轴承外径反算）")
    else:
        wall = T("flexspline_wall", max(0.0125 * d, 0.3), "assumed", "柔轮齿圈壁厚（经验 0.01~0.03 d，取 0.0125 d）")
    body_wall = T("flexspline_body_wall", 0.8 * wall, "assumed", "柔轮筒体壁厚（经验 0.6~0.9 倍齿圈壁厚）")
    rf = m * zf / 2 - k["hf_f"] * m
    r_in = rf - wall
    b = T("tooth_width", round(0.17 * d, 1), "assumed", "齿宽")
    L = length(d)

    # ---- 柔性轴承与凸轮 ----
    DB = 2 * r_in
    near = min(FLEX_BEARINGS, key=lambda c: abs(FLEX_BEARINGS[c][0] - DB))
    dB = T("flex_bearing_id", fbc.get("id") or round(0.75 * DB, 2), "assumed", "柔性轴承内径（公开样本比例 d≈0.75 D）")
    Bf = T("flex_bearing_width", fbc.get("width") or round(0.15 * DB, 1), "assumed", "柔性轴承宽（公开样本比例 B≈0.15 D）")
    dw = T("flex_ball_diameter", fbc.get("ball") or round(0.0926 * DB, 3), "assumed", "柔性轴承球径（公开样本比例 Dw≈0.093 D）")
    zb = T("flex_ball_count", int(fbc.get("balls") or 23), "standard", "柔性轴承球数（公开样本 21~23）", "")
    t_ring = ((DB - dB) / 2 - dw) / 2 - 0.015
    if t_ring < 0.3:
        raise ValueError("柔性轴承套圈太薄：减小 flex_ball_diameter 或 flex_bearing_id")
    return ratio, zf, zc, m, d, k, w0, wall, body_wall, rf, r_in, b, L, DB, near, dB, Bf, dw, zb, t_ring


def harmonic_engineer_py(params: dict) -> dict:
    """完整设计：返回 params（带来源）、checks、dims（内部尺寸）、level、notes。"""
    raw = dict(params or {})
    topo = topology_of(raw)
    if topo == "rv":
        return rv_engineer(raw)
    if topo != "housed_cup":
        return compact_engineer(raw, topo)
    if raw.get("max_od") is not None:
        return solve_cup_envelope(raw)
    prm, src = split_sources({k: v for k, v in raw.items() if k not in ("topology", "flexspline_type", "targets")})
    level = str(prm.pop("level", "L2")).upper()
    purpose = prm.pop("purpose", "assembly")
    thread = prm.pop("thread", "auto")
    if level not in MODEL_LEVELS:
        raise ValueError(f"level 应为 {sorted(MODEL_LEVELS)}")
    if purpose not in MODEL_PURPOSES:
        raise ValueError(f"purpose 应为 {sorted(MODEL_PURPOSES)}")
    thread_mode(thread)
    input_type = check_input_type(prm.pop("input_type", None), prm)
    bore = prm.pop("input_bore", None)
    T = ParamTable(prm)
    ratio, zf, zc, m, d, k, w0, wall, body_wall, rf, r_in, b, L, DB, near, dB, Bf, dw, zb, t_ring = _harmonic_core(
        T, prm, lambda d: T("cup_length", round(0.6 * d, 1), "assumed", "柔轮杯长（传统杯形约 1~1.25 d，短杯约 0.5~0.7 d）"))
    r_fs = max(r_in + body_wall, rf + w0 + (k["hf_f"] + k["ha_f"]) * m)

    # ---- 主轴承 ----
    b1, b2 = nearest_screw(0.05 * d), nearest_screw(0.065 * d)
    b1 = screw_size(T("small_screw", f"M{b1:g}", "assumed", "小螺钉规格（柔轮、压环、端盖、透盖）", ""))
    b2 = screw_size(T("main_screw", f"M{b2:g}", "assumed", "主螺钉规格（刚轮、输入端盖）", ""))
    cb1, cb2 = SOCKET_SCREWS[b1][6], SOCKET_SCREWS[b2][6]
    ra_c = m * zc / 2 + k["hf_c"] * m
    cs_min = float(math.ceil(2 * (ra_c + cb2 + 4.6)))
    fit = [c for c, v in CROSSED_ROLLER.items() if v[1] <= (prm.get("circular_spline_od") or cs_min) + 2]
    if not fit and "main_bearing" not in prm:
        raise ValueError("尺寸太小，没有合适的交叉滚子轴承；可以用 main_bearing 写自定义尺寸")
    code = T("main_bearing", max(fit, key=lambda c: CROSSED_ROLLER[c][1], default=None), "standard", "输出端交叉滚子轴承（THK RB 公开样本）", "")
    (bd, bD, bdp, bB), crb, _nm = main_bearing_spec(code)
    cg = crossed_roller_geometry(bd, bD, bdp, bB, crb.get("roller"))
    r_ir, r_or = cg["inner_ring_od"] / 2, cg["outer_ring_id"] / 2
    r_cav = round(max(r_or + 0.2, r_fs + 1.2), 2)            # 壳体内腔半径
    r_p4 = max((ra_c + 0.5 + cs_min / 2) / 2, r_cav + SOCKET_SCREWS[b2][7] / 2 + 1.0)      # 刚轮螺钉分布圆半径
    cs_od = T("circular_spline_od", max(cs_min, float(math.ceil(2 * (r_p4 + cb2 / 2 + 1.0)))), "assumed", "刚轮外径")
    r_lip = r_ir - 0.8                                       # 输出法兰、压环压在内圈上的最大半径

    # ---- 杯底连接 ----
    r_hub = min(0.27 * d, bd / 2 - cb1 - 1.4)
    dk1 = SOCKET_SCREWS[b1][1]
    r_p1 = r_hub - dk1 / 2 - 0.6
    r_pilot = max(min(r_p1 - dk1 / 2 - 0.8, 0.12 * d), 1.0)
    n1 = 8 if 2 * r_p1 * math.sin(math.pi / 8) >= dk1 + 0.4 else 6
    if r_p1 - dk1 / 2 - 0.4 < r_pilot or 2 * r_p1 * math.sin(math.pi / n1) < dk1 + 0.2:
        raise ValueError("杯底空间不够放螺钉：减小 small_screw 或增大尺寸")
    n1 = T.opt("flexspline_screw_count", n1, "柔轮螺钉数量", "")
    pcd1 = T.opt("flexspline_screw_pcd", 2 * r_p1, "柔轮螺钉分布圆")
    r_p1 = pcd1 / 2 if "flexspline_screw_pcd" in prm else r_p1
    th = T("hub_thickness", round(max(2.0, 0.05 * d), 1), "assumed", "柔轮杯底凸缘厚")
    td = T("diaphragm_thickness", round(max(0.5, 0.0167 * d), 2), "assumed", "柔轮膜片厚")
    tp = T("press_plate_thickness", round(max(2.0, 0.05 * d), 1), "assumed", "柔轮压板厚")
    s_cr = round(cbore_depth(b1) + 1.6, 1)                   # 内圈压环厚
    gap_d = 0.5                                             # 膜片下表面离压环的间隙

    # ---- 轴向位置（整机坐标）----
    Y = {"hub": 0.0, "crb_top": -s_cr, "crb_bot": -s_cr - bB}
    t_ec = round(cbore_depth(b1) + 2.6, 1)
    Y["ec_bot"] = Y["crb_bot"] - t_ec
    Y["of_bot"] = Y["ec_bot"] - 1.5
    b_cs = b + 2.0
    Y["cs_bot"] = L - b - 1.0
    Y["cs_top"] = Y["cs_bot"] + b_cs
    Y["hs_top"] = Y["cs_top"] + 2.0
    Y["teeth_bot"], Y["teeth_mid"] = L - b, L - b / 2
    Y["fb_bot"], Y["fb_top"] = Y["teeth_mid"] - Bf / 2, Y["teeth_mid"] + Bf / 2
    cam_lip = round(max(0.8, 0.02 * d), 1)
    Y["cam_bot"] = Y["fb_bot"] - cam_lip

    # ---- 输入轴系 ----
    ds = T("input_shaft_diameter", _pick(SHAFT_SERIES, 0.2 * d), "assumed", "输入轴直径（凸轮座与外伸端）")
    if ds not in SHAFT_SERIES:
        raise ValueError(f"input_shaft_diameter 可选 {SHAFT_SERIES}")
    db = min(x for x in (10, 12, 15, 17, 20, 25, 30, 35) if x >= ds + 2)
    bcode = T("input_bearing", {10: "6000", 12: "6001", 15: "6002", 17: "6003", 20: "6004", 25: "6005", 30: "6006", 35: "6007"}[db],
              "standard", "输入端深沟球轴承（GB/T 276）", "")
    if bcode not in BEARINGS:
        raise ValueError(f"input_bearing 可选 {', '.join(BEARINGS)}")
    db, dD, dBw = BEARINGS[bcode]
    if db not in CIRCLIPS or db <= ds:
        raise ValueError("输入轴承内径必须大于输入轴直径，且有对应挡圈")
    H = (dD - db) / 2
    r_col = round(db / 2 + 0.22 * H, 2)                      # 轴肩、隔套外半径：小于内圈挡边
    r_ocl = round(dD / 2 - 0.22 * H, 2)                      # 外圈止口内半径：大于外圈挡边
    lip = 2.5
    ls = T("bearing_spacer", round(max(4.0, 0.08 * d), 1), "assumed", "两轴承间隔套长")
    Y["db1"] = Y["hs_top"] + lip
    Y["sp"] = Y["db1"] + dBw
    Y["db2"] = Y["sp"] + ls
    Y["boss_top"] = Y["db2"] + dBw
    c1, c2 = CIRCLIPS[ds], CIRCLIPS[db]
    seal_D, seal_b = OIL_SEALS[ds]
    h_rel = round(c2[2] + 1.6, 2)
    t_sc = round(h_rel + 1.5 + seal_b, 2)
    Y["seal"] = Y["boss_top"] + h_rel + 1.5
    Y["sc_top"] = Y["boss_top"] + t_sc
    r_boss = round(dD / 2 + cb1 + 2.4, 1)
    r_boss = max(r_boss, round(seal_D / 2 + cb1 + 2.0, 1))
    Y["sh_bot"] = Y["cam_bot"] - c1[2] - 1.5
    ext = T("input_extension", round(max(2.0 * ds, 16.0), 1), "assumed", "输入轴外伸长度")
    Y["sh_top"] = Y["sc_top"] + ext
    key = key_for_shaft(ds)
    cam_w = Y["fb_top"] - Y["cam_bot"]
    key_L = math.floor(2 * (cam_w - 1.0)) / 2
    if key_L <= key["b"] + 0.5:
        raise ValueError("凸轮太薄，放不下平键：增大 flex_bearing_width")

    # ---- 壳体 ----
    w_h = max(cb2, cb1) + 3.0
    hs_od = T("housing_od", float(math.ceil(max(bD, cs_od) + 2 * w_h)), "assumed", "壳体外径")
    r_p5 = (cs_od / 2 + hs_od / 2) / 2
    r_p3 = (bD / 2 + hs_od / 2) / 2
    dh2 = SOCKET_SCREWS[b2][5]
    mf_od = T("mount_flange_od", float(math.ceil(hs_od + 2 * (dh2 + 5))), "assumed", "壳体安装法兰外径")
    mf_t = T("mount_flange_thickness", round(max(5.0, 0.12 * d), 1), "assumed", "壳体安装法兰厚")
    n_main = T("main_screw_count", 8, "assumed", "主螺钉数量（刚轮、端盖、安装孔）", "")
    r_p2 = (r_hub + 0.3 + bd / 2) / 2                         # 压环螺钉
    r_out = (r_pilot + bd / 2) / 2 if d < 40 else bd / 2 - 0.28 * bd / 2     # 输出螺纹孔分布圆半径
    out_screw = screw_size(T("output_screw", f"M{nearest_screw(0.075 * d):g}", "assumed", "输出法兰螺纹孔规格", ""))
    t_ic = round(cbore_depth(b2) + 3.4, 1)
    # [V3.14] 每一处连接的数量和分布圆都可以单独指定
    J = {}
    for jk, label, cnt, r in (("press_ring_screw", "压环螺钉", 6, r_p2), ("output_cover_screw", "输出端盖螺钉", n_main, r_p3), ("circular_spline_screw", "刚轮螺钉", n_main, r_p4),
                               ("input_cover_screw", "输入端盖螺钉", n_main, r_p5), ("mount_hole", "壳体安装孔", n_main, (hs_od + mf_od) / 4), ("output_hole", "输出法兰螺纹孔", 6, r_out)):
        c = T.opt(jk + "_count", cnt, label + "数量", "")
        p = T.opt(jk + "_pcd", 2 * r, label + "分布圆")
        J[jk] = (c, r if jk + "_pcd" not in prm else p / 2)
    (n_p2, r_p2), (n_p3, r_p3), (n_p4, r_p4), (n_p5, r_p5), (n_mt, r_mt), (n_out, r_out) = J.values()

    # ---- 螺钉长度 ----
    P1, P2 = SOCKET_SCREWS[b1][0], SOCKET_SCREWS[b2][0]
    L1 = _screw_len(th + tp + 1.5 * b1)
    seat2 = Y["hub"] - cbore_depth(b1)                        # 压环顶面在 Y=0
    L2 = _screw_len(seat2 - Y["crb_top"] + 1.5 * b1)
    seat3 = Y["ec_bot"] + cbore_depth(b1)
    L3 = _screw_len(Y["crb_bot"] - seat3 + 1.5 * b1)
    seat4 = Y["cs_top"] - cbore_depth(b2)
    L4 = _screw_len(seat4 - Y["cs_bot"] + 1.5 * b2)
    seat5 = Y["hs_top"] + t_ic - cbore_depth(b2)
    L5 = _screw_len(seat5 - Y["hs_top"] + 1.5 * b2)
    seat6 = Y["sc_top"] - cbore_depth(b1)
    L6 = _screw_len(seat6 - Y["boss_top"] + 1.5 * b1)
    T.leftovers(("topology", "max_od", "input_type", "input_bore", "targets"))
    _mark_sources(T, src)

    D = dict(m=m, zf=zf, zc=zc, d=d, w0=w0, wall=wall, body_wall=body_wall, rf=rf, r_in=r_in, r_fs=r_fs, b=b, L=L, DB=DB, dB=dB,
             Bf=Bf, dw=dw, zb=zb, t_ring=t_ring, b1=b1, b2=b2, ra_c=ra_c, cs_od=cs_od, code=code, bd=bd, bD=bD, bB=bB,
             r_ir=r_ir, r_or=r_or, r_lip=r_lip, r_hub=r_hub, r_p1=r_p1, r_pilot=r_pilot, n1=n1, th=th, td=td, tp=tp,
             s_cr=s_cr, gap_d=gap_d, t_ec=t_ec, b_cs=b_cs, cam_lip=cam_lip, cam_w=cam_w, ds=ds, bcode=bcode, db=db, dD=dD,
             dBw=dBw, r_col=r_col, r_ocl=r_ocl, lip=lip, ls=ls, h_rel=h_rel, t_sc=t_sc, seal_D=seal_D, seal_b=seal_b,
             r_boss=r_boss, key=key, key_L=key_L, hs_od=hs_od, r_cav=r_cav, r_p2=r_p2, r_p3=r_p3, r_p4=r_p4, r_p5=r_p5,
             mf_od=mf_od, mf_t=mf_t, n_main=n_main, r_out=r_out, out_screw=out_screw, t_ic=t_ic, P1=P1, P2=P2,
             L1=L1, L2=L2, L3=L3, L4=L4, L5=L5, L6=L6, seat2=seat2, seat3=seat3, seat4=seat4, seat5=seat5, seat6=seat6,
             ext=ext, Y=Y, level=level, thread=thread, topology="housed_cup", crb=crb, input_type=input_type, rows=T.rows,
             n_p2=n_p2, n_p3=n_p3, n_p4=n_p4, n_p5=n_p5, n_mt=n_mt, r_mt=r_mt, n_out=n_out, given=sorted(T.used))
    if input_type == "bore":
        wave_hub(T, D, bore if bore is not None else ds, src.get("input_bore"))
    checks = harmonic_checks(D)
    pending = [{"key": q, **v} for q, v in T.rows.items() if v["source"] == "assumed"]
    notes = [f"模型等级 {level}：{MODEL_LEVELS[level]}；用途：{MODEL_PURPOSES[purpose]}",
             "柔轮和柔性轴承按装入波发生器后的变形状态（椭圆长轴在 X 方向）建模，所以静态装配不会穿插",
             "筒体到齿圈的过渡用多层微小台阶近似锥形变形；柔性轴承套圈没有画沟道",
             f"按尺寸最接近的公开柔性轴承是 {near}（外径 {FLEX_BEARINGS[near][0]}），本机柔性轴承外径 {DB:.2f}，不是标准件"]
    if abs(d - (prm.get("pitch_diameter") or d)) > 0.02 * d:
        notes.append(f"模数取标准系列后，柔轮分度圆是 {d:g}，不是要求的 {prm['pitch_diameter']:g}；要精确尺寸请直接给 module")
    if purpose == "motion":
        notes.append("运动仿真限制：柔轮是刚体，转动波发生器时变形不会跟着走；只能演示输入/输出转速比，不能模拟真实啮合")
    if level == "L3" or purpose == "manufacture":
        notes.append("达不到 L3：本引擎没有经过验证的公差、材料、热处理和真实齿形数据。模型按 L2 几何生成，不能直接用于加工")
    if input_type == "bore":
        notes.append("空心孔输入：没有输入轴、轴承和端盖，电机法兰直接装在壳体输入端的螺纹孔上")
    return finish_design(T, D, {"design": "harmonic", "topology": "housed_cup", "level": level, "purpose": purpose, "params": T.rows, "pending": pending, "checks": checks,
                                "ok": all(c["ok"] for c in checks), "notes": notes, "dims": D, "nearest_flex_bearing": near}, raw)


def harmonic_checks(D: dict) -> list[dict]:
    Y, out = D["Y"], []

    def ck(name, value, minimum, unit="mm"):
        out.append({"name": name, "value": round(value, 4), "min": minimum, "unit": unit, "ok": value >= minimum - 1e-9})
    mesh = harmonic_mesh_check(D["m"], D["zf"], D["w0"])
    ck("齿面最小间隙（静态，负数=齿形干涉）", mesh["min_clearance"], 0.0)
    ck("长轴处啮合深度 / 模数", mesh["depth_at_major_axis"] / D["m"], 1.0, "")
    ck("柔轮与刚轮齿数差", D["zc"] - D["zf"], 2, "")
    ck("柔轮与壳体内腔径向间隙", D["r_cav"] - D["r_fs"], 1.0)
    ck("壳体内腔避开主轴承内圈", D["r_cav"] - D["r_ir"], 0.5)
    ck("主轴承外圈轴向定位宽度", D["bD"] / 2 - D["r_cav"], 1.5)
    s1, s2 = SOCKET_SCREWS[D["b1"]], SOCKET_SCREWS[D["b2"]]
    ck("刚轮螺纹孔到壳体内腔壁厚", D["r_p4"] - s2[7] / 2 - D["r_cav"], 0.9)
    ck("刚轮沉孔到齿根壁厚", D["r_p4"] - s2[6] / 2 - D["ra_c"], 0.8)
    ck("刚轮沉孔到外圆壁厚", D["cs_od"] / 2 - D["r_p4"] - s2[6] / 2, 0.8)
    ck("端盖螺钉孔到壳体外圆壁厚", D["hs_od"] / 2 - D["r_p5"] - s2[6] / 2, 0.9)
    ck("刚轮座孔到端盖螺纹孔壁厚", D["r_p5"] - s2[7] / 2 - D["cs_od"] / 2, 0.9)
    ck("主轴承座孔到输出端盖螺纹孔壁厚", D["r_p3"] - s1[7] / 2 - D["bD"] / 2, 0.9)
    ck("输入轴凸台与端盖螺钉头间隙", D["r_p5"] - s2[1] / 2 - D["r_boss"], 0.5)
    ck("压环螺钉沉孔到凸缘孔壁厚", D["r_p2"] - s1[6] / 2 - D["r_hub"] - 0.3, 0.4)
    ck("输入轴下端与柔轮螺钉头轴向间隙", Y["sh_bot"] - (D["th"] + D["tp"] + s1[2]), 0.5)
    ck("凸轮下端与柔轮螺钉头轴向间隙", Y["cam_bot"] - (D["th"] + D["tp"] + s1[2]), 0.5)
    ck("凸轮壁厚（短轴方向，内孔到外缘）", D["dB"] / 2 - D["w0"] - D["ds"] / 2 - D["key"]["t2"], 1.0)
    ck("柔轮筒体段长度", Y["teeth_bot"] - D["th"] - D["td"] - 2, 3.0)
    ck("输出法兰内螺纹剩余厚度", -Y["of_bot"] - (D["L1"] - D["th"] - D["tp"]) - 2 * D["P1"], 1.0)
    ck("刚轮螺钉座下厚度", D["seat4"] - Y["cs_bot"], 1.0)
    s2h = SOCKET_SCREWS[D["b2"]][5]
    ck("安装孔到法兰外圆壁厚", D["mf_od"] / 2 - D["r_mt"] - s2h / 2, 1.0)      # [V3.14] 法兰外径小于壳体外径时截面会自相交，这里先拦下
    ck("安装孔到壳体外圆壁厚", D["r_mt"] - s2h / 2 - D["hs_od"] / 2, 0.5)
    for key, n_, r_, dia in (("flexspline_screw", "n1", "r_p1", s1[1]), ("press_ring_screw", "n_p2", "r_p2", s1[6]), ("output_cover_screw", "n_p3", "r_p3", s1[6]),
                             ("circular_spline_screw", "n_p4", "r_p4", s2[6]), ("input_cover_screw", "n_p5", "r_p5", s2[6]), ("mount_hole", "n_mt", "r_mt", s2[1])):
        if {key + "_count", key + "_pcd"} & set(D["given"]):
            ck(f"相邻孔的间隔（{D['rows'].get(key + '_count', D['rows'].get(key + '_pcd'))['label']}）", 2 * D[r_] * math.sin(math.pi / D[n_]) - dia, 0.3)
    if {"flexspline_screw_pcd", "small_screw"} & set(D["given"]):
        ck("柔轮螺钉头到凸缘外圆", D["r_hub"] - D["r_p1"] - s1[1] / 2, 0.2)
        ck("柔轮螺钉头到定位孔", D["r_p1"] - s1[1] / 2 - D["r_pilot"], 0.2)
    if "output_hole_pcd" in D["given"]:
        ck("输出螺纹孔到法兰外圆壁厚", D["r_lip"] - D["r_out"] - D["out_screw"] / 2, 1.0)
    if D["input_type"] == "bore":
        out = [c for c in out if "输入轴" not in c["name"] and "凸轮壁厚" not in c["name"]] + wave_hub_checks(D)
    return out


# ================= 零件 =================
def harmonic_parts(res: dict) -> list[dict]:
    """零件清单：id、中文名、材料、配方 ops、预期外形、来源（custom 自制 / library 标准件库）。"""
    if res["dims"]["topology"] != "housed_cup":
        return rv_parts(res) if res["dims"]["topology"] == "rv" else compact_parts(res)
    D, Y = res["dims"], res["dims"]["Y"]
    m, zf, w0, L, b = D["m"], D["zf"], D["w0"], D["L"], D["b"]
    b1, b2, n = D["b1"], D["b2"], D["n_main"]
    s1, s2 = SOCKET_SCREWS[b1], SOCKET_SCREWS[b2]
    simple = D["level"] == "L1"
    parts: list[dict] = []
    r5 = lambda v: round(v, 5)  # noqa: E731

    def add(pid, name, material, look, ops, datums=None, size=None, functions="", bodies=1):
        parts.append({"id": pid, "name": name, "kind": "custom", "material": material, "structure": functions,
                      "expect": {"size_mm": [round(v, 3) for v in size] if size else None, "bodies": bodies}, "datums": datums or {},
                      "ops": [{"op": "material", "name": material, "optional": True}] + ops + datum_ops(datums)
                      + [{"op": "appearance", "name": look, "target": "part", "optional": True}]})

    def lib(pid, name, kind, params, functions=""):
        parts.append({"id": pid, "name": name, "kind": "library", "library_kind": kind, "params": params, "expect": {},
                      "structure": functions})

    # --- 输出法兰（local 0 = of_bot）---
    o = -Y["of_bot"]
    y_top, y_seat, y_lip = o, o + Y["crb_top"], o + Y["crb_bot"]
    dep1 = D["L1"] - D["th"] - D["tp"] + 2 * D["P1"]
    dep2 = D["L2"] - (D["seat2"] - Y["crb_top"]) + 2 * D["P1"]
    rl = D["r_lip"]
    add("OF", "输出法兰", "合金钢", "机加工钢",
        rev_ops("本体", [(0, 0), (rl, 0, 0.5), (rl, y_lip), (D["bd"] / 2, y_lip), (D["bd"] / 2, y_seat, 0.3), (D["r_hub"], y_seat),
                        (D["r_hub"], y_top, 0.3), (D["r_pilot"] - 0.02, y_top), (D["r_pilot"] - 0.02, y_top + 0.7 * D["th"], 0.2),
                        (0, y_top + 0.7 * D["th"])])
        + hole_ops("柔轮螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b1:g}", y=r5(y_top), pcd=r5(2 * D["r_p1"]), count=D["n1"], depth=dep1)
        + hole_ops("压环螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b1:g}", y=r5(y_seat), pcd=r5(2 * D["r_p2"]), count=D["n_p2"], depth=dep2)
        + hole_ops("输出螺纹孔", type="tapped", size=f"M{D['out_screw']:g}", y=0, pcd=r5(2 * D["r_out"]), count=D["n_out"],
                   start_angle=180.0 / D["n_out"], depth=min(2 * D["out_screw"], 0.6 * (y_seat)))
        + hole_ops("定位销孔", type="plain", diameter=max(2, round(0.05 * D["d"])), y=0, pcd=r5(2 * D["r_out"]), count=2,
                   depth=min(5, 0.4 * y_seat)),
        {"轴承座端面": y_lip, "轴承压紧面": y_seat, "柔轮安装面": y_top}, [2 * rl, y_top + 0.7 * D["th"], 2 * rl],
        "法兰面、轴承座、柔轮定位止口、连接螺纹孔、销孔")
    # --- 主轴承 ---
    lib("CRB", "交叉滚子轴承", "crossed_roller_real", D["crb"], "内圈、外圈、交叉滚子")
    # --- 内圈压环 ---
    add("CR", "内圈压环", "合金钢", "机加工钢",
        rev_ops("本体", [(D["r_hub"] + 0.2, 0), (rl, 0), (rl, D["s_cr"], 0.4), (D["r_hub"] + 0.2, D["s_cr"], 0.3)])
        + hole_ops("螺钉沉孔", type="counterbore", size=f"M{b1:g}", y=D["s_cr"], pcd=r5(2 * D["r_p2"]), count=D["n_p2"], through=True),
        {"顶面": D["s_cr"]}, [2 * rl, D["s_cr"], 2 * rl], "压紧面、沉头孔")
    # --- 壳体（local 0 = crb_bot）---
    o = -Y["crb_bot"]
    ht, hcs, hsh = o + Y["hs_top"], o + Y["cs_bot"], o + Y["crb_top"]
    R, Rf, Rc = D["hs_od"] / 2, D["mf_od"] / 2, D["cs_od"] / 2
    add("HS", "壳体", "6061 合金", "喷砂铝",
        rev_ops("本体", [(D["bD"] / 2, 0, 0.5), (Rf, 0, 0.8), (Rf, D["mf_t"], 0.8), (R, D["mf_t"]), (R, ht, 0.8), (Rc, ht, 0.4),
                        (Rc, hcs), (D["r_cav"], hcs), (D["r_cav"], hsh), (D["bD"] / 2, hsh)])
        + hole_ops("输出端盖螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b1:g}", y=0, pcd=r5(2 * D["r_p3"]), count=D["n_p3"],
                   depth=D["L3"] - (Y["crb_bot"] - D["seat3"]) + 2 * D["P1"])
        + hole_ops("刚轮螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b2:g}", y=r5(hcs), pcd=r5(2 * D["r_p4"]), count=D["n_p4"],
                   depth=min(D["L4"] - (D["seat4"] - Y["cs_bot"]) + 2 * D["P2"], hcs - hsh - 0.5))
        + hole_ops("输入端盖螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b2:g}", y=r5(ht), pcd=r5(2 * D["r_p5"]), count=D["n_p5"],
                   start_angle=180.0 / D["n_p5"], depth=D["L5"] - (D["seat5"] - Y["hs_top"]) + 2 * D["P2"])
        + hole_ops("安装通孔", type="clearance", size=f"M{b2:g}", y=0, pcd=r5(2 * D["r_mt"]), count=D["n_mt"], start_angle=180.0 / D["n_mt"],
                   depth=D["mf_t"]),
        {"主轴承挡肩": hsh, "刚轮安装面": hcs, "输入端盖安装面": ht}, [2 * Rf, ht, 2 * Rf],
        "外壳、主轴承座孔、刚轮座孔、安装法兰、螺纹孔")
    # --- 输出端盖 ---
    ri = D["r_lip"] + 0.5
    te = D["t_ec"]
    add("EC", "输出端盖", "6061 合金", "喷砂铝",
        rev_ops("本体", [(ri, 0, 0.3), (R, 0, 0.8), (R, te), (D["r_or"] + 0.6, te), (D["r_or"] + 0.6, te - 0.5), (ri, te - 0.5)])
        + hole_ops("螺钉沉孔", type="counterbore", size=f"M{b1:g}", y=0, pcd=r5(2 * D["r_p3"]), count=D["n_p3"], through=True),
        {"顶面": te}, [2 * R, te, 2 * R], "外圈压紧面、迷宫间隙、沉头孔")
    # --- 柔轮 ---
    add("FS", "柔轮", "合金钢", "抛光钢", _flexspline_ops(D, simple), {"杯口端面": L, "齿宽中面": Y["teeth_mid"]},
        [2 * (rf_tip(D) + w0), L, 2 * max(rf_tip(D) - w0, D["r_in"] + D["body_wall"])], "薄壁杯体、膜片、杯底凸缘、外齿圈")
    add("PP", "柔轮压板", "合金钢", "机加工钢",
        rev_ops("本体", [(D["r_pilot"], 0), (D["r_hub"], 0), (D["r_hub"], D["tp"], 0.4), (D["r_pilot"], D["tp"], 0.2)])
        + hole_ops("螺钉通孔", type="clearance", size=f"M{b1:g}", y=0, pcd=r5(2 * D["r_p1"]), count=D["n1"], depth=D["tp"]),
        {"顶面": D["tp"]}, [2 * D["r_hub"], D["tp"], 2 * D["r_hub"]], "压紧面、通孔")
    # --- 刚轮 ---
    bore = [{"type": "circle", "center": [0, 0], "diameter": r5(2 * D["ra_c"])} if simple else
            {"type": "harmonic_teeth", "role": "circular", "module": m, "teeth": zf, "w0": w0}]
    add("CS", "刚轮", "普通碳钢", "机加工钢",                   # 先做带倒角的毛坯再切内齿，不用在上千条齿边里选倒角边
        rev_ops("齿圈毛坯", [(0, 0), (Rc, 0, 0.5), (Rc, D["b_cs"], 0.5), (0, D["b_cs"])])
        + [{"op": "sketch", "id": "内齿草图", "on": "Top", "entities": bore},
           {"op": "cut", "id": "内齿", "sketch": "内齿草图", "end": "through_all_both"}]
        + hole_ops("螺钉沉孔", type="counterbore", size=f"M{b2:g}", y=D["b_cs"], pcd=r5(2 * D["r_p4"]), count=D["n_p4"], through=True),
        {"顶面": D["b_cs"]}, [D["cs_od"], D["b_cs"], D["cs_od"]], "内齿、安装端面、沉头孔")
    # --- 波发生器：柔性轴承 + 凸轮 ---
    add("FB", "柔性轴承", "合金钢", "抛光钢", _flex_bearing_ops(D), {"顶面": D["Bf"]},
        [D["DB"] + 2 * w0 - 0.04, D["Bf"], D["DB"] - 2 * w0 - 0.04], "椭圆内圈、椭圆外圈、钢球",
        bodies=2 + (0 if simple else D["zb"]))
    add("CAM", "波发生器凸轮", "合金钢", "拉丝不锈钢", _cam_ops(D), {"轴承安装面": D["cam_lip"], "顶面": D["cam_w"]},
        [D["dB"] + 2 * w0 + 1.2 * D["t_ring"], D["cam_w"], D["dB"] - 2 * w0 + 1.2 * D["t_ring"]], "椭圆凸轮、轴承挡边、键槽、减重孔")
    if D["input_type"] == "bore":                            # [V3.14] 空心轴孔输入：波发生器带轮毂，没有输入轴系
        parts[-1] = wave_generator_part(D)
        for i, (nm, sz, ln) in enumerate([("柔轮螺钉", b1, D["L1"]), ("压环螺钉", b1, D["L2"]), ("输出端盖螺钉", b1, D["L3"]), ("刚轮螺钉", b2, D["L4"])]):
            lib(f"S{i + 1}", nm, "socket_screw", {"size": f"M{sz:g}", "length": ln, "thread": D["thread"]})
        return parts
    # --- 输入轴系 ---
    add("SH", "输入轴", "合金钢", "抛光钢", _shaft_ops(D),
        {"凸轮定位轴肩": Y["fb_top"] - Y["sh_bot"], "轴承定位轴肩": Y["db1"] - Y["sh_bot"]},
        [2 * D["r_col"], Y["sh_top"] - Y["sh_bot"], 2 * D["r_col"]], "轴段、轴肩、键槽、挡圈槽、轴端螺纹孔")
    lib("KEY", "平键", "flat_key", {"shaft_diameter": D["ds"], "length": D["key_L"]})
    lib("CL1", "凸轮挡圈", "circlip", {"shaft_diameter": D["ds"]})
    lib("CL2", "轴承挡圈", "circlip", {"shaft_diameter": D["db"]})
    lib("DB", "输入轴承", "ball_bearing_real", {"code": D["bcode"]}, "内圈、外圈、钢球")
    add("SP", "轴承隔套", "普通碳钢", "机加工钢",
        rev_ops("本体", [(D["db"] / 2, 0, 0.2), (D["r_col"], 0, 0.2), (D["r_col"], D["ls"], 0.2), (D["db"] / 2, D["ls"], 0.2)]),
        {"顶面": D["ls"]}, [2 * D["r_col"], D["ls"], 2 * D["r_col"]])
    # --- 输入端盖（local 0 = hs_top）---
    o = -Y["hs_top"]
    hb, bt = D["lip"], o + Y["boss_top"]
    rs = D["ra_c"] + 1.0
    add("IC", "输入端盖", "6061 合金", "喷砂铝",
        rev_ops("本体", [(D["r_ocl"], 0), (rs, 0), (rs, -2.0), (Rc - 0.02, -2.0, 0.3), (Rc - 0.02, 0), (R, 0), (R, D["t_ic"], 0.8),
                        (D["r_boss"], D["t_ic"]), (D["r_boss"], bt, 0.5), (D["dD"] / 2, bt, 0.4), (D["dD"] / 2, hb), (D["r_ocl"], hb)])
        + hole_ops("螺钉沉孔", type="counterbore", size=f"M{b2:g}", y=D["t_ic"], pcd=r5(2 * D["r_p5"]), count=D["n_p5"],
                   start_angle=180.0 / D["n_p5"], depth=D["t_ic"])
        + hole_ops("透盖螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{b1:g}", y=r5(bt), pcd=r5(_sc_pcd(D)), count=6,
                   depth=D["L6"] - (D["seat6"] - Y["boss_top"]) + 2 * D["P1"]),
        {"轴承座端面": hb, "透盖安装面": bt}, [2 * R, bt + 2.0, 2 * R], "轴承座孔、定位止口、安装孔")
    # --- 透盖 + 油封 ---
    t = D["t_sc"]
    r_rel = CIRCLIPS[D["db"]][1] / 2 + CIRCLIPS[D["db"]][3] + 0.8
    r_rel = min(max(r_rel, D["r_col"] + 0.5), D["dD"] / 2 - 1.2)
    y6 = D["h_rel"]
    add("SC", "透盖", "6061 合金", "喷砂铝",
        rev_ops("本体", [(r_rel, 0), (D["r_boss"], 0, 0.3), (D["r_boss"], t, 0.6), (D["seal_D"] / 2, t, 0.4), (D["seal_D"] / 2, y6 + 1.5),
                        (D["ds"] / 2 + 1.0, y6 + 1.5), (D["ds"] / 2 + 1.0, y6), (r_rel, y6)])
        + hole_ops("螺钉沉孔", type="counterbore", size=f"M{b1:g}", y=t, pcd=r5(_sc_pcd(D)), count=6, through=True),
        {"油封座面": y6 + 1.5, "顶面": t}, [2 * D["r_boss"], t, 2 * D["r_boss"]], "油封座、外圈压紧面、沉头孔")
    lib("OS", "油封", "oil_seal", {"shaft_diameter": D["ds"]})
    for i, (nm, sz, ln) in enumerate([("柔轮螺钉", b1, D["L1"]), ("压环螺钉", b1, D["L2"]), ("输出端盖螺钉", b1, D["L3"]),
                                      ("刚轮螺钉", b2, D["L4"]), ("输入端盖螺钉", b2, D["L5"]), ("透盖螺钉", b1, D["L6"])]):
        lib(f"S{i + 1}", nm, "socket_screw", {"size": f"M{sz:g}", "length": ln, "thread": D["thread"]})
    return parts


def rf_tip(D):
    """柔轮齿顶圆半径（未变形）。"""
    return D["m"] * D["zf"] / 2 + HARMONIC_TOOTH["ha_f"] * D["m"]


def _sc_pcd(D):
    r_in = max(D["dD"], D["seal_D"]) / 2
    return r_in + D["r_boss"]


def _ellipse(rm, w):
    return {"type": "ellipse", "center": [0, 0], "major": round(2 * (rm + w), 5), "minor": round(2 * (rm - w), 5)}


def _ring_sketch(sid, on, ro, ri, w):
    if abs(w) < 1e-9:
        e = [{"type": "circle", "center": [0, 0], "diameter": round(2 * r, 5)} for r in (ro, ri)]
    else:
        e = [_ellipse(ro, w), _ellipse(ri, w)]
    return {"op": "sketch", "id": sid, "on": on, "entities": e}


def _flexspline_ops(D, simple: bool) -> list[dict]:
    r_i, w, th, td = D["r_in"], D["w0"], D["th"], D["td"]
    r_o, g, L, b = r_i + D["body_wall"], D["gap_d"], D["L"], D["b"]
    Rc = max(1.5, 0.05 * D["d"])                              # 膜片到筒体的过渡圆角（外）
    Ri = max(Rc - td, 0.5)
    y0, y1 = g + Rc, None
    y1 = max(y0, g + td + Ri) + 0.02 * D["d"]                 # 杯底段结束高度，往上开始变形
    k = math.sqrt(0.5)
    r5 = lambda v: round(v, 5)  # noqa: E731
    pts1 = [[r5(r_i - Ri), r5(g + td)], [r5(D["r_hub"]), r5(g + td)], [r5(D["r_hub"]), th], [r5(D["r_pilot"]), th],
            [r5(D["r_pilot"]), 0], [r5(D["r_hub"]), 0], [r5(D["r_hub"]), g], [r5(r_o - Rc), g]]
    ops = [{"op": "sketch", "id": "杯底截面", "on": "Front", "entities": [
        {"type": "polyline", "closed": False, "points": pts1},
        {"type": "arc", "start": [r5(r_o - Rc), g], "end": [r5(r_o), r5(g + Rc)], "mid": [r5(r_o - Rc + Rc * k), r5(g + Rc - Rc * k)]},
        {"type": "polyline", "closed": False, "points": [[r5(r_o), r5(g + Rc)], [r5(r_o), r5(y1)], [r5(r_i), r5(y1)],
                                                         [r5(r_i), r5(g + td + Ri)]]},
        {"type": "arc", "start": [r5(r_i), r5(g + td + Ri)], "end": [r5(r_i - Ri), r5(g + td)],
         "mid": [r5(r_i - Ri + Ri * k), r5(g + td + Ri - Ri * k)]},
        {"type": "centerline", "from": [0, 0], "to": [0, r5(y1)]}]},
        {"op": "revolve", "id": "杯底", "sketch": "杯底截面", "angle": 360}]
    ops += _tube_and_teeth(D, y1, L - b, simple)
    return ops + hole_ops("杯底螺钉孔", type="clearance", size=f"M{D['b1']:g}", y=0, pcd=r5(2 * D["r_p1"]), count=D["n1"], depth=th)


def _tube_and_teeth(D, y1, ye, simple: bool) -> list[dict]:
    """柔轮从 y1（没有变形）到 ye（齿圈开始，变形量 w0）的筒体，加上外齿圈。杯形、帽形共用。"""
    r_i, w, b = D["r_in"], D["w0"], D["b"]
    r_o, ops = r_i + D["body_wall"], []
    r5 = lambda v: round(v, 5)  # noqa: E731
    # 筒体：变形量从 0 线性增加到 w0，分层拉伸；每层错位不超过壁厚的 1/5
    n = max(3, math.ceil(w / (0.2 * D["body_wall"])))
    for i in range(n):
        a = r5(y1 + (ye - y1) * i / n)
        z = r5(y1 + (ye - y1) * (i + 1) / n)
        ops += [{"op": "plane", "id": f"筒体面{i + 1}", "base": "Top", "offset": a},
                _ring_sketch(f"筒体草图{i + 1}", f"筒体面{i + 1}", r_o, r_i, w * (i + 1) / n),
                {"op": "extrude", "id": f"筒体{i + 1}", "sketch": f"筒体草图{i + 1}", "depth": r5(z - a)}]
    outer = _ellipse(rf_tip(D), w) if simple else {"type": "harmonic_teeth", "role": "flexspline", "module": D["m"],
                                                   "teeth": D["zf"], "w0": w}
    ops += [{"op": "plane", "id": "齿圈面", "base": "Top", "offset": r5(ye)},
            {"op": "sketch", "id": "外齿草图", "on": "齿圈面", "entities": [outer, _ellipse(r_i, w)]},
            {"op": "extrude", "id": "外齿圈", "sketch": "外齿草图", "depth": b}]
    return ops


def _flex_bearing_ops(D) -> list[dict]:
    ro, ri, w, t, B = D["DB"] / 2 - 0.02, D["dB"] / 2, D["w0"], D["t_ring"], D["Bf"]
    ops = [_ring_sketch("内圈草图", "Top", ri + t, ri, w), {"op": "extrude", "id": "内圈", "sketch": "内圈草图", "depth": B},
           _ring_sketch("外圈草图", "Top", ro, ro - t, w), {"op": "extrude", "id": "外圈", "sketch": "外圈草图", "depth": B, "merge": False}]
    rm = ((ri + t) + (ro - t)) / 2
    pts = []
    for i in range(D["zb"]):
        a = 2 * math.pi * i / D["zb"]
        R = rm + w * math.cos(2 * a)
        pts.append([round(R * math.cos(a), 5), round(R * math.sin(a), 5)])
    dia = round((ro - t) - (ri + t) - 0.02, 4)
    if D["level"] == "L1":
        return ops
    return ops + [{"op": "balls", "id": "钢球", "y": B / 2, "diameter": dia, "points": pts}]


def _cam_ops(D) -> list[dict]:
    r, w, t, h, W, k = D["dB"] / 2 - 0.02, D["w0"], D["t_ring"], D["cam_lip"], D["cam_w"], D["key"]
    bore = {"type": "circle", "center": [0, 0], "diameter": float(D["ds"])}
    ops = [{"op": "sketch", "id": "挡边草图", "on": "Top", "entities": [_ellipse(r + 0.02 + 0.6 * t, w), dict(bore)]},
           {"op": "extrude", "id": "轴承挡边", "sketch": "挡边草图", "depth": h},
           {"op": "plane", "id": "凸轮面", "base": "Top", "offset": h},
           {"op": "sketch", "id": "凸轮草图", "on": "凸轮面", "entities": [_ellipse(r, w), dict(bore)]},
           {"op": "extrude", "id": "椭圆凸轮", "sketch": "凸轮草图", "depth": round(W - h, 5)},
           {"op": "sketch", "id": "键槽草图", "on": "Top", "entities": [
               {"type": "rectangle", "corner1": [-k["b"] / 2, 0], "corner2": [k["b"] / 2, round(D["ds"] / 2 + k["t2"], 4)]}]},
           {"op": "cut", "id": "键槽", "sketch": "键槽草图", "end": "through_all_both"}]
    r0, r1 = D["ds"] / 2 + k["t2"] + 1.5, r - w - 1.5
    if r1 - r0 >= 3:
        ops += hole_ops("减重孔", type="plain", diameter=round(min(r1 - r0, 0.7 * (r0 + r1) / 2), 2), y=0, pcd=round(r0 + r1, 4),
                        count=4, start_angle=45, through=True)
    return ops


def _shaft_ops(D) -> list[dict]:
    Y, y0 = D["Y"], D["Y"]["sh_bot"]
    c1, c2 = CIRCLIPS[D["ds"]], CIRCLIPS[D["db"]]
    rs, rb, k = D["ds"] / 2, D["db"] / 2, D["key"]
    h = lambda q: round(Y[q] - y0, 5)  # noqa: E731
    top, g2 = h("sh_top"), h("boss_top")
    step = round(g2 + c2[2] + 1.0, 5)
    ops = rev_ops("轴体", [(0, 0), (rs, 0, 0.4), (rs, round(h("cam_bot") - c1[2], 5)), (c1[1] / 2, round(h("cam_bot") - c1[2], 5)),
                          (c1[1] / 2, h("cam_bot")), (rs, h("cam_bot")), (rs, h("fb_top")), (D["r_col"], h("fb_top"), 0.3),
                          (D["r_col"], h("db1")), (rb, h("db1")), (rb, g2), (c2[1] / 2, g2), (c2[1] / 2, round(g2 + c2[2], 5)),
                          (rb, round(g2 + c2[2], 5)), (rb, step, 0.4), (rs, step), (rs, top, 0.8), (0, top)])
    half = (D["key_L"] - k["b"]) / 2
    yk1 = (h("cam_bot") + h("fb_top")) / 2
    ke = min(D["ext"] - 4, 25.0)
    yk2 = top - 2 - ke / 2
    ops += [{"op": "plane", "id": "键槽面", "base": "Front", "offset": rs},
            {"op": "sketch", "id": "凸轮键槽草图", "on": "键槽面", "entities": [
                {"type": "slot", "start": [0, round(yk1 - half, 5)], "end": [0, round(yk1 + half, 5)], "width": k["b"]}]},
            {"op": "cut", "id": "凸轮键槽", "sketch": "凸轮键槽草图", "depth": k["t1"]},
            {"op": "sketch", "id": "外伸键槽草图", "on": "键槽面", "entities": [
                {"type": "slot", "start": [0, round(yk2 - (ke - k["b"]) / 2, 5)], "end": [0, round(yk2 + (ke - k["b"]) / 2, 5)], "width": k["b"]}]},
            {"op": "cut", "id": "外伸键槽", "sketch": "外伸键槽草图", "depth": k["t1"]}]
    ms = max(x for x in SOCKET_SCREWS if x <= 0.4 * D["ds"])
    return ops + hole_ops("轴端螺纹孔", type="tapped", size=f"M{ms:g}", y=top, points=[[0, 0]], depth=min(2.5 * ms, 0.6 * D["ext"]))


# ================= 装配布局 =================
FLIP_X = [1.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, -1.0]                 # 绕 X 轴翻转 180°
IDENT = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]


def harmonic_layout(res: dict) -> list[dict]:
    """每个零部件实例：part（零件 id）、rot（9 位旋转，SolidWorks 行向量约定）、pos（mm）、mates、group（fixed/output/input）。
    mates 里 to/to_datum 是已装好的零件及其基准面，datum 是本零件的基准面。"""
    if res["dims"]["topology"] != "housed_cup":
        return rv_layout(res) if res["dims"]["topology"] == "rv" else compact_layout(res)
    D, Y = res["dims"], res["dims"]["Y"]
    out = []

    def put(part, y, group, to=None, to_datum=None, datum="Top", rot=None, pos=None, inst=None, host=None):
        out.append({"part": part, "inst": inst or part, "rot": rot or IDENT, "pos": pos or [0.0, round(y, 5), 0.0], "group": group, "host": host,
                    "mate": {"to": to, "to_datum": to_datum, "datum": datum} if to else None})

    def screws(part, y, r, count, group, host, start=0.0, flip=False):
        for i in range(count):
            a = 2 * math.pi * i / count + start * DEG
            put(part, 0, group, host=host, rot=FLIP_X if flip else IDENT, inst=f"{part}#{i + 1}",
                pos=[round(r * math.cos(a), 5), round(y, 5), round(r * math.sin(a), 5)])
    put("HS", Y["crb_bot"], "fixed")
    put("CRB", Y["crb_bot"], "fixed", "HS", "Top")
    put("OF", Y["of_bot"], "output", "CRB", "Top", "轴承座端面")
    put("CR", Y["crb_top"], "output", "OF", "轴承压紧面")
    put("EC", Y["ec_bot"], "fixed", "HS", "Top", "顶面")
    put("FS", 0.0, "output", "OF", "柔轮安装面")
    put("PP", D["th"], "output", "OF", "柔轮安装面")
    out[-1]["mate"]["distance"] = D["th"]
    put("CS", Y["cs_bot"], "fixed", "HS", "刚轮安装面")
    if D["input_type"] == "bore":
        put("CAM", Y["cam_bot"], "input", "HS", "刚轮安装面")
        out[-1]["mate"]["distance"] = round(Y["cam_bot"] - Y["cs_bot"], 5)
        put("FB", Y["fb_bot"], "input", "CAM", "轴承安装面")
        screws("S1", D["th"] + D["tp"], D["r_p1"], D["n1"], "output", "OF")
        screws("S2", D["seat2"], D["r_p2"], D["n_p2"], "output", "OF")
        screws("S3", D["seat3"], D["r_p3"], D["n_p3"], "fixed", "HS", flip=True)
        screws("S4", D["seat4"], D["r_p4"], D["n_p4"], "fixed", "HS")
        return out
    put("IC", Y["hs_top"], "fixed", "HS", "输入端盖安装面")
    put("DB", Y["db1"], "fixed", "IC", "轴承座端面", inst="DB#1")
    put("SH", Y["sh_bot"], "input", "DB#1", "Top", "轴承定位轴肩")
    put("CAM", Y["cam_bot"], "input", "SH", "凸轮定位轴肩", "顶面")
    put("FB", Y["fb_bot"], "input", "CAM", "轴承安装面")
    put("CL1", Y["cam_bot"], "input", "CAM", "Top", rot=FLIP_X)
    put("SP", Y["sp"], "input", "SH", "轴承定位轴肩")
    out[-1]["mate"]["distance"] = float(D["dBw"])
    put("DB", Y["db2"], "fixed", "IC", "轴承座端面", inst="DB#2")
    out[-1]["mate"]["distance"] = round(Y["db2"] - Y["db1"], 5)
    put("CL2", Y["boss_top"], "input", "SH", "轴承定位轴肩")
    out[-1]["mate"]["distance"] = round(Y["boss_top"] - Y["db1"], 5)
    put("SC", Y["boss_top"], "fixed", "IC", "透盖安装面")
    put("OS", Y["seal"], "fixed", "SC", "油封座面")
    k = D["key"]
    # 平键：长度方向沿轴线（+Y），高度方向朝 +Z；行 = 零件各轴在整机中的方向
    put("KEY", 0, "input", host="SH", rot=[0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0],
        pos=[0.0, round((Y["cam_bot"] + Y["fb_top"]) / 2, 5), round(D["ds"] / 2 - k["t1"], 5)])
    screws("S1", D["th"] + D["tp"], D["r_p1"], D["n1"], "output", "OF")
    screws("S2", D["seat2"], D["r_p2"], D["n_p2"], "output", "OF")
    screws("S3", D["seat3"], D["r_p3"], D["n_p3"], "fixed", "HS", flip=True)
    screws("S4", D["seat4"], D["r_p4"], D["n_p4"], "fixed", "HS")
    screws("S5", D["seat5"], D["r_p5"], D["n_p5"], "fixed", "HS", start=180.0 / D["n_p5"])
    screws("S6", D["seat6"], _sc_pcd(D) / 2, 6, "fixed", "IC")
    return out


def harmonic_key_distances(res: dict) -> list[dict]:
    """装配后要核对的关键距离：a/b = [实例, 该零件自身坐标里的高度]，expect = b − a（沿轴线，mm）。"""
    if res["dims"]["topology"] != "housed_cup":
        return rv_key_distances(res) if res["dims"]["topology"] == "rv" else compact_key_distances(res)
    D, Y = res["dims"], res["dims"]["Y"]

    def kd(name, a, ya, b, yb):
        return {"name": name, "a": [a, round(ya, 5)], "b": [b, round(yb, 5)], "expect": None, "tol": 0.02}
    rows = [kd("柔性轴承中面 → 柔轮齿宽中面（应为 0）", "FB", D["Bf"] / 2, "FS", Y["teeth_mid"]),
            kd("刚轮下端面 → 柔轮齿圈下端（刚轮比柔轮齿圈多出的宽度）", "CS", 0, "FS", Y["teeth_bot"]),
            kd("柔轮杯口 → 刚轮上端面", "FS", D["L"], "CS", D["b_cs"]),
            kd("柔轮螺钉头顶 → 凸轮下端面（轴向间隙）", "S1#1", SOCKET_SCREWS[D["b1"]][2], "CAM", 0),
            kd("壳体安装面 → 输出法兰外端面（法兰凸出量，负值）", "EC", 0, "OF", 0),
            kd("两个输入轴承中心距", "DB#1", D["dBw"] / 2, "DB#2", D["dBw"] / 2)]
    if D["input_type"] == "bore":
        rows.pop()
    at = {q["inst"]: q["pos"][1] for q in harmonic_layout(res)}
    for r in rows:
        r["expect"] = round(at[r["b"][0]] + r["b"][1] - at[r["a"][0]] - r["a"][1], 4)
    return rows


def harmonic_expected_contacts(res: dict | None = None) -> list[tuple]:
    """允许出现的“干涉”：外螺纹大径与螺纹底孔的重叠，这是螺纹连接的正常画法。"""
    topo = res["dims"]["topology"] if res else "housed_cup"
    if topo != "housed_cup":
        return {"housed_hat": [("S1", "OR"), ("S2", "IR")], "rv": [("SB", "OF")]}.get(topo, [])
    if res and res["dims"]["input_type"] == "bore":
        return [("S1", "OF"), ("S2", "OF"), ("S3", "HS"), ("S4", "HS")]
    return [("S1", "OF"), ("S2", "OF"), ("S3", "HS"), ("S4", "HS"), ("S5", "HS"), ("S6", "IC")]


# 知识库：给 AI 查的零件目录（结构、定位基准、参数名、没有数据时怎么办）
REDUCER_KNOWLEDGE = {
    "harmonic": {
        "原理": "双波谐波：波发生器（椭圆凸轮+柔性轴承）把柔轮撑成椭圆，长轴两端与刚轮啮合；刚轮比柔轮多 2 齿，刚轮固定、柔轮输出时速比 = 柔轮齿数/2，方向相反",
        "零件": {
            "刚轮": {"id": "CS", "结构": "内齿、安装端面、沉头孔", "定位": "主轴线 + 壳体的刚轮安装面", "参数": ["circular_spline_od", "tooth_width", "main_screw"]},
            "柔轮": {"id": "FS", "结构": "薄壁杯体、膜片、杯底凸缘、外齿圈", "定位": "主轴线 + 输出法兰的柔轮安装面", "参数": ["cup_length", "flexspline_wall", "flexspline_body_wall", "tooth_width", "hub_thickness", "diaphragm_thickness"]},
            "波发生器": {"id": "CAM + FB", "结构": "椭圆凸轮、柔性轴承内外圈、钢球", "定位": "输入轴线 + 凸轮定位轴肩；轴向中面对准齿宽中面", "参数": ["deformation_factor", "flex_bearing_id", "flex_bearing_width", "flex_ball_diameter", "flex_ball_count"]},
            "输入轴": {"id": "SH", "结构": "轴段、轴肩、键槽、挡圈槽、轴端螺纹孔", "定位": "输入轴承内圈 + 轴承定位轴肩", "参数": ["input_shaft_diameter", "input_extension", "input_bearing"]},
            "输出法兰": {"id": "OF", "结构": "法兰面、轴承座、定位止口、螺纹孔、销孔", "定位": "主轴承内圈孔 + 轴承座端面", "参数": ["output_screw"]},
            "壳体": {"id": "HS", "结构": "主轴承座孔、刚轮座孔、安装法兰、螺纹孔", "定位": "整机基准（固定件）", "参数": ["housing_od", "mount_flange_od", "mount_flange_thickness"]},
            "轴承": {"id": "CRB, DB", "结构": "内圈、外圈、滚动体", "定位": "座孔圆柱面 + 端面", "参数": ["main_bearing", "input_bearing"]},
            "端盖与密封": {"id": "EC, IC, SC, OS, CR, PP, SP, CL1, CL2", "结构": "压紧、止口、油封、挡圈、隔套", "定位": "各自相邻零件的端面", "参数": ["bearing_spacer", "press_plate_thickness"]},
            "紧固件": {"id": "S1~S6, KEY", "结构": "内六角螺钉（带牙）、平键", "定位": "分布圆 + 沉孔底面", "参数": ["small_screw", "main_screw", "main_screw_count", "thread"]}},
        "来源": ["交叉滚子轴承：THK 公开样本 A18-24", "柔性轴承比例：3E/1000 系列公开尺寸表", "壁厚、齿宽：谐波设计资料经验范围",
               "螺钉/键/深沟球轴承/挡圈：GB/T 70.1、GB/T 1095、GB/T 276、DIN 471"]},
    "rv": {
        "原理": "两级：输入齿轮带三个行星齿轮（第一级），行星齿轮装在曲柄轴上；曲柄轴两段偏心相差 180°，推两片摆线轮在针齿壳里摆动（第二级），摆线轮再带动输出轴。速比 = 1 + 行星齿数/输入齿数×针齿数（针齿壳固定）",
        "零件": {
            "针齿壳": {"id": "PH", "结构": "针齿槽、两端主轴承座、安装法兰、安装孔", "定位": "整机基准（固定件）", "参数": ["housing_od", "pin_circle_diameter", "pins", "mount_hole_count", "mount_hole_pcd", "mount_hole_size"]},
            "针齿销": {"id": "PN", "结构": "圆柱销", "定位": "针齿槽", "参数": ["pin_diameter", "pins"]},
            "摆线轮": {"id": "CD", "结构": "摆线齿形、三个曲柄轴孔、三个立柱窗口、中心孔；两片是同一个零件翻面用", "定位": "曲柄轴偏心段", "参数": ["eccentricity", "disc_width"]},
            "曲柄轴": {"id": "CK", "结构": "两段支承、两段相差 180° 的偏心、花键、挡圈槽", "定位": "输出轴上的曲柄孔", "参数": ["crank_pcd", "eccentric_diameter", "journal_diameter"]},
            "滚针组件": {"id": "NE, NJ", "结构": "滚针和保持架", "定位": "曲柄轴", "参数": ["needle_diameter", "journal_needle_length"]},
            "主轴承": {"id": "MB", "结构": "角接触球轴承：内圈、外圈、钢球、保持架", "定位": "针齿壳轴承座", "参数": ["main_bearing"]},
            "输出轴": {"id": "OF", "结构": "法兰盘、主轴承座、三个立柱、安装螺纹孔", "定位": "主轴承内圈", "参数": ["output_flange_thickness", "output_hole_count", "output_hole_pcd", "output_hole_size", "center_bore"]},
            "支撑法兰": {"id": "SF", "结构": "主轴承座、曲柄轴支承孔、螺钉沉孔", "定位": "输出轴立柱端面", "参数": ["support_flange_lip", "clamp_screw"]},
            "行星齿轮": {"id": "PG", "结构": "渐开线外齿、花键孔、挡圈凹台", "定位": "曲柄轴花键", "参数": ["planet_teeth", "gear_module", "gear_width"]},
            "油封、螺钉、挡圈": {"id": "SL, SB, CL", "结构": "标准件和密封", "定位": "各自的孔和槽", "参数": ["clamp_screw"]},
            "输入齿轮": {"id": "IG", "结构": "渐开线外齿、轴段；input_gear=true 才有", "定位": "中心线", "参数": ["sun_teeth"]}},
        "来源": ["组成按 RV 减速机公开的构成图", "比例是经验值，不是任何厂家的数据；有图纸就把尺寸写进 params", "螺钉、挡圈：GB/T 70.1、DIN 471"]},
    "topologies": TOPOLOGIES_TEXT,
    "模型等级": MODEL_LEVELS, "模型用途": MODEL_PURPOSES,
    "螺纹画法": {"auto": "默认。螺钉用环槽牙；螺纹孔是装饰螺纹线加环槽牙，被螺钉占住的孔只切孔口几牙",
             "ring": "环槽外观螺纹：看得到牙，一次旋转成形", "cosmetic": "装饰螺纹线：最轻，工程图能识别",
             "helix": "真实螺旋实体：最慢，只在需要展示或打印时用", "none": "光杆"}}


@selftest_case
def _st_harmonic(check):
    for i, dia in ((50, 60), (80, 45), (100, 60), (100, 32), (120, 80), (160, 110)):
        r = harmonic_engineer_py({"ratio": i, "pitch_diameter": dia})
        bad = [c["name"] for c in r["checks"] if not c["ok"]]
        cnt = 0
        for p in harmonic_parts(r):
            if p["kind"] == "library":
                library_target(p["library_kind"], p["params"])
            else:
                normalize_ops(p["ops"])
            cnt += 1
        ids = {p["id"] for p in harmonic_parts(r)}
        check(f"谐波引擎 i={i} Φ{dia}：{cnt} 种零件配方有效、校核全过 {bad or ''}", not bad and {q["part"] for q in harmonic_layout(r)} == ids)
    r = harmonic_engineer_py({"ratio": 100, "pitch_diameter": 60})
    check("谐波引擎：没给的尺寸都标为假设", any(p["key"] == "cup_length" for p in r["pending"]) and r["params"]["ratio"]["source"] == "user")
    try:
        harmonic_engineer_py({"ratio": 100, "abc": 1})
        check("应拒绝未知参数", False)
    except ValueError:
        check("拒绝未知参数", True)
