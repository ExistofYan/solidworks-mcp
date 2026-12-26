# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.14 谐波减速机的其他类型】帽形整机、三件组件、扁平形，空心轴孔输入，按最大外径反算，图纸值对照
# 本文件全部是纯计算，不碰 SolidWorks，可以离线测试。带壳体的杯形整机在 30_harmonic_engine.py。
#
# topology（整机类型）：
#   housed_cup     带壳体的杯形整机（默认）。input_type=shaft 实心输入轴；bore 空心轴孔
#   housed_hat     帽形整机：柔轮的外翻法兰装在交叉滚子轴承外圈后面，刚轮装在内圈前面，波发生器和刚轮露在外面，中间是带键槽的孔
#   component_set  三件组件：刚轮、柔轮、波发生器，没有壳体、轴承、端盖；flexspline_type=cup|hat
#   flat_set       扁平形组件：环形柔轮，两个刚轮（一个比柔轮多 2 齿，一个和柔轮同齿数）
#
# 帽形整机坐标：轴线 = Y 轴；Y=0 是轴承外圈和柔轮法兰的贴合面；+Y 是输入端（刚轮、波发生器露出来的一面）。

TOPOLOGIES = {"housed_cup": "带壳体的杯形整机", "housed_hat": "帽形整机（刚轮和波发生器外露，柔轮带外翻法兰）",
              "component_set": "三件组件（刚轮、柔轮、波发生器，没有壳体）", "flat_set": "扁平形组件（环形柔轮、两个刚轮）", "rv": "MRV（RV）减速机，不是谐波"}
_TOPO_WORDS = {"mrv": "rv", "rv减速机": "rv", "mrv减速机": "rv", "摆线针轮": "rv", "cup": "housed_cup", "杯形": "housed_cup", "整机": "housed_cup", "hat": "housed_hat", "帽形": "housed_hat", "礼帽形": "housed_hat", "帽型": "housed_hat",
               "component": "component_set", "组件": "component_set", "三件套": "component_set", "三件组件": "component_set",
               "flat": "flat_set", "pancake": "flat_set", "扁平": "flat_set", "扁平形": "flat_set", "饼形": "flat_set"}
MATES_WITH_BORE = "H7"


def topology_of(prm: dict) -> str:
    v = str(prm.get("topology") or "").strip()
    fs = str(prm.get("flexspline_type") or "").strip().lower()
    fs = {"杯形": "cup", "杯型": "cup", "帽形": "hat", "帽型": "hat", "礼帽形": "hat"}.get(fs, fs)
    if fs not in ("", "cup", "hat"):
        raise ValueError("flexspline_type 应为 cup（杯形）或 hat（帽形）")
    t = v if v in TOPOLOGIES else _TOPO_WORDS.get(v.lower()) if v else ("housed_hat" if fs == "hat" else "housed_cup")
    if t is None:
        raise ValueError(f"topology 应为 {'、'.join(f'{k}（{n}）' for k, n in TOPOLOGIES.items())}")
    if (t, fs) in (("housed_cup", "hat"), ("housed_hat", "cup")):
        raise ValueError(f"topology={t} 和 flexspline_type={fs} 矛盾：帽形柔轮用 housed_hat 或 component_set")
    return t


def check_input_type(v, prm) -> str:
    t = {"轴": "shaft", "实心轴": "shaft", "孔": "bore", "空心孔": "bore", "空心轴孔": "bore"}.get(str(v or "").strip(), str(v or "").strip().lower())
    t = t or ("bore" if prm.get("input_bore") is not None else "shaft")
    if t not in ("shaft", "bore"):
        raise ValueError("input_type 应为 shaft（实心输入轴）或 bore（空心轴孔）")
    if t == "shaft" and prm.get("input_bore") is not None:
        raise ValueError("input_type=shaft 不能再给 input_bore；空心孔写 input_type=bore")
    return t


# ================= 带轮毂和键槽孔的波发生器 =================
def parse_bore(v) -> tuple[float, str]:
    """14、"14H7"、"Φ14 H7" → (14.0, "H7")。"""
    m_ = re.fullmatch(r"\s*[ΦφØø]?\s*(\d+(?:\.\d+)?)\s*([A-Za-z]{1,2}\d{1,2})?\s*", str(v))
    if not m_:
        raise ValueError(f"input_bore 写成 14 或 \"14H7\"，收到 {v!r}")
    return float(m_.group(1)), m_.group(2) or MATES_WITH_BORE


def wave_hub(T, D: dict, bore, source=None) -> None:
    """空心孔输入：孔、键槽、轮毂、端面盘和顶丝孔。结果写进 D。"""
    d, tol = parse_bore(bore)
    row = T.rows["input_bore"] = {"label": "输入孔直径", "value": f"{d:g}{tol}", "unit": "mm", "source": "user" if T_given(T, bore) else "assumed"}
    if source:
        row.update(source="drawing", **{"from": source})
    k = key_for_shaft(d) if d > 6 else {"b": 2, "h": 2, "t1": 1.2, "t2": 1.0}
    kw = T("key_width", float(k["b"]), "standard", "输入键槽宽（GB/T 1095）")
    kt = T("key_depth", float(k["t2"]), "standard", "输入键槽深（孔壁到槽底，GB/T 1095 的 t2）")
    r_seat = D["dB"] / 2 - 0.02 - D["w0"]                     # 凸轮短轴半径
    hub = T("hub_od", round(min(d + 2 * (kt + max(2.0, 0.2 * d)), 2 * (r_seat - 3.0)), 1), "assumed", "波发生器轮毂外径")
    hl = T("hub_length", round(max(4.0, 0.12 * D["d"]), 1), "assumed", "轮毂伸出长度")
    face = round(max(1.0, 0.02 * D["d"]), 1)
    ms = 3 if r_seat - hub / 2 >= 9 else 2.5 if r_seat - hub / 2 >= 7 else 2
    ms = screw_size(T.opt("hub_screw", f"M{ms:g}", "波发生器端面螺纹孔规格", ""))
    n = T.opt("hub_screw_count", 4, "波发生器端面螺纹孔数量", "")
    p = T.opt("hub_screw_pcd", hub / 2 + r_seat - 0.6, "波发生器端面螺纹孔分布圆")
    D.update(bore=d, bore_tol=tol, kw=kw, kt=kt, hub_od=hub, hub_len=hl, wg_face=face, wg_screw=ms, n_wg=n, r_wg=p / 2, r_seat=r_seat,
             wg_len=round(D["cam_lip"] + D["Bf"] + face + hl, 5))


def T_given(T, bore) -> bool:
    return bool(getattr(T, "bore_given", False)) if hasattr(T, "bore_given") else bore is not None


def wave_hub_checks(D) -> list[dict]:
    out = []

    def ck(name, value, minimum):
        out.append({"name": name, "value": round(value, 4), "min": minimum, "unit": "mm", "ok": value >= minimum - 1e-9})
    ck("轮毂壁厚（键槽底到轮毂外圆）", D["hub_od"] / 2 - D["bore"] / 2 - D["kt"], 1.0)
    ck("凸轮短轴到轮毂外圆", D["r_seat"] - D["hub_od"] / 2, 1.5)
    ck("端面螺纹孔到轮毂外圆壁厚", D["r_wg"] - D["wg_screw"] / 2 - D["hub_od"] / 2, 0.5)
    ck("端面螺纹孔到凸轮边缘壁厚", D["r_seat"] - 1.0 - D["r_wg"] - D["wg_screw"] / 2, 0.3)
    return out


def _wave_generator_ops(D) -> list[dict]:
    """零件坐标：Y=0 是里侧挡边端面，+Y 朝输入端（轮毂伸出的一面）。"""
    r, w, h, bf = D["dB"] / 2 - 0.02, D["w0"], D["cam_lip"], D["Bf"]
    y1, y2, y3 = round(h + bf, 5), round(h + bf + D["wg_face"], 5), D["wg_len"]
    key = {"type": "rectangle", "corner1": [-D["kw"] / 2, 0], "corner2": [D["kw"] / 2, round(D["bore"] / 2 + D["kt"], 4)]}
    ops = [{"op": "sketch", "id": "挡边草图", "on": "Top", "entities": [_ellipse(r + 0.02 + 0.6 * D["t_ring"], w)]},
           {"op": "extrude", "id": "轴承挡边", "sketch": "挡边草图", "depth": h},
           {"op": "plane", "id": "凸轮面", "base": "Top", "offset": h},
           {"op": "sketch", "id": "凸轮草图", "on": "凸轮面", "entities": [_ellipse(r, w)]},
           {"op": "extrude", "id": "椭圆凸轮", "sketch": "凸轮草图", "depth": bf},
           {"op": "plane", "id": "端面盘面", "base": "Top", "offset": y1},
           {"op": "sketch", "id": "端面盘草图", "on": "端面盘面", "entities": [_ellipse(r - 0.8, w)]},
           {"op": "extrude", "id": "端面盘", "sketch": "端面盘草图", "depth": D["wg_face"]},
           {"op": "plane", "id": "轮毂面", "base": "Top", "offset": y2},
           {"op": "sketch", "id": "轮毂草图", "on": "轮毂面", "entities": [{"type": "circle", "center": [0, 0], "diameter": D["hub_od"]}]},
           {"op": "extrude", "id": "轮毂", "sketch": "轮毂草图", "depth": round(y3 - y2, 5)},
           {"op": "sketch", "id": "输入孔草图", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": D["bore"]}]},
           {"op": "cut", "id": "输入孔", "sketch": "输入孔草图", "end": "through_all_both", "thread": "none"},
           {"op": "sketch", "id": "键槽草图", "on": "Top", "entities": [key]},
           {"op": "cut", "id": "键槽", "sketch": "键槽草图", "end": "through_all_both"},
           {"op": "chamfer", "id": "轮毂倒角", "distance": 0.5, "edges": {"of_face": "top", "type": "circle"}, "optional": True}]
    return ops + hole_ops("端面螺纹孔", type="tapped", size=f"M{D['wg_screw']:g}", y=y2, pcd=round(2 * D["r_wg"], 4), count=D["n_wg"],
                          start_angle=0, depth=round(min(2.2 * D["wg_screw"], y2 - 1.0), 2))


def wave_generator_part(D) -> dict:
    dat = {"轴承安装面": D["cam_lip"], "顶面": D["wg_len"]}
    s = D["dB"] + 1.2 * D["t_ring"]
    return {"id": "CAM", "name": "波发生器", "kind": "custom", "material": "合金钢", "structure": "椭圆凸轮、轴承挡边、轮毂、带键槽的输入孔、端面螺纹孔",
            "expect": {"size_mm": [round(s + 2 * D["w0"], 3), D["wg_len"], round(s - 2 * D["w0"], 3)], "bodies": 1}, "datums": dat,
            "ops": [{"op": "material", "name": "合金钢", "optional": True}] + _wave_generator_ops(D) + datum_ops(dat)
            + [{"op": "appearance", "name": "拉丝不锈钢", "target": "part", "optional": True}]}


# ================= 设计 =================
def _joint(T, key, label, size, count, r, phase=0.0) -> dict:
    """一圈孔：规格、数量、分布圆、起始角都可以指定。"""
    b = screw_size(T.opt(key + "_size", f"M{size:g}", label + "规格", ""))
    n = T.opt(key + "_count", int(count), label + "数量", "")
    p = T.opt(key + "_pcd", 2.0 * r, label + "分布圆")
    return {"size": b, "n": n, "r": p / 2 if T.given.get(key + "_pcd") is not None else r, "phase": phase, "label": label, "key": key}


def _hat_rings(T, d, ra_c, r_b, bi, bo, wall, od=None, od_src="assumed") -> dict:
    """帽形整机的径向尺寸链：内圈孔 → 刚轮螺钉 → 内圈外缘 → 滚子 → 外圈 → 安装孔 → 外径。wall 是孔边最小壁厚。"""
    mb = T.given.get("main_bearing")
    if isinstance(mb, dict):
        (bid, bod, dp, _B), spec, _nm = main_bearing_spec(mb)
        r_b, od, od_src = bid / 2, od or bod, "user"
    elif mb is not None:
        raise ValueError("帽形整机的主轴承两个圈上带螺钉孔，不是标准件。main_bearing 写尺寸 {\"id\",\"od\",\"pitch\",\"width\",\"roller\"}，或只写 bearing_pitch")
    else:
        spec, dp = {}, None
    dhi, dho = SOCKET_SCREWS[bi][5], SOCKET_SCREWS[bo][5]
    r_pi = max(r_b + bi / 2 + wall, ra_c + SOCKET_SCREWS[bi][6] / 2 + 0.6)     # 螺钉沉孔还要避开刚轮齿根
    if T.given.get("output_hole_pcd"):
        r_pi = float(T.given["output_hole_pcd"]) / 2
    if dp is None and T.given.get("bearing_pitch"):
        dp = float(T.given["bearing_pitch"])
    g = 0.5
    if dp is None:
        dp = round(2 * (r_pi + bi / 2 + wall + g), 1)
    a = spec.get("roller") or T.given.get("bearing_roller") or round(min(0.075 * d, 8.0), 1)
    q = a / math.sqrt(2) + 0.02
    r_po = dp / 2 + q + 0.8 + dho / 2
    r_od = r_po + dho / 2 + wall
    if od:
        r_od, r_po = od / 2, max(od / 2 - wall - dho / 2, r_po if od / 2 >= r_od else 0)
    if T.given.get("mount_hole_pcd"):
        r_po = float(T.given["mount_hole_pcd"]) / 2
        r_od = od / 2 if od else r_po + dho / 2 + wall
    return {"r_b": r_b, "r_pi": r_pi, "dp": dp, "g": g, "roller": a, "q": q, "r_po": r_po, "r_od": r_od, "dhi": dhi, "dho": dho, "bi": bi, "bo": bo, "wall": wall}


def compact_engineer(raw: dict, topo: str) -> dict:
    """帽形整机、三件组件、扁平形的设计。返回结构和 harmonic_engineer_py 相同。"""
    prm, src = split_sources({k: v for k, v in raw.items() if k not in ("topology", "targets")})
    fs = str(prm.pop("flexspline_type", None) or "").lower()
    hat = topo == "housed_hat" or (topo == "component_set" and fs in ("hat", "帽形", "帽型", "礼帽形"))
    level, purpose, thread = str(prm.pop("level", "L2")).upper(), prm.pop("purpose", "assembly"), prm.pop("thread", "auto")
    if level not in MODEL_LEVELS or purpose not in MODEL_PURPOSES:
        raise ValueError(f"level 应为 {sorted(MODEL_LEVELS)}，purpose 应为 {sorted(MODEL_PURPOSES)}")
    thread_mode(thread)
    if check_input_type(prm.pop("input_type", None) or "bore", prm) != "bore":
        raise ValueError("只有带壳体的杯形整机（housed_cup）有实心输入轴；这种类型用 input_bore 给孔径")
    max_od = prm.get("max_od")
    prm.pop("max_od", None)
    if max_od is not None and (not _num(max_od) or max_od < 30):
        raise ValueError("max_od 应为外径上限（mm）")
    limit = max_od or prm.get("unit_od")
    guess = {"housed_hat": 0.58, "component_set": 0.72 if not hat else 0.58, "flat_set": 0.72}[topo]
    if limit and "module" not in prm and "pitch_diameter" not in prm:
        ratio = float(prm.get("ratio") or 100)
        sizes = sorted(m_ for m_ in {nearest_module(guess * limit * f / (2 * ratio), series2=True) for f in (0.8, 0.9, 1.0, 1.05)} if m_ * 2 * ratio <= guess * 1.05 * limit)
        prm["module"] = sizes[-1] if sizes else round(guess * limit / (2 * ratio), 3)
        auto_module = True
    else:
        auto_module = False
    T = ParamTable(prm)
    T.bore_given = "input_bore" in prm
    bore = prm.pop("input_bore", None)
    T.given.pop("input_bore", None)
    ratio, zf, zc, m, d, k, w0, wall, body_wall, rf, r_in, b, L, DB, near, dB, Bf, dw, zb, t_ring = _harmonic_core(T, prm, lambda d_: None)
    if auto_module:
        T.rows["module"].update(source="calc", label=f"模数（按外径 {limit:g} 反推）")
    r_o, tip = r_in + body_wall, m * zf / 2 + k["ha_f"] * m
    ra_c = m * zc / 2 + k["hf_c"] * m
    cam_lip = round(max(0.8, 0.02 * d), 1)
    D = dict(topology=topo, hat=hat, m=m, zf=zf, zc=zc, d=d, w0=w0, wall=wall, body_wall=body_wall, rf=rf, r_in=r_in, r_o=r_o, tip=tip, b=b, DB=DB, dB=dB, Bf=Bf, dw=dw, zb=zb,
             t_ring=t_ring, ra_c=ra_c, cam_lip=cam_lip, level=level, thread=thread, input_type="bore", rows=T.rows, n_out=0, solver=[])
    if topo == "housed_hat":
        _size_hat_unit(T, D, max_od, prm)
    elif topo == "component_set":
        _size_component_set(T, D, max_od, prm)
    else:
        _size_flat_set(T, D, max_od, prm)
    D["cam_w"] = None
    dflt = float(_pick([5, 6, 8, 9, 10, 11, 12, 14, 16, 19, 22, 24, 28, 32], 0.22 * d))
    wave_hub(T, D, bore if bore is not None else dflt, src.get("input_bore"))
    T.leftovers(("topology", "flexspline_type", "max_od", "input_type", "input_bore", "targets"))
    _mark_sources(T, src)
    checks = compact_checks(D)
    notes = [f"整机类型：{TOPOLOGIES[topo]}" + ("，帽形柔轮" if hat and topo == "component_set" else "，杯形柔轮" if topo == "component_set" else ""),
             f"模型等级 {level}：{MODEL_LEVELS[level]}；用途：{MODEL_PURPOSES[purpose]}",
             "柔轮和柔性轴承按装入波发生器后的变形状态（椭圆长轴在 X 方向）建模",
             f"按尺寸最接近的公开柔性轴承是 {near}（外径 {FLEX_BEARINGS[near][0]}），本机柔性轴承外径 {DB:.2f}"]
    notes += D["solver"]
    if topo == "housed_hat":
        notes += ["主轴承两个圈上带连接孔，按尺寸画成外圈、内圈、滚子组三个零件，不是市售标准件",
                  "没有给的尺寸只有按柔轮大小推算的参考值，都列在 questions 里请工程师填；手册上有的写进参数，并注明出处"]
    if purpose == "motion":
        notes.append("运动仿真限制：柔轮是刚体，转动波发生器时变形不会跟着走；只能演示转速比")
    if level == "L3" or purpose == "manufacture":
        notes.append("达不到 L3：没有经过验证的公差、材料、热处理和真实齿形数据，不能直接用于加工")
    pending = [{"key": q, **v} for q, v in T.rows.items() if v["source"] == "assumed"]
    return finish_design(T, D, {"design": "harmonic", "topology": topo, "level": level, "purpose": purpose, "params": T.rows, "pending": pending, "checks": checks,
                                "ok": all(c["ok"] for c in checks), "notes": notes, "dims": D, "nearest_flex_bearing": near}, raw)


def _size_hat_unit(T, D, max_od, prm) -> None:
    d, w0, b = D["d"], D["w0"], D["b"]
    r_b = max(D["r_o"] + w0, D["tip"]) + 0.8                  # 内圈孔要让柔轮筒体和齿顶穿过去
    r_b = T("bearing_bore", 2 * math.ceil(2 * r_b) / 2, "assumed", "主轴承内圈孔径") / 2 if not isinstance(prm.get("main_bearing"), dict) else r_b
    bi0, bo0 = screw_size(prm.get("output_hole_size") or f"M{nearest_screw(0.0625 * d):g}"), screw_size(prm.get("mount_hole_size") or f"M{nearest_screw(0.0625 * d):g}")
    down = [s for s in sorted(SOCKET_SCREWS, reverse=True) if s >= 2]
    od = prm.get("unit_od")
    if od and max_od and od > max_od + 1e-9:
        raise ValueError(f"unit_od {od:g} 大于 max_od {max_od:g}")
    if not od and isinstance(prm.get("main_bearing"), dict):
        od = main_bearing_spec(prm["main_bearing"])[0][1]
    want = od or max_od
    R_, tried = None, []
    free = _hat_rings(T, d, D["ra_c"], r_b, bi0, bo0, 1.75)
    if not want:
        R_ = free
        R_["r_od"] = math.ceil(2 * R_["r_od"]) / 2
        R_["r_po"] = R_["r_od"] - 1.75 - R_["dho"] / 2 if not prm.get("mount_hole_pcd") else R_["r_po"]
    else:
        for wall in (1.75, 1.4, 1.1):                         # 先保住大螺钉，再减壁厚，再换小一号螺钉
            for bi in ([bi0] if prm.get("output_hole_size") else [s for s in down if s <= bi0][:3]):
                for bo in ([bo0] if prm.get("mount_hole_size") else [s for s in down if s <= bo0][:3]):
                    q = _hat_rings(T, d, D["ra_c"], r_b, bi, bo, wall)
                    tried.append((q["r_od"], bi, bo, wall))
                    if q["r_od"] <= want / 2 + 1e-6:
                        q = _hat_rings(T, d, D["ra_c"], r_b, bi, bo, wall, want)
                        if R_ is None or (bi + bo, wall) > (R_["bi"] + R_["bo"], R_["wall"]):
                            R_ = q
            if R_ is not None and wall == 1.75 and R_["bi"] + R_["bo"] == bi0 + bo0:
                break
        if R_ is None:
            if od:                                          # 图纸外径必须照做：按图纸值排，交给校核指出哪里太薄
                R_ = _hat_rings(T, d, D["ra_c"], r_b, bi0, bo0, 1.4, want)
            else:
                lo = min(tried)
                raise ValueError(f"最大外径 {max_od:g} 放不下：柔轮分度圆 {d:g} 时帽形整机最小要 Φ{2 * lo[0]:.1f}（螺钉已降到 M{lo[1]:g}/M{lo[2]:g}，孔边壁厚 {lo[3]}）。"
                                 f"把 pitch_diameter 减到约 {d * max_od / (2 * lo[0]) * 0.98:.0f}，或放宽外径，或改用 topology=component_set")
        if (R_["bi"], R_["bo"]) != (bi0, bo0) or R_["wall"] < 1.75:
            D["solver"].append(f"按外径 Φ{want:g} 反算：刚轮侧螺钉 M{R_['bi']:g}，安装孔 M{R_['bo']:g}，孔边壁厚 {R_['wall']} mm")
    if max_od:
        T.rows["max_od"] = {"label": "允许的最大外径", "value": float(max_od), "unit": "mm", "source": "user"}
    unit = T("unit_od", round(2 * R_["r_od"], 3), "calc" if want else "assumed", "整机外径（轴承外圈、柔轮法兰）")
    if isinstance(prm.get("main_bearing"), dict):
        T("main_bearing", None, "user", "主轴承尺寸", "")
    else:
        R_["dp"] = T("bearing_pitch", float(R_["dp"]), "calc", "主轴承滚子节圆直径")
        R_["roller"] = T("bearing_roller", float(R_["roller"]), "assumed", "主轴承滚子直径")
    ja, js = nearest_screw(0.04 * d), R_["bi"]
    t_rim = T("flange_thickness", round(cbore_depth(ja) + max(1.0, 0.018 * d), 1), "assumed", "柔轮法兰厚")
    td = T("diaphragm_thickness", round(max(0.5, 0.0125 * d), 2), "assumed", "柔轮膜片厚")
    bcs = T("circular_spline_width", round(b + max(2.5, 0.045 * d), 1), "assumed", "刚轮厚")
    mouth = round(max(0.8, 0.02 * d), 1)                      # 柔轮口缩在刚轮端面里面多少
    mb = prm.get("main_bearing")
    L = prm.get("hat_length")
    bw0 = float(mb["width"]) if isinstance(mb, dict) else round(max(0.25 * d, 2 * R_["q"] + 6.5), 1)
    if not isinstance(mb, dict) and not L:                    # 刚轮螺钉孔底不能碰到滚道：轴承不够宽就加宽
        cut = max(R_["q"] - (R_["dp"] / 2 - R_["r_pi"] - js / 2), 0.0)
        need = _screw_len(bcs - cbore_depth(js) + js) - (bcs - cbore_depth(js)) + 1.2 * SOCKET_SCREWS[js][0]
        while bw0 - max(R_["q"] + 1.2, min(0.42 * bw0, bw0 / 2)) - cut - 0.6 < need:
            bw0 = round(bw0 + 0.5, 1)
    if L and not isinstance(mb, dict) and "bearing_width" not in prm:
        bw0 = round(L - t_rim - bcs + mouth, 3)
        if bw0 < 2 * R_["q"] + 3:
            raise ValueError(f"hat_length {L:g} 太短：法兰 {t_rim:g} + 主轴承至少 {2 * R_['q'] + 3:.1f} + 刚轮 {bcs:g} 放不下，最短约 {t_rim + 2 * R_['q'] + 3 + bcs - mouth:.1f}；减小 tooth_width、circular_spline_width 或 bearing_roller")
    B = bw0 if isinstance(mb, dict) else T("bearing_width", bw0, "assumed", "主轴承宽")
    L = T("hat_length", round(t_rim + B + bcs - mouth, 3), "calc", "柔轮总长（法兰背面到齿口）")
    mouth = t_rim + B + bcs - L
    step = round(max(0.8, 0.015 * d), 1)                      # 外圈前端面比内圈低一点，刚轮不会擦到外圈
    q = R_["q"]
    yc = round(max(q + 1.2, min(0.42 * B, B / 2)), 3)
    yc = round(T.opt("bearing_roller_offset", yc, "滚子中心到柔轮法兰贴合面"), 3)
    rcs = R_["r_pi"] + SOCKET_SCREWS[js][6] / 2 + max(1.0, 0.018 * d)
    cs_od = T("circular_spline_od", round(2 * max(rcs, R_["dp"] / 2 - 0.2), 1), "assumed", "刚轮外径")
    s = 360.0 / 48
    tight = 2 * R_["r_pi"] * math.sin(math.pi / 32) - (R_["dhi"] + SOCKET_SCREWS[js][6]) / 2 < 0.5
    out = _joint(T, "output_hole", "刚轮安装孔", R_["bi"], 12 if tight else 16, R_["r_pi"], s)
    n = out["n"]
    # 组装螺钉放在两个安装孔正中间：安装孔数量是 4 的倍数时四颗均布
    na = 4 if n % 4 == 0 else 3 if n % 3 == 0 else 2 if n % 2 == 0 else 1
    mnt = _joint(T, "mount_hole", "整机安装孔", R_["bo"], 12, R_["r_po"], 0.0)
    nb = 4 if mnt["n"] % 4 == 0 else 3 if mnt["n"] % 3 == 0 else 2 if mnt["n"] % 2 == 0 else 1
    turn = float(T.opt("circular_spline_phase", 15.0, "刚轮上孔组相对键槽转过的角度", "°"))
    j2 = _joint(T, "circular_spline_screw", "刚轮组装螺钉", js, na, out["r"], turn)
    out["phase"] = turn + 180.0 / n
    j1 = _joint(T, "flange_screw", "柔轮法兰组装螺钉", ja, nb, mnt["r"], 180.0 / mnt["n"])
    for q_, key in ((out, "output_hole"), (mnt, "mount_hole")):
        dia = T.opt(key + "_diameter", SOCKET_SCREWS[q_["size"]][5], q_["label"] + "孔径")
        q_["dia"] = float(dia)
    cbd1, cbd2 = cbore_depth(j1["size"]), cbore_depth(j2["size"])
    L1 = _screw_len(t_rim - cbd1 + 1.4 * j1["size"])
    dep1 = L1 - (t_rim - cbd1) + 2 * SOCKET_SCREWS[j1["size"]][0]
    gap = R_["dp"] / 2 - (j2["r"] + j2["size"] / 2)           # 螺纹孔外缘到节圆；滚道槽在那里的半高 = q − gap
    room = B - (yc + max(q - gap, 0.0) + 0.6)
    lens = [x for x in SCREW_LENGTHS if x >= bcs - cbd2 + 1.0 * j2["size"] and x - (bcs - cbd2) + 1.2 * SOCKET_SCREWS[j2["size"]][0] <= room]
    L2 = lens[0] if lens else _screw_len(bcs - cbd2 + 1.0 * j2["size"])
    dep2 = min(L2 - (bcs - cbd2) + 2 * SOCKET_SCREWS[j2["size"]][0], max(room, L2 - (bcs - cbd2) + 0.6 * SOCKET_SCREWS[j2["size"]][0]))
    Y = {"fs": -t_rim, "ir_top": B, "or_top": round(B - step, 5), "cs": B, "cs_top": round(B + bcs, 5), "mouth": round(L - t_rim, 5)}
    Y["teeth_bot"], Y["teeth_mid"] = round(Y["mouth"] - b, 5), round(Y["mouth"] - b / 2, 5)
    Y["fb_bot"] = round(Y["teeth_mid"] - D["Bf"] / 2, 5)
    Y["cam_bot"] = round(Y["fb_bot"] - D["cam_lip"], 5)
    D.update(R_, unit_od=unit, r_od=unit / 2, B=B, Brow=B, t_rim=t_rim, td=td, bcs=bcs, mouth_gap=mouth, L=L, step=step, yc=yc, cs_od=cs_od, out=out, mnt=mnt, j1=j1, j2=j2,
             cbd1=cbd1, cbd2=cbd2, L1=L1, L2=L2, dep1=dep1, dep2=dep2, room=room, Y=Y, r_ir=R_["dp"] / 2 - R_["g"], r_or=R_["dp"] / 2 + R_["g"],
             r_rim=R_["dp"] / 2 + R_["g"] + 0.4, pilot=2.0, seal_w=min(2.4, round(0.3 * (R_["r_po"] - R_["dho"] / 2 - R_["dp"] / 2), 2) + 0.8))


def _size_component_set(T, D, max_od, prm) -> None:
    d, b, w0 = D["d"], D["b"], D["w0"]
    bcs = T("circular_spline_width", round(b + 2.0, 1), "assumed", "刚轮厚")
    bi = screw_size(prm.get("output_hole_size") or f"M{nearest_screw(0.055 * d):g}")
    r_p, od = _ring_holes(T, D, max_od, prm, bi)
    D["cs_od"] = od
    D["out"] = _joint(T, "output_hole", "刚轮安装孔", bi, 12, r_p)
    D["out"]["dia"] = float(T.opt("output_hole_diameter", SOCKET_SCREWS[D["out"]["size"]][5], "刚轮安装孔孔径"))
    if D["hat"]:
        L = T("hat_length", round(0.5 * d, 1), "assumed", "柔轮总长（法兰背面到齿口）")
        t_rim = T("flange_thickness", round(max(2.0, 0.045 * d), 1), "assumed", "柔轮法兰厚")
        td = T("diaphragm_thickness", round(max(0.5, 0.0125 * d), 2), "assumed", "柔轮膜片厚")
        bo = screw_size(prm.get("mount_hole_size") or f"M{nearest_screw(0.0625 * d):g}")
        r_rim = D["r_o"] + 0.17 * d
        r0 = r_rim + 0.8 + SOCKET_SCREWS[bo][5] / 2
        mnt = _joint(T, "mount_hole", "柔轮法兰安装孔", bo, 12, r0)
        mnt["dia"] = float(T.opt("mount_hole_diameter", SOCKET_SCREWS[mnt["size"]][5], "柔轮法兰安装孔孔径"))
        fo = T("flange_od", float(math.ceil(2 * (mnt["r"] + mnt["dia"] / 2 + 1.75))), "assumed", "柔轮法兰外径")
        if max_od and fo > max_od + 1e-9:
            raise ValueError(f"最大外径 {max_od:g} 放不下帽形柔轮的法兰（要 Φ{fo:g}）：减小 pitch_diameter 到约 {d * max_od / fo:.0f}，或指定 flange_od、mount_hole_pcd")
        D.update(L=L, t_rim=t_rim, td=td, mnt=mnt, r_od=fo / 2, r_rim=min(r_rim, mnt["r"] - mnt["dia"] / 2 - 0.5))
    else:
        L = T("cup_length", round(0.6 * d, 1), "assumed", "柔轮杯长（传统杯形约 1~1.25 d，短杯约 0.5~0.7 d）")
        b1 = screw_size(T("small_screw", f"M{nearest_screw(0.05 * d):g}", "assumed", "柔轮杯底螺钉规格", ""))
        dk = SOCKET_SCREWS[b1][1]
        r_hub = T.opt("hub_diameter", 0.54 * d, "柔轮杯底凸缘直径") / 2 if prm.get("hub_diameter") else 0.27 * d
        n1 = T.opt("flexspline_screw_count", 8 if 2 * (r_hub - dk / 2 - 0.6) * math.sin(math.pi / 8) >= dk + 0.4 else 6, "柔轮螺钉数量", "")
        p1 = T.opt("flexspline_screw_pcd", 2 * (r_hub - dk / 2 - 0.6), "柔轮螺钉分布圆")
        r_p1 = p1 / 2
        r_pi = T.opt("hub_bore", 2 * max(min(r_p1 - dk / 2 - 0.8, 0.12 * d), 1.0), "柔轮杯底中心孔直径") / 2
        th = T("hub_thickness", round(max(2.0, 0.05 * d), 1), "assumed", "柔轮杯底凸缘厚")
        td = T("diaphragm_thickness", round(max(0.5, 0.0167 * d), 2), "assumed", "柔轮膜片厚")
        D.update(L=L, b1=b1, r_hub=r_hub, n1=n1, r_p1=r_p1, r_pilot=r_pi, th=th, td=td, gap_d=0.5)
    _set_axial(D, bcs)


def _ring_holes(T, D, max_od, prm, bi) -> tuple[float, float]:
    """刚轮上一圈通孔的分布圆半径和刚轮外径。给了最大外径就往里收，收不下说明差多少。"""
    dh = float(prm.get("output_hole_diameter") or SOCKET_SCREWS[bi][5])
    r0 = D["ra_c"] + 1.5 + dh / 2
    lo = 2 * (r0 + dh / 2 + 1.2)
    od = prm.get("circular_spline_od")
    r_p = float(prm["output_hole_pcd"]) / 2 if prm.get("output_hole_pcd") else None
    if od is None:
        od = max_od if max_od and not D["hat"] else float(math.ceil(2 * ((r_p or r0) + dh / 2 + max(1.5, 0.03 * D["d"]))))
        if max_od and (lo > max_od + 1e-9):
            raise ValueError(f"最大外径 {max_od:g} 放不下：柔轮分度圆 {D['d']:g} 时刚轮最小要 Φ{lo:.1f}（M{bi:g} 孔）。减小 pitch_diameter 到约 {D['d'] * max_od / lo:.0f}，或用更小的 output_hole_size")
    od = T("circular_spline_od", float(od), "calc" if max_od else "assumed", "刚轮外径")
    if max_od:
        T.rows["max_od"] = {"label": "允许的最大外径", "value": float(max_od), "unit": "mm", "source": "user"}
    return r_p or (D["ra_c"] + od / 2) / 2, od


def _set_axial(D, bcs) -> None:
    """三件组件：柔轮底面在 Y=0，齿口朝 +Y，刚轮比齿宽两边各多一点。"""
    b, L = D["b"], D["L"]
    Y = {"fs": 0.0, "mouth": L, "teeth_bot": round(L - b, 5), "teeth_mid": round(L - b / 2, 5)}
    Y["cs"] = round(Y["teeth_mid"] - bcs / 2, 5)
    Y["cs_top"] = round(Y["cs"] + bcs, 5)
    Y["fb_bot"] = round(Y["teeth_mid"] - D["Bf"] / 2, 5)
    Y["cam_bot"] = round(Y["fb_bot"] - D["cam_lip"], 5)
    D.update(Y=Y, bcs=bcs)


def _size_flat_set(T, D, max_od, prm) -> None:
    d = D["d"]
    gap = round(max(0.5, 0.012 * d), 1)                       # 两个刚轮之间的缝
    bcs = T("circular_spline_width", D["b"], "assumed", "每个刚轮的厚度（等于一侧齿宽）")
    D["b"] = L = round(2 * bcs + gap, 5)                      # 环形柔轮全长都有齿
    T.rows["tooth_width"].update(label="一侧齿宽")
    D["Bf"] = Bf = T.rows["flex_bearing_width"]["value"] if "flex_bearing_width" in prm or "flex_bearing" in prm else round(0.75 * L, 1)
    T.rows["flex_bearing_width"].update(value=Bf)
    bi = screw_size(prm.get("output_hole_size") or f"M{nearest_screw(0.055 * d):g}")
    r_p, od = _ring_holes(T, D, max_od, prm, bi)
    D["out"] = _joint(T, "output_hole", "刚轮安装孔", bi, 12, r_p)
    D["out"]["dia"] = float(T.opt("output_hole_diameter", SOCKET_SCREWS[D["out"]["size"]][5], "刚轮安装孔孔径"))
    mid = L / 2
    D.update(cs_od=od, L=L, bcs=bcs, gap=gap,
             Y={"fs": 0.0, "mouth": L, "teeth_bot": 0.0, "teeth_mid": mid, "cs": round(bcs + gap, 5), "cs_top": L, "ds": 0.0,
                "fb_bot": round(mid - Bf / 2, 5), "cam_bot": round(mid - Bf / 2 - D["cam_lip"], 5)})


# ================= 校核 =================
def compact_checks(D) -> list[dict]:
    out, Y, topo = [], D["Y"], D["topology"]

    def ck(name, value, minimum, unit="mm"):
        out.append({"name": name, "value": round(value, 4), "min": minimum, "unit": unit, "ok": value >= minimum - 1e-9})

    def ring(q, dia, what):
        if q["n"] > 1:
            ck(f"相邻孔间壁厚（{what}）", 2 * q["r"] * math.sin(math.pi / q["n"]) - dia, 0.6)
    mesh = harmonic_mesh_check(D["m"], D["zf"], D["w0"])
    ck("齿面最小间隙（静态，负数=齿形干涉）", mesh["min_clearance"], 0.0)
    ck("长轴处啮合深度 / 模数", mesh["depth_at_major_axis"] / D["m"], 1.0, "")
    q = D["out"]
    ck("刚轮安装孔到齿根壁厚", q["r"] - q["dia"] / 2 - D["ra_c"], 0.8)
    ck("刚轮安装孔到外圆壁厚", D["cs_od"] / 2 - q["r"] - q["dia"] / 2, 0.8)
    ck("柔性轴承不伸出柔轮齿口", Y["mouth"] - Y["fb_bot"] - D["Bf"], 0.0)
    if topo == "flat_set":
        ck("同齿数刚轮齿面间隙", harmonic_mesh_check(D["m"], D["zf"], D["w0"], "dynamic")["min_clearance"], 0.0)
        ring(q, q["dia"], "刚轮安装孔")
        return out + wave_hub_checks(D)
    if D["hat"]:
        y1 = _hat_y1(D)
        ck("柔轮筒体段长度", (Y["teeth_bot"] - Y["fs"]) - y1, 3.0)
        mn = D["mnt"]
        ck("柔轮法兰安装孔到外圆壁厚", D["r_od"] - mn["r"] - mn["dia"] / 2, 0.8)
        ck("柔轮法兰安装孔到膜片壁厚", mn["r"] - mn["dia"] / 2 - D["r_rim"], 0.4)
        ck("膜片径向宽度", D["r_rim"] - D["r_o"], 3.0)
        ck("波发生器里端到膜片轴向间隙", Y["cam_bot"] - Y["fs"] - D["td"], 1.0)
    else:
        ck("柔轮筒体段长度", Y["teeth_bot"] - D["th"] - D["td"] - 2, 3.0)
        ck("波发生器里端与柔轮螺钉头轴向间隙", Y["cam_bot"] - (D["th"] + SOCKET_SCREWS[D["b1"]][2]), 0.5)
        ck("柔轮螺钉头到凸缘外圆", D["r_hub"] - D["r_p1"] - SOCKET_SCREWS[D["b1"]][1] / 2, 0.2)
        ck("柔轮螺钉头到中心孔", D["r_p1"] - SOCKET_SCREWS[D["b1"]][1] / 2 - D["r_pilot"], 0.2)
        ck("膜片径向宽度", D["r_o"] - D["r_hub"], 2.0)
    if topo == "component_set":
        ring(q, q["dia"], "刚轮安装孔")
        if D["hat"]:
            ring(D["mnt"], D["mnt"]["dia"], "柔轮法兰安装孔")
        return out + wave_hub_checks(D)
    j1, j2, mn, B, yc, rq = D["j1"], D["j2"], D["mnt"], D["B"], D["yc"], D["q"]
    cb2, cb1 = SOCKET_SCREWS[j2["size"]][6], SOCKET_SCREWS[j1["size"]][6]
    ck("柔轮筒体穿过内圈的间隙", D["r_b"] - max(D["r_o"] + D["w0"], D["tip"]), 0.5)
    ck("内圈螺纹孔到内圈孔壁厚", min(q["r"] - q["size"] / 2, j2["r"] - j2["size"] / 2) - D["r_b"], 0.8)
    ck("内圈螺纹孔到内圈外缘壁厚", D["r_ir"] - max(q["r"] + q["size"] / 2, j2["r"] + j2["size"] / 2), 0.8)
    ck("刚轮螺钉孔底到滚道槽", D["room"] - D["dep2"] + 0.6, 0.4)
    ck("刚轮螺钉旋入长度 / 直径", (D["L2"] - D["bcs"] + D["cbd2"]) / j2["size"], 1.0, "")
    ck("柔轮法兰螺钉旋入长度 / 直径", (D["L1"] - D["t_rim"] + D["cbd1"]) / j1["size"], 1.2, "")
    ck("刚轮螺钉沉孔到齿根壁厚", j2["r"] - cb2 / 2 - D["ra_c"], 0.5)
    ck("刚轮螺钉沉孔到外圆壁厚", D["cs_od"] / 2 - j2["r"] - cb2 / 2, 0.5)
    ck("安装孔到滚道槽底壁厚", mn["r"] - mn["dia"] / 2 - D["dp"] / 2 - rq, 0.5)
    ck("滚道槽到内圈孔壁厚", D["dp"] / 2 - rq - D["r_b"], 0.8)
    ck("滚道槽到轴承后端面", yc - rq, 0.8)
    ck("滚道槽到密封圈槽", D["Y"]["or_top"] - D["seal_w"] - yc - rq, 0.3)
    ck("密封圈槽到安装孔壁厚", mn["r"] - mn["dia"] / 2 - D["r_or"] - D["seal_w"], 0.4)
    ck("外圈连接法兰螺钉孔底以上厚度", D["Y"]["or_top"] - D["dep1"], 1.0)
    ck("柔轮法兰沉孔下厚度", D["t_rim"] - D["cbd1"], 0.6)
    ck("柔轮口缩进刚轮端面", D["mouth_gap"], 0.2)
    ck("刚轮外径不超过整机外径", D["r_od"] - D["cs_od"] / 2, 0.0)
    for a, da, b_, db_, what in ((q, q["dia"], j2, cb2, "刚轮安装孔和组装螺钉沉孔"), (mn, mn["dia"], j1, cb1, "整机安装孔和法兰螺钉沉孔")):
        ck(f"孔间壁厚（{what}）", _pair_gap(a, da, b_, db_), 0.4)
    ring(q, q["dia"], "刚轮安装孔")
    ring(mn, mn["dia"], "整机安装孔")
    return out + wave_hub_checks(D)


def _pair_gap(a, da, b, db) -> float:
    """两圈孔之间最近的两个孔的壁厚。"""
    def pts(q):
        return [(q["r"] * math.cos((q["phase"] + 360.0 * i / q["n"]) * DEG), q["r"] * math.sin((q["phase"] + 360.0 * i / q["n"]) * DEG)) for i in range(q["n"])]
    return min(math.dist(p, s) for p in pts(a) for s in pts(b)) - (da + db) / 2


# ================= 零件 =================
def _hat_y1(D) -> float:
    Rc = max(2.0, 0.05 * D["d"])
    return round(max(Rc, D["td"] + max(Rc - D["td"], 0.8)) + 0.02 * D["d"], 5)


def _hat_flexspline_ops(D, simple: bool) -> list[dict]:
    """帽形柔轮。零件坐标：Y=0 是法兰背面，筒体朝 +Y，齿圈在筒口。截面一次旋转出法兰、膜片和筒体根部。"""
    r_i, r_o, td, t, R_, rim = D["r_in"], D["r_o"], D["td"], D["t_rim"], D["r_od"], D["r_rim"]
    Rc = max(2.0, 0.05 * D["d"])                              # 里侧（背面）过渡圆角
    Ro = max(Rc - td, 0.8)
    y1, k, c = _hat_y1(D), 1 - math.sqrt(0.5), 0.4
    r5 = lambda v: round(v, 5)  # noqa: E731
    ops = [{"op": "sketch", "id": "帽形截面", "on": "Front", "entities": [
        {"type": "polyline", "closed": False, "points": [[r5(r_i + Rc), 0], [r5(R_ - c), 0], [r5(R_), c], [r5(R_), t], [r5(rim), t], [r5(rim), r5(td)], [r5(r_o + Ro), r5(td)]]},
        {"type": "arc", "start": [r5(r_o + Ro), r5(td)], "end": [r5(r_o), r5(td + Ro)], "mid": [r5(r_o + Ro * k), r5(td + Ro * k)]},
        {"type": "polyline", "closed": False, "points": [[r5(r_o), r5(td + Ro)], [r5(r_o), y1], [r5(r_i), y1], [r5(r_i), r5(Rc)]]},
        {"type": "arc", "start": [r5(r_i), r5(Rc)], "end": [r5(r_i + Rc), 0], "mid": [r5(r_i + Rc * k), r5(Rc * k)]},
        {"type": "centerline", "from": [0, 0], "to": [0, y1]}]},
        {"op": "revolve", "id": "帽形法兰", "sketch": "帽形截面", "angle": 360}]
    ops += _tube_and_teeth(D, y1, round(D["Y"]["teeth_bot"] - D["Y"]["fs"], 5), simple)
    mn = D["mnt"]
    ops += hole_ops("安装孔", type="plain", diameter=mn["dia"], y=0, pcd=r5(2 * mn["r"]), count=mn["n"], start_angle=mn["phase"], depth=t)
    if D["topology"] == "housed_hat":
        j = D["j1"]
        ops += hole_ops("组装螺钉沉孔", type="counterbore", size=f"M{j['size']:g}", y=0, pcd=r5(2 * j["r"]), count=j["n"], start_angle=r5(j["phase"]), depth=t)
    return ops


def compact_parts(res: dict) -> list[dict]:
    D, topo, simple = res["dims"], res["dims"]["topology"], res["dims"]["level"] == "L1"
    Y, w0, parts = D["Y"], D["w0"], []
    r5 = lambda v: round(v, 5)  # noqa: E731

    def add(pid, name, material, look, ops, datums=None, size=None, functions="", bodies=1):
        parts.append({"id": pid, "name": name, "kind": "custom", "material": material, "structure": functions,
                      "expect": {"size_mm": [round(v, 3) for v in size] if size else None, "bodies": bodies}, "datums": datums or {},
                      "ops": [{"op": "material", "name": material, "optional": True}] + ops + datum_ops(datums)
                      + [{"op": "appearance", "name": look, "target": "part", "optional": True}]})

    def gear_bore(role):
        r = D["ra_c"]
        return [{"type": "circle", "center": [0, 0], "diameter": r5(2 * r)}] if simple else [{"type": "harmonic_teeth", "role": role, "module": D["m"], "teeth": D["zf"], "w0": w0}]

    def ring_gear(pid, name, role, pilot=0.0):
        """外圆、端面、定位凸台一次旋转，再切内齿和孔。零件坐标 Y=0 是安装端面，+Y 朝输入端。"""
        Rc, h, q = D["cs_od"] / 2, D["bcs"], D["out"]
        prof = [(0, -pilot), (D["r_b"] - 0.02, -pilot, 0.3), (D["r_b"] - 0.02, 0)] if pilot else [(0, 0)]
        prof += [(Rc, 0, 0.5), (Rc, h, 0.5), (0, h)]
        ops = rev_ops("齿圈毛坯", prof) + [{"op": "sketch", "id": "内齿草图", "on": "Top", "entities": gear_bore(role)},
                                      {"op": "cut", "id": "内齿", "sketch": "内齿草图", "end": "through_all_both", "thread": "none"}]
        ops += hole_ops("安装孔", type="plain", diameter=q["dia"], y=h, pcd=r5(2 * q["r"]), count=q["n"], start_angle=r5(q["phase"]), through=True)
        if topo == "housed_hat":
            j = D["j2"]
            ops += hole_ops("组装螺钉沉孔", type="counterbore", size=f"M{j['size']:g}", y=h, pcd=r5(2 * j["r"]), count=j["n"], start_angle=r5(j["phase"]), through=True)
        add(pid, name, "普通碳钢", "机加工钢", ops, {"顶面": h}, [2 * Rc, h + pilot, 2 * Rc], "内齿、安装端面、安装孔" + ("、定位止口、组装螺钉沉孔" if pilot else ""))

    if topo == "housed_hat":
        R_, B, Bo, yc, q, g, rm = D["r_od"], D["B"], Y["or_top"], D["yc"], D["q"], D["g"], D["dp"] / 2
        j1, j2, mn, out = D["j1"], D["j2"], D["mnt"], D["out"]
        ri, ro, sw = D["r_ir"], D["r_or"], D["seal_w"]
        add("IR", "主轴承内圈", "合金钢", "机加工钢",
            rev_ops("本体", [(D["r_b"], 0, 0.3), (ri, 0, 0.2), (ri, yc - q + g), (rm - q, yc), (ri, yc + q - g), (ri, B, 0.2), (D["r_b"], B)])
            + hole_ops("安装螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{out['size']:g}", y=r5(B), pcd=r5(2 * out["r"]), count=out["n"], start_angle=r5(out["phase"]),
                       depth=r5(min(D["room"], 2 * out["size"] + 2)))
            + hole_ops("组装螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{j2['size']:g}", y=r5(B), pcd=r5(2 * j2["r"]), count=j2["n"], start_angle=r5(j2["phase"]), depth=r5(D["dep2"])),
            {"刚轮安装面": B}, [2 * ri, B, 2 * ri], "V 形滚道、刚轮定位孔、螺纹孔")
        add("OR", "主轴承外圈", "合金钢", "机加工钢",
            rev_ops("本体", [(ro, 0, 0.2), (R_, 0), (R_, Bo, 0.6), (ro + sw, Bo), (ro + sw, Bo - sw), (ro, Bo - sw), (ro, yc + q - g), (rm + q, yc), (ro, yc - q + g)])
            + hole_ops("安装孔", type="plain", diameter=mn["dia"], y=r5(Bo), pcd=r5(2 * mn["r"]), count=mn["n"], start_angle=mn["phase"], through=True)
            + hole_ops("组装螺纹孔", type="tapped", turns=COVERED_TURNS, size=f"M{j1['size']:g}", y=0, pcd=r5(2 * j1["r"]), count=j1["n"], start_angle=r5(j1["phase"]), depth=r5(D["dep1"])),
            {"前端面": Bo, "密封圈座面": Bo - sw}, [2 * R_, Bo, 2 * R_], "V 形滚道、安装孔、密封圈座、螺纹孔")
        ge = crossed_roller_geometry(2 * D["r_b"], 2 * R_, D["dp"], 2 * max(yc, q + 0.5), D["roller"])
        ext = D["dp"] + (ge["roller"] + ge["roller_length"]) / math.sqrt(2)
        add("RL", "交叉滚子组", "合金钢", "抛光钢", [{"op": "crossed_rollers", "id": "滚子", "y": yc, "pcd": float(D["dp"]), "count": ge["count"], "diameter": ge["roller"], "length": ge["roller_length"]}],
            None, None, "交错 90° 的圆柱滚子", bodies=ge["count"])
        D["roller_count"], D["roller_extent"] = ge["count"], ext
        rs = ro + sw - 0.02
        add("SL", "密封圈", "橡胶", "橡胶", rev_ops("本体", [(ri + 0.03, 0, 0.15), (rs, 0), (rs, sw - 0.1, 0.2), (ri + 0.6, sw - 0.1), (ri + 0.6, 0.5 * sw), (ri + 0.03, 0.35 * sw)]),
            {"顶面": sw - 0.1}, [2 * rs, sw - 0.1, 2 * rs], "唇口、外圆")
        ring_gear("CS", "刚轮", "circular", D["pilot"])
    else:
        ring_gear("CS", "刚轮", "circular")
        if topo == "flat_set":
            ring_gear("DS", "同齿数刚轮", "dynamic")
    tooth = [2 * (D["tip"] + w0), 2 * (D["tip"] - w0)]
    if topo == "flat_set":
        outer = _ellipse(D["tip"], w0) if simple else {"type": "harmonic_teeth", "role": "flexspline", "module": D["m"], "teeth": D["zf"], "w0": w0}
        add("FS", "环形柔轮", "合金钢", "抛光钢", [{"op": "sketch", "id": "外齿草图", "on": "Top", "entities": [outer, _ellipse(D["r_in"], w0)]},
                                           {"op": "extrude", "id": "外齿圈", "sketch": "外齿草图", "depth": D["L"]}],
            {"齿宽中面": Y["teeth_mid"]}, [tooth[0], D["L"], tooth[1]], "薄壁环、外齿")
    elif D["hat"]:
        dat = {"齿口端面": D["L"], "齿宽中面": r5(Y["teeth_mid"] - Y["fs"]), "法兰前端面": D["t_rim"]}
        add("FS", "帽形柔轮", "合金钢", "抛光钢", _hat_flexspline_ops(D, simple), dat, [2 * D["r_od"], D["L"], 2 * D["r_od"]], "薄壁筒体、外翻膜片、安装法兰、外齿圈")
    else:
        add("FS", "柔轮", "合金钢", "抛光钢", _flexspline_ops(D, simple), {"杯口端面": D["L"], "齿宽中面": Y["teeth_mid"]},
            [tooth[0], D["L"], max(tooth[1], 2 * D["r_o"])], "薄壁杯体、膜片、杯底凸缘、外齿圈")
    add("FB", "柔性轴承", "合金钢", "抛光钢", _flex_bearing_ops(D), {"顶面": D["Bf"]}, [D["DB"] + 2 * w0 - 0.04, D["Bf"], D["DB"] - 2 * w0 - 0.04],
        "椭圆内圈、椭圆外圈、钢球", bodies=2 + (0 if simple else D["zb"]))
    parts.append(wave_generator_part(D))
    if topo == "housed_hat":
        for pid, nm, j, ln in (("S1", "柔轮法兰螺钉", D["j1"], D["L1"]), ("S2", "刚轮螺钉", D["j2"], D["L2"])):
            parts.append({"id": pid, "name": nm, "kind": "library", "library_kind": "socket_screw", "params": {"size": f"M{j['size']:g}", "length": ln, "thread": D["thread"]},
                          "expect": {}, "structure": ""})
    return parts


# ================= 装配布局 =================
def compact_layout(res: dict) -> list[dict]:
    """约定：刚轮固定，柔轮输出，波发生器输入。"""
    D, topo, out = res["dims"], res["dims"]["topology"], []
    Y = D["Y"]

    def put(part, y, group, to=None, to_datum=None, datum="Top", dist=None, rot=None, pos=None, inst=None, host=None):
        q = {"part": part, "inst": inst or part, "rot": rot or IDENT, "pos": pos or [0.0, round(y, 5), 0.0], "group": group, "host": host,
             "mate": {"to": to, "to_datum": to_datum, "datum": datum} if to else None}
        if dist is not None and abs(dist) > 1e-9:
            q["mate"]["distance"] = round(abs(dist), 5)
        out.append(q)

    def screws(part, y, j, group, host, flip=False):
        for i in range(j["n"]):
            a = (j["phase"] + 360.0 * i / j["n"]) * DEG
            put(part, 0, group, host=host, rot=FLIP_X if flip else IDENT, inst=f"{part}#{i + 1}", pos=[round(j["r"] * math.cos(a), 5), round(y, 5), round(j["r"] * math.sin(a), 5)])
    if topo == "housed_hat":
        put("IR", 0.0, "fixed")
        put("CS", Y["cs"], "fixed", "IR", "刚轮安装面")
        put("RL", 0.0, "fixed", "IR", "Top")
        put("OR", 0.0, "output", "IR", "Top")
        put("SL", Y["or_top"] - D["seal_w"], "output", "OR", "密封圈座面")
        put("FS", Y["fs"], "output", "OR", "Top", "法兰前端面")
    else:
        put("CS", Y["cs"], "fixed")
        if topo == "flat_set":
            put("DS", Y["ds"], "output", "CS", "Top", "Top", Y["ds"] - Y["cs"])
        put("FS", Y["fs"], "output", "CS", "Top", "Top", Y["fs"] - Y["cs"])
    put("CAM", Y["cam_bot"], "input", "CS", "Top", "Top", Y["cam_bot"] - Y["cs"])
    put("FB", Y["fb_bot"], "input", "CAM", "轴承安装面")
    if topo == "housed_hat":
        screws("S1", Y["fs"] + D["cbd1"], D["j1"], "output", "OR", flip=True)
        screws("S2", Y["cs_top"] - D["cbd2"], D["j2"], "fixed", "IR")
    return out


def harmonic_gear_pair(res: dict) -> dict:
    """运动用途：速比配合加在哪两个零件之间（输入 a，输出 b）。"""
    D = res["dims"]
    return {"a": "SH" if D["input_type"] == "shaft" else "CAM", "b": {"housed_cup": "OF", "housed_hat": "OR", "component_set": "FS", "flat_set": "DS"}[D["topology"]]}


def compact_key_distances(res: dict) -> list[dict]:
    D, Y = res["dims"], res["dims"]["Y"]
    fs = Y["teeth_mid"] - Y["fs"]
    rows = [("柔性轴承中面 → 柔轮齿宽中面", "FB", D["Bf"] / 2, "FS", fs), ("柔轮齿口 → 刚轮输入端面", "FS", Y["mouth"] - Y["fs"], "CS", D["bcs"]),
            ("刚轮输入端面 → 波发生器轮毂端面（伸出量）", "CS", D["bcs"], "CAM", D["wg_len"])]
    if D["topology"] == "housed_hat":
        rows += [("柔轮法兰背面 → 刚轮输入端面（不含轮毂的总厚）", "FS", 0, "CS", D["bcs"]), ("主轴承外圈后端面 → 柔轮法兰背面", "OR", 0, "FS", 0)]
    at = {q["inst"]: q["pos"][1] for q in compact_layout(res)}
    return [{"name": n, "a": [a, round(ya, 5)], "b": [b, round(yb, 5)], "expect": round(at[b] + yb - at[a] - ya, 4), "tol": 0.02} for n, a, ya, b, yb in rows]


# ================= 对外尺寸、图纸值对照、按外径反算 =================
MEASURE_LABELS = {"max_od": "最大外径", "total_length": "总长", "input_bore": "输入孔直径", "circular_spline_od": "刚轮外径", "circular_spline_width": "刚轮厚", "bearing_pitch": "主轴承滚子节圆",
                  "flex_bearing_od": "柔性轴承外径", "mount_hole_pcd": "整机安装孔分布圆", "mount_hole_count": "整机安装孔数量", "mount_hole_diameter": "整机安装孔孔径",
                  "output_hole_pcd": "输出侧安装孔分布圆", "output_hole_count": "输出侧安装孔数量", "output_hole_diameter": "输出侧安装孔孔径", "hub_protrusion": "轮毂伸出刚轮端面",
                  "body_length": "不含轮毂的总厚", "hub_od": "轮毂外径", "pitch_diameter": "柔轮分度圆直径", "flexspline_length": "柔轮总长", "key_width": "输入键槽宽"}


def design_measures(D) -> dict:
    """整机的对外尺寸，用来和手册逐项比。"""
    if D["topology"] == "rv":
        return rv_measures(D)
    Y, topo = D["Y"], D["topology"]
    r = {"flex_bearing_od": D["DB"], "pitch_diameter": D["d"], "circular_spline_od": D["cs_od"], "flexspline_length": D["L"]}
    if D["input_type"] == "bore":
        r.update(input_bore=D["bore"], hub_od=D["hub_od"], key_width=D["kw"])
    if topo == "housed_cup":
        top = Y["sh_top"] if D["input_type"] == "shaft" else max(Y["hs_top"], Y["cam_bot"] + D["wg_len"])
        r.update(max_od=max(D["mf_od"], D["hs_od"]), total_length=top - Y["of_bot"], bearing_pitch=D["crb"].get("dp") or CROSSED_ROLLER[D["crb"]["code"]][2],
                 mount_hole_pcd=2 * D["r_mt"], mount_hole_count=D["n_mt"], output_hole_pcd=2 * D["r_out"], output_hole_count=D["n_out"], circular_spline_width=D["b_cs"])
        return {k: round(v, 4) for k, v in r.items()}
    hub = Y["cam_bot"] + D["wg_len"]
    lo = min(Y["fs"], Y["cam_bot"], Y.get("ds", 0.0))
    r.update(circular_spline_width=D["bcs"], total_length=max(hub, Y["cs_top"]) - lo, hub_protrusion=hub - Y["cs_top"], output_hole_pcd=2 * D["out"]["r"], output_hole_count=D["out"]["n"],
             output_hole_diameter=D["out"]["dia"], max_od=max(D["cs_od"], 2 * D.get("r_od", 0)))
    if D["hat"]:
        r.update(mount_hole_pcd=2 * D["mnt"]["r"], mount_hole_count=D["mnt"]["n"], mount_hole_diameter=D["mnt"]["dia"], body_length=Y["cs_top"] - Y["fs"])
    if topo == "housed_hat":
        r["bearing_pitch"] = D["dp"]
    return {k: round(v, 4) for k, v in r.items()}


FIXES = (("齿面", "module、deformation_factor"), ("筒体段", "cup_length 或 hat_length（加长）"), ("轮毂", "hub_od、input_bore"), ("凸轮", "input_bore、flex_bearing_id"), ("端面螺纹孔", "hub_screw、hub_screw_pcd"),
         ("安装孔到法兰外圆", "mount_flange_od（加大）或 mount_hole_pcd"), ("安装孔到壳体", "mount_flange_od 或 mount_hole_pcd（加大）"), ("端盖螺钉孔到壳体", "housing_od（加大）或 main_screw（减小）"),
         ("刚轮座孔", "housing_od（加大）或 circular_spline_od（减小）"), ("主轴承座孔", "housing_od（加大）或换小的 main_bearing"), ("刚轮沉孔到外圆", "circular_spline_od（加大）"),
         ("刚轮螺钉孔底", "bearing_width（加大）、bearing_roller（减小）或 circular_spline_screw_size（减小）"), ("旋入", "bearing_width（加大）或 circular_spline_screw_size（减小）"),
         ("滚道槽", "bearing_roller（减小）、bearing_width 或 bearing_pitch"), ("密封圈", "bearing_width（加大）或 mount_hole_pcd（加大）"), ("外圆壁厚", "unit_od 或 circular_spline_od（加大）、对应的 pcd（减小）"),
         ("齿根", "output_hole_pcd（加大）或 output_hole_size（减小）"), ("内圈", "output_hole_pcd、bearing_pitch、output_hole_size"), ("相邻孔", "对应的数量（减少）、规格（减小）或分布圆（加大）"),
         ("孔间", "对应的数量或分布圆"), ("膜片", "mount_hole_pcd 或 unit_od（加大）"), ("输入轴凸台", "housing_od（加大）或 input_shaft_diameter（减小）"), ("输入轴下端", "cup_length（加长）"))


def fix_hint(name: str, table=FIXES) -> str | None:
    return next((v for k, v in table if k in name), None)


def finish_design(T, D, res: dict, raw: dict) -> dict:
    """补上对外尺寸、和图纸值的对照、不通过时该改哪个参数，并在建模前把每个零件的截面和草图都验算一遍。"""
    if T is not None:
        res["more_params"] = {k: [v["value"], v["label"]] for k, v in T.optional.items()}
    labels = {**MEASURE_LABELS, **RV_LABELS} if D["topology"] == "rv" else MEASURE_LABELS
    res["measures"] = design_measures(D)
    for c in res["checks"]:
        if not c["ok"]:
            c["adjust"] = fix_hint(c["name"], RV_FIXES if D["topology"] == "rv" else FIXES)
    targets, _src = split_sources(raw.get("targets") or {})
    bad = [k for k in targets if k not in labels]
    if bad:
        raise ValueError(f"targets 里没有 {bad}；可对照：{'、'.join(f'{k}（{v}）' for k, v in labels.items())}")
    rows = []
    for k, v in targets.items():
        want = parse_bore(v)[0] if k == "input_bore" else float(v)
        got = res["measures"].get(k)
        rows.append({"key": k, "name": labels[k], "drawing": want, "model": got, "diff": None if got is None else round(got - want, 4), "ok": got is not None and abs(got - want) <= 0.05,
                     **({"from": _src[k]} if k in _src else {})})
    if rows:
        res["drawing_compare"] = rows
        if any(not r["ok"] for r in rows):
            res["notes"].append(f"和图纸对照有 {sum(not r['ok'] for r in rows)} 项不一致，见 drawing_compare；把这些数直接写进对应参数再算一次")
    if res["ok"]:
        problem = design_precheck(res)
        if problem:
            res["checks"].append({"name": f"零件能不能建成：{problem}", "value": 0, "min": 1, "unit": "", "ok": False, "adjust": "按说明调整冲突的两个尺寸"})
            res["ok"] = False
    return res


def design_precheck(res: dict) -> str | None:
    """[V3.14] 不碰 SolidWorks，把每个零件的配方展开检查一遍：截面自相交、孔压孔、草图写法。返回第一个问题。"""
    try:
        for p in harmonic_parts(res):
            if p["kind"] == "library":
                library_target(p["library_kind"], p["params"])
            else:
                normalize_ops(p["ops"])
    except (SwError, ValueError, ArithmeticError) as e:
        return str(e)[:300]
    return None


def solve_cup_envelope(raw: dict) -> dict:
    """带壳体杯形整机：给定最大外径，换小一号的轴承、螺钉，压缩壳体壁厚，找能通过全部校核的组合。"""
    limit = raw["max_od"]["value"] if isinstance(raw["max_od"], dict) else raw["max_od"]
    if not _num(limit) or limit < 30:
        raise ValueError("max_od 应为外径上限（mm）")
    base = {k: v for k, v in raw.items() if k not in ("max_od", "targets")}
    base["ratio"] = base.get("ratio", 100)
    if "module" not in base and "pitch_diameter" not in base:
        base["pitch_diameter"] = round(0.42 * limit, 1)
    best, fail = None, "没有可用的组合"
    first = harmonic_engineer_py(base)
    d = first["dims"]
    screws = [s for s in sorted(SOCKET_SCREWS, reverse=True) if s <= d["b2"]][:3]
    given = set(base)
    for b2 in [None] if "main_screw" in given else screws:
        for b1 in [None] if "small_screw" in given else [s for s in sorted(SOCKET_SCREWS, reverse=True) if s <= d["b1"]][:2]:
            p = dict(base, **({"main_screw": f"M{b2:g}"} if b2 else {}), **({"small_screw": f"M{b1:g}"} if b1 else {}))
            try:
                q = harmonic_engineer_py(p)["dims"]
                codes = [None] if "main_bearing" in given else [c for c, v in CROSSED_ROLLER.items() if v[1] <= max(q["bD"], q["cs_od"])][-3:]
                for c in codes:
                    p2 = dict(p, **({"main_bearing": c} if c else {}))
                    q = harmonic_engineer_py(p2)["dims"]
                    hs = q["hs_od"]
                    s1, s2 = SOCKET_SCREWS[q["b1"]], SOCKET_SCREWS[q["b2"]]
                    if "housing_od" not in given:           # 壳体壁里要放下端盖螺钉：两侧壁厚按校核下限算
                        need = max(q["cs_od"] + 2 * (s2[7] / 2 + s2[6] / 2 + 1.85), q["cs_od"] + 4 * (0.9 + s2[7] / 2) + 0.02, q["cs_od"] + 4 * (0.9 + s2[6] / 2) + 0.02,
                                   q["bD"] + 4 * (0.9 + s1[7] / 2) + 0.02)
                        hs = float(math.ceil(need))
                        while hs < q["hs_od"] and (q["cs_od"] / 2 + hs / 2) / 2 - s2[1] / 2 - q["r_boss"] < 0.5:
                            hs += 1
                        p2["housing_od"] = hs
                    if "mount_flange_od" not in given:
                        lo = math.ceil(hs + 2 * (s2[5] + 2.0))
                        p2["mount_flange_od"] = float(min(max(lo, limit if lo <= limit else lo), hs + 2 * (s2[5] + 5)))
                    r = harmonic_engineer_py(p2)
                    if not r["ok"]:
                        fail = "；".join(x["name"] for x in r["checks"] if not x["ok"])[:200]
                        continue
                    od = r["measures"]["max_od"]
                    rank = (max(od - limit, 0), -(r["dims"]["b2"] + r["dims"]["b1"]), -od)
                    if best is None or rank < best[0]:
                        best = (rank, od, p2, r)
            except ValueError as e:
                fail = str(e)[:200]
    if best is None:
        raise ValueError(f"按最大外径 {limit:g} 找不到能通过校核的组合：{fail}")
    if best[1] > limit + 1e-9:
        dd = best[3]["dims"]["d"]
        raise ValueError(f"最大外径 {limit:g} 放不下：柔轮分度圆 {dd:g} 时带壳体的杯形整机最小是 Φ{best[1]:g}（主轴承 {best[3]['params']['main_bearing']['value']}，螺钉 {best[3]['params']['main_screw']['value']}）。"
                         f"可以把 pitch_diameter 减到约 {dd * limit / best[1]:.0f}；要保持柔轮大小就改用 topology=housed_hat（同样大小的柔轮外径约 {1.72 * dd:.0f}）或 component_set（约 {1.32 * dd:.0f}）")
    r = harmonic_engineer_py({**best[2], **({"targets": raw["targets"]} if raw.get("targets") else {})})
    for k in set(best[2]) - given:
        if k in r["params"]:
            r["params"][k]["source"] = "calc"
    r["params"]["max_od"] = {"label": "允许的最大外径", "value": float(limit), "unit": "mm", "source": "drawing" if isinstance(raw["max_od"], dict) else "user"}
    r["pending"] = [{"key": q, **v} for q, v in r["params"].items() if v["source"] == "assumed"]
    r["notes"].append(f"按最大外径 Φ{limit:g} 反算：实际外径 Φ{r['measures']['max_od']:g}，主轴承 {best[3]['params']['main_bearing']['value']}，壳体外径 {r['params']['housing_od']['value']:g}，"
                      f"主螺钉 {r['params']['main_screw']['value']}，小螺钉 {r['params']['small_screw']['value']}")
    return r
