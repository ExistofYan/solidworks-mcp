# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.9 建模扩展】三维草图、按圆柱面/边/两点建轴、中间面、双向和薄壁旋转、不对称倒角、带引导线的放样、圆形截面扫描、SolidWorks 自带螺纹（试用）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
# 旧写法一个都不变：没有用到新参数时，直接交给原来的函数。每个新做法建完都要读回来核对，核对不了的写进 warnings，不当作成功的证据。

_REVOLVE_EXT = ("thin", "angle2", "midplane", "axis")
_base_revolve, _base_chamfer = Builder.op_revolve, Builder.op_chamfer
_base_loft, _base_sweep = Builder.op_loft, Builder.op_sweep
_base_axis = _op_axis


def _near(a, b, tol):
    return abs(a - b) <= tol


def _sel_ref(self, ref, append, mark):
    """按 id 选中前面的草图、曲线、轴。"""
    if not call(self._feature_by_id(ref), "Select2", append, mark):
        raise SwError(f"无法选中 {ref}", "FEATURE_FAILED")


# ---------------- 三维草图 ----------------
def polyline_path(points, radius=0.0) -> list:
    """折线加圆角后的图元（mm）：("line", 起, 终) 和 ("arc", 起, 终, 弧上中点)。拐角放不下圆角时报错。"""
    pts = [list(map(float, p)) for p in points]
    n = len(pts)
    cut = [0.0] * n
    arcs: dict = {}
    for i in range(1, n - 1):
        u, v = v_norm(v_sub(pts[i - 1], pts[i])), v_norm(v_sub(pts[i + 1], pts[i]))
        c = max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v))))
        inner = math.acos(c)                                # 两段之间的夹角，180° 为直线
        if inner < 1e-3:
            raise ValueError(f"points[{i}] 处路径折返，两段重叠")
        if not radius or math.pi - inner < 1e-6:
            continue
        t = radius / math.tan(inner / 2)
        bis = v_norm([a + b for a, b in zip(u, v)])
        h = radius / math.sin(inner / 2)
        ctr = [p + h * b for p, b in zip(pts[i], bis)]
        cut[i] = t
        arcs[i] = ([p + t * a for p, a in zip(pts[i], u)], [p + t * a for p, a in zip(pts[i], v)], [q - radius * b for q, b in zip(ctr, bis)])
    out = []
    for i in range(n - 1):
        need, have = cut[i] + cut[i + 1], math.dist(pts[i], pts[i + 1])
        if need > have + 1e-6:
            raise ValueError(f"points[{i}] 到 points[{i + 1}] 只有 {have:.3f} mm，放不下 R{radius:g} 的圆角（需要 {need:.3f}）")
        a = arcs[i][1] if i in arcs else pts[i]
        b = arcs[i + 1][0] if i + 1 in arcs else pts[i + 1]
        if math.dist(a, b) > 1e-6:
            out.append(("line", a, b))
        if i + 1 in arcs:
            s, e, mid = arcs[i + 1]
            out.append(("arc", s, e, mid))
    return out


def path_length(prims) -> float:
    tot = 0.0
    for p in prims:
        if p[0] == "line":
            tot += math.dist(p[1], p[2])
        else:                                               # 弧长由起点、终点、中点求出
            s, e, mid = p[1:]
            half, c = math.dist(s, mid), math.dist(s, e)
            sag = math.sqrt(max(half * half - c * c / 4, 0.0))
            r = (c * c / 4 + sag * sag) / (2 * sag)
            tot += 4 * r * math.asin(min(1.0, half / (2 * r)))
    return tot


def _check_sketch3d(op, sketches, planes, ids):
    if not op.get("id"):
        raise ValueError("sketch3d 需要 id")
    pts = op.get("points")
    if not isinstance(pts, list) or len(pts) < 2:
        raise ValueError("sketch3d.points 至少要两个点 [x,y,z]（模型坐标，mm）")
    for i, p in enumerate(pts):
        if len(_pt(p, f"points[{i}]")) != 3:
            raise ValueError(f"points[{i}] 要写 [x,y,z]")
        if i and math.dist(p, pts[i - 1]) < 1e-6:
            raise ValueError(f"points[{i}] 和前一个点重合")
    curve = op.get("curve", "polyline")
    if curve not in ("polyline", "spline"):
        raise ValueError("sketch3d.curve 应为 polyline（折线，可加圆角 radius）或 spline（过点样条）")
    if "radius" in op:
        if curve == "spline":
            raise ValueError("样条不用 radius；折线拐角才用")
        _posnum(op, "radius")
    if curve == "polyline":
        polyline_path(pts, float(op.get("radius", 0)))


def _feature_sketch(f):
    return try_call(f, "GetSpecificFeature2")


def _real_segments(sk) -> list:
    return [s for s in (try_call(sk, "GetSketchSegments") or ()) if not getattr(s, "ConstructionGeometry", False)]


@builder_op("sketch3d", check=_check_sketch3d)
def _op_sketch3d(self, op):
    """三维草图：折线（可倒圆角）或过点样条，用作扫描路径、引导线。画完读回总长核对。"""
    m, sm = self.model, self.model.SketchManager
    pts, R, spline = op["points"], float(op.get("radius", 0)), op.get("curve") == "spline"
    prims = [] if spline else polyline_path(pts, R)
    want = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) if spline else path_length(prims)
    errs = []

    def draw(to_db):
        n0 = feature_count(m)
        m.ClearSelection2(True)
        call(sm, "Insert3DSketch", True)
        if try_call(m, "GetActiveSketch2") is None:
            raise SwError("进入三维草图失败", "SKETCH_FAILED")
        try:
            sm.AddToDB = to_db
            if spline:
                segs = [call(sm, "CreateSpline2", arr_r8([v * MM for p in pts for v in p]), False)]
            else:
                segs = []
                for p in prims:
                    a = [v * MM for q in p[1:] for v in q]
                    segs.append(call(sm, "CreateLine" if p[0] == "line" else "Create3PointArc", *a))
        finally:
            sm.AddToDB = False
            call(sm, "Insert3DSketch", True)
            m.ClearSelection2(True)
        f = _new_feature_after(m, n0, ("3DProfileFeature",))
        if f is None:
            errs.append("没有生成三维草图")
            return None
        got = sum(float(try_call(s, "GetLength", default=0) or 0) for s in _real_segments(_feature_sketch(f))) / MM
        if None in segs or (got < want - 1e-3 if spline else abs(got - want) > 0.01):
            errs.append(f"画出的总长 {got:.3f}，应为 {want:.3f}")
            delete_feature_obj(m, f, absorbed=False)
            return None
        return f, got
    r = draw(True) or draw(False)
    if r is None:
        raise SwError("三维草图没有画对", "SKETCH_FAILED", "检查坐标；拐角太急时减小 radius", attempts=errs)
    self.log(f"三维草图 {self._name(r[0], op)}：{len(pts)} 个点，总长 {r[1]:.3f} mm" + (f"，拐角 R{R:g}" if R else ""))


# ---------------- 基准轴：圆柱面 / 边 / 两点 ----------------
def _check_axis_ext(op, sketches, planes, ids):
    kinds = [k for k in ("planes", "face", "edge", "points") if k in op]
    if len(kinds) > 1:
        raise ValueError(f"axis 只能用一种定义方式，现在写了 {kinds}")
    if not kinds or kinds == ["planes"]:
        return _check_axis(op, sketches, planes, ids)
    if not op.get("id"):
        raise ValueError("axis 需要 id")
    if "face" in op:
        validate_face_spec(op["face"], "axis.face")
    elif "edge" in op:
        validate_edge_spec(op["edge"], "axis.edge")
    else:
        p = op["points"]
        if not isinstance(p, list) or len(p) != 2 or any(len(_pt(q, "axis.points[]")) != 3 for q in p) or math.dist(*p) < 1e-6:
            raise ValueError("axis.points 应为两个不重合的点 [[x,y,z],[x,y,z]]")


def axis_line(f):
    """基准轴特征的 (起点, 单位方向)，单位 m。"""
    p = floats(try_call(_feature_sketch(f), "GetRefAxisParams"))
    return (p[:3], v_norm(v_sub(p[3:6], p[:3]))) if p and len(p) >= 6 else None


def line_gap(line, at, d) -> tuple:
    """(夹角°, 点 at 到直线的距离 mm)。"""
    o, u = line
    d = v_norm(d)
    c = min(1.0, abs(sum(a * b for a, b in zip(u, d))))
    w = v_sub(at, o)
    k = sum(a * b for a, b in zip(w, u))
    return math.degrees(math.acos(c)), v_len([a - k * b for a, b in zip(w, u)]) / MM


@builder_op("axis", check=_check_axis_ext)
def _op_axis_ext(self, op):
    if not any(k in op for k in ("face", "edge", "points")):
        return _base_axis(self, op)
    m = self.model
    if op["id"] in self.ctx.features:
        self.log(f"基准轴 {op['id']} 已存在")
        return
    extra = None
    if "face" in op:
        fs = [r for r in resolve_faces(m, op["face"]) if r["type"] in ("cylinder", "cone")]
        if not fs:
            raise SwError("axis.face 要选圆柱面或圆锥面", "SELECTOR_EMPTY", "用 {\"type\":\"cylinder\",\"radius\":…}")
        r = fs[0]
        par = floats(prop(r["surf"], "CylinderParams" if r["type"] == "cylinder" else "ConeParams2"))
        at, d, src = par[:3], par[3:6], f"{'圆柱' if r['type'] == 'cylinder' else '圆锥'}面 #{r['index']}"
        if len(fs) > 1:
            gaps = [line_gap((at, v_norm(d)), floats(prop(x["surf"], "CylinderParams"))[:3], floats(prop(x["surf"], "CylinderParams"))[3:6]) for x in fs[1:] if x["type"] == "cylinder"]
            if any(a > 1e-3 or b > 1e-3 for a, b in gaps):
                raise SwError(f"axis.face 选到 {len(fs)} 个不同轴的面", "SELECTOR_EMPTY", "加 near 或 radius 缩小范围")
        select = lambda: select_records(m, [r], "FACE", 0)                                  # noqa: E731
    elif "edge" in op:
        es = [r for r in resolve_edges(m, op["edge"]) if r["type"] == "line"]
        if not es:
            raise SwError("axis.edge 要选直边", "SELECTOR_EMPTY", "圆边请改选它旁边的圆柱面，写 face")
        r = es[0]
        at, d, src = r["s"], r["dir"], f"边 #{r['index']}"
        select = lambda: select_records(m, [r], "EDGE", 0, "mid")                           # noqa: E731
    else:
        a, b = ([v * MM for v in q] for q in op["points"])
        at, d, src = a, v_sub(b, a), "两点"
        extra = _inner_id(self, op, "轴线草图")
        _sub(self, {"op": "sketch3d", "id": extra, "points": op["points"]})
        seg = _real_segments(_feature_sketch(self._feature_by_id(extra)))[0]

        def select():
            m.ClearSelection2(True)
            if not call(seg, "Select4", False, call(m.SelectionManager, "CreateSelectData")):
                raise SwError("无法选中轴线", "FEATURE_FAILED")
    before = feature_count(m)
    select()
    try_call(m, "InsertAxis2", True)
    f = _new_feature_after(m, before, ("RefAxis",))
    m.ClearSelection2(True)
    if f is None:
        raise SwError(f"用{src}建基准轴失败", "FEATURE_FAILED", "可以改用两个基准面的交线 planes")
    ln = axis_line(f)
    if ln:
        ang, off = line_gap(ln, at, d)
        if ang > 0.01 or off > 0.001:
            delete_feature_obj(m, f, absorbed=False)
            raise SwError(f"基准轴位置不对：夹角 {ang:.4f}°，偏 {off:.4f} mm", "FEATURE_FAILED")
    else:
        self.warnings.append(f"基准轴 {op['id']} 的位置没有读回来核对")
    self.log(f"基准轴 {self._name(f, op)}：来自{src}")


# ---------------- 中间面 ----------------
def _plane_geom(self, ref):
    """(基准面或平面的点 m, 单位法向, 选中函数)。"""
    m = self.model
    if isinstance(ref, dict):
        fc = [r for r in resolve_faces(m, ref["face"]) if r["type"] == "plane"]
        if len(fc) != 1:
            raise SwError(f"plane.mid 的 {ref} 选到 {len(fc)} 个平面，必须唯一", "SELECTOR_EMPTY", "加 near / index 缩到一个")
        r = fc[0]
        return r["point"], r["normal"], lambda ap, mk: select_records(m, [r], "FACE", mk, append=ap)
    f = self.sess.resolve_plane(m, self.ctx, ref)
    a = floats(_feature_sketch(f).Transform.ArrayData)
    return a[9:12], a[6:9], lambda ap, mk: call(f, "Select2", ap, mk)


def check_plane_mid(op, planes):
    if not isinstance(op["mid"], list) or len(op["mid"]) != 2:
        raise ValueError("plane.mid 应为两个面，如 [\"Front\",{\"face\":\"top\"}]")
    if any(k in op for k in ("base", "offset", "angle", "axis")):
        raise ValueError("plane.mid 不能和 base / offset / angle 一起写")
    for r in op["mid"]:
        if isinstance(r, dict):
            if set(r) != {"face"}:
                raise ValueError("plane.mid 里的对象只能是 {\"face\": 选择器}")
            validate_face_spec(r["face"], "plane.mid.face")
        elif not _plane_known(r, planes):
            raise ValueError(f"plane.mid 里的 {r!r} 不是已知基准面")


def plane_mid(self, op):
    m, fm = self.model, self.model.FeatureManager
    (p1, n1, s1), (p2, n2, s2) = (_plane_geom(self, r) for r in op["mid"])
    para = abs(abs(sum(a * b for a, b in zip(n1, n2))) - 1) < 1e-9
    if not para:
        raise SwError("plane.mid 的两个面不平行", "INVALID_RECIPE", "不平行时用 angle 加 axis 建角度基准面")
    m.ClearSelection2(True)
    s1(False, 0)
    s2(True, 1)
    before = feature_count(m)
    call(fm, "InsertRefPlane", 128, 0.0, 128, 0.0, 0, 0.0)  # 128：两侧对称（中间面）
    m.ClearSelection2(True)
    f = _new_feature_after(m, before, ("RefPlane",))
    if f is None:
        raise SwError("中间面没有建成", "FEATURE_FAILED", "两个面要平行且不重合")
    a = floats(_feature_sketch(f).Transform.ArrayData)
    want = [(x + y) / 2 for x, y in zip(p1, p2)]
    off = abs(sum((x - y) * k for x, y, k in zip(a[9:12], want, n1))) / MM
    if off > 1e-3 or abs(abs(sum(x * y for x, y in zip(a[6:9], n1))) - 1) > 1e-6:
        delete_feature_obj(m, f, absorbed=False)
        raise SwError(f"中间面位置差 {off:.4f} mm", "FEATURE_FAILED")
    self.ctx.planes[op["id"]] = self._name(f, op)
    self.log(f"中间面 {self.ctx.planes[op['id']]}：在 {op['mid'][0]} 和 {op['mid'][1]} 正中")


# ---------------- 倒角：两个距离 ----------------
def _check_chamfer_ext(op, sketches, planes, ids):
    if "distance2" in op:
        _posnum(op, "distance2")
        if "angle" in op:
            raise ValueError("chamfer 的 distance2 和 angle 只能写一个")
    if "along" in op:
        if "distance2" not in op:
            raise ValueError("chamfer.along 只和 distance2 一起用")
        if op["along"] not in ("X", "Y", "Z"):
            raise ValueError("chamfer.along 应为 X/Y/Z：distance 沿哪个方向量")


@builder_op("chamfer", check=_check_chamfer_ext)
def _op_chamfer_ext(self, op):
    if "distance2" not in op:
        return _base_chamfer(self, op)
    m, fm = self.model, self.model.FeatureManager
    d1, d2, k = float(op["distance"]), float(op["distance2"]), op.get("along")
    edges, tries, seen = resolve_edges(m, op["edges"]), [], []

    def extents(f):
        """每个倒角面在 along 方向上的长度（mm）。"""
        i = "XYZ".index(k)
        bs = [floats(try_call(x, "GetBox")) for x in (try_call(f, "GetFaces") or ())]
        return [(b[i + 3] - b[i]) / MM for b in bs if b]
    # 类型 2：距离-距离；选项 4：沿切线延伸，+1：两个距离对调
    for opt, a, b in ((4, d1, d2), (5, d1, d2), (4, d2, d1)):
        v0, n0 = volume(m), feature_count(m)
        select_records(m, edges, "EDGE", 0, "mid")
        try_call(fm, "InsertFeatureChamfer", opt, 2, a * MM, 0.0, b * MM, 0.0, 0.0, 0.0)
        m.ClearSelection2(True)
        f = _new_feature_after(m, n0)
        if f is None or volume(m) >= v0:
            tries.append(f"选项 {opt}：没有生成倒角")
            if f is not None:
                delete_feature_obj(m, f, absorbed=False)
            continue
        ex = extents(f) if k else []
        if not k or (ex and all(_near(x, d1, 0.01) for x in ex)):
            self.log(f"倒角 {self._name(f, op)}：{d1:g}×{d2:g}，{len(edges)} 条边")
            if not k and abs(d1 - d2) > 1e-9:
                self.warnings.append(f"倒角 {d1:g}×{d2:g}：没有写 along，哪一边是 {d1:g} 由 SolidWorks 决定，请看图确认")
            return
        seen.append([round(x, 3) for x in ex])
        delete_feature_obj(m, f, absorbed=False)
        edges = resolve_edges(m, op["edges"])               # 删掉特征后边对象会换新
    raise SwError("不对称倒角没有做对", "FEATURE_FAILED", f"这些边在 {k} 方向量不到统一的 {d1:g}；把不同朝向的边分开倒" if seen else "减小距离，或检查选中的边",
                  attempts=tries, measured=seen)


# ---------------- 旋转：双向、对称、薄壁、指定轴 ----------------
def _check_revolve_ext(op, sketches, planes, ids):
    if "angle2" in op:
        if op.get("midplane"):
            raise ValueError("revolve 的 angle2 和 midplane 只能写一个")
        a, b = op.get("angle", 360), op["angle2"]
        if not _num(b) or b <= 0 or not _num(a) or a + b > 360:
            raise ValueError("revolve.angle2 必须是正数，且 angle + angle2 不超过 360（angle 默认 360，要一起写）")
    if "axis" in op and op["axis"] not in ids:
        raise ValueError("revolve.axis 要写前面 axis 操作的 id；不写就用草图里的 centerline")
    th = op.get("thin")
    if th is not None:
        th = {"thickness": th} if _num(th) else th
        if not isinstance(th, dict) or set(th) - {"thickness", "side"}:
            raise ValueError("revolve.thin 写壁厚，或 {\"thickness\":2,\"side\":\"outer|inner|both\"}")
        _posnum(th, "thickness")
        if th.get("side", "outer") not in ("outer", "inner", "both"):
            raise ValueError("revolve.thin.side 应为 outer / inner / both")


@builder_op("revolve", check=_check_revolve_ext)
def _op_revolve_ext(self, op):
    if not any(op.get(k) for k in _REVOLVE_EXT):
        return _base_revolve(self, op)
    m, fm = self.model, self.model.FeatureManager
    _, sname = self._sketch_ref(op)
    cut, mid = bool(op.get("cut", False)), bool(op.get("midplane", False))
    a1, a2 = float(op.get("angle", 360)), float(op.get("angle2", 0))
    th = op.get("thin")
    th = {"thickness": th} if _num(th) else th
    t, side = (float(th["thickness"]), th.get("side", "outer")) if th else (0.0, None)

    def make(thin_type, w=t):
        def select(mark):
            select_feature(m, sname)
            if op.get("axis"):
                _sel_ref(self, op["axis"], True, mark)
        return self._try_feature("旋转", select, [(
            "FeatureRevolve2", lambda: call(fm, "FeatureRevolve2", not a2, True, bool(th), cut, bool(op.get("reverse", False)), False,
                                            6 if mid else 0, 0, a1 * DEG, a2 * DEG, False, False, 0.0, 0.0, thin_type, w * MM, 0.0,
                                            bool(op.get("merge", True)), True, True))], marks=(16, 4, 0) if op.get("axis") else (0,))[0]
    v0 = volume(m)
    if not th:
        f = make(0)
    else:                                                   # 哪一侧是外由草图法向决定：两种都量一下，体积大的是外侧
        gain = []
        for k in (0, 1):
            f = make(k)
            gain.append(abs(volume(m) - v0))
            if k == 0:
                delete_feature_obj(m, f, absorbed=False)
        if side == "both":                                  # 对称薄壁应等于两侧的平均；接口的厚度是总厚还是单侧厚，量了再定
            want = sum(gain) / 2
            for w in (t, t / 2):
                delete_feature_obj(m, f, absorbed=False)
                f = make(2, w)
                if _near(abs(volume(m) - v0) / want, 1, 0.05):
                    break
            else:
                self.warnings.append(f"两侧对称薄壁的总厚度没有核对上，应为 {t:g}，请量一下")
        else:
            if _near(gain[0], gain[1], 1e-15):
                self.warnings.append("薄壁向内和向外体积相同，分不出内外，请看图确认")
            if (gain[1] > gain[0]) != (side == "outer"):
                delete_feature_obj(m, f, absorbed=False)
                f = make(0)
    dv = volume(m) - v0
    if dv * (-1 if cut else 1) <= 0:
        delete_feature_obj(m, f, absorbed=False)
        raise SwError("旋转没有" + ("去掉" if cut else "增加") + "材料", "FEATURE_FAILED", "检查轮廓、轴和方向")
    d = try_call(f, "GetDefinition")
    got = [try_call(d, "GetRevolutionAngle", w) for w in (True, False)] if d is not None else [None, None]
    if got[0] is None:
        self.warnings.append("旋转角度没有读回来核对")
    elif not _near(got[0] / DEG, a1, 0.01) or (a2 and not _near((got[1] or 0) / DEG, a2, 0.01)):
        delete_feature_obj(m, f, absorbed=False)
        raise SwError(f"旋转角度不对：读回 {[round((x or 0) / DEG, 3) for x in got]}，应为 {[a1, a2]}", "FEATURE_FAILED")
    self.log(f"旋转 {self._name(f, op)}：{a1:g}°" + (f" + 反向 {a2:g}°" if a2 else "") + ("（两侧对称）" if mid else "") +
             (f"，薄壁 {t:g} {side}" if th else "") + f"，体积 {dv / MM ** 3:+.1f} mm³")


# ---------------- 放样：引导线、中心线、封闭、切除 ----------------
def _check_loft_ext(op, sketches, planes, ids):
    g = op.get("guides")
    if g is not None and (not isinstance(g, list) or not g or any(x not in ids for x in g)):
        raise ValueError("loft.guides 要写前面草图或 sketch3d 的 id 数组")
    if op.get("centerline") is not None:
        if op["centerline"] not in ids:
            raise ValueError("loft.centerline 要写前面草图或 sketch3d 的 id")
    if op.get("closed") and len(op.get("profiles") or ()) < 3:
        raise ValueError("封闭放样至少要 3 个轮廓")


@builder_op("loft", check=_check_loft_ext)
def _op_loft_ext(self, op):
    if not any(op.get(k) for k in ("guides", "centerline", "closed", "cut")):
        return _base_loft(self, op)
    m, fm = self.model, self.model.FeatureManager
    cut, closed, guides, ctr = bool(op.get("cut")), bool(op.get("closed")), op.get("guides") or [], op.get("centerline")

    def select():                                           # 标记：轮廓 1、引导线 2、中心线 4
        m.ClearSelection2(True)
        for ref in op["profiles"]:
            _sel_ref(self, ref, True, 1)
        for ref in guides:
            _sel_ref(self, ref, True, 2)
        if ctr:
            _sel_ref(self, ctr, True, 4)

    def boss():
        select()
        return call(fm, "InsertProtrusionBlend2", closed, True, False, 1.0, 0, 0, 1.0, 1.0, False, False, False, 0.0, 0.0, 0,
                    bool(op.get("merge", True)), True, True, 0)

    def cut_a():
        select()
        return call(fm, "InsertCutBlend", closed, True, False, 1.0, 0, 0, False, 0.0, 0.0, 0, True, True)

    def cut_b():
        select()
        return call(m, "InsertCutBlend4", closed, True, False, 1.0, 0, 0, False, 0.0, 0.0, 0)
    f, dv, how = _new_solid(self, "放样切除" if cut else "放样", [("InsertCutBlend", cut_a), ("InsertCutBlend4", cut_b)] if cut else [("InsertProtrusionBlend2", boss)],
                            "引导线必须和每个轮廓相交（穿透或重合），中心线要穿过每个轮廓内部", -1 if cut else 1)
    d = try_call(f, "GetDefinition")
    if guides or ctr:
        n = try_call(d, "GetGuideCurvesCount") if d is not None else None
        if n is None:
            self.warnings.append("放样的引导线没有读回来核对")
        elif int(n) != len(guides):
            delete_feature_obj(m, f, absorbed=False)
            raise SwError(f"放样只用上 {n} 条引导线，应为 {len(guides)}", "FEATURE_FAILED", "引导线要和每个轮廓相交")
    self.log(f"放样{'切除' if cut else ''} {self._name(f, op)}：{len(op['profiles'])} 个轮廓，引导线 {len(guides)}" + ("，有中心线" if ctr else "") + ("，封闭" if closed else "") +
             f"，体积 {dv:+.1f} mm³（{how}）")


# ---------------- 扫描：圆形截面、三维路径、切除 ----------------
def _check_sweep_ext(op, sketches, planes, ids):
    if op.get("path") not in ids | sketches:
        raise ValueError("sweep.path 要写前面草图、sketch3d 或 helix 的 id")
    if ("diameter" in op) == ("profile" in op):
        raise ValueError("sweep 的截面写 profile（草图 id）或 diameter（圆形截面直径），二选一")
    if "diameter" in op:
        _posnum(op, "diameter")
    elif op["profile"] not in sketches:
        raise ValueError("sweep.profile 必须是已有草图 id")


def path_info(self, ref) -> dict:
    """扫描路径的长度和最小圆角（mm），从模型里读。读不到的为 None。"""
    f = self._feature_by_id(ref)
    if call(f, "GetTypeName2") not in ("ProfileFeature", "3DProfileFeature"):
        return {"length": None, "min_radius": None, "curve": "螺旋线"}
    segs = _real_segments(_feature_sketch(f))
    rs = [float(call(s, "GetRadius")) / MM for s in segs if try_call(s, "GetType") == 1]     # 1：圆弧
    return {"length": sum(float(call(s, "GetLength")) for s in segs) / MM, "min_radius": min(rs) if rs else None,
            "curve": "样条" if any(try_call(s, "GetType") == 3 for s in segs) else "折线圆弧"}


@builder_op("sweep", check=_check_sweep_ext)
def _op_sweep_ext(self, op):
    plain = "diameter" not in op and not op.get("cut") and op["path"] in self.ctx.sketches
    if plain:
        return _base_sweep(self, op)
    m, fm = self.model, self.model.FeatureManager
    dia, cut, merge = float(op.get("diameter", 0)), bool(op.get("cut")), bool(op.get("merge", True))
    info = path_info(self, op["path"])
    R = info["min_radius"]
    if dia and R is not None and R < dia / 2 - 1e-6:
        raise SwError(f"路径最小圆角 R{R:g} 小于截面半径 {dia / 2:g}，扫描会自相交", "INVALID_RECIPE", f"把路径圆角加到 R{dia / 2:g} 以上，或减小直径")
    if dia and info["curve"] == "样条":
        self.warnings.append("样条路径的最小弯曲半径没有检查")

    def run(pm):
        def go():
            m.ClearSelection2(True)
            if not dia:
                _sel_ref(self, op["profile"], False, 1)
            _sel_ref(self, op["path"], True, pm)
            if cut:
                return call(fm, "InsertCutSwept5", False, True, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0,
                            True, True, 0.0, True, False, True, True, bool(dia), dia * MM, 0)
            return call(fm, "InsertProtrusionSwept4", False, False, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0, merge, True, True, 0.0, True,
                        bool(dia), dia * MM, 0)
        return go
    f, dv, how = _new_solid(self, "扫描切除" if cut else "扫描", [("路径标记 4", run(4)), ("路径标记 1", run(1))] if dia else [("路径标记 4", run(4))],
                            "路径要连续；截面要垂直于路径起点；弯太急时加大路径圆角", -1 if cut else 1)
    L = info["length"]
    if dia and L:
        full = math.pi * dia * dia / 4 * L
        if abs(dv) > full * 1.02:
            delete_feature_obj(m, f, absorbed=False)
            raise SwError(f"扫描体积 {abs(dv):.1f} 大于截面×路径长 {full:.1f} mm³，结果不对", "FEATURE_FAILED")
        if abs(dv) < full * 0.98:
            self.warnings.append(f"扫描体积只有截面×路径长的 {abs(dv) / full * 100:.0f}%：" + ("一部分路径在实体外面" if cut else "和已有实体有重叠，或路径有尖角"))
    self.log(f"扫描{'切除' if cut else ''} {self._name(f, op)}：" + (f"圆截面 Φ{dia:g}" if dia else f"截面 {op['profile']}") + (f"，路径长 {L:.2f}" if L else "") +
             f"，体积 {dv:+.1f} mm³（{how}）")


# ---------------- SolidWorks 自带的螺纹特征（试用） ----------------
NATIVE_THREAD_LIMIT = 12


def native_thread_size(d, P) -> str:
    return f"M{d:g}x{P:.1f}" if abs(P - round(P, 1)) < 1e-9 else f"M{d:g}x{P:g}"


def native_threads(self, op, g, d, P) -> int:
    """用 SolidWorks 自带的“螺纹”特征切真实螺旋牙，一个孔一个特征。按切除量核对，不对就换方向，还不对就撤掉。"""
    m, fm = self.model, self.model.FeatureManager
    edges, ok = _cosmetic_edges(self, g), 0
    if len(edges) != len(g):
        raise SwError(f"{len(g)} 处螺纹只找到 {len(edges)} 条孔口圆边", "SELECTOR_EMPTY")
    keys = [e["s"] for e in edges]
    t0 = time.time()
    for q, at in list(zip(g, keys))[:NATIVE_THREAD_LIMIT]:
        errs = []
        L = min(q["depth"], q["b"] - q["a"])
        groove = math.pi * (d - 0.6 * P) * 0.38 * P * P * L / P         # 60° 牙型的牙槽体积，只用来识别“切错了地方”
        for rev in (False, True):
            e = next((r for r in edge_records(m) if r["type"] == "circle" and r["s"] and math.dist(r["s"], at) < 1e-6 and abs(r["radius"] / MM - q["r"]) < 0.01), None)
            if e is None:
                raise SwError("孔口圆边找不到了", "SELECTOR_EMPTY")
            v0, n0 = volume(m), feature_count(m)
            data = call(fm, "CreateDefinition", 87)         # 87：螺纹
            if data is None:
                raise SwError("这个版本的 SolidWorks 没有提供螺纹特征接口", "FEATURE_FAILED")
            try_call(data, "InitializeThreadData")
            data.Type = "Metric Tap" if q["inner"] else "Metric Die"
            data.Size = native_thread_size(d, P)
            data.ThreadMethod = 0
            data.Edge = e["_obj"]
            data.EndCondition = 0
            data.BlindDepth = L * MM
            data.ReverseDirection = rev
            data.RightHanded = True
            got = str(getattr(data, "Size", "") or "")
            if got != native_thread_size(d, P):
                raise SwError(f"螺纹库里没有 {native_thread_size(d, P)}（读回 {got!r}）", "FEATURE_FAILED", "检查 SolidWorks 选项→文件位置→螺纹轮廓")
            f = try_call(fm, "CreateFeature", data)
            f = _new_feature_after(m, n0)
            dv = (v0 - volume(m)) / MM ** 3
            if f is not None and 0.4 * groove < dv < 2.0 * groove:
                self._thread_no = getattr(self, "_thread_no", 0) + 1
                rename_feature(f, f"{op.get('id') or '螺纹 ' + thread_label(d, P)}_自带{self._thread_no}")
                ok += 1
                break
            if f is not None:
                delete_feature_obj(m, f, absorbed=False)
            errs.append(f"反向={rev}：切除 {dv:.2f} mm³，应约 {groove:.2f}")
        else:
            raise SwError("SolidWorks 自带螺纹没有做对", "FEATURE_FAILED", "", attempts=errs)
    ms = int((time.time() - t0) * 1000)
    self.log(f"SolidWorks 自带螺纹 {thread_label(d, P)} × {ok}，{ms} ms，平均每个 {ms // max(ok, 1)} ms")
    if ok < len(g):
        self.warnings.append(f"{len(g)} 处里只做了 {ok} 处自带螺纹（每批最多 {NATIVE_THREAD_LIMIT} 处，太慢），其余只有装饰螺纹线")
    return ok


# ---------------- 自测 ----------------
@selftest_case
def _st_v39_model(check):
    p = polyline_path([[0, 0, 0], [0, 50, 0], [40, 50, 0]], 10)
    check("V3.9 三维路径圆角", [x[0] for x in p] == ["line", "arc", "line"] and abs(path_length(p) - (40 + 30 + 5 * math.pi)) < 1e-9 and abs(math.dist(p[1][3], [10, 40, 0]) - 10) < 1e-9)
    base = [{"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": 10}]}, {"op": "extrude", "id": "b", "sketch": "s", "depth": 10}]

    def ok(*ops):
        try:
            normalize_ops(base + list(ops))
            return True
        except RecipeError:
            return False
    path = {"op": "sketch3d", "id": "p", "points": [[0, 0, 0], [0, 50, 0], [40, 50, 20]], "radius": 8}
    check("V3.9 圆截面扫描", ok(path, {"op": "sweep", "path": "p", "diameter": 6}) and not ok(path, {"op": "sweep", "path": "p"})
          and not ok(path, {"op": "sweep", "path": "p", "diameter": 6, "profile": "s"}) and not ok(path, {"op": "extrude", "sketch": "p", "depth": 3}))
    check("V3.9 圆角放不下要报错", not ok({**path, "radius": 60}) and not ok({**path, "points": [[0, 0, 0]]}))
    check("V3.9 基准轴三种新定义", ok({"op": "axis", "id": "a", "face": {"type": "cylinder"}}) and ok({"op": "axis", "id": "a", "points": [[0, 0, 0], [0, 9, 0]]})
          and ok({"op": "axis", "id": "a"}) and not ok({"op": "axis", "id": "a", "face": "top", "points": [[0, 0, 0], [1, 0, 0]]}))
    check("V3.9 中间面", ok({"op": "plane", "id": "m", "mid": ["Top", {"face": "top"}]}) and not ok({"op": "plane", "id": "m", "mid": ["Top"]}) and not ok({"op": "plane", "id": "m", "mid": ["Top", "Top2"]}))
    ax = {"op": "axis", "id": "a"}
    check("V3.9 旋转", ok(ax, {"op": "revolve", "sketch": "s", "angle": 90, "angle2": 30, "axis": "a"}) and not ok({"op": "revolve", "sketch": "s", "angle2": 30})
          and ok({"op": "revolve", "sketch": "s", "thin": {"thickness": 1, "side": "inner"}}) and not ok({"op": "revolve", "sketch": "s", "thin": 0}))
    e = {"of_face": "top"}
    check("V3.9 不对称倒角", ok({"op": "chamfer", "distance": 1, "distance2": 2, "along": "Y", "edges": e}) and not ok({"op": "chamfer", "distance": 1, "distance2": 2, "angle": 30, "edges": e}))
    check("V3.9 自带螺纹规格写法", native_thread_size(6, 1.0) == "M6x1.0" and native_thread_size(8, 1.25) == "M8x1.25" and native_thread_size(10, 1.5) == "M10x1.5")
