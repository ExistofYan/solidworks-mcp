# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.5 基准样机引擎】带壳体和输出支承的谐波整机（CSF-2UH 类）：结构、共享接口、零件配方、装配布局、BOM、期望自由度
# 纯计算，不碰 SolidWorks。
#
# 总装坐标：主轴 = Z；安装法兰基准面 Z=0；+Z 指向输出端（客户负载），−Z 是输入端（电机）；
#           0° = 总装 +X，也是波发生器长轴方向；从输出端朝 −Z 看是“输出端视图”。
# 零件坐标：仍沿用本项目约定，零件轴线 = Y。装配时用 ROT_UP（零件 +Y → 总装 +Z）或 ROT_DOWN（零件 +Y → 总装 −Z）。
ROT_UP = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -1.0, 0.0]
ROT_DOWN = [1.0, 0.0, 0.0, 0.0, 0.0, -1.0, 0.0, 1.0, 0.0]
DETAILS = {"FAST": "定位和快速迭代：齿带画成光滑环，不画滚动体和装饰螺纹，孔系、安装面、基准不变",
           "STANDARD": "默认整机：完整齿数的近似齿、滚动体、真实孔型、可查询的装饰螺纹",
           "DETAIL": "在 STANDARD 上加：输出端第 1 个螺纹孔做成实体螺旋内螺纹，齿顶加倒角；配对内外螺纹在夹具 1 展示"}
PROTO_VERSION = "3.5.0"
FEATURE_TOL = 0.02            # mm：真实模型回读与设计值的计算容限（不是图纸公差）


def _scr(d):
    P, dk, k, sw, t, dh, dcb, drill = SOCKET_SCREWS[d]
    return {"d": d, "P": P, "dk": dk, "k": k, "dh": dh, "dcb": dcb, "drill": drill}


def proto_engineer_py(params: dict | None = None) -> dict:
    """参数 → 全部尺寸 D、参数表（带来源）、校核。型号决定外部接口；内部结构是假设，可以逐项覆盖。"""
    prm = dict(params or {})
    model = str(prm.pop("model", "CSF-20-100-2UH")).upper()
    detail = str(prm.pop("detail", "STANDARD")).upper()
    if detail not in DETAILS:
        raise ValueError(f"detail 应为 {'/'.join(DETAILS)}")
    if model not in CATALOG_2UH:
        raise ValueError(f"model 可选 {', '.join(CATALOG_2UH)}")
    c = CATALOG_2UH[model]
    a, b, k8 = c["28"], c["29"], c["8"]
    T = ParamTable(prm)
    D: dict = {"model": model, "detail": detail, "level": "L1" if detail == "FAST" else "L2"}

    def cat(key, val, label, unit="mm"):
        D[key] = T(key, val if isinstance(val, int) and unit == "个" else float(val), "standard", label, unit)

    def cal(key, val, label, unit="mm"):
        D[key] = T(key, val, "calc", label, unit)

    def asm(key, val, label, unit="mm"):
        D[key] = T(key, val, "assumed", label, unit)
    # ---- 外部接口（样本）----
    cat("case_od", a["A"], "壳体外径 A")
    cat("total_length", a["B"], "总长 B")
    cat("body_length", a["C"], "输出端面到输入安装端面 C")
    cat("wg_length", a["N"], "波发生器长度 N")
    cat("pilot_od", a["O"], "壳体止口外径 O")
    cat("cs_od", a["P"], "刚轮外径 P")
    cat("cs_pilot_od", a["T"], "输入端凸缘外径 T")
    cat("flange_face", a["F"], "安装面到输出端面 F")
    cat("input_bore", a["U"], "输入孔 U")
    cat("key_height", a["V"], "孔底到键槽顶 V")
    cat("key_width", a["W"], "键槽宽 W")
    cat("output_bore", a["R1"], "输出端中心孔 R1")
    cat("output_bore_depth", a["J"], "输出端中心孔深 J（引线待核对）")
    cat("output_boss", b["k"], "输出内圈轴颈 k（引线待核对）")
    cat("face_lift", a["L"], "输出端面高出壳体端面 L（引线待核对）")
    cat("dp", c["30"]["dp"], "交叉滚子节圆")
    cat("crb_offset", c["30"]["R"], "输出端面到滚子中心")
    cat("cup_clearance_d", k8["a"], "柔轮外侧最小壳体内径 a")
    # ---- 齿 ----
    ratio = T("ratio", float(c["ratio"]), "standard", "速比", "")
    if not 30 <= ratio <= 160 or abs(2 * ratio - round(2 * ratio)) > 1e-9:
        raise ValueError("ratio 应在 30~160，且 2×ratio 为整数")
    D["ratio"], D["zf"] = ratio, int(round(2 * ratio))
    D["zc"] = D["zf"] + 2
    D["d"] = T("pitch_diameter", c["size"] * 2.54, "calc", "柔轮分度圆（型号数字 = 分度圆英寸数×10，推断）")
    D["m"] = m = D["d"] / D["zf"]
    T.rows["module"] = {"label": "模数", "value": round(m, 5), "unit": "mm", "source": "calc"}
    h = HARMONIC_TOOTH
    D["w0"] = w0 = m * T("deformation_factor", 1.0, "assumed", "径向变形系数 w0/m", "")
    asm("wall", round(0.0125 * D["d"], 3), "柔轮齿圈壁厚")
    asm("body_wall", round(0.01 * D["d"], 3), "柔轮筒体壁厚")
    asm("td", round(0.012 * D["d"], 3), "膜片厚")
    D["r_in"] = m * D["zf"] / 2 - h["hf_f"] * m - D["wall"]
    D["r_tip"] = m * D["zf"] / 2 + h["ha_f"] * m
    D["ra_c"] = m * D["zc"] / 2 + h["hf_c"] * m
    # ---- 轴向基准（总装 Z）----
    Z: dict = {}
    Z["out"] = D["flange_face"]
    Z["in"] = round(Z["out"] - D["body_length"], 5)
    Z["wg_end"] = round(Z["out"] - D["total_length"], 5)
    Z["wg_top"] = round(Z["wg_end"] + D["wg_length"], 5)
    asm("comp_length", float(k8["B"]), "三件套总长 B（用来推柔轮安装面：Z = 输出端面 −（整机 B − 三件套 B））")
    Z["fs"] = round(Z["out"] - (D["total_length"] - D["comp_length"]), 5)
    Z["crb"] = round(Z["out"] - D["crb_offset"], 5)
    Z["case_top"] = round(Z["out"] - D["face_lift"], 5)
    # ---- 刚轮 ----
    asm("cs_spigot", 3.0, "刚轮两侧凸缘高")
    asm("cs_flange", float(round(0.178 * D["d"])), "刚轮法兰厚")
    Z["cs_face"] = round(Z["in"] + D["cs_spigot"], 5)
    Z["cs_mate"] = round(Z["cs_face"] + D["cs_flange"], 5)
    Z["cs_top"] = round(Z["cs_mate"] + D["cs_spigot"], 5)
    cat("cs_inner_spigot_od", k8["I"], "刚轮内侧定位凸缘外径（三件套 I）")
    D["r_cav"] = D["cup_clearance_d"] / 2
    asm("tooth_width", round(0.197 * D["d"], 1), "柔轮齿宽")
    Z["fs_end"] = round(Z["in"] + 1.7, 5)
    Z["ft0"], Z["ft1"] = Z["fs_end"], round(Z["fs_end"] + D["tooth_width"], 5)
    Z["ct0"], Z["ct1"] = round(Z["in"] + 2.0, 5), Z["cs_mate"]
    D["b"], D["L"] = D["tooth_width"], round(Z["fs"] - Z["fs_end"], 5)
    Z["mesh"] = round((Z["ft0"] + Z["ft1"]) / 2, 5)
    # ---- 交叉滚子 ----
    roller = asm("roller", max(2.0, round(0.07 * D["dp"] * 2) / 2), "滚子直径") or D["roller"]
    n = int(math.pi * D["dp"] / (1.22 * roller))
    D["rollers"] = n - (n - 2) % 4
    D["roller_len"] = round(roller - 2 * (roller / 2) ** 2 / D["dp"] - 0.04, 3)
    D["gap"], D["q"] = 0.25, roller / math.sqrt(2) + 0.02
    asm("lip", 1.6, "滚道两侧挡边厚")
    Z["ring_lo"], Z["ring_hi"] = round(Z["crb"] - D["q"] - D["lip"], 3), round(Z["crb"] + D["q"] + D["lip"], 3)
    # ---- 柔轮杯底 ----
    s5, s3 = c["22"], c["26"]
    D["b1"], D["n1"], D["r_p1"] = s5["screw"], s5["count"], s5["pcd"] / 2
    D["b3"], D["n3"], D["r_p3"] = s3["screw"], s3["count"], s3["pcd"] / 2
    S1, S3, So, Sc = _scr(D["b1"]), _scr(D["b3"]), _scr(b["Z"][0]), _scr(b["g"])
    asm("th", 1.0 * D["b1"], "杯底凸缘厚")
    asm("hub_d", float(k8["J"] or 2 * (D["r_p1"] + S1["dk"] / 2)), "杯底凸缘外径（三件套 J，引线待核对）")
    asm("hub_bore", float(k8["K"] or 0.31 * D["d"] // 1), "杯底定位孔（三件套 K，引线待核对）")
    D["r_hub"], D["r_pilot"] = D["hub_d"] / 2, D["hub_bore"] / 2
    D["gap_d"] = round(max(2.0, Z["fs"] - Z["ring_lo"] + 1.0), 3)
    D["boss_h"] = round(0.5 * D["th"], 3)
    # ---- 螺钉 ----
    D["L1"] = _screw_len(D["th"] + 1.3 * D["b1"])
    D["eng1"] = round(D["L1"] - D["th"], 3)
    D["thread1"] = round(D["eng1"] + 2 * S1["P"], 3)
    D["drill1"] = round(D["thread1"] + S1["P"], 3)
    D["cb3_d"] = round(min(S3["dcb"], 2 * (D["r_p3"] - D["cs_pilot_od"] / 2) - 0.2), 2)
    D["cb3"] = round(S3["k"] + 0.2, 2)
    D["grip3"] = round(D["cs_flange"] - D["cb3"], 3)
    D["L3"] = _screw_len(D["grip3"] + 1.3 * D["b3"])
    D["eng3"] = round(D["L3"] - D["grip3"], 3)
    D["thread3"] = round(D["eng3"] + 2 * S3["P"], 3)
    D["drill3"] = round(D["thread3"] + S3["P"], 3)
    D["out_screw"], D["n_out"], D["r_out"] = b["Z"][0], b["Y"], a["X"] / 2
    cat("out_thread_depth", b["Z"][1], "输出孔有效牙深")
    asm("out_drill_extra", So["P"], "输出孔底孔比牙深多出的长度")
    D["out_drill"] = round(D["out_thread_depth"] + D["out_drill_extra"], 3)
    D["n_case"], D["r_case"], D["case_hole"] = b["c"], b["b"] / 2, float(b["d"])
    D["case_tap"], D["n_tap"] = b["g"], b["f"]
    # 相位（零件坐标，绕 Y）：全部是假设，样本表没有给
    D["phase_out"] = float(prm.get("phase_out", 0.0))
    D["phase_fs"] = float(prm.get("phase_fs", D["phase_out"] + 180.0 / D["n1"]))
    D["phase_case"] = float(prm.get("phase_case", 0.0))
    D["phase_cs"] = float(prm.get("phase_cs", 180.0 / D["n3"]))
    T.used |= {"phase_out", "phase_fs", "phase_case", "phase_cs"}
    for key, lab in (("phase_out", "输出孔起始角"), ("phase_fs", "柔轮螺钉起始角"), ("phase_case", "壳体安装孔起始角"), ("phase_cs", "刚轮螺钉起始角")):
        T.rows[key] = {"label": lab, "value": D[key], "unit": "°", "source": "user" if key in prm else "assumed"}
    # ---- 密封 ----
    asm("seal_width", 3.0, "输出油封宽")
    D["seal_od"] = D["output_boss"] + 8.0
    Z["seal"] = round(Z["case_top"] - 0.1 - D["seal_width"], 5)
    # ---- 波发生器 ----
    D["DB"] = 2 * D["r_in"]
    asm("dB", round(0.75 * D["DB"], 2), "柔性轴承内径")
    asm("Bf", round(0.15 * D["DB"], 1), "柔性轴承宽")
    asm("ball", round(0.0926 * D["DB"], 3), "柔性轴承球径")
    D["zb"] = T("ball_count", 23, "assumed", "柔性轴承球数", "个")
    D["t_ring"] = ((D["DB"] - D["dB"]) / 2 - D["ball"]) / 2 - 0.015
    Z["fb0"], Z["fb1"] = round(Z["mesh"] - D["Bf"] / 2, 5), round(Z["mesh"] + D["Bf"] / 2, 5)
    Z["cam_in"], Z["cam_out"] = round(Z["fb0"] - 0.4, 5), round(Z["fb1"] + 0.8, 5)
    need = 2 * (D["key_height"] - D["input_bore"] / 2 + 1.6)
    hub = min(x for x in CIRCLIPS if CIRCLIPS[x][1] >= need)
    D["hub_od"] = hub
    ct, cd2, cm, cb = CIRCLIPS[hub]
    D["clip"] = {"t": ct, "d2": cd2, "m": cm, "b": cb}
    Z["gr1"] = round(Z["wg_top"] - 1.2, 5)
    Z["gr0"] = round(Z["gr1"] - cm, 5)
    Z["clip"] = round(Z["gr0"] + 0.05, 5)                    # 挡圈贴在凸轮沉台底面
    D["r_clip"] = round(cd2 / 2 + cb + 0.8, 3)
    asm("old_t", 2.7, "十字滑块厚")
    Z["old_out"] = round(Z["cam_in"] + 0.1 + D["old_t"], 5)
    Z["old_in"] = round(Z["cam_in"] + 0.1, 5)
    Z["pocket"] = round(Z["old_out"] + 0.1, 5)
    D["r_pocket"] = math.floor(2 * (D["dB"] / 2 - w0 - 3.5)) / 2
    D["r_old"] = round(D["r_pocket"] - 0.2, 3)
    D["r_old_in"] = hub / 2 + 0.2
    span = D["r_old"] - D["r_old_in"]
    D["lug_h"], D["lug_c"] = round(D["r_old_in"] + 0.42 * span, 3), round(D["r_old"] - 0.42 * span, 3)
    D["lug_w"] = 4.0
    D["Z"] = Z
    unknown = sorted(set(prm) - T.used)
    if unknown:
        raise ValueError(f"未知参数 {unknown}；可用：{'、'.join(sorted(set(T.rows)))}")
    checks = proto_checks(D)
    notes = ["外部接口取自公开样本表；内部结构、齿形、柔性轴承、挡圈、滑块、孔相位是演示假设，不代表厂商实际设计",
             "柔轮按装入波发生器后的变形状态建模（ASSEMBLED_STATIC，输入角 0°）；自由状态另有独立零件（FREE）",
             "滚子的装填孔和堵塞、滚子隔离块、柔性轴承保持架、O 形圈没有画：样本没有给出位置",
             DETAILS[detail]]
    return {"design": "prototype", "model": model, "detail": detail, "params": T.rows, "dims": D, "checks": checks,
            "ok": all(q["ok"] for q in checks), "notes": notes, "version": PROTO_VERSION,
            "pending": [dict(v, key=k) for k, v in T.rows.items() if v["source"] == "assumed"]}


def proto_checks(D: dict) -> list[dict]:
    Z, out = D["Z"], []

    def ck(name, value, minimum, unit="mm"):
        out.append({"name": name, "value": round(value, 4), "min": minimum, "unit": unit, "ok": value >= minimum - 1e-9})
    S1, S3, So, Sc = _scr(D["b1"]), _scr(D["b3"]), _scr(D["out_screw"]), _scr(D["case_tap"])
    mesh = harmonic_mesh_check(D["m"], D["zf"], D["w0"])
    ck("齿面最小间隙（静态，负数=齿形干涉）", mesh["min_clearance"], 0.0)
    ck("长轴处啮合深度 / 模数", mesh["depth_at_major_axis"] / D["m"], 1.0, "")
    ck("柔轮齿带与刚轮齿带的轴向重叠 / 柔轮齿宽", (min(Z["ft1"], Z["ct1"]) - max(Z["ft0"], Z["ct0"])) / D["b"], 0.9, "")
    ck("柔性轴承全部落在柔轮齿带内（单侧余量）", min(Z["fb0"] - Z["ft0"], Z["ft1"] - Z["fb1"]), 0.3)
    ck("柔轮长轴处与壳体内腔径向间隙", D["r_cav"] - D["r_tip"] - D["w0"], 0.15)
    ck("膜片与输出内圈轴向间隙", Z["ring_lo"] - (Z["fs"] - D["gap_d"]), 0.8)
    ck("杯底螺钉头到波发生器端面间隙", Z["fs"] - D["th"] - S1["k"] - Z["wg_top"], 0.5)
    ck("输出孔底到柔轮安装面壁厚", Z["out"] - D["out_drill"] - Z["fs"], 1.0)
    ck("柔轮螺纹孔底到输出端面壁厚", Z["out"] - Z["fs"] - D["drill1"], 1.0)
    dist = min(math.hypot(D["r_out"] * math.cos(t) - D["r_p1"], D["r_out"] * math.sin(t)) for t in
               [math.radians(D["phase_out"] - D["phase_fs"] + 360.0 * i / D["n_out"]) for i in range(D["n_out"])])
    ck("输出孔与柔轮螺纹孔之间壁厚", dist - D["out_screw"] / 2 - D["b1"] / 2, 0.8)
    ck("柔轮螺纹孔到中心孔壁厚", D["r_p1"] - D["b1"] / 2 - D["output_bore"] / 2, 0.8)
    ck("柔轮螺钉旋入长度 / 直径", D["eng1"] / D["b1"], 1.2, "")
    ck("刚轮螺钉旋入长度 / 直径", D["eng3"] / D["b3"], 1.2, "")
    ck("刚轮螺钉孔底到滚道槽轴向距离", (Z["crb"] - D["q"]) - (Z["cs_mate"] + D["drill3"]), 1.0)
    ck("刚轮螺纹孔到壳体止口外圆壁厚", D["pilot_od"] / 2 - D["r_p3"] - D["b3"] / 2, 1.0)
    ck("刚轮螺纹孔到定位孔壁厚", D["r_p3"] - D["b3"] / 2 - D["cs_inner_spigot_od"] / 2, 0.8)
    ck("刚轮沉孔到外圆壁厚", D["cs_od"] / 2 - D["r_p3"] - D["cb3_d"] / 2, 0.5)
    ck("刚轮沉孔比螺钉头大（直径差）", D["cb3_d"] - S3["dk"], 0.2)
    ck("刚轮内齿根到凸缘外径壁厚", min(D["cs_pilot_od"], D["cs_inner_spigot_od"]) / 2 - max(D["r_cav"], D["ra_c"]), 0.45)
    ck("壳体安装孔到止口外圆壁厚", D["r_case"] - D["case_hole"] / 2 - D["pilot_od"] / 2, 0.0)
    ck("壳体安装孔到外圆壁厚", D["case_od"] / 2 - D["r_case"] - D["case_hole"] / 2, 1.0)
    ck("油封宽度处壳体与内圈让位", Z["seal"] - Z["ring_hi"], 0.3)
    ck("凸轮短轴处壁厚（外缘到滑块槽）", D["dB"] / 2 - D["w0"] - D["r_pocket"], 2.0)
    ck("凸轮腹板厚", Z["gr0"] - Z["pocket"], 1.5)
    ck("输入轮毂键槽顶到挡圈槽底壁厚", D["clip"]["d2"] / 2 - (D["key_height"] - D["input_bore"] / 2), 1.0)
    ck("输入轮毂轴端到挡圈槽", Z["wg_top"] - Z["gr1"], 1.0)
    return out


# ================= 共享接口 =================
def proto_interfaces(D: dict) -> list[dict]:
    """每圈孔只在这里定义一次：孔数、分布圆、起始角、规格。通孔件、螺纹件、螺钉都从这里取。
    phase 是零件坐标里的起始角；through/tapped 写明各自的零件、孔口和深度（零件坐标由 proto_parts 换算）。"""
    Z = D["Z"]
    S1, S3, So, Sc = _scr(D["b1"]), _scr(D["b3"]), _scr(D["out_screw"]), _scr(D["case_tap"])
    return [
        {"id": "柔轮连接孔", "count": D["n1"], "pcd": 2 * D["r_p1"], "phase": D["phase_fs"], "size": D["b1"], "pitch": S1["P"], "hand": "右旋",
         "clear": {"part": "FS", "dia": S1["dh"], "cbore": None}, "tap": {"part": "OF", "drill": S1["drill"], "z": Z["fs"], "dir": 1,
                                                                        "thread_depth": D["thread1"], "drill_depth": D["drill1"]},
         "screw": {"part": "S1", "length": D["L1"], "seat": round(Z["fs"] - D["th"], 5), "engage": D["eng1"]}, "basis": "三件套样本表22；相位为假设"},
        {"id": "刚轮连接孔", "count": D["n3"], "pcd": 2 * D["r_p3"], "phase": D["phase_cs"], "size": D["b3"], "pitch": S3["P"], "hand": "右旋",
         "clear": {"part": "CS", "dia": S3["dh"], "cbore": [D["cb3_d"], D["cb3"]]},
         "tap": {"part": "HS", "drill": S3["drill"], "z": Z["cs_mate"], "dir": 1, "thread_depth": D["thread3"], "drill_depth": D["drill3"]},
         "screw": {"part": "S3", "length": D["L3"], "seat": round(Z["cs_face"] + D["cb3"], 5), "engage": D["eng3"]}, "basis": "三件套样本表26；相位为假设"},
        {"id": "输出螺纹孔", "count": D["n_out"], "pcd": 2 * D["r_out"], "phase": D["phase_out"], "size": D["out_screw"], "pitch": So["P"], "hand": "右旋",
         "clear": None, "tap": {"part": "OF", "drill": So["drill"], "z": Z["out"], "dir": -1, "thread_depth": D["out_thread_depth"], "drill_depth": D["out_drill"]},
         "screw": None, "basis": "整机样本表28/29/32；客户安装孔，留空"},
        {"id": "壳体安装孔", "count": D["n_case"], "pcd": 2 * D["r_case"], "phase": D["phase_case"], "size": None, "pitch": None, "hand": None,
         "clear": {"part": "HS", "dia": D["case_hole"], "cbore": None}, "tap": None, "screw": None, "basis": "整机样本表29/33；客户安装孔，留空"},
        {"id": "壳体螺纹孔", "count": D["n_tap"], "pcd": 2 * D["r_case"], "phase": D["phase_case"] + 180.0 / D["n_case"], "size": D["case_tap"], "pitch": Sc["P"],
         "hand": "右旋", "clear": None, "tap": {"part": "HS", "drill": Sc["drill"], "z": Z["case_top"], "dir": -1, "thread_depth": Z["case_top"], "drill_depth": Z["case_top"],
                                              "through": True}, "screw": None, "basis": "整机样本表29 f/g，位置为推断；客户用孔，留空"}]


# ================= 零件配方 =================
def _slot_rect(x0, x1, w):
    return {"type": "rectangle", "corner1": [round(x0, 4), -w / 2], "corner2": [round(x1, 4), w / 2]}


def proto_parts(res: dict) -> list[dict]:
    D = res["dims"]
    Z, m, zf, w0, fast, deep = D["Z"], D["m"], D["zf"], D["w0"], D["detail"] == "FAST", D["detail"] == "DETAIL"
    itf = {q["id"]: q for q in proto_interfaces(D)}
    parts: list[dict] = []
    r4 = lambda v: round(v, 4)  # noqa: E731

    def add(pid, name, material, look, ops, datums, size, bodies, structure, group, integral, why):
        parts.append({"id": pid, "name": name, "kind": "shared", "folder": res["model"], "material": material, "structure": structure,
                      "expect": {"size_mm": [round(v, 3) for v in size], "bodies": bodies}, "datums": datums or {}, "group": group,
                      "integral": integral, "basis": why,
                      "ops": [{"op": "material", "name": material, "optional": True}] + ops + datum_ops(datums)
                      + [{"op": "appearance", "name": look, "target": "part", "optional": True}]})

    def holes(iid, side, y, **kw):
        """从共享接口生成一圈孔。side: clear / tap；y 是孔口在零件坐标里的高度。"""
        q = itf[iid]
        base = {"y": r4(y), "pcd": q["pcd"], "count": q["count"], "start_angle": q["phase"]}
        if side == "clear":
            return hole_ops(iid, type="plain", diameter=q["clear"]["dia"], through=True, **base, **kw)
        t = q["tap"]
        end = {"through": True} if t.get("through") else {"depth": t["drill_depth"]}
        return hole_ops(iid, type="tapped", size=f"M{q['size']:g}", thread_depth=t["thread_depth"], thread="ring" if fast else "auto",
                        **({"turns": COVERED_TURNS} if q["screw"] else {}),
                        require_thread=not fast, **end, **base, **kw)
    # --- 壳体（零件 Y = 总装 Z）：安装法兰 + 止口 + 交叉滚子外圈滚道 + 油封孔 ---
    rm, q, g = D["dp"] / 2, D["q"], D["gap"]
    ro = rm + g
    R, Rp, rc, rsp = D["case_od"] / 2, D["pilot_od"] / 2, D["r_cav"], D["cs_inner_spigot_od"] / 2
    rs = D["seal_od"] / 2
    zc, y_lo = Z["crb"], Z["ring_lo"]
    prof = [(rsp, Z["cs_mate"], 0.2), (Rp, Z["cs_mate"], 0.5), (Rp, 0), (R, 0, 0.5), (R, Z["case_top"], 0.5), (rs, Z["case_top"], 0.3), (rs, Z["seal"]),
            (ro, Z["seal"]), (ro, zc + q - g), (rm + q, zc), (ro, zc - q + g), (ro, y_lo), (rc, y_lo), (rc, Z["cs_top"] + 0.2), (rsp, Z["cs_top"] + 0.2)]
    add("HS", "壳体", "合金钢", "机加工钢",
        rev_ops("本体", prof) + holes("刚轮连接孔", "tap", Z["cs_mate"], axes="孔轴_刚轮") + holes("壳体安装孔", "clear", Z["case_top"])
        + holes("壳体螺纹孔", "tap", Z["case_top"]),
        {"刚轮安装面": Z["cs_mate"], "滚道中面": zc, "油封座面": Z["seal"], "输出侧端面": Z["case_top"]},
        [2 * R, Z["case_top"] - Z["cs_mate"], 2 * R], 1, "安装法兰、止口、外圈 V 形滚道、油封孔、刚轮定位孔、螺纹孔", "固定",
        "壳体与主轴承外圈一体", "外形尺寸来自样本；外圈与壳体一体是推断（外径 93 内放不下独立轴承座）")
    # --- 输出法兰（零件 Y=0 是柔轮安装面）---
    o = -Z["fs"]
    ri = rm - g
    rb, rj = D["output_bore"] / 2, D["output_boss"] / 2
    rk = D["r_hub"] + 1.0
    prof = [(0, -D["boss_h"]), (D["r_pilot"] - 0.01, -D["boss_h"], 0.3), (D["r_pilot"] - 0.01, 0), (rk, 0), (rk, y_lo + o), (ri, y_lo + o, 0.2),
            (ri, zc - q + g + o), (rm - q, zc + o), (ri, zc + q - g + o), (ri, Z["ring_hi"] + o, 0.2), (rj, Z["ring_hi"] + o), (rj, Z["out"] + o, 0.5),
            (rb, Z["out"] + o, 0.3), (rb, Z["out"] - D["output_bore_depth"] + o), (0, Z["out"] - D["output_bore_depth"] + o)]
    add("OF", "输出法兰", "合金钢", "机加工钢",
        rev_ops("本体", prof) + holes("柔轮连接孔", "tap", 0, axes="孔轴_柔轮")
        + holes("输出螺纹孔", "tap", Z["out"] + o, **({"solid_thread": {"opening": "+Y"}} if deep else {})),
        {"滚道中面": zc + o, "输出端面": Z["out"] + o}, [2 * ri, Z["out"] + o + D["boss_h"], 2 * ri], 1,
        "内圈 V 形滚道、柔轮定位凸台、输出螺纹孔、中心孔", "输出", "输出法兰与主轴承内圈一体", "端面孔系来自样本；内圈一体是推断")
    # --- 滚子组 ---
    ring = rev_ops("滚子包络", [(rm - 0.6 * q, zc - zc - 0.3 * q), (rm + 0.6 * q, -0.3 * q), (rm + 0.6 * q, 0.3 * q), (rm - 0.6 * q, 0.3 * q)])
    rl = D["roller_len"]
    ext = (rl + D["roller"]) * math.sqrt(0.5)
    add("CR", "交叉滚子组", "合金钢", "抛光钢",
        ring if fast else [{"op": "crossed_rollers", "id": "滚子", "y": 0.0, "pcd": D["dp"], "count": D["rollers"], "diameter": D["roller"], "length": rl}],
        {}, [2 * rm + (1.2 * q if fast else ext), 0.6 * q if fast else ext, 2 * rm + (1.2 * q if fast else ext)], 1 if fast else D["rollers"],
        "±45° 交替的圆柱滚子", "轴承", "独立滚动体", "节圆和位置来自样本；滚子直径、数量是假设")
    # --- 输出油封（标准件模板，零件 Y=0 是座面）---
    parts.append({"id": "SL", "name": "输出油封", "kind": "library", "library_kind": "oil_seal", "group": "固定", "integral": "独立件",
                  "params": {"shaft_diameter": D["output_boss"], "outer_diameter": D["seal_od"], "width": D["seal_width"]}, "expect": {}, "material": "橡胶",
                  "structure": "简化截面的唇形密封", "basis": "样本写明输出侧有密封，截面和尺寸是假设"})
    # --- 刚轮（零件 Y=0 是与壳体贴合的面，+Y 朝输出端）---
    o = -Z["cs_mate"]
    rt, rco = D["cs_pilot_od"] / 2, D["cs_od"] / 2
    yi, yf, y1 = Z["in"] + o, Z["cs_face"] + o, Z["cs_top"] + o
    # 毛坯先把非齿区内孔加工好；齿区留到最小内孔，再切内齿
    rtip = m * D["zc"] / 2 - HARMONIC_TOOTH["ha_c"] * m
    y_t0 = Z["ct0"] + o
    blank = [(rtip - 0.6, y_t0), (rc, y_t0), (rc, yi), (rt, yi, 0.3), (rt, yf), (rco, yf, 0.4), (rco, 0, 0.3), (rsp - 0.01, 0), (rsp - 0.01, y1, 0.2), (rc, y1),
             (rc, 0), (rtip - 0.6, 0)]
    bore = ([{"type": "circle", "center": [0, 0], "diameter": r4(2 * D["ra_c"])}] if fast else
            [{"type": "harmonic_teeth", "role": "circular", "module": m, "teeth": zf, "w0": w0, "relief": 0.12 if deep else 0}])
    qh = itf["刚轮连接孔"]
    add("CS", "刚轮", "普通碳钢", "机加工钢",
        rev_ops("齿圈毛坯", blank)
        + [{"op": "plane", "id": "齿带起始面", "base": "Top", "offset": r4(y_t0)},
           {"op": "sketch", "id": "内齿草图", "on": "齿带起始面", "entities": bore},
           {"op": "cut", "id": "内齿", "sketch": "内齿草图", "end": "through_all_both"}]
        + holes("刚轮连接孔", "clear", yf)
        + hole_ops("刚轮沉孔", type="plain", diameter=D["cb3_d"], y=r4(yf), pcd=qh["pcd"], count=qh["count"], start_angle=qh["phase"], depth=D["cb3"]),
        {"输入安装端面": yi, "法兰输入面": yf, "螺钉座面": yf + D["cb3"], "齿带起始面2": y_t0 + 0.001}, [D["cs_od"], y1 - yi, D["cs_od"]], 1,
        "内齿工作区、两侧非齿区内孔、内外定位凸缘、沉头孔", "固定", "独立件", "外径、凸缘、螺钉圈来自样本；法兰厚和齿宽是假设")
    # --- 柔轮（零件 Y=0 是杯底安装面，+Y 朝输入端）---
    def flexspline(pid, name, w, group, why):
        E = dict(D, w0=w, wall_state=pid)
        ops = _flexspline_ops(E, fast)
        if deep:
            for op in ops:
                for e in op.get("entities", []) if op["op"] == "sketch" else []:
                    if e.get("type") == "harmonic_teeth":
                        e["relief"] = 0.12
        for op in ops:
            if op.get("name") == "hole_pattern":            # 孔从共享接口取，不用模板里自带的那一圈
                op.clear()
        ops = [x for x in ops if x] + holes("柔轮连接孔", "clear", 0)
        add(pid, name, "合金钢", "抛光钢", ops, {"螺钉座面": D["th"], "杯口端面": D["L"], "齿宽中面": Z["fs"] - Z["mesh"]},
            [2 * (D["r_tip"] + w), D["L"], 2 * max(D["r_tip"] - w, D["r_in"] + D["body_wall"])], 1,
            "薄壁杯筒、开口端外齿带、膜片、内外过渡圆角、杯底凸缘", group, "独立件", why)
    flexspline("FS", "柔轮_装配态", w0, "输出", "变形按 w=w0·cos2φ、中线不伸长计算；从杯底到齿带线性过渡，是几何近似，不是弹性计算")
    # --- 柔性轴承 ---
    add("FB", "柔性轴承", "合金钢", "抛光钢", _flex_bearing_ops(D), {"顶面": D["Bf"], "中面": D["Bf"] / 2},
        [D["DB"] + 2 * w0 - 0.04, D["Bf"], D["DB"] - 2 * w0 - 0.04], 2 + (0 if fast else D["zb"]), "椭圆内圈、椭圆外圈、滚珠", "输入", "独立件",
        "比例取自同类柔性轴承公开样本；厂商实际内部尺寸未知")
    # --- 凸轮（零件 Y=0 是输出侧端面，+Y 朝输入端）---
    o = Z["cam_out"]
    W, lip, rcam = o - Z["cam_in"], 0.8, D["dB"] / 2 - 0.02
    ypk, yrc = o - Z["pocket"], o - Z["gr0"]
    pocket = [{"op": "plane", "id": "滑块槽面", "base": "Top", "offset": r4(W)},
              {"op": "sketch", "id": "滑块槽草图", "on": "滑块槽面", "entities": [{"type": "circle", "center": [0, 0], "diameter": 2 * D["r_pocket"]}]},
              {"op": "cut", "id": "滑块槽", "sketch": "滑块槽草图", "depth": r4(W - ypk)},
              {"op": "plane", "id": "滑块槽底", "base": "Top", "offset": r4(ypk)},
              {"op": "sketch", "id": "驱动凸块草图", "on": "滑块槽底", "entities": [
                  _slot_rect(D["lug_c"] + 0.1, D["r_pocket"] + 0.6, D["lug_w"] - 0.1), _slot_rect(-D["r_pocket"] - 0.6, -D["lug_c"] - 0.1, D["lug_w"] - 0.1)]},
              {"op": "extrude", "id": "驱动凸块", "sketch": "驱动凸块草图", "depth": r4(W - ypk - 0.2)},
              {"op": "sketch", "id": "挡圈沉台草图", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": 2 * D["r_clip"]}]},
              {"op": "cut", "id": "挡圈沉台", "sketch": "挡圈沉台草图", "depth": r4(yrc)}]
    cb_ = {"type": "circle", "center": [0, 0], "diameter": r4(D["hub_od"] + 0.3)}
    add("CAM", "波发生器凸轮", "合金钢", "拉丝不锈钢",
        [{"op": "sketch", "id": "挡边草图", "on": "Top", "entities": [_ellipse(rcam + 0.02 + 0.6 * D["t_ring"], w0), dict(cb_)]},
         {"op": "extrude", "id": "轴承挡边", "sketch": "挡边草图", "depth": lip},
         {"op": "plane", "id": "凸轮面", "base": "Top", "offset": lip},
         {"op": "sketch", "id": "凸轮草图", "on": "凸轮面", "entities": [_ellipse(rcam, w0), dict(cb_)]},
         {"op": "extrude", "id": "椭圆凸轮", "sketch": "凸轮草图", "depth": r4(W - lip)}] + pocket,
        {"轴承安装面": lip, "挡圈座面": yrc}, [D["dB"] + 2 * w0 + 1.2 * D["t_ring"], W, D["dB"] - 2 * w0 + 1.2 * D["t_ring"]], 1,
        "椭圆外廓、轴承挡边、十字滑块槽和驱动凸块、挡圈沉台", "输入", "独立件", "样本说明波发生器带 Oldham 联轴结构；具体形状是假设")
    # --- 十字滑块（零件 Y=0 是输出侧面）---
    t = D["old_t"]
    ro_, ri_ = D["r_old"], D["r_old_in"]
    add("OLD", "十字滑块", "合金钢", "机加工钢",
        rev_ops("本体", [(ri_, 0), (ro_, 0, 0.2), (ro_, t, 0.2), (ri_, t)])
        + [{"op": "sketch", "id": "轮毂槽草图", "on": "Top", "entities": [
            {"type": "rectangle", "corner1": [-D["lug_w"] / 2, -D["lug_h"]], "corner2": [D["lug_w"] / 2, D["lug_h"]]}]},
           {"op": "cut", "id": "轮毂槽", "sketch": "轮毂槽草图", "end": "through_all_both"},
           {"op": "sketch", "id": "凸轮槽草图", "on": "Top", "entities": [_slot_rect(D["lug_c"], ro_ + 1, D["lug_w"]), _slot_rect(-ro_ - 1, -D["lug_c"], D["lug_w"])]},
           {"op": "cut", "id": "凸轮槽", "sketch": "凸轮槽草图", "end": "through_all_both"}],
        {}, [2 * ro_, t, 2 * ro_], 1, "两组互成 90° 的滑槽", "输入", "独立件", "同上，形状是假设")
    # --- 输入轮毂（零件 Y=0 是内端面，+Y 朝输入端）---
    o = Z["wg_top"]
    rh, L, clip = D["hub_od"] / 2, D["wg_length"], D["clip"]
    yg0, yg1 = o - Z["gr1"], o - Z["gr0"]
    yl0, yl1, yc1 = o - Z["old_out"] + 0.05, o - Z["old_in"] + 0.05, o - Z["old_in"] + 2.0
    rcol, ub = D["lug_h"] + 0.8, D["input_bore"] / 2
    add("HUB", "输入轮毂", "合金钢", "机加工钢",
        rev_ops("本体", [(ub, 0, 0.3), (rh, 0, 0.3), (rh, yg0), (clip["d2"] / 2, yg0), (clip["d2"] / 2, yg1), (rh, yg1), (rh, yl1), (rcol, yl1), (rcol, yc1, 0.3),
                        (rh, yc1), (rh, L, 0.5), (ub, L, 0.5)])
        + [{"op": "sketch", "id": "键槽草图", "on": "Top", "entities": [
            {"type": "rectangle", "corner1": [-D["key_width"] / 2, 0], "corner2": [D["key_width"] / 2, r4(D["key_height"] - ub)]}]},
           {"op": "cut", "id": "键槽", "sketch": "键槽草图", "end": "through_all_both"},
           {"op": "plane", "id": "凸块面", "base": "Top", "offset": r4(yl0)},
           {"op": "sketch", "id": "驱动凸块草图", "on": "凸块面", "entities": [
               {"type": "rectangle", "corner1": [-D["lug_w"] / 2 + 0.05, sg * (rh - 0.5)], "corner2": [D["lug_w"] / 2 - 0.05, sg * (D["lug_h"] - 0.1)]} for sg in (1, -1)]},
           {"op": "extrude", "id": "驱动凸块", "sketch": "驱动凸块草图", "depth": r4(yl1 - yl0)}],
        {"输入端面": L, "滑块贴合面": yl1, "挡圈面": yg1}, [2 * rcol, L, 2 * rcol], 1,
        "输入孔、键槽、驱动凸块、挡圈槽、轴肩", "输入", "独立件", "孔、键槽、总长来自样本；其余是假设")
    parts.append({"id": "CIR", "name": "轮毂挡圈", "kind": "library", "library_kind": "circlip", "params": {"shaft_diameter": D["hub_od"]}, "expect": {},
                  "group": "输入", "integral": "独立件", "structure": "开口挡圈", "material": "普通碳钢", "basis": "波发生器轴向限位方式是假设；尺寸按 DIN 471"})
    for pid, nm, sz, ln, grp in (("S1", "柔轮螺钉", D["b1"], D["L1"], "输出"), ("S3", "刚轮螺钉", D["b3"], D["L3"], "固定")):
        parts.append({"id": pid, "name": nm, "kind": "library", "library_kind": "socket_screw", "group": grp, "integral": "独立件", "material": "合金钢",
                      "params": {"size": f"M{sz:g}", "length": ln, "thread": "auto"}, "expect": {},
                      "structure": "内六角圆柱头螺钉", "basis": "规格和数量来自三件套样本螺钉表；长度按旋入 ≥1.2d 选取"})
    return parts


def proto_free_flexspline(res: dict) -> dict:
    """自由状态（未装波发生器）的柔轮零件，与装配态来自同一份参数，只有 w0=0 不同。"""
    r = dict(res, dims=dict(res["dims"], w0=0.0))
    p = next(q for q in proto_parts(r) if q["id"] == "FS")
    p.update(id="FS_FREE", name="柔轮_自由态", basis="同一参数、未变形；只供单件检查，不进总装")
    return p


# ================= 装配布局：初始位姿 + 真实配合 =================
def proto_layout(res: dict, only: tuple | None = None) -> list[dict]:
    """mates 每条：label、kind(axis/plane/lock)、a=[父实例, 基准]、b=本件基准、distance。lock 类在运动配置里可压缩（lockable）。"""
    D = res["dims"]
    Z, out = D["Z"], []

    def put(part, z, rot, group, mates=None, inst=None, xy=(0.0, 0.0), host=None):
        out.append({"part": part, "inst": inst or part, "rot": list(rot), "pos": [round(xy[0], 6), round(xy[1], 6), round(z, 5)], "group": group,
                    "host": host, "fixed": not out, "mate": None, "mates": mates or [], "no_fallback": True})

    def std(to, face, own, dist=0.0, lock="防转", lockable=False):
        return [{"label": "同轴", "kind": "axis", "a": [to, "主轴线"], "b": "主轴线"},
                {"label": "端面", "kind": "plane", "a": [to, face], "b": own, "distance": dist},
                {"label": lock, "kind": "lock", "a": [to, "Front"], "b": "Front", "lockable": lockable}]
    U, N = ROT_UP, ROT_DOWN
    put("HS", 0.0, U, "固定")
    put("CS", Z["cs_mate"], U, "固定", std("HS", "刚轮安装面", "Top"))
    put("CR", Z["crb"], U, "轴承", std("HS", "滚道中面", "Top"))
    put("OF", Z["fs"], U, "输出", std("HS", "滚道中面", "滚道中面", lock="锁_输出组", lockable=True))
    put("SL", Z["seal"], U, "固定", std("HS", "油封座面", "Top"))
    put("FS", Z["fs"], N, "输出", std("OF", "Top", "Top"))
    put("HUB", Z["wg_top"], N, "输入", std("CS", "输入安装端面", "输入端面", dist=round(Z["in"] - Z["wg_end"], 5), lock="锁_输入组", lockable=True))
    put("OLD", Z["old_out"], N, "输入", std("HUB", "滑块贴合面", "Top", dist=round(D["old_t"] + 0.05, 5)))
    put("CAM", Z["cam_out"], N, "输入", std("HUB", "挡圈面", "挡圈座面"))
    put("FB", Z["fb1"], N, "输入", std("CAM", "轴承安装面", "Top"))
    put("CIR", Z["clip"], U, "输入", std("HUB", "挡圈面", "Top", dist=0.05))
    for q in proto_interfaces(D):
        s = q["screw"]
        if not s:
            continue
        host, tap = q["clear"]["part"], q["tap"]["part"]
        axis = "孔轴_柔轮" if s["part"] == "S1" else "孔轴_刚轮"
        for i, (x, z) in enumerate(_ring_points(q["pcd"], q["count"], q["phase"]), 1):
            # 孔所在零件都用 ROT_UP 定义相位：零件 (x, z) → 总装 (x, −z)
            put(s["part"], s["seat"], N, "输出" if s["part"] == "S1" else "固定", inst=f"{s['part']}#{i}", xy=(x, -z), host=tap, mates=[
                {"label": "孔同轴", "kind": "axis", "a": [tap, f"{axis}_{i}"], "b": "主轴线"},
                {"label": "头下贴合", "kind": "plane", "a": [host, "螺钉座面"], "b": "Top", "distance": 0.0},
                {"label": "防转", "kind": "lock", "a": [tap, "Front"], "b": "Front"}])
    if only:
        out = [q for q in out if q["part"] in only]
        have = {q["inst"] for q in out}
        for q in out:
            q["fixed"] = q is out[0]
            q["mates"] = [t for t in q["mates"] if t["a"][0] in have]
    return out


def proto_expected_dof(res: dict) -> list[dict]:
    return [{"group": "固定", "parts": ["HS", "CS", "SL", "S3"], "static": 0, "motion": 0, "why": "壳体装在机架上；只有壳体是固定件，其余靠配合"},
            {"group": "轴承", "parts": ["CR"], "static": 0, "motion": 0, "why": "滚子真实运动不建模，整组随壳体静止展示"},
            {"group": "输出", "parts": ["OF", "FS", "S1"], "static": 0, "motion": 1, "why": "交叉滚子只留绕主轴转动；STATIC 用“锁_输出组”锁住"},
            {"group": "输入", "parts": ["HUB", "OLD", "CAM", "FB", "CIR"], "static": 0, "motion": 1, "why": "输入轮毂随电机轴转动；STATIC 用“锁_输入组”锁住。滑块的微小径向浮动不建模"}]


def proto_overlaps(res: dict, layout=None) -> list[dict]:
    """允许的重叠，逐个实例登记：螺钉大径圆柱与螺纹底孔的环形重叠。给出理论体积和区域，超出就算意外干涉。"""
    D, out = res["dims"], []
    for q in proto_interfaces(D):
        s = q["screw"]
        if not s:
            continue
        S = _scr(q["size"])
        c = 0.6 * S["P"]                                    # 螺钉端部倒角，体积按平均值扣掉
        ring = math.pi / 4 * (S["d"] ** 2 - S["drill"] ** 2)
        full = max(0.0, s["engage"] - c) * ring
        for i, (x, z) in enumerate(_ring_points(q["pcd"], q["count"], q["phase"]), 1):
            z0 = q["tap"]["z"]
            out.append({"pair": [f"{s['part']}#{i}", q["tap"]["part"]], "volume_mm3": round(full, 3), "center": [round(x, 4), round(-z, 4)],
                        "radius": S["d"] / 2, "z": sorted([z0, z0 + q["tap"]["dir"] * s["engage"]]), "tol": 0.2, "configs": ["STATIC", "MOTION"],
                        "reason": f"M{S['d']:g} 螺纹的简化画法：螺钉按大径、孔按底孔直径"})
    return out


def proto_bom(res: dict) -> list[dict]:
    lay, rows = proto_layout(res), []
    for i, p in enumerate(proto_parts(res), 1):
        rows.append({"no": i, "part_id": p["id"], "name": p["name"], "qty": sum(q["part"] == p["id"] for q in lay), "material": p.get("material", ""),
                     "group": p.get("group"), "integral": p.get("integral"), "structure": p.get("structure"), "basis": p.get("basis"),
                     "instances": [q["inst"] for q in lay if q["part"] == p["id"]]})
    return rows


def proto_sections(res: dict) -> list[dict]:
    """带编号的轴向剖面布局：每个零件的实际轴段（总装 Z）、内外径、定位面、相邻件、作用。"""
    D = res["dims"]
    Z = D["Z"]
    S1, S3 = _scr(D["b1"]), _scr(D["b3"])
    rm, g = D["dp"], 2 * D["gap"]
    rows = [
        ("HS", "止口段", Z["cs_mate"], 0.0, 2 * D["r_cav"], D["pilot_od"], "Z=0 安装面、止口外圆", "刚轮、柔轮（留间隙）", "把刚轮和主轴承连到机架"),
        ("HS", "法兰段", 0.0, Z["case_top"], rm + g, D["case_od"], "Z=0 安装面", "滚子、油封", "客户安装、外圈滚道"),
        ("CS", "输入凸缘", Z["in"], Z["cs_face"], 2 * D["r_cav"], D["cs_pilot_od"], "输入安装端面", "电机法兰（客户件）", "定心"),
        ("CS", "法兰段", Z["cs_face"], Z["cs_mate"], 2 * D["ra_c"], D["cs_od"], "刚轮安装面", "壳体、刚轮螺钉", "固定的内齿"),
        ("CS", "内齿工作区", Z["ct0"], Z["ct1"], None, 2 * D["ra_c"], "主轴线", "柔轮齿带", "与柔轮长轴两端啮合"),
        ("CS", "内凸缘", Z["cs_mate"], Z["cs_top"], 2 * D["r_cav"], D["cs_inner_spigot_od"], "定位孔", "壳体", "与壳体定心"),
        ("CR", "滚子", Z["crb"] - D["q"], Z["crb"] + D["q"], rm - 2 * D["q"], rm + 2 * D["q"], "滚道中面", "壳体、输出法兰", "输出支承"),
        ("OF", "内圈段", Z["ring_lo"], Z["ring_hi"], 2 * D["r_hub"] + 2, rm - g, "滚道中面", "滚子", "输出支承内圈"),
        ("OF", "端面段", Z["fs"], Z["out"], D["output_bore"], D["output_boss"], "柔轮安装面、输出端面", "柔轮、客户负载", "输出连接"),
        ("SL", "油封", Z["seal"], Z["seal"] + D["seal_width"], D["output_boss"], D["seal_od"], "油封座面", "壳体、输出法兰", "密封"),
        ("FS", "杯底凸缘", Z["fs"] - D["th"], Z["fs"], D["hub_bore"], D["hub_d"], "杯底安装面、定位孔", "输出法兰、柔轮螺钉", "输出转矩"),
        ("FS", "膜片", Z["fs"] - D["gap_d"] - D["td"], Z["fs"] - D["gap_d"], D["hub_d"], 2 * (D["r_in"] + D["body_wall"]), "", "输出内圈（留间隙）", "吸收变形"),
        ("FS", "筒体", Z["ft1"], Z["fs"] - D["gap_d"], 2 * D["r_in"], 2 * (D["r_in"] + D["body_wall"]), "", "壳体内腔（留间隙）", "薄壁传扭"),
        ("FS", "外齿带", Z["ft0"], Z["ft1"], 2 * D["r_in"], 2 * D["r_tip"], "主轴线", "刚轮内齿、柔性轴承", "啮合"),
        ("FB", "柔性轴承", Z["fb0"], Z["fb1"], D["dB"], D["DB"], "轴承安装面", "凸轮、柔轮", "把椭圆传给柔轮"),
        ("CAM", "凸轮", Z["cam_in"], Z["cam_out"], D["hub_od"], D["dB"], "挡圈座面", "柔性轴承、十字滑块、轮毂", "椭圆激励"),
        ("OLD", "十字滑块", Z["old_in"], Z["old_out"], 2 * D["r_old_in"], 2 * D["r_old"], "滑块贴合面", "轮毂、凸轮", "补偿电机轴偏心"),
        ("HUB", "输入轮毂", Z["wg_end"], Z["wg_top"], D["input_bore"], D["hub_od"], "输入端面", "电机轴（客户件）、滑块、挡圈", "接电机轴和键"),
        ("CIR", "挡圈", Z["clip"], Z["clip"] + D["clip"]["t"], D["clip"]["d2"], D["clip"]["d2"] + 2 * D["clip"]["b"], "凸轮沉台底", "轮毂、凸轮", "轴向限位"),
        ("S1", "柔轮螺钉", Z["fs"] - D["th"] - S1["k"], Z["fs"] - D["th"] + D["L1"], 0, S1["dk"], "螺钉座面、孔轴", "柔轮、输出法兰", "连接"),
        ("S3", "刚轮螺钉", Z["cs_face"] + D["cb3"] - S3["k"], Z["cs_face"] + D["cb3"] + D["L3"], 0, S3["dk"], "螺钉座面、孔轴", "刚轮、壳体", "连接")]
    return [{"no": i, "part": r[0], "segment": r[1], "z_min": round(r[2], 3), "z_max": round(r[3], 3), "id_mm": None if r[4] is None else round(r[4], 3),
             "od_mm": round(r[5], 3), "locates_on": r[6], "neighbours": r[7], "role": r[8]} for i, r in enumerate(rows, 1)]


def harmonic_kinematics(zf: int, zc: int, input_rev: float = 1.0) -> dict:
    """刚轮固定、波发生器输入、柔轮输出：ω柔/ω波 = −(Z刚−Z柔)/Z柔。正负号按从输出端看逆时针为正。"""
    k = -(zc - zf) / zf
    return {"ratio": round(1 / k, 6), "output_deg": round(360.0 * input_rev * k, 6), "note": "理想传动公式，不代表真实齿形或弹性接触已验证"}
