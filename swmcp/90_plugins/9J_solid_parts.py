# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【零件做成一个整体实体（V3.15）】配方步骤 combine 把相接的多个实体合成一个；轴承、滚针这类组件可以直接画成一整块。
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
#   {"op":"combine"}                                              全部实体合成一个
#   {"op":"combine","bodies":["板","柱"]}                          只合并指定的（特征 id、实体名或序号）
#   {"op":"combine","how":"subtract","main":"板","bodies":["柱"]}   从 main 里减掉；how:"common" 只留重叠部分
# 单个轴承：模板参数 "solid":true。整机：params 里写 "solid_parts":["主轴承","偏心滚针组件"]，或 "all"。
COMBINE = {"add": 15903, "subtract": 15902, "common": 15901}                  # swBodyOperationType_e
SOLID_LIB = ("ball_bearing_real", "crossed_roller_real")


def _check_combine(op, sketches, planes, ids):
    how, b = op.get("how", "add"), op.get("bodies", "all")
    if how not in COMBINE:
        raise ValueError("combine.how 应为 add（合并）、subtract（减掉）或 common（只留重叠）")
    if b != "all" and (not isinstance(b, list) or not b or not all(isinstance(x, (str, int)) and not isinstance(x, bool) for x in b)):
        raise ValueError('combine.bodies 应为 "all"，或数组：特征 id、实体名、序号')
    if how == "subtract" and (op.get("main") is None or b == "all"):
        raise ValueError("combine.how=subtract 要写 main（保留的实体）和 bodies（要减掉的实体）")
    if how != "subtract" and b != "all" and len(b) < 2:
        raise ValueError("combine.bodies 至少写两个实体")


def _named_bodies(self, refs) -> list:
    """和 _scope_bodies 一样按 id、名称、序号找，但一个特征有几块（例如阵列）就全都要。"""
    out = []
    for r in refs:
        got = _feature_bodies(self._feature_by_id(r)) if isinstance(r, str) and r in self.ctx.features else _scope_bodies(self, [r])
        if not got:
            raise SwError(f"{r!r} 没有实体", "SELECTOR_EMPTY", "写生成实体的特征 id，或 inspect_model(what=\"bodies\") 里的名称、序号")
        for b in got:
            n = str(getattr(b, "Name", "") or "")
            if not n or n not in [str(getattr(x, "Name", "") or "") for x in out]:
                out.append(b)
    return out


@builder_op("combine", check=_check_combine)
def _op_combine(self, op):
    m, fm, how = self.model, self.model.FeatureManager, op.get("how", "add")
    code = COMBINE[how]
    n0, v0 = len(_bodies(m)), volume(m)

    def pick():                                              # 每次试之前重新取：撤销特征以后旧的实体对象会失效
        main = _named_bodies(self, [op["main"]])[0] if op.get("main") is not None else None
        return main, _bodies(m) if op.get("bodies", "all") == "all" else _named_bodies(self, op["bodies"])
    main, bs = pick()
    if main is not None and str(getattr(main, "Name", "")) in [str(getattr(b, "Name", "")) for b in bs]:
        raise SwError(f"combine：main {op['main']!r} 和 bodies 里写的是同一块实体", "INVALID_RECIPE", "用 inspect_model(what=[\"bodies\"]) 看有哪几块。拉伸时没写 \"merge\":false 的，本来就是一块")
    n = len(bs) + (how == "subtract")
    if n < 2:
        self.warnings.append("combine：本来就只有一个实体，不用合并")
        return

    def select(b, mark):
        data = call(m.SelectionManager, "CreateSelectData")
        data.Mark = mark
        call(b, "Select2", True, data)

    def by_array():
        main, bs = pick()
        return call(fm, "InsertCombineFeature", code, main if main is not None else nothing(), arr_disp(bs))

    def by_first():
        main, bs = pick()
        return call(fm, "InsertCombineFeature", code, main if main is not None else bs[0], arr_disp(bs if main is not None else bs[1:]))

    def by_selection():
        main, bs = pick()
        if main is not None:
            select(main, 1)
        for b in bs:
            select(b, 2)
        return call(fm, "InsertCombineFeature", code, nothing(), nothing())
    errors = []
    for tag, fn in (("数组", by_array), ("首个加其余", by_first), ("选中", by_selection)):
        m.ClearSelection2(True)
        nf = feature_count(m)
        try:
            f = fn()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{tag}: {err_text(e)[:120]}")
            f = None
        m.ClearSelection2(True)
        if f is None or isinstance(f, bool):
            f = last_feature(m) if feature_count(m) > nf else None
        if f is None:
            errors.append(f"{tag}: 未生成特征")
            continue
        n1, v1 = len(_bodies(m)), volume(m)
        want = n0 - n + 1                                    # 减掉、只留重叠时，剩下的可能断成几块
        good = v1 > 1e-15 and (n1 == want and v1 <= v0 * (1 + 1e-6) if how == "add" else n1 >= want and v1 < v0 * (1 - 1e-9))
        if good:
            name = self._name(f, op)
            self.log(f"{ {'add': '合并', 'subtract': '减掉', 'common': '保留重叠'}[how]} {name}：{n0} 个实体变成 {n1} 个")
            return
        errors.append(f"{tag}: 做完是 {n1} 个实体，应为 {want} 个，已撤销")
        delete_feature_obj(m, f, absorbed=False)
    raise SwError("实体合不成一个：" + "；".join(errors), "FEATURE_FAILED",
                  "实体之间有间隙就合不起来：让它们相接或重叠，或问工程师。轴承、滚针组件不用合并，直接用 \"solid\":true 画成一整块", attempts=errors)


# ---------------- 轴承、滚针组件画成一整块 ----------------
def _solid_ring(r_in, r_out, B, c=0.0) -> list[dict]:
    """外形和原来一样（内孔、外圆、宽度、倒角），中间填实。"""
    return rev_ops("整体", [(r_in, 0, c), (r_out, 0, c), (r_out, B, c), (r_in, B, c)] if c else [(r_in, 0), (r_out, 0), (r_out, B), (r_in, B)])


def _solid_custom(p: dict, D: dict) -> tuple[list[dict], list | None]:
    """自定义的多实体零件 → 一整块的步骤和外形尺寸（None 表示和原来一样）。"""
    ops = {o.get("id"): o for o in p["ops"]}
    if "滚子" in ops:                                        # 交叉滚子组：滚子扫过的菱形环，和 V 形滚道贴合
        o = ops["滚子"]
        h, r, y = o["diameter"] / math.sqrt(2), o["pcd"] / 2, o["y"]
        return rev_ops("整体", [(r - h, y), (r, y - h), (r + h, y), (r, y + h)]), [2 * (r + h), 2 * h, 2 * (r + h)]
    if "滚针" in ops:
        q = ops["滚针草图"]["entities"][0]
        L = max(y for e in ops["保持架_截面"]["entities"] if e["type"] == "polyline" for _, y in e["points"])
        return _solid_ring(round((q["pcd"] - q["diameter"]) / 2, 5), round((q["pcd"] + q["diameter"]) / 2, 5), L), None
    if "外圈草图" in ops:                                    # 柔性轴承：外圈外形和内圈内孔之间填实
        return [{"op": "sketch", "id": "整体草图", "on": "Top", "entities": [ops["外圈草图"]["entities"][0], ops["内圈草图"]["entities"][1]]},
                {"op": "extrude", "id": "整体", "sketch": "整体草图", "depth": ops["外圈"]["depth"]}], None
    if "钢球" in ops and "r_bo" in D:                        # MRV 主轴承
        return _solid_ring(D["r_bi"], D["r_bo"], D["B"], round(min(0.6, 0.06 * (D["r_bo"] - D["r_bi"])), 3)), None
    raise ValueError(f"{p['name']} 还不能画成一整块")


def many_bodies(parts: list) -> list:
    """本来由几个实体组成的零件（轴承、滚针、滚子组）。"""
    return [p for p in parts if p.get("library_kind") in SOLID_LIB or (p.get("expect") or {}).get("bodies", 1) not in (None, 1)]


def use_solid(parts: list, names, D: dict) -> list:
    """把工程师指定的零件换成一整块实体。外形、配合基准不变，装配方法不变。"""
    if names in (None, [], False, ""):
        return parts
    can = {k: p for p in many_bodies(parts) for k in (p["id"], p["name"])}
    names = list({p["name"]: 1 for p in can.values()}) if names in ("all", True) else [names] if isinstance(names, str) else names
    have = {k for p in parts for k in (p["id"], p["name"])}
    if not isinstance(names, list) or any(n not in have for n in names):
        raise ValueError(f"solid_parts 写零件名称的列表或 \"all\"；能选的有：{'、'.join(dict.fromkeys(p['name'] for p in can.values())) or '没有'}")
    for n in names:
        p = can.get(n)
        if p is None or p.get("solid"):                      # 不在 can 里的本来就是一个实体
            continue
        p["solid"] = True
        if p["kind"] == "library":
            p["params"] = {**p["params"], "solid": True}
            continue
        ops, size = _solid_custom(p, D)
        i = next(k for k, o in enumerate(p["ops"]) if o.get("id") == "主轴线")
        tail = [o for o in p["ops"][i:] if not (o["op"] == "appearance" and isinstance(o.get("target"), dict))]
        p["ops"] = [o for o in p["ops"][:1] if o["op"] == "material"] + ops + tail
        p["expect"] = {**p["expect"], "bodies": 1, **({"size_mm": [round(v, 3) for v in size]} if size and p["expect"].get("size_mm") else {})}
        p["structure"] = "一整块实体（外形和原来一样，不分内外圈和滚动体）"
    return parts


def finish_parts(res: dict, parts: list, prm: dict) -> list:
    """工程师填的 materials 和 solid_parts 落到零件上。先换实体，再换材料。"""
    return use_materials(use_solid(parts, prm.get("solid_parts"), res["dims"]), prm.get("materials"))


def engine_params(prm: dict) -> dict:
    return {k: v for k, v in prm.items() if k not in ("materials", "solid_parts")}


def solid_question(parts: list) -> list:
    names = list(dict.fromkeys(p["name"] for p in many_bodies(parts)))
    return [_q("solid_parts", f"哪些零件做成一整块实体（可选：{'、'.join(names)}；写名称列表，全部写 \"all\"，都不要写 []）", "", [])] if names else []


# ---------------- 现场验证、自测 ----------------
@verify_case("solid_part", "多个实体合成一个；轴承画成一整块", ("combine", "create_standard_part.solid"))
def _vc_solid_part(v):
    two = [{"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 40, 40)], "depth": 10, "end": "midplane"}, {"op": "extrude", "id": "柱", "entities": [_vcir(0, 0, 20)], "depth": 30, "merge": False}]
    r = v.do("build_part", recipe={"name": "V_合并", "ops": two + [{"op": "combine", "id": "合"}]}, preview=False)
    v.true("合并后是一个实体", len(v.do("inspect_model", what=["bodies"])["bodies"]) == 1)
    v.near("合并后体积", r["model"]["volume_mm3"], 16000 + 100 * PI * 25)
    v.shut()
    r = v.do("build_part", recipe={"name": "V_减掉", "ops": two + [{"op": "combine", "how": "subtract", "main": "板", "bodies": ["柱"]}]}, preview=False)
    v.near("减掉后体积", r["model"]["volume_mm3"], 16000 - 100 * PI * 5)
    v.shut()
    r = v.raw("build_part", recipe={"name": "V_不相接", "ops": [two[0], {"op": "extrude", "id": "远", "entities": [_vrect(100, 0, 10, 10)], "depth": 10}, {"op": "combine"}]}, preview=False)
    v.true("不相接的合不起来，如实报错", r.get("success") is False and r.get("code") == "FEATURE_FAILED", r.get("error"))
    v.shut()
    r = v.do("create_standard_part", kind="ball_bearing_real", params={"code": "6002", "solid": True}, preview=False)
    v.true("整块轴承是一个实体", len(v.do("inspect_model", what=["bodies"])["bodies"]) == 1)
    v.near("整块轴承的宽", r["model"]["size_mm"]["Y"], 9, ab=1e-3)
    v.shut()


@selftest_case
def _st_solid(check):
    for tag, p in (("带壳体杯形", {}), ("帽形", {"topology": "housed_hat"}), ("组件", {"topology": "component_set"}), ("扁平形", {"topology": "flat_set"}), ("MRV", {"topology": "rv"})):
        res = harmonic_engineer_py(p)
        a, b = harmonic_parts(res), use_solid(harmonic_parts(res), "all", res["dims"])
        for q in b:
            normalize_ops(q["ops"]) if q["kind"] != "library" else library_target(q["library_kind"], q["params"])
        done = [q for q in b if q.get("solid")]
        same = all(x["datums"] == y["datums"] for x, y in zip(a, b) if x["kind"] != "library")
        check(f"{tag}：{'、'.join(q['name'] for q in done)} 能画成一整块，配合基准不变", done and same and all((q.get("expect") or {}).get("bodies", 1) == 1 for q in b) and len(a) == len(b))
    d = machine_design({"solid_parts": ["交叉滚子组", "柔性轴承"]})
    check("基准样机也能指定整块零件", all(p["expect"]["bodies"] == 1 for p in d["parts"] if p["id"] in ("CR", "FB")))
    res = harmonic_engineer_py({"topology": "rv"})
    check("零件名写错会说明能选哪些", _raises_with(lambda: use_solid(harmonic_parts(res), ["不存在"], res["dims"]), "主轴承"))
    check("整块轴承：一次旋转", [o["op"] for o in expand_template("ball_bearing_real", {"code": "6002", "solid": True}, "") if o["op"] in ("revolve", "balls")] == ["revolve"]
          and [o["op"] for o in expand_template("crossed_roller_real", {"code": "RB5013", "solid": True}, "") if o["op"] in ("revolve", "crossed_rollers")] == ["revolve"])
    check("combine 写法检查", _raises(lambda: normalize_ops([{"op": "combine", "how": "x"}])) and _raises(lambda: normalize_ops([{"op": "combine", "how": "subtract"}])) and bool(normalize_ops([{"op": "combine"}])))
    check("整机会问哪些做成整块", [q["key"] for q in solid_question(harmonic_parts(res))] == ["solid_parts"])


def _raises_with(fn, word) -> bool:
    try:
        fn()
    except ValueError as e:
        return word in str(e)
    return False
