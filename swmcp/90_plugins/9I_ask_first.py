# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【先问工程师（V3.15）】没有给的数不猜、不填默认值：列成清单返回 NEED_PARAMS，不开始建模。
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
# 国家标准和公开样本里查得到的（螺钉头径、键槽、按型号查的轴承）、由已给的数算得出来的，不算猜，不问。
ASK = {"on": True}                   # 现场验证和自测用固定的数，跑的时候关掉
ASKED: list = []                     # 已经列给工程师看过的清单（每份是一组键），accept_assumptions 只对看过的有效
ASK_NEXT = "结构和主要尺寸定了以后，会再列一次其余尺寸（带计算出的参考值）。"
ASK_HINT = ("把 questions 整理成一张表，一次发给工程师，请他逐项填写；不要自己填，也不要替他选参考值。"
            "收到后把数写进参数再调用，工程师说某项用参考值时就写那个参考值。")


def _q(key, label, unit="mm", ref=None, where=None) -> dict:
    return {"key": key, "label": label, "unit": unit, **({"reference": ref} if ref is not None else {}), **({"where": where} if where else {})}


def need_answers(questions: list, hint: str = ASK_HINT, **extra) -> SwError:
    ASKED.append({q["key"] for q in questions})
    del ASKED[:-50]
    return SwError(f"还有 {len(questions)} 项没有给，没有开始建模，先问工程师：" + "、".join(q["label"].split("（")[0] for q in questions[:12])
                   + ("……" if len(questions) > 12 else ""), "NEED_PARAMS", hint, questions=questions, **extra)


def shown_before(questions: list) -> bool:
    keys = {q["key"] for q in questions}
    return any(keys <= a for a in ASKED)


# ---------------- 模板 ----------------
def _absent(p, k) -> bool:
    return p.get(k) is None


def _bolts(count, dia, pcd, what):
    """一圈孔：数量没给就问；给了数量（不是 0）再问孔径和分布圆。"""
    def f(p):
        if _absent(p, "bolt_count"):
            return [_q("bolt_count", f"{what}数量（没有孔写 0）", "个"), _q("bolt_diameter", f"{what}孔径"), _q("bolt_pcd", f"{what}分布圆直径")]
        return [_q(k, lb) for k, lb in (("bolt_diameter", f"{what}孔径"), ("bolt_pcd", f"{what}分布圆直径")) if p["bolt_count"] and _absent(p, k)]
    return f


def _bore(p):
    if _absent(p, "bore"):
        return [_q("bore", "中心孔直径（没有孔写 0）"), _q("keyway", "孔里要不要键槽（true / false）", "")]
    return [_q("keyway", "孔里要不要键槽（true / false）", "")] if _num(p["bore"]) and p["bore"] > 6 and _absent(p, "keyway") else []


_GEAR = [_bore, ("chamfer", "齿顶端面倒角（不倒角写 0）")]
_OBJECT = [("length", "总长"), ("width", "总宽"), ("height", "总高")]
TEMPLATE_ASK = {
    "plate_with_holes": [lambda p: [] if "holes" in p or not _absent(p, "hole_margin") else [_q("hole_margin", "孔中心离板边的距离（或用 holes 写每个孔的坐标）")]],
    "spur_gear": _GEAR, "helical_gear": [("helix_angle", "螺旋角", "°"), ("hand", "旋向（right / left）", ""), *_GEAR],
    "internal_gear": [("outer_diameter", "齿圈外径")], "gear_rack": [("height", "齿条高")],
    "hex_bolt": [("size", "螺栓规格，如 M8", ""), ("length", "螺栓长度")], "hex_nut": [("size", "螺母规格，如 M8", "")], "flat_washer": [("size", "垫圈规格，如 M8", "")],
    "flexspline": [("wall", "柔轮壁厚"), ("cup_length", "杯长"), ("tooth_width", "齿宽"), ("bottom_thickness", "杯底厚"), ("hub_bore", "杯底中心孔直径"), _bolts(8, 0, 0, "杯底螺栓孔")],
    "circular_spline": [("outer_diameter", "刚轮外径"), _bolts(8, 0, 0, "刚轮螺栓孔")], "wave_generator": [_bore],
    "planet_carrier": [("planets", "行星轮个数", "个"), ("outer_diameter", "行星架外径"), ("center_bore", "中心孔直径")],
    "cycloid_disc": [("thickness", "摆线轮厚"), ("center_bore", "中心孔直径"), ("output_holes", "输出销孔数量（没有写 0）", "个"),
                     lambda p: [_q(k, lb) for k, lb in (("output_pcd", "输出销孔分布圆直径"), ("output_pin_diameter", "输出销直径")) if p.get("output_holes") != 0 and _absent(p, k)]],
    "pin_housing": [("outer_diameter", "针齿壳外径")],
    "ball_bearing_real": [("solid", "整块实体还是带内外圈和钢球（true 整块 / false 带钢球）", "")],
    "crossed_roller_real": [("solid", "整块实体还是带内外圈和滚子（true 整块 / false 带滚子）", ""), lambda p: [] if "code" in p else [_q(k, lb) for k, lb in (("dp", "滚子节圆直径"), ("roller", "滚子直径")) if _absent(p, k)]],
    "shaft_coupling": [("outer_diameter", "联轴器外径"), ("length", "联轴器长度"), ("set_screw", "紧定螺钉规格，如 M5", ""), ("set_screw_at", "两个紧定螺钉离左端的距离，如 [10,30]")],
    "hole_pattern": [("type", "孔的种类（tapped 螺纹孔 / clearance 通孔 / counterbore 沉头孔 / plain 光孔）", ""),
                     lambda p: [_q("depth", "螺纹孔深（打通写 through:true）")] if p.get("type") == "tapped" and _absent(p, "depth") and not p.get("through") else []],
    "revolved_part": [lambda p: [dict(q, key=f"holes[{i}].{q['key']}") for i, h in enumerate(p.get("holes") or []) if isinstance(h, dict) for q in template_questions("hole_pattern", h)]],
    "toy_car": [*_OBJECT, ("wheel_diameter", "车轮直径")], "mug": [("diameter", "外径"), ("height", "高"), ("wall", "壁厚")],
    "table": [*_OBJECT, ("top_thickness", "桌面厚"), ("leg_size", "桌腿截面边长")]}
OP_ASK = {"base_flange": [("radius", "折弯内半径"), ("k_factor", "K 因子（按板材和折弯工艺）", "")], "edge_flange": [("angle", "折弯角度", "°")], "sketched_bend": [("angle", "折弯角度", "°")]}


def _ask_table(rows, p) -> list:
    out = []
    for r in rows:
        if callable(r):
            out += r(p)
        elif _absent(p, r[0]):
            out.append(_q(*r))
    return out


def template_questions(kind: str, p: dict) -> list:
    return _ask_table(TEMPLATE_ASK.get(kind, ()), p or {})


def ops_questions(ops, part: str = "") -> list:
    out = []
    for i, o in enumerate(ops if isinstance(ops, list) else ()):
        if not isinstance(o, dict):
            continue
        qs = template_questions(str(o.get("name")), o) if o.get("op") == "template" else _ask_table(OP_ASK.get(str(o.get("op")), ()), o)
        out += [dict(q, where=f"{part + ' 的 ' if part else ''}{o.get('id') or f'ops[{i}]'}") for q in qs]
    return out


def ask_ops(ops, part: str = "") -> None:
    """配方里的模板、钣金步骤有没写的尺寸：不建，列出来。"""
    qs = ops_questions(ops, part) if ASK["on"] else []
    if qs:
        raise need_answers(qs)


def ask_template(kind, p) -> None:
    qs = template_questions(str(kind), p) if ASK["on"] else []
    if qs:
        raise need_answers(qs)


def note_material(out, rec):
    """没写材料、或者做出来是几块分开的实体：模型照建，但不替工程师定，返回里提醒去问。"""
    res = out[0] if isinstance(out, tuple) else out
    if ASK["on"] and isinstance(res, dict) and res.get("success") and isinstance(rec, dict) and not rec.get("material") \
            and not any(isinstance(o, dict) and o.get("op") == "material" for o in rec.get("ops") or ()):
        res["ask_engineer"] = ["没有给材料，模型上没有设材料，质量不能用。问工程师用什么材料，再写进 material"]
    n = (res.get("model") or {}).get("solid_bodies") if ASK["on"] and isinstance(res, dict) and res.get("success") else None
    if n and isinstance(rec, dict) and not any(isinstance(o, dict) and (o.get("op") == "combine" or "solid" in o) for o in rec.get("ops") or ()):
        res.setdefault("ask_engineer", []).append(f"这个零件里有 {n} 块分开的实体。问工程师要不要合成一整块：要就用 apply_operations 加 {{\"op\":\"combine\"}}")
    return out


# ---------------- 谐波、MRV 整机 ----------------
_BY_RULE = {"main_screw_count", "key_width", "key_depth", "flex_ball_count", "hat_length", "crank_pcd", "max_od", "flexspline_wall"}       # 查标准，或由别的数算出来；main_screw_count 由各处的数量代替


def structure_questions(prm: dict) -> list:
    """第一轮：结构类型、速比、外形尺寸。这些定了，后面要问哪些、参考值是多少才算得出来。"""
    given = {k for k, v in prm.items() if v is not None}
    known = topology_of(prm) if "topology" in given else None

    def only(t, tip):
        return "" if known else f"；只有 {t} {tip}"
    out = [] if known else [_q("topology", "结构类型（housed_cup 带壳体杯形 / housed_hat 帽形 / component_set 三件组件 / flat_set 扁平形 / rv MRV）", "")]
    out += [_q(*t.split(" ", 1), unit="") for t in harmonic_missing({k: prm[k] for k in given})]
    if known in (None, "component_set") and "flexspline_type" not in given:
        out.append(_q("flexspline_type", f"柔轮形状（cup 杯形 / hat 帽形{only('component_set', '要填')}）", ""))
    if known in (None, "housed_cup") and not {"input_type", "input_bore"} & given:
        out.append(_q("input_type", f"输入端（shaft 实心轴；要孔就改写 input_bore，如 14H7{only('housed_cup', '要填')}）", ""))
    if known in (None, "rv") and "input_gear" not in given:
        out.append(_q("input_gear", f"装配里要不要中间的输入齿轮（true / false{only('rv', '要填')}）", ""))
    return out


def reducer_questions(prm: dict, res: dict | None = None) -> list:
    """整机还差哪些数。先问结构，结构定了再把其余尺寸一次列全（带参考值）。"""
    out = structure_questions(prm)
    if out:
        return out
    given = {k for k, v in prm.items() if v is not None}
    if res is None:
        res = harmonic_engineer_py(engine_params(prm))
    topo = res["dims"]["topology"]
    skip = set(_BY_RULE)
    if topo != "rv":
        if "flex_bearing" in given:
            skip |= {"flex_bearing_id", "flex_bearing_width", "flex_ball_diameter"}
        else:                                                # 一个轴承合成一问
            D = res["dims"]
            skip |= {"flex_bearing_id", "flex_bearing_width", "flex_ball_diameter"}
            out.append(_q("flex_bearing", "柔性轴承：写型号，或外径 od、内径 id、宽 width、球径 ball、球数 balls", "mm",
                          {"od": round(D["DB"], 2), "id": D["dB"], "width": D["Bf"], "ball": D["dw"], "balls": D["zb"]}))
        if "main_bearing" in given:
            skip |= {"bearing_bore", "bearing_pitch", "bearing_roller", "bearing_width", "unit_od"}
        skip |= {"module", "pitch_diameter"} if {"module", "pitch_diameter"} & given else {"pitch_diameter"}
        if "max_od" in given:
            skip |= {"unit_od"}
    if "max_od" in given:
        skip |= {"housing_od"}
    if topo == "rv":                                         # 孔不一定均布，所以问角度；工程师要均布就改写数量
        D = res["dims"]
        for key, g in (("mount_hole", D["mnt"]), ("output_hole", D["out"])):
            skip.add(key + "_count")
            if not {key + "_count", key + "_angles"} & given:
                out.append(_q(key + "_angles", f"{g['label']}角度列表（0° 在 +X，90° 是第一根曲柄轴方向；要均布就改写 {key}_count 数量）", "°", list(g["angles"])))
        if "output_hole_inner" not in given:
            r = D["out"]["inner"]
            out.append(_q("output_hole_inner", "输出端面里圈螺纹孔（没有写 false）", "", {"pcd": round(2 * r[0][0], 3), "angles": [q for _, q in r]} if r else False))
    skip |= {"ratio"} | {k for k in res.get("more_params") or {} if k.endswith("_diameter")}                            # 过孔直径由螺钉规格查表
    for k, v in res["params"].items():
        if k not in given and k not in skip and v["source"] not in ("user", "drawing"):
            out.append(_q(k, v["label"], v["unit"], v["value"]))
    for k, (v, label) in (res.get("more_params") or {}).items():
        if k not in given and k not in skip:
            out.append(_q(k, label, "个" if k.endswith("_count") else "°" if k.endswith(("_phase", "_angle")) else "" if k.endswith(("_size", "_screw")) else "mm", v))
    if "solid_parts" not in given:                           # [] 也算给了
        out += solid_question(harmonic_parts(res))
    if "materials" not in given:
        out.append(_materials_question(harmonic_parts(res)))
    return out


def component_questions(r: dict) -> list:
    """单个零件只问影响它的数：把每个数改一点重新算，零件的步骤变了（或算不下去）就算有关。"""
    prm, res, ids = r["params"], r["design"], [p["id"] for p in r["parts"]]
    calc = engine_params(prm)
    plain = {p["id"]: p for p in harmonic_parts(res)}        # 没换材料、没换整块的样子
    base = [ops_hash(plain[i]["ops"]) for i in ids]
    asked = reducer_questions({"flexspline_type": "", "input_type": "", "input_gear": False, **prm}, res)
    try:                                                     # 其余的数先固定在参考值上，免得互相推算时被当成有关
        full = {**{q["key"]: q["reference"] for q in asked if q["key"] not in ("materials", "solid_parts", "flex_bearing") and q.get("reference") is not None}, **calc}
        parts = {p["id"]: p for p in harmonic_parts(harmonic_engineer_py(full))}
        calc, base = full, [ops_hash(parts[i]["ops"]) for i in ids]
    except (ValueError, KeyError, ZeroDivisionError):
        pass
    screws = [f"M{d}" for d in SOCKET_SCREWS]

    def nearby(v):
        if isinstance(v, bool):
            return [not v]
        if isinstance(v, int):
            return [v + 1, v + 2, v - 1]
        if isinstance(v, float):
            return [round(v * 1.03, 3), round(v * 0.97, 3)]
        if v in screws:
            i = screws.index(v)
            return screws[i + 1:i + 2] + screws[max(i - 1, 0):i]
        return []

    def matters(q):
        ref = q.get("reference")
        if q["key"] == "flex_bearing":
            tries = [{"flex_bearing_width": ref["width"] * 1.05}, {"flex_ball_diameter": ref["ball"] * 0.97}, {"flex_bearing_id": ref["id"] * 0.98}]
        else:
            tries = [{q["key"]: v} for v in nearby(ref)]
        for t in tries:
            try:
                parts = {p["id"]: p for p in harmonic_parts(harmonic_engineer_py({**calc, **t}))}
            except (ValueError, KeyError, ZeroDivisionError):
                continue
            return any(i not in parts or ops_hash(parts[i]["ops"]) != h for i, h in zip(ids, base))
        return bool(tries) or q["key"] in r["related"]       # 怎么改都算不下去：照问；选型号的按知识库里“零件的参数”判断
    out, topo = [], res["dims"]["topology"]
    if "topology" not in prm:
        out.append(structure_questions({"ratio": 1, "module": 1})[0])
    if topo == "component_set" and "FS" in ids and "flexspline_type" not in prm:
        out += structure_questions(dict(prm, topology=topo))[:1]
    if topo == "housed_cup" and {"CAM", "SH"} & set(ids) and not {"input_type", "input_bore"} & set(prm):
        out += structure_questions(dict(prm, topology=topo))[-1:]
    if out:
        return out
    if "FS" in ids and not {"flexspline_wall", "flex_bearing"} & set(prm):
        out.append(_q("flexspline_wall", "柔轮齿圈壁厚", "mm", res["params"]["flexspline_wall"]["value"]))
    for q in asked:
        if q["key"] == "solid_parts":
            out += solid_question(r["parts"])
        elif q["key"] == "materials":
            mats = _materials_question(r["parts"])
            out += [mats] if mats["reference"] else []
        elif matters(q) and not (q["key"] == "input_shaft_diameter" and {"CS", "FS"} & set(ids)):
            out.append(q)
    return out


def _materials_question(parts) -> dict:
    return _q("materials", "各零件的材料，写成 {\"零件名\":\"材料名\"}", "", {p["name"]: p["material"] for p in parts if p.get("kind") != "library" and p.get("material")})


def use_materials(parts: list, materials) -> list:
    """按工程师给的材料改零件。"""
    if not materials:
        return parts
    if not isinstance(materials, dict) or not all(isinstance(v, str) and v.strip() for v in materials.values()):
        raise ValueError("materials 写成 {\"零件名\":\"材料名\"}")
    own = {k: p for p in parts if p.get("kind") != "library" for k in (p["id"], p["name"])}
    bad = [k for k in materials if k not in own]
    if bad:
        raise ValueError(f"materials 里没有这些零件：{bad}；有：{'、'.join(p['name'] for p in parts if p.get('kind') != 'library')}")
    for k, v in materials.items():
        p = own[k]
        if v != p["material"]:                               # 换过的材料库里没有就报错去问，不能悄悄跳过
            p["material"] = v
            p["ops"] = [{"op": "material", "name": v} if o.get("op") == "material" else o for o in p["ops"]]
    return parts


def ask_reducer(prm: dict, res: dict | None, accept: bool, seen: bool = False) -> None:
    """整机没给全就不建。accept=工程师看过清单后明确说其余用参考值；清单没列过的不算。"""
    if not ASK["on"]:
        return
    qs = reducer_questions(prm, res)
    if not qs:
        return
    first = bool(structure_questions(prm))
    if accept and not first and (seen or shown_before(qs)):
        accept_rows(res)
        return
    raise need_answers(qs, ASK_HINT + ("accept_assumptions=true 只在工程师看过这份清单、并且明确说“其余都用参考值”时用。" if not first else ASK_NEXT))


def accept_rows(res: dict) -> None:
    for v in res["params"].values():
        if v["source"] == "assumed":
            v["source"] = "accepted"
    res["pending"] = []


# ---------------- 行星、单级摆线（build_reducer）----------------
def build_reducer_questions(rtype: str, prm: dict) -> list:
    def ask(rows):
        return [_q(*r) for r in rows if _absent(prm, r[0])]
    if rtype == "planetary":
        out = ask([("ratio", "速比", "")] if _absent(prm, "sun_teeth") or _absent(prm, "planet_teeth") else [])
        out += ask([("module", "模数"), ("planets", "行星轮个数", "个")])
        d = None if out else planetary_design(prm.get("ratio"), float(prm["module"]), int(prm["planets"]), prm.get("sun_teeth"), prm.get("planet_teeth"), float(prm.get("max_error", 0.03)))
        b = d["best"] if d else {}
        return out + ask([("sun_teeth", "太阳轮齿数", "", b.get("sun_teeth")), ("planet_teeth", "行星轮齿数", "", b.get("planet_teeth")), ("face_width", "齿宽"),
                          ("sun_bore", "太阳轮内孔直径（没有写 0）"), ("planet_bore", "行星轮内孔（行星轴）直径"),
                          ("ring_outer_diameter", "内齿圈外径", "mm", d and d["geometry"]["ring_suggested_outer_diameter"]), ("carrier_thickness", "行星架厚")])
    if rtype == "harmonic":
        out = ask([("ratio", "速比", "")]) + ([] if {"module", "pitch_diameter"} & {k for k, v in prm.items() if v is not None} else [_q("pitch_diameter", "柔轮分度圆直径（或 module 模数）")])
        return out + ask([("cup_length", "柔轮杯长"), ("tooth_width", "齿宽"), ("wall", "柔轮壁厚"), ("bottom_thickness", "杯底厚"), ("outer_diameter", "刚轮外径"), ("input_bore", "凸轮内孔直径")])
    if rtype == "cycloid":
        out = ([] if prm.get("pins") or prm.get("ratio") else [_q("pins", "针齿数（或 ratio，单级速比 = 针齿数 − 1）", "个")]) + ask([("pin_circle_diameter", "针齿中心圆直径")])
        d = {} if out else cycloid_design(prm.get("pins"), prm.get("ratio"), prm.get("pin_circle_diameter"), prm.get("pin_diameter"), prm.get("eccentricity"))
        s = d.get("suggested", {})
        return out + ask([("pin_diameter", "针齿销直径", "mm", d.get("pin_diameter")), ("eccentricity", "偏心距", "mm", d.get("eccentricity")), ("disc_thickness", "单片摆线轮厚", "mm", s.get("disc_thickness")),
                          ("center_bore", "中心孔直径", "mm", s.get("center_bore")), ("output_holes", "输出销孔数量", "个", s.get("output_holes")), ("output_pcd", "输出销孔分布圆直径", "mm", s.get("output_pcd")),
                          ("output_pin_diameter", "输出销直径", "mm", s.get("output_pin_diameter")), ("housing_outer_diameter", "针齿壳外径", "mm", s.get("housing_outer_diameter"))])
    return []


# ---------------- 基准样机 ----------------
def prototype_questions(prm: dict, design: dict) -> list:
    out = [] if prm.get("model") else [_q("model", "按哪个公开样本型号做", "", design["model"])]
    out += [_q(q["key"], q["label"], q["unit"], q["value"]) for q in design["pending"] if q["key"] not in prm]
    out += [] if prm.get("solid_parts") is not None else solid_question(design["parts"])
    return out + ([] if prm.get("materials") else [_materials_question(design["parts"])])


@verify_case("ask_first", "没给全就不建：列出要问的数，不新建文件；给全以后照数建好", ("create_standard_part", "build_part", "harmonic_run"))
def _vc_ask_first(v):
    ASK["on"] = True                                         # 验证时整体是关的，只在这一条里打开
    try:
        r = v.raw("create_standard_part", kind="internal_gear", params={"module": 2, "teeth": 40, "face_width": 10}, preview=False)
        v.true("没给齿圈外径：不建，要求先问", r.get("code") == "NEED_PARAMS" and [q["key"] for q in r.get("questions", ())] == ["outer_diameter"], r.get("error"))
        r = v.raw("build_part", recipe={"name": "V_先问", "ops": [{"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 60, 40)], "depth": 15},
                                                                 {"op": "template", "name": "hole_pattern", "type": "tapped", "size": "M6", "on": "top", "origin": "center", "points": [[0, 0]]}]}, preview=False)
        v.true("螺纹孔没给深度：不建，要求先问", r.get("code") == "NEED_PARAMS" and [q["key"] for q in r.get("questions", ())] == ["depth"], r.get("error"))
        r = v.raw("harmonic_run", job="V_先问", params={"topology": "housed_hat", "ratio": 100, "max_od": 90})
        v.true("整机没给全：不建，一次列全", r.get("code") == "NEED_PARAMS" and len(r.get("questions", ())) > 20, r.get("error"))
        r = v.do("build_part", recipe={"name": "V_先问", "ops": [{"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 60, 40)], "depth": 15}]}, preview=False)
        v.near("给全以后的体积", r["model"]["volume_mm3"], 36000)
        v.true("没给材料：照建，但提醒去问", bool(r.get("ask_engineer")))
    finally:
        ASK["on"] = False
        v.shut()


# ---------------- 自测 ----------------
def _reference_answers(qs) -> dict:
    return {q["key"]: q["reference"] for q in qs if q.get("reference") is not None}


@selftest_case
def _st_ask_first(check):
    def code(fn):
        try:
            fn()
        except SwError as e:
            return e.code, [q["key"] for q in (e.extra or {}).get("questions", ())]
        return "", []
    old = ASK["on"], list(ASKED)
    ASK["on"] = True
    ASKED.clear()
    try:
        # 模板：每种都先按“什么都没给”问，问到的键模板都认得
        given = {"spur_gear": {"module": 2, "teeth": 20, "face_width": 20}, "hex_bolt": {}, "shaft_coupling": {"shaft_diameter": 20}, "internal_gear": {"module": 2, "teeth": 60, "face_width": 20}}
        answers = {"spur_gear": {"bore": 20, "keyway": True, "chamfer": 0.8}, "hex_bolt": {"size": "M8", "length": 30}, "shaft_coupling": {"outer_diameter": 36, "length": 60, "set_screw": "M6", "set_screw_at": [15, 45]},
                   "internal_gear": {"outer_diameter": 140}}
        for k, a in answers.items():
            op = {"op": "template", "name": k, **given[k]}
            c, keys = code(lambda op=op: ask_ops([op]))
            check(f"模板 {k} 没给全时先问，不建", c == "NEED_PARAMS" and set(keys) <= set(a), keys)
            check(f"模板 {k} 给全后不再问，也能展开", code(lambda op=op, a=a: ask_ops([{**op, **a}]))[0] == "" and bool(normalize_ops([{**op, **a}])))
        ch = [o["distance"] for o in normalize_ops([{"op": "template", "name": "spur_gear", **given["spur_gear"], **answers["spur_gear"]}]) if isinstance(o, dict) and o.get("op") == "chamfer"]
        check("齿轮倒角按工程师给的数", 0.8 in ch, ch)
        check("普通步骤（尺寸都写了的）不拦", not ops_questions([{"op": "extrude", "sketch": "a", "depth": 5}, {"op": "template", "name": "box", "length": 1, "width": 1, "height": 1}]))
        check("钣金没给折弯半径、K 因子就问", [q["key"] for q in ops_questions([{"op": "base_flange", "sketch": "a", "thickness": 2}])] == ["radius", "k_factor"])
        # 整机：先问结构，再把其余的一次列全；全部填上以后不再问，算出来的和参考方案一样
        c, keys = code(lambda: ask_reducer({}, None, False))
        check("整机什么都没给：先问结构、速比、尺寸", c == "NEED_PARAMS" and {"topology", "ratio"} <= set(keys) and len(keys) <= 6, keys)
        for tag, p in (("带壳体杯形", {"topology": "housed_cup", "input_type": "shaft", "ratio": 100, "pitch_diameter": 60}), ("帽形", {"topology": "housed_hat", "ratio": 100, "max_od": 90}),
                       ("三件组件", {"topology": "component_set", "flexspline_type": "cup", "ratio": 100, "pitch_diameter": 60}), ("扁平形", {"topology": "flat_set", "ratio": 100, "pitch_diameter": 60}),
                       ("MRV", {"topology": "rv", "ratio": 121, "housing_od": 160, "input_gear": False})):
            a = harmonic_engineer_py(p)
            qs = reducer_questions(p, a)
            full = {**p, **_reference_answers(qs)}
            mats = full.pop("materials", None)
            b = harmonic_engineer_py(engine_params(full))
            left = [q["key"] for q in reducer_questions({**full, "materials": mats}, b)]
            check(f"{tag}：{len(qs)} 项一次列全，都有参考值，填好后不再问", len(qs) > 10 and all(q.get("reference") is not None for q in qs) and not left, left)
            pa, pb = harmonic_parts(a), use_materials(harmonic_parts(b), mats)
            diff = [x["name"] for x, y in zip(pa, pb) if ops_hash(x.get("ops") or [x.get("params")]) != ops_hash(y.get("ops") or [y.get("params")])]
            check(f"{tag}：全用参考值填写时校核通过，零件和参考方案一样", b["ok"] and len(pa) == len(pb) and not diff, [diff, [c for c in b["checks"] if not c["ok"]]])
        p = {"topology": "housed_hat", "ratio": 100, "max_od": 90}
        res = harmonic_engineer_py(p)
        ASKED.clear()
        check("没列过清单就说“用参考值”：不算数", code(lambda: ask_reducer(p, res, True))[0] == "NEED_PARAMS")
        check("列过清单、工程师同意后：放行，来源记成“工程师已同意”", code(lambda: ask_reducer(p, res, True))[0] == "" and any(v["source"] == "accepted" for v in res["params"].values())
              and not any(v["source"] == "assumed" for v in res["params"].values()))
        qs = component_questions(resolve_component("CircularSpline", {"topology": "component_set", "flexspline_type": "cup", "ratio": 100, "module": 0.3}))
        check("单个零件只问影响它的数", {"circular_spline_od", "circular_spline_width", "materials"} <= {q["key"] for q in qs} and not {"cup_length", "hub_od", "flex_bearing"} & {q["key"] for q in qs}, [q["key"] for q in qs])
        m = use_materials(harmonic_parts(harmonic_engineer_py(p)), {"刚轮": "40Cr"})
        check("材料按工程师给的写进零件", [q["ops"][0]["name"] for q in m if q["name"] == "刚轮"] == ["40Cr"])
        for t, p, need in (("planetary", {"ratio": 5, "module": 2, "planets": 3}, {"face_width", "sun_teeth", "carrier_thickness"}), ("cycloid", {"pins": 12, "pin_circle_diameter": 100}, {"pin_diameter", "eccentricity"}),
                           ("harmonic", {"ratio": 100, "module": 0.5}, {"cup_length", "input_bore"})):
            keys = {q["key"] for q in build_reducer_questions(t, p)}
            check(f"build_reducer {t}：没给的都问", need <= keys and not keys & set(p), keys)
        d = machine_design({"ratio": 100})
        qs = prototype_questions({"ratio": 100}, d)
        check("基准样机：样本里没有的内部尺寸都列给工程师", {q["key"] for q in d["pending"]} <= {q["key"] for q in qs}, len(qs))
    finally:
        ASK["on"] = old[0]
        ASKED[:] = old[1]
