# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.6 草图工具】几何约束、驱动尺寸、完全定义、偏移、剪裁、延伸、草图圆角/倒角、转换实体引用、镜像、草图阵列、构造线、文字
#
# 全部写在一个 sketch 操作里，一次提交；不写下面这些键的旧配方行为和速度不变：
#   {"op":"sketch","id":"s1","on":"Front",
#    "entities":[{"type":"rectangle","id":"R","center":[0,0],"width":80,"height":50},
#                {"type":"circle","id":"C","center":[0,0],"diameter":20},
#                {"type":"line","from":[0,-25],"to":[0,25],"construction":true},
#                {"type":"text","text":"A-01","at":[0,15],"height":5,"align":"center"}],
#    "edits":[{"do":"offset","of":["C"],"distance":3},{"do":"fillet","corner":["R[0]","R[1]"],"radius":5}],
#    "relations":[{"type":"concentric","of":["C","origin"]}],
#    "dims":[{"of":["R[0]"],"value":80,"name":"总长"},{"of":["C"],"type":"diameter","value":20}],
#    "fully_define":true}
#   {"op":"sketch_edit","sketch":"s1", "edits"/"relations"/"dims"/"fully_define": …}      给已有草图补约束和尺寸
#
# 引用写法：实体 id（没写 id 的按顺序叫 e0、e1…）；多条线的实体加序号 R[0]（矩形 0 下 1 右 2 上 3 左）；
#   点 L1.start / L1.end / C.center；原点 "origin"；{"point":[a,b]} 最近的草图点；{"near":[a,b]} 最近的草图线；{"edge":边选择器} 模型边。
#
# 接口调用顺序（约束用 RelationManager.AddRelation、剪裁按线长判断是否成功、标尺寸前关闭输入框等）参考了开源项目
# solidworks-mcp-python 2.2.0（MIT 许可，Copyright (c) 2025 ESPO Corporation），代码按本项目结构重写；许可全文见 docs\第三方许可.txt。

SKETCH_TOOL_KEYS = ("edits", "relations", "dims", "fully_define", "auto_relations")

REL_TYPES = {"horizontal": 4, "vertical": 5, "tangent": 6, "parallel": 7, "perpendicular": 8, "coincident": 9,
             "concentric": 10, "symmetric": 11, "midpoint": 12, "equal": 14, "fix": 17, "collinear": 27, "coradial": 28,
             "merge": 42}
REL_CN = {"水平": "horizontal", "竖直": "vertical", "相切": "tangent", "平行": "parallel", "垂直": "perpendicular",
          "重合": "coincident", "同心": "concentric", "对称": "symmetric", "中点": "midpoint", "相等": "equal",
          "固定": "fix", "共线": "collinear", "全等": "coradial", "合并": "merge"}
REL_COUNT = {"horizontal": (1, 2), "vertical": (1, 2), "fix": (1, 1), "symmetric": (3, 3), "tangent": (2, 2),
             "parallel": (2, 2), "perpendicular": (2, 2), "coincident": (2, 2), "concentric": (2, 2), "midpoint": (2, 2),
             "equal": (2, 2), "collinear": (2, 2), "coradial": (2, 2), "merge": (2, 2)}
DIM_TYPES = ("linear", "horizontal", "vertical", "radius", "diameter", "angle")
EDIT_KINDS = ("offset", "trim", "extend", "fillet", "chamfer", "convert", "construction", "delete", "mirror",
              "linear_pattern", "circular_pattern")
SK_STATUS = {1: "未知", 2: "欠定义", 3: "完全定义", 4: "过定义", 5: "无解", 6: "解无效", 7: "自动求解已关闭"}
_REF_RE = re.compile(r"^([^\[\].]+)(?:\[(\d+)\])?(?:\.(start|end|center|mid))?$")
_POINT_KINDS = ("start", "end", "center")


def sketch_needs_tools(op: dict) -> bool:
    return any(op.get(k) for k in SKETCH_TOOL_KEYS) or any(
        isinstance(e, dict) and (e.get("construction") or e.get("id")) for e in (op.get("entities") or []))


# ---------------- 文字实体 ----------------
@sketch_entity("text")
def _entity_text(e):
    s = e.get("text")
    if not isinstance(s, str) or not s.strip():
        raise ValueError("text 需要非空的 text 字符串")
    al = e.get("align", "left")
    if al not in ("left", "center"):
        raise ValueError("text.align 应为 left 或 center")
    font = e.get("font")
    if font is not None and not isinstance(font, str):
        raise ValueError("text.font 应为字体名")
    return [("text", _pt(e.get("at", [0, 0]), "at"), s, _posnum(e, "height") if "height" in e else 5.0, al, font,
             bool(e.get("bold", False)))]


def _draw_text(self, xf, prim):
    """InsertSketchText + 字高；居中时量出文字外形再平移（对齐参数在 SolidWorks 里不可靠）。"""
    m = self.model
    _, at, text, h, align, font, bold = prim
    x, y = xf.to_sketch(at)
    m.ClearSelection2(True)
    t = try_call(m, "InsertSketchText", x, y, 0.0, text, 0, 0, 0, 100, 100)
    m.ClearSelection2(True)
    if t is None:
        return None
    tf = try_call(t, "GetTextFormat")
    if tf is not None:
        try:
            tf.CharHeight = h * MM
            if font:
                tf.TypeFaceName = font
            if bold:
                tf.Bold = True
        except Exception as e:  # noqa: BLE001
            self.warnings.append(f"文字 {text!r} 字高/字体设置失败：{err_text(e)}")
        try_call(t, "SetTextFormat", False, tf)
    if align == "center":
        pts = []
        for ed in (try_call(t, "GetEdges2") or try_call(t, "GetEdges") or ()):
            cp = floats(try_call(ed, "GetCurveParams2"))
            for p in ((cp[:3], cp[3:6]) if cp else ()):
                q = xf._pt(p, xf.m2s)
                pts.append((q[0], q[1]))
        cur = floats(try_call(t, "GetCoordinates"))
        if pts and cur:
            cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
            cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
            try_call(t, "SetCoordinates", cur[0] + x - cx, cur[1] + y - cy, 0.0)
        else:
            self.warnings.append(f"文字 {text!r} 量不到外形，没有居中，起点在给定点")
    return t


# ---------------- 校验 ----------------
def _ref_entities(ents) -> dict:
    """引用名 → 该实体展开后的图元列表。"""
    out = {}
    for k, e in enumerate(ents or []):
        try:
            prims = expand_entity(e)
        except ValueError:
            continue            # 实体本身的错误由草图校验报告
        name = str(e.get("id") or f"e{k}") if isinstance(e, dict) else f"e{k}"
        if name in out or name == "origin":
            raise ValueError(f"草图实体 id {name!r} 重复或不可用")
        out[name] = prims
    return out


def _check_ref(r, known, label):
    if isinstance(r, dict):
        if set(r) not in ({"point"}, {"near"}, {"edge"}):
            raise ValueError(f"{label} 引用对象只能是 {{\"point\":[a,b]}}、{{\"near\":[a,b]}} 或 {{\"edge\":边选择器}}")
        if "edge" in r:
            validate_edge_spec(r["edge"], f"{label}.edge")
        else:
            _pt(next(iter(r.values())), label)
        return
    if r == "origin":
        return
    mt = _REF_RE.match(r) if isinstance(r, str) else None
    if not mt:
        raise ValueError(f"{label} 引用 {r!r} 格式不对，应为 L1、R[0]、L1.start、C.center、origin 或对象")
    if known is None:
        return
    name, i, _ = mt.groups()
    if name not in known:
        raise ValueError(f"{label} 引用了不存在的草图实体 {name!r}，可用 {sorted(known)[:20]}")
    n = len(known[name])
    if i is not None and int(i) >= n:
        raise ValueError(f"{label} {name} 只有 {n} 条线，序号应为 0~{n - 1}")
    if i is None and n > 1 and mt.group(3):
        raise ValueError(f"{label} {name} 由 {n} 条线组成，取点要写序号，如 {name}[0].start")


def _check_sketch_tools(op, known):
    def refs(lst, label, lo, hi):
        if not isinstance(lst, list) or not lo <= len(lst) <= hi:
            raise ValueError(f"{label} 需要 {lo}{'' if lo == hi else f'~{hi}'} 个引用")
        for r in lst:
            _check_ref(r, known, label)
    for k, e in enumerate(op.get("edits") or []):
        lb = f"edits[{k}]"
        if not isinstance(e, dict) or e.get("do") not in EDIT_KINDS:
            raise ValueError(f"{lb}.do 应为 {list(EDIT_KINDS)}")
        d = e["do"]
        if d == "offset":
            refs(e.get("of"), f"{lb}.of", 1, 500)
            if not _num(e.get("distance")) or e["distance"] == 0:
                raise ValueError(f"{lb}.distance 必须是非零数字（负数为反方向）")
        elif d in ("trim", "extend"):
            _pt(e.get("at"), f"{lb}.at")
        elif d in ("fillet", "chamfer"):
            if "corner" in e:
                refs(e["corner"], f"{lb}.corner", 2, 2)
            else:
                _pt(e.get("at"), f"{lb}.at（交点坐标，或用 corner:[线1,线2]）")
            _posnum(e, "radius" if d == "fillet" else "distance")
            if d == "chamfer" and "distance2" in e:
                _posnum(e, "distance2")
            if d == "chamfer" and "angle" in e and not (_num(e["angle"]) and 0 < e["angle"] < 90):
                raise ValueError(f"{lb}.angle 必须在 (0, 90)")
        elif d == "convert":
            if bool(e.get("edges")) == bool(e.get("face")):
                raise ValueError(f"{lb} 需要 edges（边选择器）或 face（面选择器）二选一")
            validate_edge_spec(e["edges"], f"{lb}.edges") if e.get("edges") else validate_face_spec(e["face"], f"{lb}.face")
        elif d == "mirror":
            refs(e.get("of"), f"{lb}.of", 1, 500)
            _check_ref(e.get("about"), known, f"{lb}.about")
        elif d == "linear_pattern":
            refs(e.get("of"), f"{lb}.of", 1, 100)
            c, s = e.get("count"), e.get("spacing")
            if not (isinstance(c, list) and len(c) == 2 and all(isinstance(v, int) and v >= 1 for v in c) and c[0] * c[1] > 1):
                raise ValueError(f"{lb}.count 应为 [列数, 行数]")
            if not (isinstance(s, list) and len(s) == 2 and all(_num(v) for v in s)):
                raise ValueError(f"{lb}.spacing 应为 [列距, 行距]")
        elif d == "circular_pattern":
            refs(e.get("of"), f"{lb}.of", 1, 100)
            _pt(e.get("center", [0, 0]), f"{lb}.center")
            if not isinstance(e.get("count"), int) or e["count"] < 2:
                raise ValueError(f"{lb}.count 必须是 ≥2 的整数")
        else:
            refs(e.get("of"), f"{lb}.of", 1, 500)
    for k, r in enumerate(op.get("relations") or []):
        lb = f"relations[{k}]"
        t = REL_CN.get(r.get("type"), r.get("type")) if isinstance(r, dict) else None
        if t not in REL_TYPES:
            raise ValueError(f"{lb}.type 应为 {sorted(REL_TYPES)}")
        refs(r.get("of"), f"{lb}.of", *REL_COUNT[t])
    names = set()
    for k, d in enumerate(op.get("dims") or []):
        lb = f"dims[{k}]"
        if not isinstance(d, dict):
            raise ValueError(f"{lb} 应为对象 {{of, value, type?, name?}}")
        t = d.get("type", "linear")
        if t not in DIM_TYPES:
            raise ValueError(f"{lb}.type 应为 {list(DIM_TYPES)}")
        refs(d.get("of"), f"{lb}.of", *((1, 1) if t in ("radius", "diameter") else (2, 2) if t == "angle" else (1, 2)))
        _posnum(d, "value")
        if d.get("name") is not None:
            if not isinstance(d["name"], str) or not d["name"].strip() or d["name"] in names or "@" in d["name"]:
                raise ValueError(f"{lb}.name 必须是不重复的名称，且不含 @")
            names.add(d["name"])


def _check_sketch(op, sketches, planes, ids):
    for k in ("edits", "relations", "dims"):
        if op.get(k) is not None and not isinstance(op[k], list):
            raise ValueError(f"{k} 应为列表")
    _check_sketch_tools(op, _ref_entities(op.get("entities")))


def _check_sketch_edit(op, sketches, planes, ids):
    if not isinstance(op.get("sketch", "last"), str):
        raise ValueError("sketch_edit.sketch 应为草图 id、特征树里的草图名，或 last")
    if not any(op.get(k) for k in SKETCH_TOOL_KEYS):
        raise ValueError(f"sketch_edit 至少要有 {list(SKETCH_TOOL_KEYS)} 之一")
    for k in ("edits", "relations", "dims"):
        if op.get(k) is not None and not isinstance(op[k], list):
            raise ValueError(f"{k} 应为列表")
    _check_sketch_tools(op, None)       # 引用在执行时按草图里的实际内容解析


OP_CHECKS["sketch"] = _check_sketch     # sketch 是内置操作，这里只补充新键的校验


# ---------------- 执行 ----------------
class _SketchSession:
    """在已打开的草图里按引用找到线和点，执行编辑、约束、尺寸。"""

    def __init__(self, builder, sk, xf, refs):
        self.b, self.m, self.sk, self.xf, self.refs = builder, builder.model, sk, xf, refs
        self.sm, self.app = self.m.SketchManager, builder.app
        self.inv = call(xf.m2s, "Inverse")

    # ---- 查找 ----
    def segs(self):
        return list(try_call(self.sk, "GetSketchSegments") or ())

    def points(self):
        return list(try_call(self.sk, "GetSketchPoints2") or ())

    def _ends(self, seg):
        out = []
        for meth in ("GetStartPoint2", "GetEndPoint2", "GetCenterPoint2"):
            p = try_call(seg, meth)
            out.append(p)
        return out                      # [起点, 终点, 圆心]，没有的为 None

    @staticmethod
    def _xy(p):
        return float(p.X), float(p.Y)

    def _nearest_seg(self, xy):
        best = None
        for s in self.segs():
            c = try_call(s, "GetCurve")
            q = self.xf._pt([xy[0], xy[1], 0.0], self.inv)
            r = floats(try_call(c, "GetClosestPointOn", *q)) if c is not None else None
            d = v_len(v_sub(r[:3], q)) if r else None
            if d is None:
                pts = [self._xy(p) for p in self._ends(s)[:2] if p is not None]
                if len(pts) < 2:
                    continue
                d = math.hypot((pts[0][0] + pts[1][0]) / 2 - xy[0], (pts[0][1] + pts[1][1]) / 2 - xy[1])
            if best is None or d < best[0]:
                best = (d, s)
        if best is None:
            raise SwError("草图里没有线", "SKETCH_FAILED")
        return best[1]

    def _nearest_point(self, xy, pts=None):
        pts = [p for p in (pts if pts is not None else self.points()) if p is not None]
        if not pts:
            raise SwError("草图里找不到点", "SKETCH_FAILED")
        return min(pts, key=lambda p: math.hypot(self._xy(p)[0] - xy[0], self._xy(p)[1] - xy[1]))

    def _origin(self):
        for f in iter_features(self.m):
            if call(f, "GetTypeName2") == "OriginProfileFeature":
                s = try_call(f, "GetSpecificFeature2")
                pts = try_call(s, "GetSketchPoints2") if s is not None else None
                if pts:
                    return pts[0]
        raise SwError("找不到零件原点", "SKETCH_FAILED")

    def get(self, ref):
        """返回 (类别, 对象列表)：seg / point / edge。"""
        if ref == "origin":
            return "point", [self._origin()]
        if isinstance(ref, dict):
            if "point" in ref:
                return "point", [self._nearest_point(self.xf.to_sketch(ref["point"]))]
            if "near" in ref:
                return "seg", [self._nearest_seg(self.xf.to_sketch(ref["near"]))]
            return "edge", [r["_obj"] for r in resolve_edges(self.m, ref["edge"])]
        name, i, pt = _REF_RE.match(ref).groups()
        items = self.refs.get(name)
        if items is None:                            # 已有草图：按 SolidWorks 里的线名找（如 直线1 / Line1）
            hit = [s for s in self.segs() if str(try_call(s, "GetName")) == name]
            if not hit:
                raise SwError(f"草图里没有 {name!r}", "INVALID_RECIPE", "用实体 id、草图里的线名，或 {\"near\":[a,b]}",
                              candidates=sorted(self.refs) + [str(try_call(s, "GetName")) for s in self.segs()][:40])
            items = [(None, hit[0])]
        if i is not None:
            items = [items[int(i)]]
        if pt is None:
            return ("point" if items[0][0] and items[0][0][0] == "point" else "seg"), [o for _, o in items]
        prim, seg = items[0]
        st, en, ce = self._ends(seg)
        if pt == "center":
            if ce is None:
                raise SwError(f"{ref} 没有圆心", "INVALID_RECIPE")
            return "point", [ce]
        if st is None or en is None:
            raise SwError(f"{ref} 没有端点", "INVALID_RECIPE")
        if prim is None:
            return "point", [st if pt == "start" else en]
        want = prim[1] if pt == "start" else prim[2]    # 圆弧的起点终点可能被 SolidWorks 对调，按坐标认
        return "point", [self._nearest_point(self.xf.to_sketch(want), [st, en])]

    def one(self, ref):
        k, objs = self.get(ref)
        if len(objs) != 1:
            raise SwError(f"{ref!r} 对应 {len(objs)} 条线，请加序号，如 {ref}[0]", "INVALID_RECIPE")
        return k, objs[0]

    def select(self, objs, append=False, mark=0):
        if not append:
            self.m.ClearSelection2(True)
        data = try_call(self.m.SelectionManager, "CreateSelectData")
        if data is not None:
            data.Mark = mark
        for o in objs:
            if not try_call(o, "Select4", True, data if data is not None else nothing()):
                raise SwError("无法选中草图对象", "SKETCH_FAILED")

    def length(self):
        return sum(float(try_call(s, "GetLength") or 0) for s in self.segs())

    # ---- 编辑 ----
    def edit(self, e):
        d, sm, m = e["do"], self.sm, self.m
        n0, l0 = len(self.segs()), self.length()
        changed = lambda: len(self.segs()) != n0 or abs(self.length() - l0) > 1e-9  # noqa: E731
        if d in ("offset", "mirror", "linear_pattern", "circular_pattern", "delete", "construction"):
            objs = [o for r in e["of"] for o in self.get(r)[1]]
        if d == "offset":
            self.select(objs)
            v = float(e["distance"]) * MM
            try_call(sm, "SketchOffset2", v, bool(e.get("both", False)), bool(e.get("chain", True)), 0, 0,
                     bool(e.get("dimension", False)))
            ok = changed()
        elif d == "construction":
            for o in objs:
                o.ConstructionGeometry = bool(e.get("on", True))
            ok = True
        elif d == "delete":
            self.select(objs)
            try_call(m.Extension, "DeleteSelection2", 0)
            ok = changed()
        elif d == "trim":
            x, y = self.xf.to_sketch(e["at"])
            self.select([self._nearest_seg((x, y))])
            try_call(sm, "SketchTrim", 0, x, y, 0.0)       # 成功也可能返回 False，看线长
            ok = changed()
        elif d == "extend":
            x, y = self.xf.to_sketch(e["at"])
            self.select([self._nearest_seg((x, y))])
            try_call(sm, "SketchExtend", x, y, 0.0)
            ok = changed()
        elif d in ("fillet", "chamfer"):
            if "corner" in e:
                a, b = (self.one(r)[1] for r in e["corner"])
                pa = [p for p in self._ends(a)[:2] if p is not None]
                pb = [p for p in self._ends(b)[:2] if p is not None]
                c = min(((p, q) for p in pa for q in pb), key=lambda t: math.dist(self._xy(t[0]), self._xy(t[1])),
                        default=None)
                if c is None or math.dist(self._xy(c[0]), self._xy(c[1])) > 1e-6:
                    raise SwError(f"{e['corner']} 没有公共角点", "SKETCH_FAILED", "两条线要首尾相接，或改用 at 给出交点")
                self.select([a, b])
            else:
                self.select([self._nearest_point(self.xf.to_sketch(e["at"]))])
            if d == "fillet":
                r = try_call(sm, "CreateFillet", float(e["radius"]) * MM, 1)
            elif "distance2" in e:
                r = try_call(sm, "CreateChamfer", 1, float(e["distance"]) * MM, float(e["distance2"]) * MM)
            elif "angle" in e:
                r = try_call(sm, "CreateChamfer", 0, float(e["distance"]) * MM, float(e["angle"]) * DEG)
            else:
                r = try_call(sm, "CreateChamfer", 2, float(e["distance"]) * MM, float(e["distance"]) * MM)
            ok = r is not None and changed()
        elif d == "convert":
            recs = resolve_edges(m, e["edges"]) if e.get("edges") else resolve_faces(m, e["face"])
            select_records(m, recs, "EDGE" if e.get("edges") else "FACE", 0, "mid" if e.get("edges") else "point")
            try_call(sm, "SketchUseEdge3", False, bool(e.get("inner_loops", True)))
            ok = changed()
        elif d == "mirror":
            kind, axis = self.one(e["about"])
            if kind != "seg":
                raise SwError("mirror.about 必须是一条线", "INVALID_RECIPE")
            axis.ConstructionGeometry = True               # 镜像轴必须是构造线
            self.select(objs, mark=1)
            self.select([axis], append=True, mark=2)
            try_call(m, "SketchMirror")
            ok = changed()
        elif d == "linear_pattern":
            (nx, ny), (sx, sy) = e["count"], [float(v) * MM for v in e["spacing"]]
            self.select(objs)
            a = float(e.get("angle", 0)) * DEG
            try_call(sm, "CreateLinearSketchStepAndRepeat", nx, ny, abs(sx), abs(sy),
                     (a + (math.pi if sx < 0 else 0)) % math.tau, (a + math.pi / 2 + (math.pi if sy < 0 else 0)) % math.tau, "", False, False, False, False, False)
            ok = len(self.segs()) >= n0 + (nx * ny - 1) * len(objs)
        else:                                               # circular_pattern
            cx, cy = self.xf.to_sketch(e.get("center", [0, 0]))
            pts = [self._xy(p) for p in self._ends(objs[0]) if p is not None]
            px, py = pts[-1] if len(pts) != 2 else ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            n, tot = int(e["count"]), float(e.get("angle", 360)) * DEG
            step = tot / n if abs(tot - 2 * math.pi) < 1e-9 else tot / (n - 1)
            self.select(objs)
            # 圆弧半径 = 图形到阵列中心的距离，圆弧角 = 从图形指向中心的方向
            try_call(sm, "CreateCircularSketchStepAndRepeat", max(math.hypot(cx - px, cy - py), MM),
                     math.atan2(cy - py, cx - px) % math.tau,          # 负角度会被 SolidWorks 拒绝
                     n, step, True, "", False, False, False)
            ok = len(self.segs()) >= n0 + (n - 1) * len(objs)
        m.ClearSelection2(True)
        if not ok:
            raise SwError(f"草图编辑 {d} 没有生效：{json.dumps(e, ensure_ascii=False)}", "SKETCH_FAILED",
                          "偏移检查距离是否过大；剪裁/延伸检查 at 是否点在要处理的线段上；圆角检查半径是否超过相邻线长")

    # ---- 约束 ----
    def relate(self, rtype, objs) -> bool:
        rm = self.sk.RelationManager
        n0 = int(try_call(rm, "GetRelationsCount", 0) or 0)
        r = try_call(rm, "AddRelation", arr_disp(objs), REL_TYPES[rtype])
        return r is not None or int(try_call(rm, "GetRelationsCount", 0) or 0) > n0

    def add_relations(self, rels):
        n = 0
        for r in rels:
            t = REL_CN.get(r["type"], r["type"])
            got = [self.get(x) for x in r["of"]]
            objs = [o for _, lst in got for o in lst]
            if t in ("horizontal", "vertical", "fix") and all(k == "seg" for k, _ in got):
                todo = [[o] for o in objs]                    # 单线约束：逐条加
            elif t in ("equal", "parallel", "collinear") and len(objs) > 2:
                todo = [[objs[0], o] for o in objs[1:]]
            else:
                if t in ("horizontal", "vertical") and len(objs) == 2:
                    todo, t2 = [objs], {"horizontal": 25, "vertical": 26}[t]     # 两点对齐
                    rm = self.sk.RelationManager
                    if try_call(rm, "AddRelation", arr_disp(objs), t2) is None:
                        raise SwError(f"约束 {r['type']} 添加失败：{r['of']}", "SKETCH_FAILED")
                    n += 1
                    continue
                todo = [objs]
            for o in todo:
                if not self.relate(t, o):
                    raise SwError(f"约束 {r['type']} 添加失败：{r['of']}", "SKETCH_FAILED",
                                  "确认对象类型适合该约束（同心要圆/圆弧/点，相切要含圆弧，对称要两个对象加一条中心线）")
                n += 1
        return n

    def merge_ends(self):
        """画线时关闭了自动捕捉，首尾相接的端点可能还是两个点：坐标相同就合并，之后加约束不会散开。"""
        seen, n = {}, 0
        for s in self.segs():
            if int(try_call(s, "GetType") or 0) not in (0, 1):
                continue
            for p in self._ends(s)[:2]:
                if p is None:
                    continue
                k = tuple(round(v * 1e7) for v in self._xy(p))
                i = str(try_call(p, "GetID"))
                q = seen.setdefault(k, (i, p))
                if q[0] != i and self.relate("merge", [q[1], p]):
                    n += 1
        return n

    def infer(self):
        """按画出来的样子补约束：水平/竖直、线弧相切、圆心在原点、等半径。加不上的跳过。"""
        n, tol = 0, 1e-7
        segs = [s for s in self.segs() if int(try_call(s, "GetType") or 0) in (0, 1)]
        lines = [s for s in segs if int(try_call(s, "GetType") or 0) == 0]
        arcs = [s for s in segs if int(try_call(s, "GetType") or 0) == 1]
        for s in lines:
            a, b = (self._xy(p) for p in self._ends(s)[:2])
            if abs(a[1] - b[1]) < tol:
                n += self.relate("horizontal", [s])
            elif abs(a[0] - b[0]) < tol:
                n += self.relate("vertical", [s])
        for c in arcs:
            st, en, ce = self._ends(c)
            if ce is None or st is None or en is None:
                continue
            cx, cy = self._xy(ce)
            for s in lines:
                ends = [self._xy(p) for p in self._ends(s)[:2]]
                for p in (self._xy(st), self._xy(en)):
                    j = next((k for k in (0, 1) if math.dist(ends[k], p) < tol), None)
                    if j is None:
                        continue
                    u = (ends[1 - j][0] - p[0], ends[1 - j][1] - p[1])
                    v = (p[0] - cx, p[1] - cy)
                    if abs(u[0] * v[0] + u[1] * v[1]) < 1e-6 * math.hypot(*u) * math.hypot(*v):
                        n += self.relate("tangent", [s, c])
        o = self.xf._pt([0.0, 0.0, 0.0], self.xf.m2s)
        rad, org = {}, None
        for c in arcs:
            ce = self._ends(c)[2]
            if ce is None:
                continue
            if math.dist(self._xy(ce), (o[0], o[1])) < tol and abs(o[2]) < tol:
                org = org or self._origin()
                n += self.relate("coincident", [ce, org])
            r = round(float(try_call(c, "GetRadius") or 0) * 1e7)
            if r in rad:
                n += self.relate("equal", [rad[r], c])
            else:
                rad[r] = c
        return n

    # ---- 尺寸 ----
    @contextmanager
    def quiet_dims(self):
        """标尺寸时不弹数值输入框、不弹“设为从动”询问；做完恢复用户原来的设置。"""
        want = {"swInputDimValOnCreate": (10, False), "swSketchAcceptNumericInput": (372, False),
                "swSketchCreateDimensionOnlyWhenEntered": (520, False), "swScaleSketchOnFirstDimension": (642, False),
                "swSketchOverdefiningDimsPromptToSetState": (100, False),
                "swSketchOverdefiningDimsSetDrivenByDefault": (101, True)}
        old = []
        for name, (num, val) in want.items():
            pid = SwConst.get(name, num)
            cur = try_call(self.app, "GetUserPreferenceToggle", pid)
            if cur is not None and bool(cur) != val:
                old.append((pid, bool(cur)))
            try_call(self.app, "SetUserPreferenceToggle", pid, val)
        try:
            yield
        finally:
            for pid, v in old:
                try_call(self.app, "SetUserPreferenceToggle", pid, v)

    def _place(self, objs, d, k):
        """尺寸文字位置：对象外形中心，朝远离草图中心的方向移开；用户给 at 就用 at。返回模型坐标。"""
        if d.get("at"):
            x, y = self.xf.to_sketch(d["at"])
        else:
            pts = [self._xy(p) for o in objs for p in (self._ends(o) if try_call(o, "GetType") is not None else [o])
                   if p is not None and hasattr(p, "X")] or [(0.0, 0.0)]
            x = sum(p[0] for p in pts) / len(pts)
            y = sum(p[1] for p in pts) / len(pts)
            every = [self._xy(p) for p in self.points()] or [(0.0, 0.0)]
            mx, my = sum(p[0] for p in every) / len(every), sum(p[1] for p in every) / len(every)
            size = max(max(p[0] for p in every) - min(p[0] for p in every),
                       max(p[1] for p in every) - min(p[1] for p in every), 5 * MM)
            off = size * (0.18 + 0.06 * (k % 4))
            t = d.get("type", "linear")
            if t == "horizontal" or (t == "linear" and len(pts) >= 2 and abs(pts[0][1] - pts[1][1]) < 1e-9):
                y += off if y >= my else -off
            elif t == "vertical" or (t == "linear" and len(pts) >= 2 and abs(pts[0][0] - pts[1][0]) < 1e-9):
                x += off if x >= mx else -off
            elif t == "angle":
                x, y = x + (mx - x) * 0.3, y + (my - y) * 0.3
            else:
                x, y = x + off, y + off
        return self.xf._pt([x, y, 0.0], self.inv)

    def dimension(self, d, k):
        t, m = d.get("type", "linear"), self.m
        objs = [self.one(r)[1] for r in d["of"]]
        x, y, z = self._place(objs, d, k)
        self.select(objs)
        meth = {"linear": "AddDimension2", "horizontal": "AddHorizontalDimension2", "vertical": "AddVerticalDimension2",
                "radius": "AddRadialDimension2", "diameter": "AddDiameterDimension2", "angle": "AddDimension2"}[t]
        dd = try_call(m, meth, x, y, z)
        if dd is None and t == "linear":
            dd = try_call(m.Extension, "AddDimension", x, y, z, 1)
        m.ClearSelection2(True)
        if dd is None or dd is False:
            raise SwError(f"尺寸标注失败：{json.dumps(d, ensure_ascii=False)}", "SKETCH_FAILED",
                          "直径/半径要选圆或圆弧，角度要选两条不平行的线；也可用 at 指定文字位置")
        dim = try_call(dd, "GetDimension2", 0) or try_call(dd, "GetDimension")
        if dim is None:
            raise SwError("尺寸已建但读不到尺寸对象", "SKETCH_FAILED")
        unit = DEG if t == "angle" else MM
        v = float(d["value"]) * unit
        if t == "angle" and abs(float(dim.SystemValue) - v) > 1e-6 and abs(math.pi - float(dim.SystemValue) - v) < 1e-6:
            v = math.pi - v                                    # 文字落在补角一侧：数值取补角，几何不变
        if getattr(dim, "DrivenState", None) == 1:
            try_call(m, "EditUndo2", 1)
            raise SwError(f"尺寸 {d.get('name') or d['of']} 多余：草图在这个方向上已经定死了", "SKETCH_FAILED",
                          "删掉这条尺寸，或去掉与它冲突的约束")
        if abs(float(dim.SystemValue) - v) > 1e-9:
            r = try_call(dim, "SetSystemValue3", v, 1, empty())
            if r is None or abs(float(dim.SystemValue) - v) > 1e-7:
                try_call(dim, "SetSystemValue2", v, 1)
            if abs(float(dim.SystemValue) - v) > 1e-7:
                try:
                    dim.SystemValue = v
                except Exception:
                    pass
            if abs(float(dim.SystemValue) - v) > 1e-7:
                raise SwError(f"尺寸改不到 {d['value']}（现在 {float(dim.SystemValue) / unit:g}）", "SKETCH_FAILED",
                              "这个值和其他约束矛盾")
        if d.get("name"):
            try:
                dim.Name = d["name"]
            except Exception as e:  # noqa: BLE001
                self.b.warnings.append(f"尺寸命名 {d['name']} 失败：{err_text(e)}")

    def status(self) -> int:
        return int(try_call(self.sk, "GetConstrainedStatus") or 1)

    def fully_define(self):
        if self.status() == 3:
            return
        org = self._origin()
        # 全部实体；关系全选 1023；尺寸用基准式，以原点为基准；位置在上方/左侧
        try_call(self.sm, "FullyDefineSketch", True, True, 1023, True, 1, org, 1, org, 1, 1)

    def run(self, op) -> dict:
        info = {}
        for e in op.get("edits") or []:
            self.edit(e)
        if any(op.get(k) for k in ("relations", "dims", "fully_define", "auto_relations")):
            self.merge_ends()
        if op.get("fully_define") or op.get("auto_relations"):
            info["auto"] = self.infer()
        nr = self.add_relations(op.get("relations") or [])
        if op.get("dims") or op.get("fully_define"):
            with self.quiet_dims():
                for k, d in enumerate(op.get("dims") or []):
                    self.dimension(d, k)
                if op.get("fully_define"):
                    self.fully_define()
        st = self.status()
        if st in (4, 5, 6):
            raise SwError(f"草图{SK_STATUS[st]}：约束或尺寸互相矛盾", "SKETCH_FAILED", "去掉多余的约束/尺寸后重试")
        if op.get("fully_define") and st != 3:
            self.b.warnings.append(f"草图 {op.get('id') or op.get('sketch')} 仍是{SK_STATUS.get(st, st)}，不影响建模，改尺寸时可能整体移动")
        self.b.log(f"草图工具：编辑 {len(op.get('edits') or [])}，约束 {nr} + 自动 {info.get('auto', 0)}，"
                   f"尺寸 {len(op.get('dims') or [])}，状态 {SK_STATUS.get(st, st)}")
        return {"status": SK_STATUS.get(st, st)}


def _entity_refs(op, drawn):
    refs: dict = {}
    for k, prim, seg in drawn:
        e = op["entities"][k]
        refs.setdefault(str(e.get("id") or f"e{k}"), []).append((prim, seg))
        if e.get("construction") and prim[0] not in ("point", "text"):
            seg.ConstructionGeometry = True
    return refs


def _sketch_tools(self, sk, xf, op, drawn) -> dict:
    refs = _entity_refs(op, drawn)
    out = {"refs": {n: [(p, str(try_call(s, "GetName") or "")) for p, s in v] for n, v in refs.items()}}
    if any(op.get(k) for k in SKETCH_TOOL_KEYS):
        out.update(_SketchSession(self, sk, xf, refs).run(op))
    return out


Builder._draw_text = _draw_text
Builder._sketch_tools = _sketch_tools


@builder_op("sketch_edit", check=_check_sketch_edit)
def _op_sketch_edit(self, op):
    m = self.model
    sid = op.get("sketch", "last")
    sid = self.ctx.last_sketch if sid == "last" else sid
    name = self.ctx.sketches.get(sid) or sid
    if not name:
        raise SwError("前面没有草图", "INVALID_RECIPE")
    select_feature(m, name)
    call(m, "EditSketch")
    sk = try_call(m, "GetActiveSketch2")
    if sk is None:
        raise SwError(f"无法编辑草图 {name}", "SKETCH_FAILED", "确认这是一个二维草图")
    try:
        xf = Xform(self.app, sk)
        segs = {str(try_call(s, "GetName")): s for s in (try_call(sk, "GetSketchSegments") or ())}
        meta = self.ctx.sketch_meta.get(sid) or {}
        refs = {}
        for n, items in (meta.get("refs") or {}).items():
            live = [(tuple(p), segs[g]) for p, g in items if g in segs]
            if len(live) == len(items):
                refs[n] = live
        res = _SketchSession(self, sk, xf, refs).run(op)
        meta.update(res)
    finally:
        try_call(m.SketchManager, "InsertSketch", True)
    self.log(f"草图 {name} 已更新：{res.get('status')}")
