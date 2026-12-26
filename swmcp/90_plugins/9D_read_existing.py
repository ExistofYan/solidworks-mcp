# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.13] 看懂现有零件：每个特征的设置（拉到哪、方向、孔规格、阵列数量），以及零件上所有孔的位置和大小
# 只读，不改模型。inspect_model 的 what 里多了两段：settings（特征设置）、holes（孔清单）。修改在 9E_edit_existing.py。
# ---- 以上为模块说明 ----

END_NAMES = {0: "blind", 1: "through_all", 2: "through_next", 3: "up_to_vertex", 4: "up_to_surface", 5: "offset_from_surface", 6: "midplane", 7: "up_to_body",
             9: "through_all_both", 10: "up_to_selection", 11: "up_to_next"}
# SolidWorks 特征类型 → 本服务的分类；不在表里的只读尺寸
FEATURE_FAMILY = {"Boss": "extrude", "BossThin": "extrude", "Extrusion": "extrude", "Cut": "cut", "CutThin": "cut", "ICE": "cut", "Revolution": "revolve", "RevolutionThin": "revolve",
                  "RevCut": "revolve_cut", "RevCutThin": "revolve_cut", "Fillet": "fillet", "VarFillet": "var_fillet", "Chamfer": "chamfer", "Shell": "shell", "HoleWzd": "hole_wizard",
                  "LPattern": "linear_pattern", "CirPattern": "circular_pattern", "MirrorPattern": "mirror", "CosmeticThread": "cosmetic_thread"}
FAMILY_CN = {"extrude": "拉伸", "cut": "切除", "revolve": "旋转", "revolve_cut": "旋转切除", "fillet": "圆角", "var_fillet": "变半径圆角", "chamfer": "倒角", "shell": "抽壳",
             "hole_wizard": "异形孔", "linear_pattern": "线性阵列", "circular_pattern": "圆周阵列", "mirror": "镜像", "cosmetic_thread": "装饰螺纹线"}
IMPORTED_TYPES = ("Imported", "MBimport", "BaseBody")
STANDARD_NAMES = {v: k for k, v in HOLE_STANDARDS.items()}
FASTENER_KINDS = {(HOLE_STANDARDS[s], n): k for s, d in HOLE_FASTENERS.items() for k, n in d.items()}


def data_get(d, name, *args):
    """读特征定义里的一个值；这种特征没有这一项时返回 None。"""
    try:
        return call(d, name, *args) if args or name.startswith("Get") else prop(d, name)
    except Exception:  # noqa: BLE001
        return None


def _len(d, name, *args):
    v = data_get(d, name, *args)
    return round(float(v) / MM, 6) if _num(v) else None


def _ang(d, name, *args):
    v = data_get(d, name, *args)
    return round(float(v) / DEG, 6) if _num(v) else None


def _set_extrude(d, cut: bool) -> dict:
    r = {}
    both = bool(data_get(d, "BothDirections"))
    for fw, sfx in ((True, ""), (False, "2")):
        if not fw and not both:
            break
        e = data_get(d, "GetEndCondition", fw)
        r["end" + sfx] = END_NAMES.get(e, f"type_{e}")
        if e in (0, 5, 6):
            r["depth" + sfx] = _len(d, "GetDepth", fw)
        if data_get(d, "GetDraftWhileExtruding", fw):
            r["draft" + sfx], r["draft_outward" + sfx] = _ang(d, "GetDraftAngle", fw), bool(data_get(d, "GetDraftOutward", fw))
    r["reverse"] = bool(data_get(d, "ReverseDirection"))
    frm = data_get(d, "FromType")
    if frm == 3:
        r["start_offset"] = _len(d, "FromOffsetDistance")
    elif frm in (1, 2):
        r["start"] = "从选定的面或点开始"
    if cut and data_get(d, "FlipSideToCut"):
        r["flip_side"] = True
    if not cut and data_get(d, "Merge") is False:
        r["merge"] = False
    return r


def _set_revolve(d) -> dict:
    r = {"angle": _ang(d, "GetRevolutionAngle", True), "reverse": bool(data_get(d, "ReverseDirection"))}
    a2 = _ang(d, "GetRevolutionAngle", False)
    if a2:
        r["angle2"] = a2
    return r


def _set_fillet(d) -> dict:
    return {"radius": _len(d, "DefaultRadius"), "edges": data_get(d, "GetEdgeCount"), "tangent": bool(data_get(d, "PropagateToTangentFaces")),
            **({"multiple_radius": True} if data_get(d, "IsMultipleRadius") else {}), **({"type": "面圆角或完整圆角"} if data_get(d, "Type") else {})}


def _set_chamfer(d) -> dict:
    t = data_get(d, "Type")
    r = {"distance": _len(d, "GetEdgeChamferDistance", 0), "edges": data_get(d, "GetEdgeCount")}
    if t == 1:
        r["angle"] = _ang(d, "EdgeChamferAngle")
    elif t == 2 and not data_get(d, "EqualDistance"):
        r["distance2"] = _len(d, "GetEdgeChamferDistance", 1)
    elif t == 3:
        r["type"] = "顶点倒角"
    return r


HOLE_DEPTHS = ("Depth", "HoleDepth", "TapDrillDepth", "ThruHoleDepth", "ThruTapDrillDepth")
_HOLE_EXTRA = (("CounterBoreDiameter", "counterbore_diameter"), ("CounterBoreDepth", "counterbore_depth"), ("CounterSinkDiameter", "countersink_diameter"), ("ThreadDepth", "thread_depth"))


def _set_hole(d) -> dict:
    std, fast = data_get(d, "Standard2"), data_get(d, "FastenerType2")
    kind = FASTENER_KINDS.get((std, fast))
    r = {"kind": kind or f"类型 {fast}", "standard": STANDARD_NAMES.get(std, std), "size": str(data_get(d, "FastenerSize") or "") or None}
    e = data_get(d, "EndCondition")
    r["end"] = END_NAMES.get(e, f"type_{e}")
    if e == 0:
        r["depth"] = _len(d, "Depth")
    dia = next((v for n in ("HoleDiameter", "TapDrillDiameter", "ThruHoleDiameter", "Diameter") if (v := _len(d, n)) and v > 0), None)
    if dia:
        r["hole_diameter"] = dia
    for n, k in _HOLE_EXTRA:
        if k.startswith("counterbore") and kind not in (None, "counterbore") or k.startswith("countersink") and kind not in (None, "countersink") or k == "thread_depth" and kind != "tapped":
            continue
        v = _len(d, n)
        if v and v > 0:
            r[k] = v
    n = data_get(d, "GetSketchPointCount")
    if _num(n):
        r["count"] = int(n)
    return r


def _seed_names(d) -> list:
    return [fname(x) for x in (data_get(d, "PatternFeatureArray") or ())]


def _set_lpattern(d) -> dict:
    r = {"count": data_get(d, "D1TotalInstances"), "spacing": _len(d, "D1Spacing"), "reverse": bool(data_get(d, "D1ReverseDirection"))}
    n2 = data_get(d, "D2TotalInstances")
    if _num(n2) and n2 > 1:
        r.update(count2=n2, spacing2=_len(d, "D2Spacing"), reverse2=bool(data_get(d, "D2ReverseDirection")))
    return {**r, **_pattern_common(d)}


def _set_cpattern(d) -> dict:
    eq = bool(data_get(d, "EqualSpacing"))
    return {"count": data_get(d, "TotalInstances"), "angle": _ang(d, "Spacing"), "equal": eq, "angle_means": "总角度" if eq else "相邻两个的夹角",
            "reverse": bool(data_get(d, "ReverseDirection")), **_pattern_common(d)}


def _pattern_common(d) -> dict:
    n, s = data_get(d, "GetSkippedItemCount"), _seed_names(d)
    return {**({"skipped": int(n)} if _num(n) and n else {}), **({"features": s} if s else {})}


_SETTING_READERS = {"extrude": lambda d: _set_extrude(d, False), "cut": lambda d: _set_extrude(d, True), "revolve": _set_revolve, "revolve_cut": _set_revolve, "fillet": _set_fillet,
                    "chamfer": _set_chamfer, "shell": lambda d: {"thickness": _len(d, "Thickness"), "faces_removed": data_get(d, "FacesRemovedCount")}, "hole_wizard": _set_hole,
                    "linear_pattern": _set_lpattern, "circular_pattern": _set_cpattern, "mirror": lambda d: {"features": _seed_names(d)},
                    "cosmetic_thread": lambda d: {"diameter": _len(d, "Diameter"), "size": str(data_get(d, "Size") or "") or None, "depth": _len(d, "BlindDepth")}}


def feature_family(f) -> str | None:
    return FEATURE_FAMILY.get(str(call(f, "GetTypeName2")))


def feature_settings(f) -> dict | None:
    """一个特征的设置。没有对应读法或读不到定义时返回 None。"""
    rd = _SETTING_READERS.get(feature_family(f))
    d = try_call(f, "GetDefinition") if rd else None
    return {k: v for k, v in rd(d).items() if v is not None} if d is not None else None


def feature_dims(f) -> dict:
    """特征自己的尺寸和它的草图尺寸：{D1@切除-拉伸1: 10, …}；从动尺寸不列。"""
    out = {}
    for o in [f, *sub_features(f)]:
        d, n = try_call(o, "GetFirstDisplayDimension"), 0
        while d is not None and n < 300:
            n += 1
            r = dim_record(d, fname(o))
            if r and data_get(r["_dim"], "DrivenState") != 1:
                out["@".join(r["name"].split("@")[:2])] = r["value"]
            d = try_call(o, "GetNextDisplayDimension", d)
    return out


def _faces_box(f) -> list | None:
    """这个特征留在零件上的面占的范围，用来分清是哪一个圆角、哪一个凸台。"""
    bs = [b for x in list(try_call(f, "GetFaces") or ())[:200] if (b := floats(try_call(x, "GetBox"))) and len(b) >= 6]
    return [round(fn(b[i] for b in bs) / MM, 3) for fn, rng in ((min, range(3)), (max, range(3, 6))) for i in rng] if bs else None


def _in_settings(self, m, ctx, t):
    rows = []
    for f in user_features(m):
        ty = str(call(f, "GetTypeName2"))
        fam = FEATURE_FAMILY.get(ty)
        r = {"name": fname(f), "type": FAMILY_CN.get(fam, ty)}
        if try_call(f, "IsSuppressed", default=False):
            r["suppressed"] = True
        s = feature_settings(f)
        if s:
            r["settings"] = s
        d = feature_dims(f)
        if d:
            r["dims"] = d
        b = _faces_box(f)
        if b:
            r["box_mm"] = b
        if _feature_error(f)[0]:
            r["error"] = FEATURE_ERRORS.get(_feature_error(f)[0], "有错误")
        if ty in IMPORTED_TYPES:
            r["note"] = "外部格式导入的外形，没有建模过程，只能在上面继续加工"
        rows.append(r)
    return rows


# ---------------- 孔清单 ----------------
def _sense_flag(faces):
    """FaceInSurfaceSense 返回 True 时是不是“面和曲面方向相反”：拿这个零件自己的平面比一次，不靠记忆。"""
    for f in faces:
        s = try_call(f, "GetSurface")
        if s is None or not try_call(s, "IsPlane", default=False):
            continue
        n, p = data_get(f, "Normal"), _surface_normal(f, s)
        n, flag = floats(n) if n else None, try_call(f, "FaceInSurfaceSense")
        if p and n and flag is not None and v_len(n[:3]) > 1e-9:
            return bool(flag) == (v_dot(p[1], n[:3]) < 0)
    return None


def _surface_normal(face, s) -> tuple | None:
    """面上靠中间的一点（m）和曲面在那里的法向。"""
    b = floats(try_call(face, "GetBox"))
    p = floats(try_call(face, "GetClosestPointOn", *[(b[i] + b[i + 3]) / 2 for i in range(3)])) if b else None
    n = floats(try_call(s, "EvaluateAtPoint", *p[:3])) if p else None
    return (p[:3], n[:3]) if n and len(n) >= 3 else None


def _is_bore(face, c, inverted) -> bool | None:
    """圆柱面的外法向指向轴线就是孔，背离轴线就是轴。"""
    s = try_call(face, "GetSurface") if inverted is not None else None
    pn = _surface_normal(face, s) if s is not None else None
    if pn is None:
        return None
    q = v_sub([v / MM for v in pn[0]], c["o"])
    rad = v_sub(q, v_scale(c["d"], v_dot(q, c["d"])))
    flag = bool(try_call(face, "FaceInSurfaceSense"))
    return v_dot(pn[1], rad) * (-1 if flag == inverted else 1) < 0


def _axial_range(face, c) -> tuple | None:
    """圆柱面沿轴线的起止位置（相对轴线上离原点最近的点，mm）。"""
    ts = [v_dot([v / MM for v in q], c["d"]) for e in (try_call(face, "GetEdges") or ()) if (r := EdgeRec(e, -1))["type"] == "circle" and (q := r["center"])]
    if len(ts) >= 2 and max(ts) - min(ts) > 1e-6:
        return min(ts), max(ts)
    b = floats(try_call(face, "GetBox"))
    if not b:
        return None
    k = dominant_axis(c["d"])
    pad = c["r"] * math.sqrt(max(0.0, 1 - c["d"][k] ** 2))
    v = sorted((x / MM - c["foot"][k]) / c["d"][k] for x in (b[k], b[k + 3]))
    return v[0] + pad / abs(c["d"][k]), v[1] - pad / abs(c["d"][k])


def read_holes(m) -> list[dict]:
    """零件上所有的圆孔。同一轴线上的几段（沉头孔、台阶孔）算一个孔。坐标是零件坐标，mm。"""
    faces = [f for b in _bodies(m) for f in (try_call(b, "GetFaces") or ())]
    inverted, segs = _sense_flag(faces), {}
    for f in faces:
        c = cylinder_info(f)
        if not c:
            continue
        k = dominant_axis(c["d"])
        if c["d"][k] < 0:
            c["d"] = [-v for v in c["d"]]
        c["foot"] = v_sub(c["o"], v_scale(c["d"], v_dot(c["o"], c["d"])))
        if not _is_bore(f, c, inverted):
            continue
        rng = _axial_range(f, c)
        if rng is None or rng[1] - rng[0] < 1e-6:
            continue
        key = (tuple(round(v, 4) + 0.0 for v in c["d"]), tuple(round(v, 3) + 0.0 for v in c["foot"]))
        segs.setdefault(key, []).append((c, rng, float(try_call(f, "GetArea") or 0) / MM ** 2, f))
    out = []
    for lst in segs.values():
        steps = []
        for c, rng, area, f in sorted(lst, key=lambda x: (x[0]["r"], x[1])):
            s = steps[-1] if steps else None
            if s and abs(s["r"] - c["r"]) < 1e-4 and rng[0] <= s["to"] + 1e-4:      # 一个孔壁分成几片
                s["to"], s["area"] = max(s["to"], rng[1]), s["area"] + area
                s["faces"].append(f)
            else:
                steps.append({"r": c["r"], "from": rng[0], "to": rng[1], "area": area, "faces": [f]})
        steps = [dict(s, cover=s["area"] / (2 * math.pi * s["r"] * (s["to"] - s["from"]))) for s in steps]
        steps = [s for s in steps if s["cover"] >= 0.6]      # 圆角、槽的两端只有一部分圆柱面，不算孔
        if not steps:
            continue
        c = lst[0][0]
        for s in steps:
            o = try_call(s["faces"][0], "GetFeature")
            s["feature"] = fname(o) if o is not None else None
        top = max(s["to"] for s in steps)
        out.append({"axis": c["d"], "foot": c["foot"], "at": [round(c["foot"][i] + c["d"][i] * top, 4) + 0.0 for i in range(3)], "steps": steps})
    return out


def hole_public(h) -> dict:
    k = dominant_axis(h["axis"])
    ax = "XYZ"[k] if abs(h["axis"][k]) > 0.999999 else [round(v, 5) for v in h["axis"]]
    st = sorted(h["steps"], key=lambda s: -s["to"])
    r = {"at": h["at"], "axis": ax, "diameter": round(2 * min(s["r"] for s in st), 4)}
    if len(st) > 1:
        r["steps"] = [{"diameter": round(2 * s["r"], 4), "length": round(s["to"] - s["from"], 4), "feature": s["feature"]} for s in st]
    else:
        r["length"] = round(st[0]["to"] - st[0]["from"], 4)
    r["feature"] = st[-1]["feature"]
    if any(s["cover"] < 0.98 for s in st):
        r["note"] = "孔壁不完整：和别的孔、槽相交，或切到了边缘"
    return r


def group_holes(rows: list[dict]) -> list[dict]:
    """一样的孔合成一行，列出每个的位置。"""
    out = {}
    for r in rows:
        key = json.dumps({k: v for k, v in r.items() if k != "at"}, ensure_ascii=False, sort_keys=True)
        out.setdefault(key, {**{k: v for k, v in r.items() if k != "at"}, "at": []})["at"].append(r["at"])
    return [{"count": len(r["at"]), **r} for r in out.values()]


def _in_holes(self, m, ctx, t):
    faces = [f for b in _bodies(m) for f in (try_call(b, "GetFaces") or ())]
    if any(cylinder_info(f) for f in faces) and _sense_flag(faces) is None:
        raise SwError("分不清圆柱面是孔还是轴（零件上没有平面可以对照）", "NOT_CHECKED", "用 query_geometry(kind='faces') 看圆柱面")
    return group_holes([hole_public(h) for h in read_holes(m)])


INSPECT_SECTIONS[1] += ("settings", "holes")
INSPECT_ALL += ("settings", "holes")
