# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.13] 改现有零件的配方步骤：edit_feature 改特征的设置，edit_hole 挪孔、改孔径，sketch_edit 里加 draw / move / resize
#
#   {"op":"edit_feature","feature":"切除-拉伸1","set":{"end":"through_all"}}
#   {"op":"edit_feature","feature":"圆角1","set":{"radius":3,"add_edges":{"near":[30,20,0]},"remove_edges":[[0,20,15]]}}
#   {"op":"edit_hole","at":[20,15,10],"move":[5,0,0]}    {"op":"edit_hole","at":[[20,15,10],[-20,15,10]],"diameter":8}
#   {"op":"sketch_edit","sketch":"草图2","draw":[{"type":"circle","center":[10,5],"diameter":6}],"edits":[{"do":"move","of":["直线1"],"by":[0,3]}]}
#
# 每一步改完都重建并从模型读回来核对：值没改成、别的特征因此报错、孔不完整，都会改回原样再报错，不留下改了一半的模型。
# ---- 以上为模块说明 ----

END_CODES = {"blind": 0, "through_all": 1, "through_next": 2, "midplane": 6, "through_all_both": 9, "up_to_next": 11}
_EXTRUDE_KEYS = ("end", "depth", "end2", "depth2", "both", "reverse", "draft", "draft_outward", "draft2", "draft_outward2", "start_offset", "flip_side", "merge")
EDIT_KEYS = {"extrude": tuple(k for k in _EXTRUDE_KEYS if k != "flip_side"), "cut": tuple(k for k in _EXTRUDE_KEYS if k != "merge"), "revolve": ("angle", "angle2", "reverse"),
             "revolve_cut": ("angle", "angle2", "reverse"), "fillet": ("radius", "tangent", "add_edges", "remove_edges"), "chamfer": ("distance", "distance2", "angle", "add_edges", "remove_edges"),
             "shell": ("thickness",), "hole_wizard": ("size", "standard", "depth", "through_all", "thread_depth"),
             "linear_pattern": ("count", "spacing", "reverse", "count2", "spacing2", "reverse2"), "circular_pattern": ("count", "angle", "equal", "reverse")}
_EDIT_BOOL = {"both", "reverse", "draft_outward", "draft_outward2", "flip_side", "merge", "tangent", "through_all", "reverse2", "equal"}
_EDIT_COUNT = {"count", "count2"}
_EDIT_ANY = {"end", "end2", "size", "standard", "add_edges", "remove_edges"}


def _has_index(spec) -> bool:
    return any(_has_index(x) for x in spec) if isinstance(spec, list) else isinstance(spec, dict) and ("index" in spec or any(_has_index(v) for v in spec.values()))


def _check_edit_feature(op, sketches, planes, ids):
    s = op.get("set")
    if not isinstance(op.get("feature"), str) or not op["feature"].strip():
        raise ValueError("edit_feature.feature 应为特征树里的名称或配方步骤 id")
    if not isinstance(s, dict) or not s:
        raise ValueError("edit_feature.set 写要改的设置，例如 {\"end\":\"through_all\"}")
    known = {k for v in EDIT_KEYS.values() for k in v}
    bad = [k for k in s if k not in known]
    if bad:
        raise ValueError(f"edit_feature.set 不认识 {bad}，可用 {EDIT_KEYS}")
    for k, v in s.items():
        if k in ("end", "end2") and v not in END_CODES:
            raise ValueError(f"{k} 应为 {list(END_CODES)}；拉伸到指定的面请删掉这个特征重做")
        if k in _EDIT_BOOL and not isinstance(v, bool):
            raise ValueError(f"{k} 应为 true 或 false")
        if k in _EDIT_COUNT and (not isinstance(v, int) or isinstance(v, bool) or v < (2 if k == "count" else 1)):
            raise ValueError(f"{k} 应为整数，包含原来的那一个")
        if k not in _EDIT_BOOL | _EDIT_COUNT | _EDIT_ANY and (not _num(v) or v < 0 or v == 0 and k not in ("draft", "draft2", "start_offset", "angle2")):
            raise ValueError(f"{k} 应为正数")
    if s.get("standard") is not None and str(s["standard"]).lower() not in HOLE_STANDARDS:
        raise ValueError(f"standard 应为 {sorted(HOLE_STANDARDS)}")
    if "through_all" in s and ("depth" in s or not s["through_all"]):
        raise ValueError("改成贯穿写 through_all:true，改成盲孔写 depth，二选一")
    if s.get("add_edges") is not None:
        validate_edge_spec(s["add_edges"], "add_edges")
        if _has_index(s["add_edges"]):
            raise ValueError("add_edges 不能用 index：改圆角时模型会退回到圆角之前，序号会变。用 near、radius 或 of_face")
    if s.get("remove_edges") is not None and not (isinstance(s["remove_edges"], list) and s["remove_edges"] and all(isinstance(p, list) and len(p) == 3 and all(_num(x) for x in p) for p in s["remove_edges"])):
        raise ValueError("remove_edges 写原来那条棱边上的点：[[x,y,z],…]")


# ---------------- 写入各类特征的设置 ----------------
def _put(d, name, v):
    setattr(d, name, v)


def _write_extrude(self, d, s, cur):
    if ("end2" in s or "depth2" in s) and "both" not in s:
        s = {**s, "both": True}
    if "both" in s:
        _put(d, "BothDirections", s["both"])
    for fw, x in ((True, ""), (False, "2")):
        end, depth = s.get("end" + x), s.get("depth" + x)
        if end is None and depth is not None and cur.get("end" + x) not in ("blind", "midplane", "offset_from_surface"):
            end = "blind"
        if end is not None:
            call(d, "SetEndCondition", fw, END_CODES[end])
        if depth is None and end in ("blind", "midplane"):
            depth = cur.get("depth" + x)
            if not depth:
                raise SwError(f"改成 {end} 要同时给 depth{x}", "NEED_PARAMS", "问用户要多深")
        if depth is not None:
            call(d, "SetDepth", fw, float(depth) * MM)
        if "draft" + x in s:
            call(d, "SetDraftWhileExtruding", fw, s["draft" + x] > 0)
            if s["draft" + x] > 0:
                call(d, "SetDraftAngle", fw, float(s["draft" + x]) * DEG)
        if "draft_outward" + x in s:
            call(d, "SetDraftOutward", fw, s["draft_outward" + x])
    for k, n in (("reverse", "ReverseDirection"), ("flip_side", "FlipSideToCut"), ("merge", "Merge")):
        if k in s:
            _put(d, n, s[k])
    if "start_offset" in s:
        _put(d, "FromType", 3 if s["start_offset"] else 0)
        if s["start_offset"]:
            _put(d, "FromOffsetDistance", float(s["start_offset"]) * MM)


def _write_revolve(self, d, s, cur):
    for k, fw in (("angle", True), ("angle2", False)):
        if k in s:
            call(d, "SetRevolutionAngle", fw, float(s[k]) * DEG)
    if "reverse" in s:
        _put(d, "ReverseDirection", s["reverse"])


def _edge_list(self, d, s):
    """在特征定义已经打开、模型退回到这个特征之前时，算出新的边清单。返回 (边, 加了几条, 减了几条)；撤销时要用的位置记在 self._edge_back。"""
    cur = list(data_get(d, "Edges") or ())
    if not cur and (data_get(d, "GetEdgeCount") or 0) > 0:
        raise SwError("读不到这个特征原来选了哪些边", "FEATURE_FAILED", "删掉它，按新的边重新做一个")
    keep, gone = list(cur), []
    for p in s.get("remove_edges") or ():
        q = [v * MM for v in p]
        ds = [(math.dist(floats(try_call(e, "GetClosestPointOn", *q) or [9, 9, 9])[:3], q), i) for i, e in enumerate(keep)]
        if not ds or min(ds)[0] > 0.05 * MM:
            raise SwError(f"{p} 处没有这个特征倒过的边", "SELECTOR_EMPTY", "写倒圆角之前那条棱边上的点（棱边的原始位置，不是圆弧面上的点）",
                          edges=[[round(v / MM, 3) for v in EdgeRec(e, -1)["mid"]] for e in keep[:40]])
        gone.append(keep.pop(min(ds)[1]))
    add = []
    if s.get("add_edges") is not None:
        have = {EdgeRec(e, -1)["key"] for e in keep}
        add = [r["_obj"] for r in resolve_edges(self.model, s["add_edges"]) if r["key"] not in have]
        if not add:
            raise SwError("要加的边已经在这个特征里了", "SELECTOR_EMPTY", "换一条边")
    if not keep and not add:
        raise SwError("边全部去掉了", "INVALID_RECIPE", "不要这个特征就用 delete_feature 或 suppress_features")
    at = [[[v / MM for v in EdgeRec(e, -1)["mid"]] for e in q] for q in (gone, add)]
    self._edge_back = {**({"add_edges": [{"near": p} for p in at[0]]} if gone else {}), **({"remove_edges": at[1]} if add else {})}
    return keep + add, len(add), len(gone)


def _write_edges(self, d, s):
    if s.get("add_edges") is not None or s.get("remove_edges"):
        lst, self._edge_delta = (r := _edge_list(self, d, s))[0], r[1] - r[2]
        _put(d, "Edges", arr_disp(lst))


def _write_fillet(self, d, s, cur):
    if cur.get("type"):
        raise SwError(f"这是{cur['type']}，不能这样改", "NOT_EDITABLE", "用 set_dimensions 改它的尺寸，或删掉重做")
    _write_edges(self, d, s)
    if "tangent" in s:
        _put(d, "PropagateToTangentFaces", s["tangent"])
    if "radius" in s:
        r = float(s["radius"]) * MM
        _put(d, "DefaultRadius", r)
        if cur.get("multiple_radius"):
            for i in range(int(data_get(d, "FilletItemsCount") or 0)):
                call(d, "SetRadius", call(d, "GetFilletItemAtIndex", i), r)


def _write_chamfer(self, d, s, cur):
    _write_edges(self, d, s)
    if "angle" in s and "angle" not in cur or "distance2" in s and "distance2" not in cur:
        raise SwError(f"这个倒角的设置是 {cur}，不能换成另一种倒角方式", "NOT_EDITABLE", "删掉它，重新倒角")
    if "distance" in s:
        call(d, "SetEdgeChamferDistance", 0, float(s["distance"]) * MM)
        if "angle" not in cur and "distance2" not in cur:
            call(d, "SetEdgeChamferDistance", 1, float(s["distance"]) * MM)
    if "distance2" in s:
        call(d, "SetEdgeChamferDistance", 1, float(s["distance2"]) * MM)
    if "angle" in s:
        _put(d, "EdgeChamferAngle", float(s["angle"]) * DEG)


def _write_shell(self, d, s, cur):
    _put(d, "Thickness", float(s["thickness"]) * MM)


def _write_hole(self, d, s, cur):
    std0, fast0 = data_get(d, "Standard2"), data_get(d, "FastenerType2")
    kind = FASTENER_KINDS.get((std0, fast0))
    depths = {n: v for n in HOLE_DEPTHS if _num(v := data_get(d, n)) and v > 0}
    td0 = data_get(d, "ThreadDepth") if kind == "tapped" else None
    if "thread_depth" in s and kind != "tapped":
        raise SwError("只有螺纹孔有 thread_depth", "INVALID_RECIPE", "")
    if "size" in s or "standard" in s:
        name = str(s.get("standard") or STANDARD_NAMES.get(std0) or "").lower()
        if kind is None and "standard" in s:
            raise SwError("认不出这个孔的类型，不能换标准", "NOT_EDITABLE", "只改 size，或删掉重新打孔")
        fast = HOLE_FASTENERS[name][kind] if "standard" in s else fast0
        size = _hole_size(s.get("size") or cur.get("size"), kind, name)
        if not call(d, "ChangeStandard", HOLE_STANDARDS.get(name, std0), fast, size):
            raise SwError(f"孔库里没有 {name or '当前标准'} {size}", "FEATURE_FAILED", "用 hole_sizes 查可用规格；写法要和孔库一致，例如细牙 M16x1.5")
    if s.get("through_all"):
        _put(d, "EndCondition", 1)
    elif "depth" in s or cur.get("end") == "blind":          # 换规格可能把深度改成默认值，这里写回
        _put(d, "EndCondition", 0)
        base = depths.get("Depth") or max(depths.values(), default=None)
        want = float(s["depth"]) * MM if "depth" in s else base
        names = [n for n, v in depths.items() if base and abs(v - base) < 1e-7] or ["Depth"]
        for n in names if want else ():
            _put(d, n, want)
        if kind == "tapped" and want:
            td = float(s["thread_depth"]) * MM if "thread_depth" in s else td0
            if td:
                _put(d, "ThreadDepth", min(td, want * THREAD_SHARE))
    elif cur.get("end") == "through_all":
        _put(d, "EndCondition", 1)
    if "thread_depth" in s and (s.get("through_all") or cur.get("end") != "blind" and "depth" not in s):
        _put(d, "ThreadDepth", float(s["thread_depth"]) * MM)


def _write_lpattern(self, d, s, cur):
    if any(k.endswith("2") for k in s) and "count2" not in cur:
        raise SwError("这个阵列只有一个方向", "NOT_EDITABLE", "第二个方向要重新做阵列")
    for k, n in (("count", "D1TotalInstances"), ("count2", "D2TotalInstances"), ("reverse", "D1ReverseDirection"), ("reverse2", "D2ReverseDirection")):
        if k in s:
            _put(d, n, s[k])
    for k, n in (("spacing", "D1Spacing"), ("spacing2", "D2Spacing")):
        if k in s:
            _put(d, n, float(s[k]) * MM)


def _write_cpattern(self, d, s, cur):
    if "equal" in s:
        _put(d, "EqualSpacing", s["equal"])
    if "count" in s:
        _put(d, "TotalInstances", s["count"])
    if "angle" in s:
        _put(d, "Spacing", float(s["angle"]) * DEG)
    if "reverse" in s:
        _put(d, "ReverseDirection", s["reverse"])


_SETTING_WRITERS = {"extrude": _write_extrude, "cut": _write_extrude, "revolve": _write_revolve, "revolve_cut": _write_revolve, "fillet": _write_fillet, "chamfer": _write_chamfer,
                    "shell": _write_shell, "hole_wizard": _write_hole, "linear_pattern": _write_lpattern, "circular_pattern": _write_cpattern}


def commit_definition(self, f, write) -> None:
    """改特征定义：取定义 → 打开选择 → 写入 → 提交。失败一定释放，不把模型留在退回状态。"""
    m, tried = self.model, []
    for access in (True, False):                            # 有些特征打开选择后反而不收，再按不打开选择试一次
        d = call(f, "GetDefinition")
        if d is None:
            raise SwError(f"读不到 {fname(f)} 的定义", "NOT_EDITABLE", "用 set_dimensions 改它的尺寸")
        opened = access and bool(try_call(d, "AccessSelections", m, nothing()))
        if access and not opened:
            tried.append("AccessSelections 返回失败")
            continue
        ok = False
        try:
            write(d)
            ok = bool(call(f, "ModifyDefinition", d, m, nothing()))
        finally:
            if opened and not ok:
                try_call(d, "ReleaseSelectionAccess")
        if ok:
            return
        tried.append("ModifyDefinition 返回失败")
    raise SwError(f"SolidWorks 没有接受 {fname(f)} 的新设置", "FEATURE_FAILED", "检查数值是否合理：深度、半径会不会超出零件，阵列会不会跑到零件外面", attempts=tried)


def feature_errors(m) -> dict:
    return {fname(f): e[0] for f in user_features(m) if (e := _feature_error(f))[0]}


def _solid_state(m) -> tuple:
    return volume(m) / MM ** 3, len(_bodies(m))


def _same_setting(a, b) -> bool:
    if _num(a) and _num(b) and not isinstance(a, bool):
        return abs(a - b) <= max(1e-5, abs(b) * 1e-8)
    return a == b


def _new_errors_text(m, before: dict) -> str:
    new = {n: c for n, c in feature_errors(m).items() if n not in before}
    return "；".join(f"{n}：{FEATURE_ERRORS.get(c, f'错误码 {c}')}" for n, c in list(new.items())[:6])


def note_change(self, **row) -> None:
    """记下这一步实际改了什么（改前、改后都从模型读），modify_part 汇总给用户。"""
    self.__dict__.setdefault("changes", []).append(row)


@builder_op("edit_feature", check=_check_edit_feature)
def _op_edit_feature(self, op):
    m, s = self.model, dict(op["set"])
    f = self._feature_by_id(op["feature"])
    name, fam = fname(f), feature_family(f)
    if fam not in EDIT_KEYS:
        raise SwError(f"{name}（{FAMILY_CN.get(fam) or call(f, 'GetTypeName2')}）不能改设置", "NOT_EDITABLE",
                      "草图用 sketch_edit；其他特征改尺寸用 set_dimensions，或删掉重做", dims=feature_dims(f))
    bad = [k for k in s if k not in EDIT_KEYS[fam]]
    if bad:
        raise SwError(f"{FAMILY_CN[fam]} {name} 没有这些设置：{bad}", "INVALID_RECIPE", f"可以改 {list(EDIT_KEYS[fam])}")
    old = feature_settings(f)
    if old is None:
        raise SwError(f"读不到 {name} 的设置", "NOT_EDITABLE", "用 set_dimensions 改它的尺寸", dims=feature_dims(f))
    errs, (v0, n0) = feature_errors(m), _solid_state(m)
    if fam == "circular_pattern" and "count" in s and "angle" not in s and old.get("equal") is False and "equal" not in s:
        self.warnings.append(f"{name} 不是等间距，改数量后夹角仍是 {old.get('angle')}°")
    self._edge_delta, self._edge_back, edge_back = 0, {}, {}
    pat = fam in ("linear_pattern", "circular_pattern")
    holes0 = read_holes(m) if pat else []
    radii = {round(c["r"], 4) for x in (try_call(f, "GetFaces") or ()) if (c := cylinder_info(x))} if fam == "hole_wizard" else set()

    def undo():
        """用改前读到的值写回，边按位置加回或去掉；是不是真的回到原样，按体积核对。"""
        back = {**edge_back, **{k: old[k] for k in s if k in old and k not in ("add_edges", "remove_edges")}}
        if fam in ("extrude", "cut"):
            back = {**{k: False for k in ("both", "flip_side") if k in s}, **{k: 0 for k in ("draft", "draft2", "start_offset") if k in s}, **back,
                    **{k: old[k] for k in ("end", "depth", "end2", "depth2") if k in old and old.get("end") in END_CODES}}
            if "end2" not in old:
                back["both"] = False
            else:
                back["both"] = True
        if fam == "hole_wizard":
            back = {k: old[k] for k in ("size", "depth", "thread_depth") if old.get(k)}
            back.update({"standard": old["standard"]} if "standard" in s and isinstance(old.get("standard"), str) else {}, **({"through_all": True} if old.get("end") == "through_all" else {}))
        try:
            if back:
                commit_definition(self, f, lambda d: _SETTING_WRITERS[fam](self, d, back, feature_settings(f) or old))
        except Exception:  # noqa: BLE001
            pass
        self.sess.rebuild(m)
        return abs(_solid_state(m)[0] - v0) <= max(1e-3, v0 * 1e-7)

    def fail(msg, code="FEATURE_FAILED", hint=""):
        raise SwError(f"{name}：{msg}", code, hint, setting_restored=undo())
    commit_definition(self, f, lambda d: _SETTING_WRITERS[fam](self, d, s, old))
    edge_back = dict(self._edge_back)
    self.sess.rebuild(m)
    f = find_feature(m, name)
    now = feature_settings(f) or {}
    want = {k: v for k, v in s.items() if k not in ("add_edges", "remove_edges", "size", "standard", "both", "through_all")}
    for k in ("draft", "draft2", "start_offset", "angle2"):
        if want.get(k) == 0:                                 # 0 就是没有，读回来没有这一项才对
            want.pop(k)
            if now.get(k):
                fail(f"{k} 没有去掉")
    if s.get("through_all"):
        want["end"] = "through_all"
    if "both" in s and s["both"] != ("end2" in now):
        fail("双向没有改成")
    if fam == "hole_wizard" and "thread_depth" in want and now.get("thread_depth") and now["thread_depth"] < want["thread_depth"]:
        self.warnings.append(f"{name}：螺纹深度最多到孔深的 {THREAD_SHARE:.0%}，实际 {now['thread_depth']:g}")
        want.pop("thread_depth")
    if want.get("flip_side") is False:
        want.pop("flip_side")
    if want.get("merge") is True:
        want.pop("merge")
    miss = {k: now.get(k) for k, v in want.items() if not _same_setting(now.get(k), v)}
    if miss:
        fail(f"没有改成：要求 {({k: want[k] for k in miss})}，读回 {miss}")
    if self._edge_delta and _num(old.get("edges")) and now.get("edges") != old["edges"] + self._edge_delta:
        fail(f"边数没有对上：原来 {old['edges']} 条，应变成 {old['edges'] + self._edge_delta} 条，读回 {now.get('edges')}")
    err = _new_errors_text(m, errs)
    if err:
        fail(f"改了以后出现错误：{err}", hint="这个值在当前零件上做不出来，或后面的特征依赖原来的形状")
    v1, n1 = _solid_state(m)
    if fam == "hole_wizard" and s.get("size") and old.get("size") != now.get("size"):
        if {round(c["r"], 4) for x in (try_call(f, "GetFaces") or ()) if (c := cylinder_info(x))} == radii and abs(v1 - v0) < 1e-6:
            fail(f"规格改成了 {now.get('size')}，但孔的大小没有变")
    elif fam == "hole_wizard" and s.get("size") and now.get("size") == old.get("size") and _hole_size(s["size"], old.get("kind"), old.get("standard")) != old.get("size"):
        fail(f"规格没有改，仍是 {now.get('size')}")
    if n1 != n0:
        self.warnings.append(f"{name} 改完后实体从 {n0} 个变成 {n1} 个，请看图确认")
    if abs(v1 - v0) < 1e-6 and any(k in s for k in ("end", "depth", "radius", "distance", "thickness", "count", "spacing", "angle")) and want:
        self.warnings.append(f"{name} 的设置已改，但零件体积没有变化，请看图确认")
    extra = {}
    if pat and holes0:
        holes1 = read_holes(m)
        extra["holes"] = [len(holes0), len(holes1)]
        if sum(s_["cover"] < 0.98 for h in holes1 for s_ in h["steps"]) > sum(s_["cover"] < 0.98 for h in holes0 for s_ in h["steps"]):
            self.warnings.append(f"{name} 改完后有孔的孔壁不完整：可能切到边缘或和别的孔重叠，请看图确认")
    self.ctx.in_sync = False
    diff = {k: [old.get(k), now.get(k)] for k in dict.fromkeys([*old, *now]) if old.get(k) != now.get(k)}
    note_change(self, feature=name, type=FAMILY_CN[fam], changed=diff, volume_change_mm3=round(v1 - v0, 3), **extra)
    self.log(f"{FAMILY_CN[fam]} {name}：" + "，".join(f"{k} {a} → {b}" for k, (a, b) in diff.items()) + f"，体积 {v1 - v0:+.1f} mm³")


# ---------------- 草图：加图形、移动、改直径 ----------------
SKETCH_TOOL_KEYS += ("draw",)
EDIT_KINDS += ("move", "resize")
_old_check_sketch_tools = _check_sketch_tools


def _check_sketch_tools(op, known):  # noqa: F811
    """在原来的检查前，先查新增的 draw / move / resize。"""
    if op.get("draw") is not None:
        if op.get("op") != "sketch_edit":
            raise ValueError("draw 只用在 sketch_edit；新草图直接写 entities")
        if not isinstance(op["draw"], list) or not op["draw"]:
            raise ValueError("draw 应为草图实体数组，写法和 entities 一样")
        for e in op["draw"]:
            expand_entity(e)
    rest = []
    for k, e in enumerate(op.get("edits") or []):
        if isinstance(e, dict) and e.get("do") in ("move", "resize"):
            if not isinstance(e.get("of"), list) or not e["of"]:
                raise ValueError(f"edits[{k}].of 写要改的线或圆，例如 [\"圆弧1\"]")
            for r in e["of"]:
                _check_ref(r, known, f"edits[{k}].of")
            if e["do"] == "move":
                _pt(e.get("by"), f"edits[{k}].by")
            else:
                _posnum(e, "diameter")
            e = {"do": "delete", "of": e["of"]}                 # 占住位置，后面报错的序号才对得上
        rest.append(e)
    _old_check_sketch_tools({**op, "edits": rest}, known)


_old_session_edit, _old_session_run = _SketchSession.edit, _SketchSession.run


def _session_edit(self, e):
    if e["do"] not in ("move", "resize"):
        return _old_session_edit(self, e)
    got = [self.get(r) for r in e["of"]]
    if e["do"] == "resize":
        for _, objs in got:
            for o in objs:
                if not try_call(o, "SetRadius", float(e["diameter"]) / 2 * MM) or abs(float(call(o, "GetRadius")) * 2 / MM - e["diameter"]) > 1e-5:
                    raise SwError(f"{e['of']} 的直径没有改成 {e['diameter']:g}", "SKETCH_LOCKED", "它标了尺寸或有相等约束，用 set_dimensions 改那个尺寸")
        return None
    a, b = self.xf.to_sketch([0, 0]), self.xf.to_sketch(e["by"])
    d, pts = (b[0] - a[0], b[1] - a[1]), {}
    for kind, objs in got:
        for o in objs:
            for p in ([o] if kind == "point" else [q for q in self._ends(o) if q is not None]):
                pts[str(try_call(p, "GetID"))] = (p, self._xy(p))
    for p, (x, y) in pts.values():
        call(p, "SetCoords", x + d[0], y + d[1], 0.0)
    if any(math.dist(self._xy(p), (x + d[0], y + d[1])) > 1e-7 for p, (x, y) in pts.values()):
        for p, (x, y) in pts.values():
            try_call(p, "SetCoords", x, y, 0.0)
        raise SwError(f"{e['of']} 挪不动，草图里的尺寸或约束把它定住了", "SKETCH_LOCKED", "用 set_dimensions 改定位尺寸；挪孔用 edit_hole，会自动找对应的尺寸")
    return None


def _session_run(self, op):
    if op.get("draw"):
        items = [(k, p) for k, e in enumerate(op["draw"]) for p in expand_entity(e)]
        self.sm.AddToDB = True
        try:
            drawn = [(k, p, self.b._draw(self.sm, self.xf, p)) for k, p in items]
        finally:
            self.sm.AddToDB = False
        self.refs.update(_entity_refs({"entities": op["draw"]}, drawn))
    return _old_session_run(self, op)


_SketchSession.edit, _SketchSession.run = _session_edit, _session_run


# ---------------- 挪孔、改孔径 ----------------
def _check_edit_hole(op, sketches, planes, ids):
    at = op.get("at")
    pts = at if isinstance(at, list) and at and isinstance(at[0], list) else [at]
    if not all(isinstance(p, list) and len(p) == 3 and all(_num(v) for v in p) for p in pts):
        raise ValueError("edit_hole.at 写孔轴线上的点 [x,y,z]（inspect_model 的 holes 里有），多个孔写 [[x,y,z],…]")
    if "move" in op and "to" in op:
        raise ValueError("move 和 to 只能写一个")
    if not any(k in op for k in ("move", "to", "diameter")):
        raise ValueError("edit_hole 需要 move:[dx,dy,dz]、to:[x,y,z] 或 diameter")
    for k in ("move", "to"):
        if k in op and not (isinstance(op[k], list) and len(op[k]) == 3 and all(_num(v) for v in op[k])):
            raise ValueError(f"edit_hole.{k} 应为 [x,y,z] 三个数，零件坐标")
    if "to" in op and len(pts) > 1:
        raise ValueError("to 只能用于一个孔；几个孔一起挪用 move")
    if "diameter" in op:
        _posnum(op, "diameter")
    if "old_diameter" in op:
        _posnum(op, "old_diameter")


def find_hole(m, at, holes=None) -> dict:
    holes = read_holes(m) if holes is None else holes
    ds = sorted(((v_len(v_sub(v_sub(at, h["foot"]), v_scale(h["axis"], v_dot(v_sub(at, h["foot"]), h["axis"])))), i) for i, h in enumerate(holes)))
    if not ds or ds[0][0] > 0.05:
        raise SwError(f"{at} 处没有孔", "HOLE_NOT_FOUND", "用 inspect_model(what=[\"holes\"]) 查孔的位置", holes=[hole_public(holes[i]) for _, i in ds[:12]])
    return holes[ds[0][1]]


def _sketch_features(f) -> list:
    return [s for s in sub_features(f) if try_call(s, "GetTypeName2") == "ProfileFeature"]


class _SketchView:
    """不进入编辑状态，读一个草图里所有的点和圆。坐标是草图坐标，m。"""

    def __init__(self, builder, name):
        self.f = find_feature(builder.model, name)
        self.sk = call(self.f, "GetSpecificFeature2")
        self.xf = Xform(builder.app, self.sk)
        self.pts = {str(try_call(p, "GetID")): (float(p.X), float(p.Y)) for p in (try_call(self.sk, "GetSketchPoints2") or ())}
        self.circles = {}
        for s in (try_call(self.sk, "GetSketchSegments") or ()):
            if try_call(s, "GetType") == 1 and try_call(s, "IsCircle"):
                c = call(s, "GetCenterPoint2")
                self.circles[str(try_call(c, "GetID"))] = (float(c.X), float(c.Y), float(call(s, "GetRadius")))

    def local(self, p_mm):
        return self.xf._pt([v * MM for v in p_mm], self.xf.m2s)


def _hole_anchor(self, feat, foot, axis, r) -> tuple:
    """这个孔由哪个草图的哪个圆（或孔位点）定位。返回 (草图名, 点 ID, 是不是孔位点)。"""
    wiz = feature_family(feat) == "hole_wizard"
    for s in _sketch_features(feat) or [x for x in sub_features(feat) if try_call(x, "GetTypeName2") == "3DProfileFeature"]:
        if try_call(call(s, "GetSpecificFeature2"), "Is3D"):
            if wiz:
                raise SwError(f"{fname(feat)} 的孔位在三维草图里", "NOT_EDITABLE", "请在 SolidWorks 里拖动，或删掉这个孔重新打")
            continue
        v = _SketchView(self, fname(s))
        if abs(abs(v_dot(v.xf.normal, axis)) - 1) > 1e-6:
            continue
        at = v.local(foot)
        cand = [(math.dist(c[:2], at[:2]), i) for i, c in v.circles.items() if abs(c[2] / MM - r) < 1e-3] if not wiz else [(math.dist(p, at[:2]), i) for i, p in v.pts.items()]
        if cand and min(cand)[0] < 5e-6:
            return fname(s), min(cand)[1], wiz
    kind = feature_family(feat)
    if kind not in ("linear_pattern", "circular_pattern", "mirror"):      # 阵列出来的面，有时记在原来的特征名下
        pat = next((f for f in user_features(self.model) if feature_family(f) in ("linear_pattern", "circular_pattern", "mirror")
                    and fname(feat) in ((feature_settings(f) or {}).get("features") or ())), None)
        feat, kind = (pat, feature_family(pat)) if pat is not None else (feat, kind)
    if kind in ("linear_pattern", "circular_pattern", "mirror"):
        raise SwError(f"这个孔是 {fname(feat)}（{FAMILY_CN[kind]}）带出来的，不能单独改", "PATTERNED_HOLE",
                      "改原来的那个孔，阵列会一起变；或用 edit_feature 改阵列的数量、间距", settings=feature_settings(feat))
    raise SwError(f"{fname(feat)} 的草图里没有找到这个孔对应的圆", "NOT_EDITABLE", "孔可能是旋转切除或转换边线做的，用 set_dimensions 改它的尺寸", dims=feature_dims(feat))


class _HoleMover:
    """挪一个孔的定位点：先直接移点；草图标了尺寸时，逐个试定位尺寸，按模型读回来的位置确认。"""

    def __init__(self, builder, sketch, pid, mates):
        self.b, self.m, self.sketch, self.pid, self.mates = builder, builder.model, sketch, pid, set(mates)
        self.used, self.dragged = [], 0

    def view(self):
        return _SketchView(self.b, self.sketch)

    def rebuild(self):
        self.b.sess.rebuild(self.m)

    def others(self, a, b) -> int:
        """除了要挪的孔以外，还有几个圆或孔位跟着动了。"""
        x, y = (a.circles, b.circles) if self.pid in a.circles else (a.pts, b.pts)
        return sum(1 for i, p in x.items() if i != self.pid and i not in self.mates and i in y and math.dist(p[:2], y[i][:2]) > 1e-7)

    def drag(self, want) -> bool:
        v0 = self.view()
        select_feature(self.m, self.sketch)
        call(self.m, "EditSketch")
        sk = try_call(self.m, "GetActiveSketch2")
        if sk is None:
            raise SwError(f"无法编辑草图 {self.sketch}", "SKETCH_FAILED")
        try:
            p = next((q for q in (try_call(sk, "GetSketchPoints2") or ()) if str(try_call(q, "GetID")) == self.pid), None)
            if p is None:
                raise SwError(f"草图 {self.sketch} 里找不到孔的定位点", "SKETCH_FAILED")
            seg = next((s for s in (try_call(sk, "GetSketchSegments") or ()) if try_call(s, "GetType") == 1 and try_call(s, "IsCircle")
                        and str(try_call(call(s, "GetCenterPoint2"), "GetID")) == self.pid), None)
            r = float(call(seg, "GetRadius")) if seg is not None else None
            try_call(p, "SetCoords", want[0], want[1], 0.0)
            if r is not None and abs(float(call(seg, "GetRadius")) - r) > 1e-9:
                try_call(seg, "SetRadius", r)
        finally:
            try_call(self.m.SketchManager, "InsertSketch", True)
        self.rebuild()
        self.dragged = self.others(v0, self.view())
        return self.at(want)

    def at(self, want) -> bool:
        p = self.view().pts.get(self.pid)
        return p is not None and math.dist(p, want) < 1e-6

    def dims(self) -> list:
        """草图里能改的线性尺寸。"""
        out, f = [], find_feature(self.m, self.sketch)
        d, n = try_call(f, "GetFirstDisplayDimension"), 0
        while d is not None and n < 200:
            n += 1
            r = dim_record(d, self.sketch)
            if r and r["kind"] == "linear" and data_get(r["_dim"], "DrivenState") != 1 and not data_get(r["_dim"], "ReadOnly"):
                out.append(r)
            d = try_call(f, "GetNextDisplayDimension", d)
        return out

    def _set(self, dim, v) -> bool:
        write_dimension(dim, v, None)
        self.rebuild()
        return abs(float(dim.SystemValue) - v) < 1e-9

    def by_dims(self, want):
        """一个方向一个方向地凑：试一个尺寸，看孔动了多少，再按比例改准。优先选不带动其他孔的尺寸。"""
        for ax in (0, 1):
            v0 = self.view()
            p0 = v0.pts[self.pid]
            need = want[ax] - p0[ax]
            if abs(need) < 1e-7:
                continue
            near = [abs(p0[ax] - q[ax]) for i, q in v0.pts.items() if i != self.pid] + [abs(p0[ax]), 2 * abs(p0[ax])]
            cand = sorted(self.dims(), key=lambda r: min(abs(float(r["_dim"].SystemValue) - x) for x in near))[:10]
            good = []
            for r in cand:
                dim, old = r["_dim"], float(r["_dim"].SystemValue)
                new = old + abs(need)
                if self._set(dim, new) and not feature_errors_in(self.m, self.sketch):
                    mv = [b - a for a, b in zip(p0, self.view().pts.get(self.pid, p0))]
                    if abs(mv[ax]) > 1e-7 and abs(mv[1 - ax]) < 1e-7:
                        new = old + (new - old) * need / mv[ax]
                        if new > 1e-6 and self._set(dim, new):
                            v1 = self.view()
                            p1 = v1.pts.get(self.pid, p0)
                            if abs(p1[ax] - want[ax]) < 1e-6 and abs(p1[1 - ax] - p0[1 - ax]) < 1e-6:
                                good.append((self.others(v0, v1), len(good), r, old, new))
                                if good[-1][0] == 0:
                                    break
                self._set(dim, old)
            if not good:
                return False
            n, _, r, old, new = min(good, key=lambda g: g[:2])
            self._set(r["_dim"], new)
            self.used.append((r["_dim"], old))
            note = "@".join(r["name"].split("@")[:2])
            self.b.log(f"尺寸 {note}：{old / MM:g} → {new / MM:g}")
            if n:
                self.b.warnings.append(f"改尺寸 {note} 时，同一草图里还有 {n} 个圆跟着移动了（它们从这个孔标注，或用了对称、相等约束），请看图确认")
        return self.at(want)

    def undo(self):
        for dim, old in reversed(self.used):
            write_dimension(dim, old, None)
        self.used.clear()
        self.rebuild()


def feature_errors_in(m, name) -> bool:
    return bool(_feature_error(find_feature(m, name))[0])


def _hole_diameter_dim(self, sketch, pid, r) -> list:
    out, f = [], find_feature(self.model, sketch)
    d, n = try_call(f, "GetFirstDisplayDimension"), 0
    while d is not None and n < 200:
        n += 1
        q = dim_record(d, sketch)
        if q and q["kind"] in ("diameter", "radius") and data_get(q["_dim"], "DrivenState") != 1 and abs(q["value"] - (2 * r if q["kind"] == "diameter" else r)) < 1e-4:
            out.append(q)
        d = try_call(f, "GetNextDisplayDimension", d)
    return out


def _resize_circle(self, sketch, pid, r, new_r):
    """改圆的半径：有直径尺寸就改尺寸，没有就直接改圆。返回撤销用的函数。"""
    ok = lambda: abs(_SketchView(self, sketch).circles.get(pid, (0, 0, 0))[2] / MM - new_r) < 1e-5  # noqa: E731
    for q in _hole_diameter_dim(self, sketch, pid, r):
        old = float(q["_dim"].SystemValue)
        write_dimension(q["_dim"], new_r * MM * (2 if q["kind"] == "diameter" else 1), None)
        self.sess.rebuild(self.model)
        if ok():
            return lambda: write_dimension(q["_dim"], old, None)
        write_dimension(q["_dim"], old, None)
        self.sess.rebuild(self.model)

    def direct(v):
        select_feature(self.model, sketch)
        call(self.model, "EditSketch")
        try:
            sk = call(self.model, "GetActiveSketch2")
            for s in (try_call(sk, "GetSketchSegments") or ()):
                if try_call(s, "GetType") == 1 and try_call(s, "IsCircle") and str(try_call(call(s, "GetCenterPoint2"), "GetID")) == pid and abs(float(call(s, "GetRadius")) / MM - (r if v == new_r else new_r)) < 1e-3:
                    try_call(s, "SetRadius", v * MM)
        finally:
            try_call(self.model.SketchManager, "InsertSketch", True)
        self.sess.rebuild(self.model)
    direct(new_r)
    if not ok():
        direct(r)
        raise SwError(f"草图 {sketch} 里这个圆的直径改不动", "SKETCH_LOCKED", "它和别的圆相等，或由别的尺寸决定；用 set_dimensions 改对应的尺寸", dims=feature_dims(find_feature(self.model, sketch)))
    return lambda: direct(r)


@builder_op("edit_hole", check=_check_edit_hole)
def _op_edit_hole(self, op):
    m = self.model
    pts = op["at"] if isinstance(op["at"][0], list) else [op["at"]]
    holes = read_holes(m)
    errs, (v0, n0) = feature_errors(m), _solid_state(m)
    jobs, seen = [], set()
    for p in pts:                                            # 先把每个孔的定位点都找到，再动手
        h = find_hole(m, p, holes)
        if id(h) in seen:
            raise SwError(f"at 里有重复的孔：{p}", "INVALID_RECIPE", "")
        seen.add(id(h))
        mv = op.get("move") or (v_sub(op["to"], h["foot"]) if "to" in op else None)
        if mv is not None:
            along = v_dot(mv, h["axis"])
            if "move" in op and abs(along) > 1e-6:
                raise SwError(f"move 里有沿孔轴线方向的分量 {along:g}，孔只能在它所在的面上挪", "INVALID_RECIPE", "改深度用 edit_feature")
            mv = v_sub(mv, v_scale(h["axis"], along))
        steps = h["steps"]
        if "diameter" in op:
            ds = sorted({round(2 * s["r"], 4) for s in steps})
            if len(ds) > 1 and "old_diameter" not in op:
                raise SwError(f"这个孔有几段直径 {ds}，不知道改哪一段", "NEED_PARAMS", "加 old_diameter 写明改哪一段")
            old_d = float(op.get("old_diameter", ds[0]))
            if not any(abs(old_d - d) < 1e-3 for d in ds):
                raise SwError(f"这个孔没有 Φ{old_d:g} 的一段，只有 {ds}", "INVALID_RECIPE", "")
        anchors = {}
        for s in steps:
            if not s["feature"]:
                raise SwError(f"{p} 处的孔查不到是哪个特征做的", "NOT_EDITABLE", "它可能是导入的外形；可以补一个更大的孔，或在 SolidWorks 里移动面")
            use = mv is not None or abs(2 * s["r"] - old_d) < 1e-3
            if use and not (feature_family(f := find_feature(m, s["feature"])) == "hole_wizard" and any(a[3] == s["feature"] for a in anchors.values())):
                sk, pid, wiz = _hole_anchor(self, f, h["foot"], h["axis"], s["r"])
                if wiz and "diameter" in op:
                    raise SwError(f"{s['feature']} 是标准孔，直径由规格决定", "NOT_EDITABLE", f"用 edit_feature 改 {s['feature']} 的 size，例如 {{\"size\":\"M8\"}}", settings=feature_settings(f))
                anchors[(sk, pid, round(s["r"], 4))] = (sk, pid, s["r"], s["feature"])
        jobs.append({"hole": h, "mv": mv, "anchors": list(anchors.values())})
    undo = []

    def fail(e):
        for fn in reversed(undo):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
        self.sess.rebuild(m)
        e.extra["setting_restored"] = abs(_solid_state(m)[0] - v0) <= max(1e-3, v0 * 1e-7)
        raise e
    try:
        todo = {}
        for j in jobs:
            for sk, pid, r, feat in j["anchors"] if j["mv"] is not None else ():
                v = _SketchView(self, sk)
                a, b = v.local(j["hole"]["foot"]), v.local([x + y for x, y in zip(j["hole"]["foot"], j["mv"])])
                p = v.pts[pid]
                todo[(sk, pid)] = (p[0] + b[0] - a[0], p[1] + b[1] - a[1], p)
        for (sk, pid), (x, y, p) in todo.items():
            mover = _HoleMover(self, sk, pid, [i for s, i in todo if s == sk])
            if mover.at((x, y)):                             # 前面的尺寸已经把它带到位了
                continue
            undo.append(lambda q=mover, p=p: (q.undo(), None if q.at(p) else q.drag(p)))
            if mover.drag((x, y)):
                if mover.dragged:
                    self.warnings.append(f"草图 {sk} 里还有 {mover.dragged} 个圆或点跟着移动了（有对称、相等等约束），请看图确认")
                continue
            if not mover.at(p):
                mover.drag(p)
            if not mover.by_dims((x, y)):
                raise SwError(f"草图 {sk} 里的尺寸和约束把这个孔定住了，没有找到能单独挪它的尺寸", "SKETCH_LOCKED",
                              "看 dims 里哪个尺寸定位这个孔，用 set_dimensions 改；或用 sketch_edit 调整", dims=feature_dims(find_feature(m, sk)))
        off = [sk for (sk, pid), (x, y, _) in todo.items() if not _HoleMover(self, sk, pid, ()).at((x, y))]
        if off:
            raise SwError(f"几个孔互相牵连，没有全部到位（草图 {sorted(set(off))}）", "SKETCH_LOCKED", "分几次挪，或用 set_dimensions 改尺寸")
        if "diameter" in op:
            done = set()
            for j in jobs:
                for sk, pid, r, feat in j["anchors"]:
                    if abs(2 * r - float(op.get("old_diameter", 2 * r))) > 1e-3 or (sk, pid) in done:
                        continue
                    done.add((sk, pid))
                    if abs(_SketchView(self, sk).circles[pid][2] / MM - op["diameter"] / 2) > 1e-5:      # 相等约束可能已经带着改了
                        undo.append(_resize_circle(self, sk, pid, r, op["diameter"] / 2))
        self.sess.rebuild(m)
        err = _new_errors_text(m, errs)
        if err:
            raise SwError(f"改孔以后出现错误：{err}", "FEATURE_FAILED", "后面的特征依赖这个孔原来的位置或大小")
        after, rows = read_holes(m), []
        for j in jobs:
            h, target = j["hole"], j["hole"]["at"] if j["mv"] is None else [a + b for a, b in zip(j["hole"]["at"], j["mv"])]
            try:
                n = find_hole(m, target, after)
            except SwError as e:
                raise SwError(f"孔应该在 {[round(v, 3) for v in target]}，但那里没有完整的孔：超出了零件，或者没有切到材料", "HOLE_POSITION", "检查移动的距离和方向") from e
            if "diameter" in op and not any(abs(2 * s["r"] - op["diameter"]) < 1e-3 for s in n["steps"]):
                raise SwError(f"孔径没有变成 {op['diameter']:g}", "FEATURE_FAILED", "")
            if not op.get("allow_edge") and min(s["cover"] for s in n["steps"]) < min(0.98, min(s["cover"] for s in h["steps"]) - 0.005):
                raise SwError(f"{[round(v, 3) for v in target]} 的孔壁不完整：超出了边缘，或者和别的孔、槽重叠", "HOLE_POSITION", "换个位置或直径；确实要这样就加 \"allow_edge\": true")
            rows.append({"old": hole_public(h), "new": hole_public(n)})
    except SwError as e:
        fail(e)
    except Exception as e:  # noqa: BLE001
        fail(SwError(f"改孔时出错：{err_text(e)}", "COM_ERROR", ""))
    v1, n1 = _solid_state(m)
    if n1 != n0:
        self.warnings.append(f"改孔后实体从 {n0} 个变成 {n1} 个，请看图确认")
    if "diameter" in op and any(feature_family(f) == "cosmetic_thread" for f in user_features(m)):
        self.warnings.append("零件里有装饰螺纹线：改了孔径不会自动改螺纹规格，请核对螺纹标注")
    self.ctx.in_sync = False
    moved = sum(1 for h in holes if id(h) not in seen and not any(v_len(v_sub(h["at"], x["at"])) < 1e-3 for x in after))
    if moved:
        self.warnings.append(f"另外有 {moved} 个孔的位置也变了（阵列、镜像会跟着原来的孔走），请确认")
    note_change(self, feature="、".join(dict.fromkeys(a[3] for j in jobs for a in j["anchors"])), type="孔", changed=rows, volume_change_mm3=round(v1 - v0, 3))
    self.log(f"改孔 {len(jobs)} 个：" + "；".join(f"{r['old']['at']} Φ{r['old']['diameter']:g} → {r['new']['at']} Φ{r['new']['diameter']:g}" for r in rows[:6]))
