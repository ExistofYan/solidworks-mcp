# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.4/3.5 工程特征】基准轴、坐标系、圆周阵列、滚动体、螺旋线、螺纹、孔（光孔/沉头孔/螺纹孔）
#
# 新增配方操作（写在 ops 里）：
#   {"op":"axis","id":"A1","planes":["Front","Right"]}                     两基准面交线作基准轴
#   {"op":"coordsys","id":"CS1"}                                            在原点建坐标系
#   {"op":"circular_pattern","features":["f1"],"count":8,"angle":360}       特征圆周阵列；"bodies":["f1"] 改为实体阵列
#   {"op":"balls","y":6,"diameter":3.5,"pcd":35,"count":23}                 一圈钢球（真实球体）；也可用 "points":[[x,z],…]
#   {"op":"crossed_rollers","y":..,"pcd":..,"count":..,"diameter":..,"length":..}  交叉滚子（±45° 交替）
#   {"op":"helix","id":"h1","diameter":10,"y0":0,"pitch":1.5,"height":20}   螺旋线
#   {"op":"thread_helix","diameter":10,"pitch":1.5,"y0":0,"length":20}      真实螺旋外螺纹（螺旋线 + 扫描切除，慢）
#   {"op":"thread_helix","internal":true,"center":[28,0],"diameter":6,"pitch":1,"y0":-10,"length":10}  真实螺旋内螺纹（V3.5）
#   {"op":"hole_axes","id":"孔轴_A","radius":2.75,"pcd":24,"count":8,"start_angle":0}  给一圈孔逐个建命名基准轴（V3.5）
#   {"op":"thread_cosmetic","edge_radius":2.5,"y":0,"diameter":6,"depth":12} 装饰螺纹线（最快，工程图可识别）
# 新增模板：hole_pattern（孔组）。轴线都平行于 Y。

def _check_axis(op, sketches, planes, ids):
    pl = op.get("planes", ["Front", "Right"])
    if not op.get("id"):
        raise ValueError("axis 需要 id")
    if not isinstance(pl, list) or len(pl) != 2 or not all(_plane_known(p, planes) for p in pl):
        raise ValueError("axis.planes 应为两个基准面，如 [\"Front\",\"Right\"]")


def _new_feature_after(model, before: int, type_names: tuple = ()):
    """特征数增加时返回最新特征；type_names 给出时必须匹配类型，避免把别的特征误当成结果。"""
    f = last_feature(model)
    if feature_count(model) <= before or f is None:
        return None
    if type_names and call(f, "GetTypeName2") not in type_names:
        return None
    return f


@builder_op("axis", check=_check_axis)
def _op_axis(self, op):
    m = self.model
    if op["id"] in self.ctx.features:                       # 圆周阵列已经自动建过同名主轴线，不重复建
        self.log(f"基准轴 {op['id']} 已存在")
        return
    before = feature_count(m)
    m.ClearSelection2(True)
    for k, p in enumerate(op.get("planes", ["Front", "Right"])):
        if not call(self.sess.resolve_plane(m, self.ctx, p), "Select2", k > 0, 0):
            raise SwError(f"无法选中基准面 {p}", "FEATURE_FAILED")
    try_call(m, "InsertAxis2", True)
    f = _new_feature_after(m, before, ("RefAxis",))
    m.ClearSelection2(True)
    if f is None:
        raise SwError("创建基准轴失败", "FEATURE_FAILED", "可加 optional；定位仍可使用三个基准面")
    self.log(f"基准轴 {self._name(f, op)}")


@builder_op("coordsys")
def _op_coordsys(self, op):
    m, fm = self.model, self.model.FeatureManager
    before = feature_count(m)
    m.ClearSelection2(True)
    try_call(fm, "InsertCoordinateSystem", False, False, False)   # 不选任何对象时建在零件原点
    f = _new_feature_after(m, before, ("CoordSys",))
    if f is None:
        try_call(fm, "CreateCoordinateSystemUsingNumericalValues", True, 0.0, 0.0, 0.0, True, 0.0, 0.0, 0.0)
        f = _new_feature_after(m, before, ("CoordSys",))
    m.ClearSelection2(True)
    if f is None:
        raise SwError("创建坐标系失败", "FEATURE_FAILED", "可加 optional；定位仍可使用三个基准面")
    self.log(f"坐标系 {self._name(f, op)}")


# ---------------- 圆周阵列 ----------------
def _check_cpattern(op, sketches, planes, ids):
    n = op.get("count")
    if not isinstance(n, int) or isinstance(n, bool) or n < 2:
        raise ValueError("circular_pattern.count 必须是 ≥2 的整数")
    ang = op.get("angle", 360)
    if not _num(ang) or not 0 < ang <= 360:
        raise ValueError("circular_pattern.angle 必须在 (0, 360]")
    refs = op.get("features") or op.get("bodies")
    if not isinstance(refs, list) or not refs or bool(op.get("features")) == bool(op.get("bodies")):
        raise ValueError("circular_pattern 需要 features:[特征 id] 或 bodies:[生成实体的特征 id]，二选一")
    for r in refs:
        if r not in ids:
            raise ValueError(f"circular_pattern 引用了不存在的特征 id {r!r}")
    ax = op.get("axis")
    if isinstance(ax, dict):                                # [V3.9] 直接指定圆柱面
        if set(ax) != {"face"}:
            raise ValueError("circular_pattern.axis 为对象时只能是 {\"face\": 圆柱面选择器}")
        validate_face_spec(ax["face"], "circular_pattern.axis.face")
    elif ax is not None and ax not in ids:
        raise ValueError("circular_pattern.axis 必须是前面 axis 操作的 id，或 {\"face\": 圆柱面选择器}（省略则自动建主轴线）")
    check_skip(op, n)


def _feature_bodies(feat) -> list:
    """特征所属的实体：由特征的面反查实体。"""
    out = []
    for f in (try_call(feat, "GetFaces") or ()):
        b = try_call(f, "GetBody")
        if b is not None and not any(b is x for x in out):
            out.append(b)
        if b is not None:
            break          # 阵列种子都是单一实体，取第一个即可
    return out


@builder_op("circular_pattern", check=_check_cpattern)
def _op_circular_pattern(self, op):
    m, fm = self.model, self.model.FeatureManager
    n, ang = int(op["count"]), float(op.get("angle", 360)) * DEG
    full = abs(ang - 2 * math.pi) < 1e-9
    aid = op.get("axis")
    if aid is None:
        aid = "主轴线"
        if aid not in self.ctx.features:
            _op_axis(self, {"op": "axis", "id": aid, "planes": ["Front", "Right"]})
    elif isinstance(aid, dict):
        face, aid = aid["face"], _inner_id(self, op, "阵列轴")
        _sub(self, {"op": "axis", "id": aid, "face": face})
    axis = self._feature_by_id(aid)
    skip, v0 = check_skip(op, n), volume(m) if op.get("skip") else 0.0
    geo = bool(op.get("geometry"))
    by_body = bool(op.get("bodies"))
    refs = [self._feature_by_id(r) for r in (op.get("bodies") or op.get("features"))]
    before_bodies = len(_bodies(m))

    def select(_mark):
        m.ClearSelection2(True)
        if not call(axis, "Select2", False, 1):
            raise SwError("无法选中阵列轴", "FEATURE_FAILED")
        if by_body:
            data = try_call(m.SelectionManager, "CreateSelectData")
            if data is not None:
                data.Mark = 256
            bodies = [b for r in refs for b in _feature_bodies(r)]
            if not bodies:
                raise SwError("找不到要阵列的实体", "FEATURE_FAILED")
            call(m.Extension, "MultiSelect2", arr_disp(bodies), True, data if data is not None else nothing())
        else:
            for r in refs:
                if not call(r, "Select2", True, 4):
                    raise SwError("无法选中要阵列的特征", "FEATURE_FAILED")
    # 等间距：Spacing 传总角度
    calls = [("FeatureCircularPattern5", lambda: call(fm, "FeatureCircularPattern5", n, ang, False, "NULL", geo, True,
                                                      False, False, False, False, 1, 2 * math.pi, "NULL", False)),
             ("FeatureCircularPattern4", lambda: call(fm, "FeatureCircularPattern4", n, ang, False, "NULL", geo, True,
                                                      False))]
    f, how = self._try_feature("圆周阵列", select, calls, marks=(0,))
    if skip:
        apply_skip(self, f, [i for i, _ in skip], len(skip), n, v0)
    if by_body and full:
        want = before_bodies + (n - 1 - len(skip)) * len(refs)
        got = len(_bodies(m))
        if got != want:
            delete_feature_obj(m, f, absorbed=False)
            raise SwError(f"实体阵列数量不对：应有 {want} 个实体，实际 {got}", "FEATURE_FAILED")
    check_copy_walls(self, op, f)
    self.log(f"圆周阵列 {self._name(f, op)}：{n} 个 / {op.get('angle', 360)}°{f"，跳过 {len(skip)} 个" if skip else ""} ({how})")


# ---------------- 滚动体 ----------------
def _ring_points(pcd, count, start_deg=0.0):
    return [[pcd / 2 * math.cos(2 * math.pi * k / count + start_deg * DEG),
             pcd / 2 * math.sin(2 * math.pi * k / count + start_deg * DEG)] for k in range(count)]


def _check_balls(op, sketches, planes, ids):
    _posnum(op, "diameter")
    if not _num(op.get("y")):
        raise ValueError("balls.y（球心高度）必须是数字")
    if "points" in op:
        pts = [_pt(p, "balls.points[]", False) for p in op["points"]]
    else:
        n = op.get("count")
        if not isinstance(n, int) or isinstance(n, bool) or n < 3:
            raise ValueError("balls.count 必须是 ≥3 的整数")
        pts = _ring_points(_posnum(op, "pcd"), n)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if len(pts) > 1 and math.hypot(a[0] - b[0], a[1] - b[1]) < op["diameter"]:
            raise ValueError("钢球过大或过多，相邻钢球重叠")


def _sub(self, op):
    """在一个操作内部执行另一个基础操作（复用已有的草图/旋转代码）。"""
    getattr(self, "op_" + op["op"])(op)


def _inner_id(self, op, name):
    self._sub_seq = getattr(self, "_sub_seq", 0) + 1
    return f"{op.get('id') or op['op']}_{name}{self._sub_seq}"


def _revolved_body(self, op, name, on, entities):
    sk, bd = _inner_id(self, op, name + "草图"), _inner_id(self, op, name)
    _sub(self, {"op": "sketch", "id": sk, "on": on, "entities": entities})
    _sub(self, {"op": "revolve", "id": bd, "sketch": sk, "angle": 360, "merge": False})
    return bd


@builder_op("balls", check=_check_balls)
def _op_balls(self, op):
    y, r = float(op["y"]), float(op["diameter"]) / 2
    if "points" not in op:                                  # 圆形分布：一个种子球 + 实体阵列
        rp = float(op["pcd"]) / 2
        seed = _revolved_body(self, op, "钢球", "Front", [
            {"type": "arc", "start": [rp, y - r], "end": [rp, y + r], "mid": [rp + r, y]},
            {"type": "line", "from": [rp, y - r], "to": [rp, y + r]},
            {"type": "centerline", "from": [rp, y - r], "to": [rp, y + r]}])
        try:
            _op_circular_pattern(self, {"op": "circular_pattern", "bodies": [seed], "count": int(op["count"]),
                                        "id": _inner_id(self, op, "钢球阵列")})
            return
        except SwError as e:
            self.warnings.append(f"钢球实体阵列失败，改为逐个建球：{e}")
        pts = _ring_points(2 * rp, int(op["count"]))[1:]     # 种子球在 0° 位置，已经存在
    else:                                                   # 椭圆分布（柔性轴承）：逐个建
        pts = [list(map(float, p)) for p in op["points"]]
    on = "Top"
    if abs(y) > 1e-9:
        on = _inner_id(self, op, "球心面")
        _sub(self, {"op": "plane", "id": on, "base": "Top", "offset": y})
    for px, pz in pts:
        _revolved_body(self, op, "钢球", on, [
            {"type": "arc", "start": [px - r, pz], "end": [px + r, pz], "mid": [px, pz + r]},
            {"type": "line", "from": [px - r, pz], "to": [px + r, pz]},
            {"type": "centerline", "from": [px - r, pz], "to": [px + r, pz]}])
    self.log(f"钢球 {len(pts)} 个（逐个建立）")


def _check_rollers(op, sketches, planes, ids):
    for k in ("pcd", "diameter", "length"):
        _posnum(op, k)
    n = op.get("count")
    if not isinstance(n, int) or n < 6 or n % 4 != 2:
        raise ValueError("crossed_rollers.count 必须是 4k+2（如 26、30、34），保证两种朝向各占一半且能交替排列")
    if not _num(op.get("y")):
        raise ValueError("crossed_rollers.y 必须是数字")


@builder_op("crossed_rollers", check=_check_rollers)
def _op_crossed_rollers(self, op):
    y, rp, n = float(op["y"]), float(op["pcd"]) / 2, int(op["count"])
    h, q = float(op["length"]) / 2, float(op["diameter"]) / 2
    k = math.sqrt(0.5)

    def seed(side):
        """side=+1：0° 位置、轴线倾斜 +45°；side=-1：180° 位置、镜像后相对径向为 −45°。"""
        c, u, v = (side * rp, y), (k, k), (-k, k)     # 都用同一个空间方向；换到对面后相对径向正好反向
        def p(a, b):
            return [c[0] + a * u[0] + b * v[0], c[1] + a * u[1] + b * v[1]]
        return _revolved_body(self, op, "滚子", "Front", [
            {"type": "polyline", "closed": True, "points": [p(-h, 0), p(h, 0), p(h, q), p(-h, q)]},
            {"type": "centerline", "from": p(-h, 0), "to": p(h, 0)}])
    a, b = seed(1), seed(-1)
    for s in (a, b):
        _op_circular_pattern(self, {"op": "circular_pattern", "bodies": [s], "count": n // 2,
                                    "id": _inner_id(self, op, "滚子阵列")})
    self.log(f"交叉滚子 {n} 个（±45° 交替）")


# ---------------- 螺旋线与螺纹 ----------------
def _check_helix(op, sketches, planes, ids):
    for k in ("diameter", "pitch"):
        _posnum(op, k)
    if op.get("spiral"):                                    # [V3.9] 平面螺旋（阿基米德螺线），用圈数定义
        if op["op"] != "helix" or "height" in op or op.get("taper"):
            raise ValueError("spiral 只用于 helix，不写 height / taper，写 turns（圈数）")
        _posnum(op, "turns")
    else:
        _posnum(op, "length" if op["op"] == "thread_helix" else "height")
    if op["op"] != "helix" and any(op.get(k) for k in ("taper", "left", "plane")):
        raise ValueError("left / taper / plane 只用于 helix；左旋螺纹目前没有做")
    if op.get("taper"):
        if not _num(op["taper"]) or not 0 < abs(op["taper"]) < 60:
            raise ValueError("helix.taper 是锥角（°），正数越往上越大，负数越往上越小")
        if op["taper"] < 0 and op["diameter"] / 2 <= op["height"] * math.tan(-op["taper"] * DEG):
            raise ValueError("锥角太大，螺旋线到不了设定高度半径就变成 0")
    if op.get("plane") is not None:
        if op.get("y0"):
            raise ValueError("helix.plane 和 y0 只能写一个")
        if isinstance(op["plane"], dict):
            if set(op["plane"]) != {"face"}:
                raise ValueError("helix.plane 为对象时只能是 {\"face\": 选择器}")
            validate_face_spec(op["plane"]["face"], "helix.plane.face")
        elif not _plane_known(op["plane"], planes):
            raise ValueError(f"helix.plane={op['plane']!r} 不是已知基准面")
    if not _num(op.get("y0", 0)):
        raise ValueError("y0 必须是数字")
    if op["op"] == "helix" and not op.get("id"):
        raise ValueError("helix 需要 id")
    if op["op"] == "thread_helix" and op["pitch"] * 0.6134 * 2 >= op["diameter"]:
        raise ValueError("螺距相对直径过大")
    if "center" in op:
        c = _pt(op["center"], "center", False)
        if op.get("internal") and abs(c[1]) > 1e-6:
            raise ValueError("实体内螺纹的孔中心必须在 Front 面上（Z=0），牙型草图才能画在孔的轴截面里")


def _make_helix(self, op, dia, y0, pitch, height, start=0.0):
    m = self.model
    on = op.get("plane") or "Top"
    if abs(y0) > 1e-9:
        on = _inner_id(self, op, "起始面")
        _sub(self, {"op": "plane", "id": on, "base": "Top", "offset": y0})
    sk = _inner_id(self, op, "螺旋基圆")
    _sub(self, {"op": "sketch", "id": sk, "on": on, "entities": [{"type": "circle", "center": list(op.get("center") or [0, 0]), "diameter": dia}]})
    before = feature_count(m)
    select_feature(m, self.ctx.sketches[sk])
    # Helixdef=2（高度和螺距），3 为平面螺旋；起始角 0；右旋；向 +Y
    taper, left = float(op.get("taper") or 0), bool(op.get("left"))
    if op.get("spiral"):
        try_call(m, "InsertHelix", False, not left, False, False, 3, 0.0, pitch * MM, float(op["turns"]), 0.0, start)
    else:
        try_call(m, "InsertHelix", False, not left, bool(taper), taper > 0, 2, height * MM, pitch * MM, 0.0, abs(taper) * DEG, start)
    f = _new_feature_after(m, before, ("Helix",))
    if f is None:
        raise SwError("螺旋线创建失败", "FEATURE_FAILED", "检查螺距和高度；或改用装饰螺纹")
    return f


@builder_op("helix", check=_check_helix)
def _op_helix(self, op):
    f = _make_helix(self, op, float(op["diameter"]), float(op.get("y0", 0)), float(op["pitch"]), float(op.get("height", 0)))
    d = try_call(f, "GetDefinition")                        # [V3.9] 读回来核对
    if d is not None and any(op.get(k) for k in ("spiral", "taper", "left")):
        got = {"spiral": getattr(d, "DefinedBy", None) == 3, "left": not getattr(d, "Clockwise", True), "taper": bool(getattr(d, "Taper", False))}
        bad = [k for k, v in got.items() if bool(op.get(k)) != v]
        if bad:
            delete_feature_obj(self.model, f, absorbed=True)
            raise SwError(f"螺旋线这些设置没有生效：{bad}", "FEATURE_FAILED")
    self.log(f"螺旋线 {self._name(f, op)}：Φ{op['diameter']} P{op['pitch']} " + (f"平面螺旋 {op['turns']} 圈" if op.get("spiral") else f"高 {op['height']}") +
             ("，左旋" if op.get("left") else "") + (f"，锥角 {op['taper']}°" if op.get("taper") else ""))


@builder_op("thread_helix", check=_check_helix)
def _op_thread_helix(self, op):
    """实体螺旋牙：牙型 60°。外螺纹牙深 0.6134P；internal=true 时从底孔壁向外切到大径（底孔要先建好）。
    截面画在螺旋起点所在的基准面上，与螺旋线扫描切除。allowance 是牙侧附加间隙（单位：螺距的倍数）。"""
    m, fm = self.model, self.model.FeatureManager
    d, P, y0, L = float(op["diameter"]), float(op["pitch"]), float(op.get("y0", 0)), float(op["length"])
    internal, cx = bool(op.get("internal")), float((op.get("center") or [0, 0])[0])
    if internal:                                            # 内螺纹：底部在材料里起刀，顶部伸出孔口一个螺距
        helix = (d, y0, P, L + P)
        drill = float(op.get("drill") or tap_drill(d, P))
        allow = float(op.get("allowance", 0.03)) * P
        r, dep, over = drill / 2, -(d / 2 + allow - drill / 2), -0.05 * P
        top = P / 16 + allow
        half = (abs(dep) + abs(over)) * math.tan(30 * DEG) + top
        y_start = y0
    else:
        helix = (d, y0 - P, P, L + P)                       # 从端面外一个螺距开始，端部能完整切入
        r, dep, over = d / 2, 0.6134 * P, 0.05 * P
        half = (dep + over) * math.tan(30 * DEG) + P / 16
        top = P / 16
        y_start = y0 - P
    v0 = volume(m)
    errors = []
    # 理论切除量：牙槽截面 × 展开长度，用来识别“切到了但切错地方”
    area = abs(r - (r - dep)) * (half - (abs(over) * math.tan(30 * DEG)) + top)
    want = area * math.pi * (d - 0.6 * P) * L / P * MM ** 3
    # 螺旋起点方位随草图坐标系而定：先按起始角 0 逐个试截面位置，偏心孔再换起始角
    centred = abs(cx) < 1e-9
    for start in ((0.0,) if centred else (0.0, math.pi, 0.5 * math.pi, 1.5 * math.pi)):
        h = _make_helix(self, op, *helix, start)
        for on, sgn in ((("Front", 1), ("Right", 1), ("Front", -1), ("Right", -1)) if centred else (("Front", 1), ("Front", -1))):
            sk = _inner_id(self, op, "牙型")
            x1, x2 = cx + sgn * (r + over), cx + sgn * (r - dep)
            pts = [(x1, y_start - half), (x1, y_start + half), (x2, y_start + top), (x2, y_start - top)]
            if on == "Right":
                pts = [(b, a) for a, b in pts]              # Right 面的点写 [Y, Z]
            _sub(self, {"op": "sketch", "id": sk, "on": on, "entities": [
                {"type": "polyline", "closed": True, "points": [list(p) for p in pts]}]})
            before = feature_count(m)
            try:
                m.ClearSelection2(True)
                call(find_feature(m, self.ctx.sketches[sk]), "Select2", False, 1)
                call(h, "Select2", True, 4)
                call(fm, "InsertCutSwept5", False, True, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0,
                     True, True, 0.0, True, False, True, True, False, 0.0, 0)
            except Exception as e:  # noqa: BLE001
                errors.append(err_text(e)[:120])
            f = _new_feature_after(m, before)
            cutv = v0 - volume(m) if f is not None else 0.0
            if f is not None and 0.5 * want < cutv < 1.6 * want:
                self.log(f"{'内' if internal else '外'}螺旋实体螺纹 {self._name(f, op)}：M{d:g}×{P:g} 长 {L:g}，切除 {cutv / MM ** 3:.2f} mm³")
                return
            if f is not None:
                delete_feature_obj(m, f, absorbed=False)
            delete_feature_obj(m, find_feature(m, self.ctx.sketches[sk]), absorbed=False)
            errors.append(f"起始角 {math.degrees(start):.0f}° {on}{sgn:+d}：切除 {cutv / MM ** 3:.2f} mm³，应约 {want / MM ** 3:.2f}")
        delete_feature_obj(m, h, absorbed=True)
    raise SwError("螺旋螺纹失败", "FEATURE_FAILED", "改用 thread=\"ring\"（环槽外观螺纹）或 \"cosmetic\"", attempts=errors)


def _hole_centers(op) -> list:
    if "points" in op:
        return [list(_pt(q, "points[]", False)) for q in op["points"]]
    c = op.get("center") or [0, 0]
    return [[round(q[0] + c[0], 6), round(q[1] + c[1], 6)] for q in _ring_points(_posnum(op, "pcd"), int(op["count"]), float(op.get("start_angle", 0)))]


def _check_hole_axes(op, sketches, planes, ids):
    _posnum(op, "radius")
    if not op.get("id"):
        raise ValueError("hole_axes 需要 id（基准轴名称前缀）")
    if "points" not in op and (not isinstance(op.get("count"), int) or op["count"] < 1):
        raise ValueError("hole_axes 需要 points，或 pcd + count")


def cylinder_info(face) -> dict | None:
    """圆柱面的真实参数（零件坐标，mm）：半径、轴上一点、轴向。不是圆柱面返回 None。"""
    s = try_call(face, "GetSurface")
    if s is None or not try_call(s, "IsCylinder", default=False):
        return None
    try:
        p = floats(s.CylinderParams)
    except Exception:
        return None
    return {"r": p[6] / MM, "o": [v / MM for v in p[:3]], "d": v_norm(p[3:6])}


@builder_op("hole_axes", check=_check_hole_axes)
def _op_hole_axes(self, op):
    """按半径 + 圆心位置找到每个孔的圆柱面，建命名基准轴 <id>_1…n。找不到或不唯一都报错，不猜。"""
    m, r = self.model, float(op["radius"])
    cyl = []
    for body in _bodies(m):
        for f in (try_call(body, "GetFaces") or ()):
            c = cylinder_info(f)
            if c and abs(c["r"] - r) < 1e-3 and abs(abs(c["d"][1]) - 1) < 1e-6:
                cyl.append((f, c))
    for k, (x, z) in enumerate(_hole_centers(op), 1):
        name = f"{op['id']}_{k}"
        if name in self.ctx.features:
            continue
        hit = [f for f, c in cyl if math.hypot(c["o"][0] - x, c["o"][2] - z) < 5e-3]
        if not hit:                                         # 同一个孔可能有几片圆柱面（切过牙的孔），轴线都一样，取哪片都行
            raise SwError(f"孔轴 {name}：在 ({x:.3f}, {z:.3f}) 没有找到半径 {r:g} 的圆柱面",
                          "SELECTOR_EMPTY", "检查孔径、分布圆和起始角是否与孔一致")
        before = feature_count(m)
        m.ClearSelection2(True)
        data = try_call(m.SelectionManager, "CreateSelectData")
        if not try_call(hit[0], "Select4", False, data if data is not None else nothing()):
            raise SwError(f"孔轴 {name}：无法选中孔壁", "FEATURE_FAILED")
        try_call(m, "InsertAxis2", True)
        f = _new_feature_after(m, before, ("RefAxis",))
        m.ClearSelection2(True)
        if f is None:
            raise SwError(f"孔轴 {name} 创建失败", "FEATURE_FAILED")
        self.ctx.features[name] = rename_feature(f, name)
    self.log(f"孔轴 {op['id']} × {len(_hole_centers(op))}")


def _check_cosmetic(op, sketches, planes, ids):
    for k in ("edge_radius", "diameter", "depth"):
        _posnum(op, k)
    if not _num(op.get("y")):
        raise ValueError("thread_cosmetic.y（孔口所在高度）必须是数字")


@builder_op("thread_cosmetic", check=_check_cosmetic)
def _op_thread_cosmetic(self, op):
    m, fm = self.model, self.model.FeatureManager
    d, dep, y, note = float(op["diameter"]), float(op["depth"]), float(op["y"]), str(op.get("note") or f"M{op['diameter']:g}")
    edges = [r for r in _filter_edges(m, {"type": "circle", "radius": float(op["edge_radius"])}, edge_records(m))
             if r["s"] is not None and abs(r["s"][1] / MM - y) < 0.01]
    done = 0
    for r in edges[:int(op.get("limit", 24))]:
        ok = None
        for args in (("InsertCosmeticThread3", -2, "", "", d * MM, 0, dep * MM, note),
                     ("InsertCosmeticThread2", 0, d * MM, dep * MM, note)):
            select_records(m, [r], "EDGE", 0, "s")
            ok = try_call(fm, *args)
            if ok is not None:
                break
        done += 1 if ok is not None else 0
    m.ClearSelection2(True)
    if not edges or done < min(len(edges), int(op.get("limit", 24))):
        raise SwError(f"装饰螺纹只完成 {done}/{len(edges)} 处", "FEATURE_FAILED", "孔已按底孔直径建好，不影响装配")
    self.log(f"装饰螺纹 {note} × {done}")


# ---------------- 内六角螺钉 / 孔的标准尺寸 ----------------
# 规格: (螺距 P, 头径 dk, 头高 k, 内六角 s, 六角深 t, 通孔 dh, 沉孔径 D, 螺纹底孔)
# dk/k/s/t 按 GB/T 70.1（光滑头），通孔按 GB/T 5277 中等级；沉孔径按 GB/T 152.3（M2/M2.5 为常用值）
SOCKET_SCREWS = {
    2: (0.4, 3.8, 2.0, 1.5, 1.0, 2.4, 4.3, 1.6), 2.5: (0.45, 4.5, 2.5, 2.0, 1.1, 2.9, 5.0, 2.05),
    3: (0.5, 5.5, 3.0, 2.5, 1.3, 3.4, 6.0, 2.5), 4: (0.7, 7.0, 4.0, 3.0, 2.0, 4.5, 8.0, 3.3),
    5: (0.8, 8.5, 5.0, 4.0, 2.5, 5.5, 10.0, 4.2), 6: (1.0, 10.0, 6.0, 5.0, 3.0, 6.6, 11.0, 5.0),
    8: (1.25, 13.0, 8.0, 6.0, 4.0, 9.0, 15.0, 6.8), 10: (1.5, 16.0, 10.0, 8.0, 5.0, 11.0, 18.0, 8.5),
    12: (1.75, 18.0, 12.0, 10.0, 6.0, 13.5, 20.0, 10.2)}
SCREW_LENGTHS = [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100]


def screw_size(v) -> float:
    s = str(v).strip().upper().lstrip("M")
    try:
        d = float(s)
    except ValueError:
        raise ValueError(f"螺纹规格 {v!r} 无法识别，应如 M4")
    d = int(d) if d == int(d) else d
    if d not in SOCKET_SCREWS:
        raise ValueError(f"暂无 M{d} 的数据，可用 {', '.join('M%g' % k for k in SOCKET_SCREWS)}")
    return d


def nearest_screw(target: float) -> float:
    return min(SOCKET_SCREWS, key=lambda d: (abs(d - target), d))


def cbore_depth(d) -> float:
    return round(SOCKET_SCREWS[d][2] + max(0.3, 0.08 * d), 2)


@template("hole_pattern")
def _tpl_hole_pattern(p, s):
    """孔组。y=孔口平面高度（孔沿 Y 向），type: plain/clearance/counterbore/tapped；分布 pcd+count[+start_angle] 或 points。
    tapped 默认就有看得见的牙（thread=auto|ring|cosmetic|helix|none）。plain 给 diameter；其余给 size（如 M4）。depth 省略时：tapped 取 2 倍螺纹直径，其他必须给或写 through:true。"""
    kind = p.get("type", "clearance")
    if kind not in ("plain", "clearance", "counterbore", "tapped"):
        raise ValueError("hole_pattern.type 应为 plain/clearance/counterbore/tapped")
    y, face = p.get("y"), p.get("on")
    if (face is None) == (not _num(y)):
        raise ValueError("hole_pattern 需要 y（孔口平面高度，孔沿 Y 向），或 on（打在哪个面上，如 \"right\"），二选一")
    if face is None and p.get("origin"):
        raise ValueError("origin 只和 on（打在哪个面上）一起用")
    if face is not None:                                    # [V3.10] 任意平面
        validate_face_spec(face, "hole_pattern.on")
        if p.get("axes") or p.get("solid_thread") or (kind == "tapped" and thread_mode(p.get("thread")) == "helix"):
            raise ValueError("axes 和实体螺旋牙只支持用 y 定位的孔组")
    if kind == "tapped":
        d, P = thread_spec(p.get("size"))
        dia, mode = tap_drill(d, P), thread_mode(p.get("thread"))
    else:
        d = None if kind == "plain" else screw_size(p.get("size"))
        dia = _posnum(p, "diameter") if kind == "plain" else SOCKET_SCREWS[d][5]
    if "points" in p:
        def ents(x):
            return [{"type": "circle", "center": list(_pt(q, "points[]", False)), "diameter": x} for q in p["points"]]
    else:
        def ents(x):
            return [{"type": "circle_pattern", "center": list(_pt(p.get("center", [0, 0]), "center", False)), "pcd": _posnum(p, "pcd"), "count": p.get("count"),
                     "diameter": x, "start_angle": float(p.get("start_angle", 0))}]
    ops, on = [], "Top" if face is None else {"face": face}
    org = {k: p[k] for k in ("origin", "allow_edge", "allow_overlap") if p.get(k)}
    if face is None and abs(y) > 1e-9:
        on = s("孔口面")
        ops.append({"op": "plane", "id": on, "base": "Top", "offset": float(y)})
    if p.get("through"):
        end = {"end": "through_all"}
    elif p.get("depth") is None and kind == "tapped":
        end = {"depth": 2.0 * d}
    else:
        end = {"depth": _posnum(p, "depth", "hole_pattern.depth")}
    ops += [{"op": "sketch", "id": s("孔草图"), "on": on, "entities": ents(dia), **org},
            {"op": "cut", "id": s("孔"), "sketch": s("孔草图"), **end, **({"thread": "none"} if kind != "tapped" or mode == "none" else {})}]
    if kind == "counterbore":
        ops += [{"op": "sketch", "id": s("沉孔草图"), "on": on, "entities": ents(float(p.get("cbore_diameter") or SOCKET_SCREWS[d][6])), **org},
                {"op": "cut", "id": s("沉孔"), "sketch": s("沉孔草图"),
                 "depth": float(p.get("cbore_depth") or cbore_depth(d))}]
    if p.get("axes"):                                       # [V3.5] 每个孔的命名基准轴，装配时用来定位螺钉
        q = {"points": p["points"]} if "points" in p else {"pcd": p["pcd"], "count": p["count"], "start_angle": float(p.get("start_angle", 0)), **({"center": list(p["center"])} if p.get("center") else {})}
        ops.append({"op": "hole_axes", "id": str(p["axes"]), "radius": dia / 2, **q})
    if kind == "tapped" and mode != "none" and face is not None:   # 面上的孔：位置由刚切好的孔自己给出
        ops.append({"op": "thread", "id": s("螺纹"), "size": thread_label(d, P), "of": s("孔"), "external": False, "mode": mode,
                    "optional": not p.get("require_thread"), "require": bool(p.get("require_thread")),
                    **({"through": True} if p.get("through") else {"depth": float(p.get("thread_depth") or max(end.get("depth", 2 * d) - 2 * P, P))})})
    elif kind == "tapped" and mode != "none":               # [V3.7] 攻丝：默认环槽牙 + 装饰螺纹线
        td = p.get("thread_depth") or (None if p.get("through") else max(end.get("depth", 2 * d) - 2 * P, P))
        q = {"points": p["points"]} if "points" in p else {"pcd": p["pcd"], "count": p["count"], "start_angle": float(p.get("start_angle", 0)), **({"center": list(p["center"])} if p.get("center") else {})}
        th = {"op": "thread", "id": s("螺纹"), "size": thread_label(d, P), "of": s("孔"), "axis": "Y", "at": float(y), "external": False,
              "mode": mode, "optional": not p.get("require_thread"), "require": bool(p.get("require_thread")), **q}
        if td:
            th["depth"] = float(td)
        if p.get("turns"):
            th["turns"] = p["turns"]
        if p.get("through"):
            th["through"] = True
        solid = p.get("solid_thread") or mode == "helix"
        if solid:                                           # [V3.5] 第 1 个孔做成真实螺旋内螺纹（在轴和装饰线之后做）
            st = solid if isinstance(solid, dict) else {}
            if not td:
                raise ValueError("螺旋内螺纹需要 thread_depth（牙的深度）")
            c = _hole_centers(q)[0]
            up = 1 if st.get("opening", "+Y") == "+Y" else -1
            lift = float(st.get("lift", 0))                 # 起点抬高量，用来和外螺纹对相位（0 ≤ lift < P）
            y0 = float(y) - td + lift if up > 0 else float(y) - P + lift
            th["helix"] = {"op": "thread_helix", "id": s("实体内螺纹"), "internal": True, "center": c, "diameter": float(d), "pitch": P,
                           "drill": dia, "y0": round(y0, 5), "length": round(td - lift if up > 0 else td, 5)}
            _check_helix(th["helix"], None, None, None)
        ops.append(th)
    return ops
