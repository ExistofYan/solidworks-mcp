# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）】几何枚举与面/边选择器
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Geometry enumeration and selectors
# --------------------------------------------------------------------------
def _bodies(model):
    b = try_call(model, "GetBodies2", SW_SOLID_BODY, True)
    return list(b) if b else []


_SURF_KIND = {4001: "plane", 4002: "cylinder", 4003: "cone", 4004: "sphere", 4005: "torus",
              4006: "other", 4007: "other", 4008: "other", 4009: "other", 4010: "other"}      # swSurfaceTypes_e
_CURVE_KIND = {3001: "line", 3002: "circle", 3003: "other", 3004: "other", 3005: "other", 3006: "other",
               3008: "other"}                                                                  # swCurveTypes_e


def _surface_kind(surf) -> str:
    k = _SURF_KIND.get(try_call(surf, "Identity"))          # [V3.7 提速] 一次问清类型；问不出来再逐个试
    if k:
        return k
    for kind, m in (("plane", "IsPlane"), ("cylinder", "IsCylinder"), ("cone", "IsCone"),
                    ("sphere", "IsSphere"), ("torus", "IsTorus")):
        if try_call(surf, m, default=False):
            return kind
    return "other"


class _Rec(dict):
    """Lazy geometry record: properties are computed via COM on first access (V2 speed-up)."""

    def __missing__(self, key):
        val = self._calc(key)
        self[key] = val
        return val


class FaceRec(_Rec):
    def __init__(self, obj, index):
        super().__init__(index=index, _obj=obj)

    def _calc(self, key):
        f = dict.__getitem__(self, "_obj")
        if key == "surf":
            return try_call(f, "GetSurface")
        if key == "type":
            s = self["surf"]
            return _surface_kind(s) if s is not None else "other"
        if key == "box":
            return floats(try_call(f, "GetBox")) or [0.0] * 6
        if key == "point":
            b = self["box"]
            c = [(b[i] + b[i + 3]) / 2 for i in range(3)]
            p = try_call(f, "GetClosestPointOn", c[0], c[1], c[2])
            return floats(p)[:3] if p else c
        if key == "normal":
            try:
                n = floats(prop(f, "Normal"))
                return v_norm(n[:3]) if n and v_len(n[:3]) > 1e-9 else None
            except Exception:
                return None
        if key == "radius":
            if self["type"] != "cylinder":
                return None
            try:
                return float(floats(prop(self["surf"], "CylinderParams"))[6])
            except Exception:
                return None
        if key == "area":
            return float(try_call(f, "GetArea", default=0.0) or 0.0)
        raise KeyError(key)


def face_records(model) -> list:
    recs = []
    for body in _bodies(model):
        for f in (try_call(body, "GetFaces") or ()):
            recs.append(FaceRec(f, len(recs)))
    return recs


def face_public(r) -> dict:
    return {"index": r["index"], "type": r["type"],
            "normal": [round(x, 4) for x in r["normal"]] if r["normal"] else None,
            "point_mm": [round(x / MM, 3) for x in r["point"]],
            "area_mm2": round(r["area"] / MM / MM, 3),
            "radius_mm": round(r["radius"] / MM, 4) if r["radius"] else None}


def edge_mid(e, cp=None, curve=None):
    cp = cp or floats(try_call(e, "GetCurveParams2"))
    curve = curve if curve is not None else try_call(e, "GetCurve")
    s = cp[0:3] if cp else None
    en = cp[3:6] if cp else None
    mid = None
    if cp and curve is not None and len(cp) >= 8:
        ev = try_call(curve, "Evaluate2", (cp[6] + cp[7]) / 2.0, 0)
        if ev:
            mid = floats(ev)[:3]
    if mid is None and s and en:
        mid = [(a + b) / 2 for a, b in zip(s, en)]
        cl = try_call(e, "GetClosestPointOn", *mid)
        if cl:
            mid = floats(cl)[:3]
    return mid or [0.0, 0.0, 0.0], s, en, curve


def _ekey(p):
    return tuple(int(round(v * 1e6)) for v in p)


class EdgeRec(_Rec):
    def __init__(self, obj, index):
        super().__init__(index=index, _obj=obj)

    def _calc(self, key):
        e = dict.__getitem__(self, "_obj")
        # [V3.7 提速] 曲线、端点、中点分开取：按“圆 + 半径”筛边时不必再算每条边的中点
        if key == "curve":
            return try_call(e, "GetCurve")
        if key == "cp":
            return floats(try_call(e, "GetCurveParams2"))
        if key in ("s", "en"):
            cp = self["cp"]
            self.update(s=cp[0:3] if cp else None, en=cp[3:6] if cp else None)
            return dict.__getitem__(self, key)
        if key == "mid":
            return edge_mid(e, self["cp"], self["curve"])[0]
        if key == "center":                                  # 圆边的圆心（m）
            if self["type"] != "circle":
                return None
            try:
                return floats(prop(self["curve"], "CircleParams"))[:3]
            except Exception:
                return None
        if key == "type":
            c = self["curve"]
            k = _CURVE_KIND.get(try_call(c, "Identity")) if c is not None else None
            if k:
                return k
            if c is not None and try_call(c, "IsLine", default=False):
                return "line"
            if c is not None and try_call(c, "IsCircle", default=False):
                return "circle"
            return "other"
        if key == "radius":
            if self["type"] != "circle":
                return None
            try:
                return float(floats(prop(self["curve"], "CircleParams"))[6])
            except Exception:
                return None
        if key in ("dir", "length"):
            s, en = self["s"], self["en"]
            if self["type"] == "line" and s and en and v_len(v_sub(en, s)) > 1e-12:
                self.update(dir=v_norm(v_sub(en, s)), length=v_len(v_sub(en, s)))
            else:
                self.update(dir=None, length=None)
            return dict.__getitem__(self, key)
        if key == "key":
            return _ekey(self["mid"])
        raise KeyError(key)


def edge_records(model) -> list:
    recs = []
    for body in _bodies(model):
        for e in (try_call(body, "GetEdges") or ()):
            recs.append(EdgeRec(e, len(recs)))
    return recs


def edge_public(r) -> dict:
    return {"index": r["index"], "type": r["type"], "mid_mm": [round(x / MM, 3) for x in r["mid"]],
            "radius_mm": round(r["radius"] / MM, 4) if r["radius"] else None,
            "length_mm": round(r["length"] / MM, 3) if r["length"] else None,
            "direction": [round(x, 4) for x in r["dir"]] if r["dir"] else None}


def _empty_selector(kind, spec, recs, pub):
    return SwError(f"{kind}选择器没有匹配到任何{kind}：{json.dumps(spec, ensure_ascii=False)}", "SELECTOR_EMPTY",
                   f"用 query_geometry(kind='{'faces' if kind == '面' else 'edges'}') 查看候选，或改用 near / index",
                   candidates=[pub(r) for r in recs[:40]])


def resolve_faces(model, spec, recs=None) -> list[dict]:
    recs = recs if recs is not None else face_records(model)
    if isinstance(spec, list):
        out, seen = [], set()
        for s in spec:
            for r in resolve_faces(model, s, recs):
                if r["index"] not in seen:
                    seen.add(r["index"])
                    out.append(r)
        return out
    if isinstance(spec, str):
        key = spec.strip()
        ax = FACE_ALIASES.get(key.lower()) or FACE_ALIASES.get(key)
        if not ax:
            raise SwError(f"无法识别的面 {spec!r}", "INVALID_RECIPE")
        spec = {"normal": ax}
    sel = list(recs)
    if "index" in spec:
        idx = set(spec["index"] if isinstance(spec["index"], list) else [spec["index"]])
        sel = [r for r in sel if r["index"] in idx]
    if "type" in spec:
        sel = [r for r in sel if r["type"] == spec["type"]]
    n = parse_axis(spec["normal"]) if "normal" in spec else None
    if n:
        sel = [r for r in sel if r["normal"] and v_dot(r["normal"], n) > 0.999]
        sel = [r for r in sel if r["type"] == "plane"]
    if "radius" in spec:
        sel = [r for r in sel if r["radius"] and abs(r["radius"] / MM - float(spec["radius"])) < 0.01]
    if "near" in spec and sel:
        p = [v * MM for v in spec["near"]]

        def dist(r):
            q = try_call(r["_obj"], "GetClosestPointOn", *p)
            return v_len(v_sub(floats(q)[:3], p)) if q else v_len(v_sub(r["point"], p))
        sel = [min(sel, key=dist)]
    pick = spec.get("pick", "extreme" if n else "all")
    if sel and pick == "extreme" and n:
        top = max(v_dot(r["point"], n) for r in sel)
        sel = [r for r in sel if v_dot(r["point"], n) >= top - TOL]
    elif sel and pick == "largest":
        sel = [max(sel, key=lambda r: r["area"])]
    elif sel and pick == "smallest":
        sel = [min(sel, key=lambda r: r["area"])]
    if not sel:
        raise _empty_selector("面", spec, recs, face_public)
    return sel


def resolve_edges(model, spec) -> list[dict]:
    recs = edge_records(model)
    if not recs:
        raise SwError("模型中没有边（还没有实体）", "SELECTOR_EMPTY", "先建立实体再倒角/圆角")
    return _filter_edges(model, spec, recs)


def _filter_edges(model, spec, recs):
    if spec == "all":
        return list(recs)
    if isinstance(spec, list):
        out, seen = [], set()
        for s in spec:
            for r in _filter_edges(model, s, recs):
                if r["key"] not in seen:
                    seen.add(r["key"])
                    out.append(r)
        return out
    idx = None
    if "index" in spec:
        idx = set(spec["index"] if isinstance(spec["index"], list) else [spec["index"]])
    if "of_face" in spec:
        # V2 speed-up: take candidates straight from the faces' own edges, not every edge in the model
        sel, seen = [], set()
        faces = resolve_faces(model, spec["of_face"])
        for fr in faces:
            for e in (try_call(fr["_obj"], "GetEdges") or ()):
                r = EdgeRec(e, -1)
                if len(faces) == 1:          # edges of a single face are unique, no dedupe needed
                    sel.append(r)
                elif r["key"] not in seen:   # edges shared by several faces: dedupe
                    seen.add(r["key"])
                    sel.append(r)
        if idx is not None:
            keys = {r["key"] for r in recs if r["index"] in idx}
            sel = [r for r in sel if r["key"] in keys]
    else:
        sel = [r for r in recs if idx is None or r["index"] in idx]
    if "type" in spec:
        sel = [r for r in sel if r["type"] == spec["type"]]
    if "radius" in spec:
        sel = [r for r in sel if r["radius"] and abs(r["radius"] / MM - float(spec["radius"])) < 0.01]
    if "parallel" in spec:
        ax = parse_axis(spec["parallel"])
        sel = [r for r in sel if r["dir"] and abs(v_dot(r["dir"], ax)) > 0.999]
    if "near" in spec and sel:
        p = [v * MM for v in spec["near"]]
        sel = [min(sel, key=lambda r: v_len(v_sub(r["mid"], p)))]
    if not sel:
        raise _empty_selector("边", spec, recs, edge_public)
    return sel


def select_records(model, recs: list, kind: str, mark: int = 0, point_key: str = "point", append: bool = False):
    """Select faces/edges. Three-step fallback: MultiSelect2 -> Select4 -> SelectByID2 by coordinates."""
    if not append:
        model.ClearSelection2(True)
    selmgr = model.SelectionManager
    data = try_call(selmgr, "CreateSelectData")
    if data is not None:
        try:
            data.Mark = mark
        except Exception:
            data = None
    count = lambda: int(try_call(selmgr, "GetSelectedObjectCount2", -1, default=0) or 0)  # noqa: E731
    before = count()
    try:
        call(model.Extension, "MultiSelect2", arr_disp([r["_obj"] for r in recs]), True,
             data if data is not None else nothing())
        if count() - before >= len(recs):
            return
    except Exception:
        pass
    if not append:
        model.ClearSelection2(True)
    for r in recs:
        ok = False
        if data is not None:
            ok = bool(try_call(r["_obj"], "Select4", True, data, default=False))
        if not ok:
            p = r[point_key]
            ok = bool(try_call(model.Extension, "SelectByID2", "", kind, p[0], p[1], p[2], True, mark,
                               nothing(), 0, default=False))
        if not ok:
            raise SwError(f"无法选中{kind} #{r['index']}", "COM_ERROR", "可尝试改用 near 选择器")
