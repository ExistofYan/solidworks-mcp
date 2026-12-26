# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 装配补充】配合错误检查、宽度/对称/齿轮配合、删除和修改配合、移动零部件、任意零部件对的最小间隙
#
# assembly_edit 新增：
#   {"do":"delete_mate","mates":["同心1"]}
#   {"do":"edit_mate","mate":"距离1","value":12}      value 单位 mm 或 °；也可 "suppressed":true/false
#   {"do":"move","components":["轴-1"],"translate":[0,0,50]}   或 "rotate":{"axis":"Z","deg":30}、"to":[x,y,z]（零件原点的位置）
# add_mates 新增 type：gear（ratio）、width（width/tab 各两个面）、symmetric（a、b、plane）。
#
# 选择标记和“用配合数据对象建宽度/对称配合”的次序参考了 SolidworksMCP v6.6.0（MIT，Copyright (c) 2026 Samsaam Ali Baig, Arda Yeşil），
# 代码按本项目结构重写；许可全文见 docs\第三方许可.txt。

MATE_CODE_NAMES = {0: "coincident", 1: "concentric", 2: "perpendicular", 3: "parallel", 4: "tangent", 5: "distance", 6: "angle",
                   8: "symmetric", 9: "cam_follower", 10: "gear", 11: "width", 13: "rack_pinion", 14: "max", 15: "path", 16: "lock", 17: "screw", 18: "linear_coupler", 22: "slot"}
MATE_ALWAYS_BAD = (38, 39, 41, 43, 45, 46, 47, 48)          # 即使 SolidWorks 只标成警告，也说明这条配合没有正确起作用
ASM_ITEMS += ("delete_mate", "edit_mate", "move")


def mate_error_map(asm) -> dict:
    """{配合名: 错误码}，只含真正有问题的配合。"""
    out = {}
    for f in mate_features(asm):
        code, warn = _feature_error(f)
        if code and (not warn or code in MATE_ALWAYS_BAD) and not try_call(f, "IsSuppressed", default=False):
            out[fname(f)] = code
    return out


def _check_asm_items_v38(items):
    probs = []
    for i, it in enumerate(items):
        if not isinstance(it, dict) or it.get("do") not in ("delete_mate", "edit_mate", "move"):
            continue
        try:
            d = it["do"]
            if d == "delete_mate":
                _names_list(it.get("mates"))
            elif d == "edit_mate":
                if not isinstance(it.get("mate"), str) or not it["mate"].strip():
                    raise ValueError("需要 mate（配合名，用 inspect_model(what=\"mates\") 查看）")
                if "value" not in it and "suppressed" not in it:
                    raise ValueError("需要 value 或 suppressed")
                if "value" in it and not _num(it["value"]):
                    raise ValueError("value 应为数字（mm 或 °）")
                if "suppressed" in it and not isinstance(it["suppressed"], bool):
                    raise ValueError("suppressed 应为 true / false")
            else:
                _names_list(it.get("components"))
                if not any(k in it for k in ("translate", "rotate", "to")):
                    raise ValueError("需要 translate、rotate 或 to")
                for k in ("translate", "to"):
                    if k in it and (not isinstance(it[k], list) or len(it[k]) != 3 or not all(_num(v) for v in it[k])):
                        raise ValueError(f"{k} 应为 [x,y,z]（mm）")
                if "to" in it and "translate" in it:
                    raise ValueError("to 和 translate 只写一个")
                if "rotate" in it:
                    r = it["rotate"]
                    if not isinstance(r, dict) or str(r.get("axis", "")).upper() not in AXES or not _num(r.get("deg")):
                        raise ValueError('rotate 应为 {"axis":"X|Y|Z","deg":角度}')
        except ValueError as e:
            probs.append(f"items[{i}] ({it.get('do')}): {e}")
    if probs:
        raise RecipeError(probs)


_check_asm_items_v36 = _check_asm_items


def _check_asm_items(items):  # noqa: F811
    """新的三项由这里检查，其余仍走原来的检查。"""
    old = [it if isinstance(it, dict) and it.get("do") not in ("delete_mate", "edit_mate", "move") else
           ({"do": "delete", "components": ["-"]} if isinstance(it, dict) else it) for it in items]
    _check_asm_items_v36(old)
    _check_asm_items_v38(items)


# ================= 三种新配合 =================
def _picked_object(self, asm, spec):
    """按 {component, face|plane} 或 {plane}（装配体自己的基准面）选中对象，返回装配体环境里的那个对象。"""
    asm.ClearSelection2(True)
    if isinstance(spec, dict) and "component" not in spec and "plane" in spec:
        idx = _plane_index(str(spec["plane"]))
        pl = std_planes(asm) if idx is not None else None
        f = pl[idx] if idx is not None else find_feature(asm, str(spec["plane"]))
        self._select_entity(asm, ("feature", f), 0, False)
    else:
        self._select_entity(asm, self._mate_entity(asm, spec), 0, False)
    obj = try_call(asm.SelectionManager, "GetSelectedObject6", 1, -1)
    asm.ClearSelection2(True)
    if obj is None:
        raise SwError(f"没有选中配合对象 {spec}", "SELECTOR_EMPTY", "先用 inspect_model 或 query_geometry 看可用的面")
    return obj


def _mate_from_data(self, asm, kind: int, label: str, fill):
    before = {fname(f) for f in mate_features(asm)}
    data = call(asm, "CreateMateData", kind)
    if data is None:
        raise SwError(f"SolidWorks 不提供{label}配合的数据接口", "COM_ERROR", "")
    fill(data)
    call(asm, "CreateMate", data)
    asm.ClearSelection2(True)
    new = [f for f in mate_features(asm) if fname(f) not in before]
    if not new:
        raise SwError(f"{label}配合没有生成", "FEATURE_FAILED", "检查所选的面是否平行、零件是否已被其他配合固定")
    return new[-1]


def _mate_width(self, asm, mt):
    for k in ("width", "tab"):
        if not isinstance(mt.get(k), list) or len(mt[k]) != 2:
            raise SwError(f"width 配合需要 {k}：两个面", "INVALID_RECIPE", '例 {"type":"width","width":[面,面],"tab":[面,面]}')
    w, t = [arr_disp([_picked_object(self, asm, s) for s in mt[k]]) for k in ("width", "tab")]

    def fill(d):
        d.WidthSelection, d.TabSelection, d.ConstraintType = w, t, 0       # 0 = 居中
    return _mate_from_data(self, asm, 11, "宽度", fill)


def _mate_symmetric(self, asm, mt):
    if not mt.get("a") or not mt.get("b") or not mt.get("plane"):
        raise SwError("symmetric 配合需要 a、b 和 plane", "INVALID_RECIPE", '例 {"type":"symmetric","a":…,"b":…,"plane":{"plane":"Front"}}')
    pl = mt["plane"] if isinstance(mt["plane"], dict) else {"plane": mt["plane"]}
    ents, plane = arr_disp([_picked_object(self, asm, mt[k]) for k in ("a", "b")]), _picked_object(self, asm, pl)

    def fill(d):
        d.EntitiesToMate, d.SymmetryPlane = ents, plane
    return _mate_from_data(self, asm, 8, "对称", fill)


def _mate_gear(self, asm, mt):
    r = mt.get("ratio")
    if not isinstance(r, list) or len(r) != 2 or not all(_num(v) and v > 0 for v in r):
        raise SwError("gear 配合需要 ratio：[a 的齿数或直径, b 的齿数或直径]", "INVALID_RECIPE", '例 "ratio":[20,60]')
    ents, before = [self._mate_entity(asm, mt[k]) for k in ("a", "b")], {fname(f) for f in mate_features(asm)}
    for mark in (1, 0):
        asm.ClearSelection2(True)
        self._select_entity(asm, ents[0], mark, False)
        self._select_entity(asm, ents[1], mark, True)
        try_call(asm, "AddMate5", 10, MATE_ALIGN["closest"], bool(mt.get("reverse", False)), 0.0, 0.0, 0.0, float(r[0]), float(r[1]), 0.0, 0.0, 0.0,
                 False, False, 0, byref_int())
        new = [f for f in mate_features(asm) if fname(f) not in before]
        if new:
            asm.ClearSelection2(True)
            return new[-1]
    asm.ClearSelection2(True)
    raise SwError("齿轮配合没有生成", "FEATURE_FAILED", "a、b 选两个零件各自的圆柱面（齿轮孔或轴颈），并先用同心配合定好两根轴")


MATE_BUILDERS = {"width": _mate_width, "宽度": _mate_width, "symmetric": _mate_symmetric, "对称": _mate_symmetric, "gear": _mate_gear, "齿轮": _mate_gear}


# ================= 配合清单 =================
def mate_info(f) -> dict:
    r = {"name": fname(f), "suppressed": bool(try_call(f, "IsSuppressed", default=False))}
    code, warn = _feature_error(f)
    if code:
        r.update(error_code=code, meaning=FEATURE_ERRORS.get(code), warning_only=warn)
    m = try_call(f, "GetSpecificFeature2")
    if m is None:
        r["type"] = str(try_call(f, "GetTypeName2") or "?")
        return r
    try:
        r["type"] = MATE_CODE_NAMES.get(int(m.Type), f"type_{m.Type}")
    except Exception:
        r["type"] = str(try_call(f, "GetTypeName2") or "?")
    comps = []
    for i in range(int(try_call(m, "GetMateEntityCount") or 0)):
        try:
            c = call(m, "MateEntity", i).ReferenceComponent
            comps.append(str(getattr(c, "Name2", "")) or "（装配体）" if c is not None else "（装配体）")
        except Exception:
            comps.append(None)
    r["components"] = comps
    d = mate_dimension(m)
    if d is not None:
        r["value"], r["unit"] = round(float(d["_dim"].SystemValue) / (DEG if d["kind"] == "angle" else MM), 6), d["unit"]
    return r


def mate_dimension(m):
    dd = None
    try:
        dd = prop_get(m, "DisplayDimension2", 0)
    except Exception:
        pass
    return dim_record(dd, "mate") if dd is not None else None


def _asm_mate_by_name(self, name):
    fs = mate_features(self.a)
    hit = [f for f in fs if fname(f) == name] or [f for f in fs if fname(f).lower() == str(name).lower()]
    if not hit:
        raise SwError(f"没有配合 {name}", "SELECTOR_EMPTY", "用 inspect_model(what=\"mates\") 查看", candidates=[fname(f) for f in fs][:80])
    return hit[0]


def _do_delete_mate(self, it):
    names = [fname(f) for f in mate_features(self.a)]
    want = [n for pat in ([it["mates"]] if isinstance(it["mates"], str) else it["mates"])
            for n in ([x for x in names if fnmatch.fnmatchcase(x, pat)] or [fname(_asm_mate_by_name(self, pat))])]
    want = list(dict.fromkeys(want))
    for n in want:
        delete_feature_obj(self.a, _asm_mate_by_name(self, n), absorbed=False)
    self.s.rebuild(self.a)
    left = [n for n in want if n in {fname(f) for f in mate_features(self.a)}]
    if left:
        raise SwError(f"这些配合没有删掉：{left}", "FEATURE_FAILED", "检查它们是否属于子装配体", deleted=[n for n in want if n not in left])
    return {"deleted": want, "mates_left": len(names) - len(want)}


def _do_edit_mate(self, it):
    f, res = _asm_mate_by_name(self, it["mate"]), {"mate": it["mate"]}
    bad0 = set(mate_error_map(self.a))
    if "suppressed" in it:
        call(f, "SetSuppression2", 0 if it["suppressed"] else 1, 1, nothing())
        self.s.rebuild(self.a)
        if bool(try_call(f, "IsSuppressed", default=not it["suppressed"])) != it["suppressed"]:
            raise SwError(f"配合 {it['mate']} 的压缩状态没有改成", "FEATURE_FAILED", "")
        res["suppressed"] = it["suppressed"]
    if "value" in it:
        d = mate_dimension(try_call(f, "GetSpecificFeature2"))
        if d is None:
            raise SwError(f"配合 {it['mate']} 没有可改的数值", "DIMENSION_NOT_FOUND", "只有距离、角度这类配合有数值；其他的删掉重加")
        k = DEG if d["kind"] == "angle" else MM
        old = float(d["_dim"].SystemValue)
        write_dimension(d["_dim"], it["value"] * k)
        self.s.rebuild(self.a)
        now = float(d["_dim"].SystemValue) / k
        new = {n: c for n, c in mate_error_map(self.a).items() if n not in bad0}
        if abs(now - it["value"]) > 1e-6 or new:
            write_dimension(d["_dim"], old)
            self.s.rebuild(self.a)
            why = f"改后这些配合报错：{[(n, FEATURE_ERRORS.get(c, c)) for n, c in new.items()][:8]}" if new else f"读回的值是 {round(now, 6)}"
            raise SwError(f"配合 {it['mate']} 改成 {it['value']:g} 不行：{why}", "MATE_ERROR", "已恢复原值", original=round(old / k, 6))
        res.update(old=round(old / k, 6), new=round(now, 6), unit=d["unit"])
    return res


def _do_move(self, it):
    rows, comps = [], self.comps(it["components"])
    fixed = [str(getattr(c, "Name2", "")) for c in comps if try_call(c, "IsFixed")]
    if fixed:
        raise SwError(f"这些零部件是固定的，不能移动：{fixed}", "FEATURE_FAILED", '先 {"do":"state","components":[…],"fixed":false}')
    plan = []
    for c in comps:
        m = self.s.component_matrix(c)
        if not m:
            raise SwError(f"读不到 {getattr(c, 'Name2', '?')} 的位置", "COM_ERROR", "它可能被压缩了")
        m = list(m[:12]) + [1.0, 0.0, 0.0, 0.0]
        w = list(m)
        if "rotate" in it:                                   # 绕过零件原点的总装坐标轴转，原点不动
            R = rotation_rows({"axis": str(it["rotate"]["axis"]).upper(), "deg": it["rotate"]["deg"]})
            w[:9] = [sum(m[3 * i + q] * R[3 * q + j] for q in range(3)) for i in range(3) for j in range(3)]
        if "translate" in it:
            w[9:12] = [m[9 + k] + it["translate"][k] * MM for k in range(3)]
        if "to" in it:
            w[9:12] = [v * MM for v in it["to"]]
        plan.append((c, m, w))
    for c, _, w in plan:
        self.s.set_component_matrix(c, w)
    self.s.rebuild(self.a)
    back = []
    for c, m, w in plan:
        g = self.s.component_matrix(c) or m
        off = max(abs(g[9 + k] - w[9 + k]) for k in range(3))
        turn = max(abs(g[k] - w[k]) for k in range(9))
        n = str(getattr(c, "Name2", ""))
        rows.append({"component": n, "from_mm": [round(v / MM, 4) for v in m[9:12]], "at_mm": [round(v / MM, 4) for v in g[9:12]]})
        if off > 1e-6 or turn > 1e-6:
            back.append(n)
    if back:
        raise SwError(f"重建后这些零部件被配合拉回，没有停在要求的位置：{back}", "MATE_ERROR", "先删掉或压缩限制它的配合（inspect_model(what=\"mates\") 查看），或改距离配合的数值",
                      positions=rows)
    return {"components": rows}


for _n, _f in (("do_delete_mate", _do_delete_mate), ("do_edit_mate", _do_edit_mate), ("do_move", _do_move)):
    setattr(_AsmEditor, _n, _f)
del _n, _f


# ================= 最小间隙 =================
@session_method
def clearance_values(self, asm, a: str, b: str, probe: float) -> list[float]:
    """两个零部件之间小于 probe（mm）的间隙，空列表 = 都大于 probe。接口不能用时抛错。"""
    mgr = asm.ClearanceVerificationManager
    if mgr is None:
        raise RuntimeError("没有间隙检查接口")
    comps = [self._component(asm, n) for n in (a, b)]
    if not call(mgr, "SetComponentsOrFacesToCheck", arr_disp(comps), empty(), byref_int()):
        raise RuntimeError("选不中要检查的零部件")
    mgr.CheckClearanceBetween = 0
    if call(mgr, "SetMinimumAcceptableClearance", probe * MM) is False:
        raise RuntimeError("设置检查范围失败")
    return [float(r.ClearanceValue) / MM for r in (call(mgr, "CalculateClearances") or ())]


@session_method
def pair_clearance(self, asm, a: str, b: str, limit: float | None = None) -> dict:
    row = {"pair": [a, b], "min_mm": None, "limit_mm": limit, "ok": None}
    for n in (a, b):
        self._component(asm, n)                              # 名称写错要直接报 COMPONENT_NOT_FOUND
    probe = max(3.0, 2 * (limit or 0))
    try:
        got = self.clearance_values(asm, a, b, probe)
        if not got and limit is None:                        # 没要求下限就再放大一次范围，尽量给出数值
            probe = 50.0
            got = self.clearance_values(asm, a, b, probe)
    except Exception as e:  # noqa: BLE001
        row["note"] = f"没有检查成：{err_text(e)[:160]}"
        return row
    if got:
        row["min_mm"] = round(min(got), 4)
        row["ok"] = limit is None or row["min_mm"] >= limit - 1e-6
    else:
        row.update(ok=True, note=f"间隙大于 {probe:g} mm")
    return row


@selftest_case
def _st_v38_assembly(check):
    ok = lambda its: not _raises(_check_asm_items, its)
    check("装配：删除配合、改配合、移动能通过校验", ok([{"do": "delete_mate", "mates": ["同心1"]}, {"do": "edit_mate", "mate": "距离1", "value": 5},
                                          {"do": "move", "components": ["轴-1"], "translate": [0, 0, 10]}]))
    check("装配：edit_mate 不写 value 被拒绝", not ok([{"do": "edit_mate", "mate": "距离1"}]))
    check("装配：move 的 to 和 translate 同时写被拒绝", not ok([{"do": "move", "components": ["a"], "to": [0, 0, 0], "translate": [0, 0, 1]}]))
    check("装配：旧的写法仍能用", ok([{"do": "delete", "components": ["a-1"]}, {"do": "state", "components": ["a-1"], "fixed": True}]))
    check("装配：不认识的 do 仍被拒绝", not ok([{"do": "xyz"}]))
