# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.6 零件特征】异形孔向导标准孔、筋、拔模、线性阵列、角度基准面、参考点、钣金（基体法兰/边线法兰/草图折弯/展开/DXF）
#
#   {"op":"hole_wizard","id":"H1","kind":"tapped","size":"M6","on":"top","points":[[20,10],[-20,10]],"depth":15}
#        kind: tapped 螺纹孔 / clearance 螺钉过孔 / counterbore 圆柱沉头 / countersink 锥形沉头 / drill 钻孔
#        通孔写 "through_all":true；一圈孔写 "pcd":60,"count":6,"start_angle":0,"center":[0,0] 代替 points
#   {"op":"rib","sketch":"s5","thickness":6}                                    开口草图线做筋
#   {"op":"draft","angle":2,"faces":选择器,"neutral":"bottom","taper":"in"}      拔模；in 减料 out 加料
#   {"op":"linear_pattern","features":["f1"],"direction":"X","count":4,"spacing":20,"direction2":"Z","count2":2,"spacing2":15}
#   {"op":"plane","id":"P1","base":"Front","axis":"A1","angle":30}              绕轴转角度的基准面
#   {"op":"plane","id":"P2","base":{"face":"top"},"offset":0}                   实体面上（或偏移）的基准面
#   {"op":"ref_point","id":"pt1","face":"top"}                                  面中心参考点；边上用 {"edge":…,"percent":50}
#   {"op":"base_flange","sketch":"s1","thickness":2,"radius":2,"k_factor":0.44,"depth":100}  钣金基体（开口轮廓要 depth）
#   {"op":"edge_flange","edge":选择器,"length":25,"angle":90}                    边线法兰
#   {"op":"sketched_bend","sketch":"s2","angle":90}                              按草图线折弯
#   {"op":"flat_pattern","flat":true}                                            展开 / 折回
#
# 异形孔类型号、孔位二次修正、钣金参数和选择标记的取值参考了 solidworks-mcp-python 2.2.0（MIT，Copyright (c) 2025 ESPO Corporation），
# 代码按本项目结构重写；许可全文见 docs\第三方许可.txt。

HOLE_KINDS = {"counterbore": 0, "countersink": 1, "clearance": 2, "drill": 2, "tapped": 4}
HOLE_KIND_CN = {"圆柱沉头孔": "counterbore", "柱形沉头孔": "counterbore", "圆柱沉头": "counterbore",
                "锥形沉头孔": "countersink", "锥孔": "countersink", "锥形沉头": "countersink",
                "过孔": "clearance", "钻孔": "drill", "螺纹孔": "tapped", "螺孔": "tapped"}
HOLE_STANDARDS = {"iso": 8, "gb": 13, "din": 4, "ansi_metric": 1, "jis": 9, "ansi_inch": 0}
# (标准, 类型) → 异形孔向导的紧固件序号
HOLE_FASTENERS = {
    "iso": {"drill": 143, "clearance": 144, "counterbore": 139, "countersink": 141, "tapped": 147},
    "gb": {"drill": 355, "clearance": 356, "counterbore": 361, "countersink": 362, "tapped": 359},
    "din": {"drill": 72, "clearance": 73, "counterbore": 67, "countersink": 69, "tapped": 76},
    "ansi_metric": {"drill": 39, "clearance": 40, "counterbore": 33, "countersink": 36, "tapped": 43},
    "jis": {"drill": 160, "clearance": 161, "counterbore": 156, "countersink": 158, "tapped": 164},
    "ansi_inch": {"drill": 18, "clearance": 22, "counterbore": 9, "countersink": 15, "tapped": 27}}
THREAD_SHARE = 0.8          # 盲螺纹孔的螺纹最深到孔深的 80%：等于孔深时 SolidWorks 会报零长度线


def _new_solid(self, label, tries, hint, want=None):
    """依次尝试 tries=[(说明, 函数)]，按体积变化判断特征是否真的起作用；没变化或方向不对就删掉再试下一种。
    want: +1 要求体积增加，-1 要求减少，None 只要有变化。返回 (特征, 体积变化 mm³, 说明)。"""
    m, errs = self.model, []
    for desc, fn in tries:
        before, v0 = feature_count(m), volume(m)
        try:
            r = fn()
        except SwError:
            raise
        except Exception as e:  # noqa: BLE001
            errs.append(f"{desc}: {err_text(e)[:120]}")
            r = None
        m.ClearSelection2(True)
        f = last_feature(m) if feature_count(m) > before else None
        if f is None:
            errs.append(f"{desc}: 未生成特征" + ("" if r is None else "（接口有返回但特征树没变）"))
            continue
        dv = volume(m) - v0
        if abs(dv) > max(1e-13, v0 * 1e-7) and (want is None or dv * want > 0):
            return f, dv / MM ** 3, desc
        errs.append(f"{desc}: 体积变化 {dv / MM ** 3:.3g} mm³，不符合预期，已撤销")
        delete_feature_obj(m, f, absorbed=False)
    raise SwError(f"{label}失败", "FEATURE_FAILED", hint, attempts=errs[:8])


# ---------------- 异形孔向导 ----------------
def _hole_size(size, kind, standard) -> str:
    """把 M6、6、Φ6.6、M8x1.25 统一成孔库里的写法：粗牙不写螺距，钻孔写 Ø6.6。"""
    s = str(size).strip().replace("×", "x").replace("X", "x")
    mt = re.fullmatch(r"[Mm]?\s*(\d+(?:\.\d+)?)(?:\s*x\s*(\d+(?:\.\d+)?))?", s)
    if kind == "drill":
        d = re.fullmatch(r"[ΦφØø⌀]?\s*(\d+(?:\.\d+)?)", s)
        if d and standard != "ansi_inch":
            return f"Ø{float(d.group(1)):.1f}"
        return s
    if mt:
        d, p = float(mt.group(1)), mt.group(2)
        coarse = {1.6: 0.35, 2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2, 16: 2,
                  18: 2.5, 20: 2.5, 22: 2.5, 24: 3, 27: 3, 30: 3.5, 33: 3.5, 36: 4, 42: 4.5, 48: 5}
        if p is not None and coarse.get(d) != float(p):
            return f"M{d:g}x{float(p):g}"
        return f"M{d:g}"
    return s


def _hole_points(op) -> list:
    if op.get("points"):
        return [list(_pt(p, "points[]")) for p in op["points"]]
    c = _pt(op.get("center", [0, 0]), "center", False)
    pcd, n, a0 = _posnum(op, "pcd"), op.get("count"), float(op.get("start_angle", 0)) * DEG
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("count 必须是 ≥1 的整数")
    return [[c[0] + pcd / 2 * math.cos(a0 + 2 * math.pi * k / n), c[1] + pcd / 2 * math.sin(a0 + 2 * math.pi * k / n)]
            for k in range(n)]


def _check_hole_wizard(op, sketches, planes, ids):
    kind = HOLE_KIND_CN.get(op.get("kind"), op.get("kind"))
    if kind == "沉头孔":
        raise ValueError("沉头孔有两种，请写清楚：圆柱头螺钉用 counterbore（圆柱沉头孔），沉头螺钉用 countersink（锥形沉头孔）")
    if kind not in HOLE_KINDS:
        raise ValueError(f"hole_wizard.kind 应为 {sorted(HOLE_KINDS)}")
    if str(op.get("standard", "iso")).lower() not in HOLE_STANDARDS:
        raise ValueError(f"hole_wizard.standard 应为 {sorted(HOLE_STANDARDS)}")
    if op.get("size") in (None, ""):
        raise ValueError("hole_wizard 需要 size，如 M6；钻孔写直径，如 6.5")
    validate_face_spec(op.get("on", "top"), "hole_wizard.on")
    if bool(op.get("points")) == ("pcd" in op):
        raise ValueError("hole_wizard 需要 points:[[a,b],…]，或 pcd+count（一圈孔），二选一")
    _hole_points(op)
    if bool(op.get("through_all")) == ("depth" in op):
        raise ValueError("hole_wizard 需要 depth（盲孔深）或 through_all:true，二选一")
    if "depth" in op:
        _posnum(op, "depth")
    if "thread_depth" in op:
        td = _posnum(op, "thread_depth")
        if kind != "tapped" or ("depth" in op and td >= op["depth"]):
            raise ValueError("thread_depth 只用于螺纹孔，且必须小于 depth")
    if op.get("thread") is not None:
        thread_mode(op["thread"])
    if op.get("origin") not in (None, "part", "center", "corner"):
        raise ValueError("hole_wizard.origin 应为 part / center / corner")
    if "fastener" in op and not isinstance(op["fastener"], int):
        raise ValueError("fastener 是孔库里的类型序号（整数），一般不用写")


def _hole_position_sketch(self, feat, first_m):
    """孔特征下面有两个草图：孔型和孔位；按第一个孔的坐标认出孔位草图。"""
    sub, best = try_call(feat, "GetFirstSubFeature"), None
    guard = 0
    while sub is not None and guard < 50:
        guard += 1
        if call(sub, "GetTypeName2") in ("ProfileFeature", "3DProfileFeature"):
            sk = try_call(sub, "GetSpecificFeature2")
            pts = list(try_call(sk, "GetSketchPoints2") or ()) if sk is not None else []
            if pts:
                xf = Xform(self.app, sk)
                at = xf._pt(first_m, xf.m2s)
                d = min(math.dist((float(p.X), float(p.Y), float(p.Z)), at) for p in pts)
                if best is None or d < best[0]:
                    best = (d, sub, sk, xf)
        sub = try_call(sub, "GetNextSubFeature")
    if best is None or best[0] > 5e-4:
        raise SwError("找不到孔位草图", "FEATURE_FAILED", "改用普通草图画圆再切除")
    return best[1:]


@builder_op("hole_wizard", check=_check_hole_wizard)
def _op_hole_wizard(self, op):
    m, fm = self.model, self.model.FeatureManager
    kind = HOLE_KIND_CN.get(op["kind"], op["kind"])
    std = str(op.get("standard", "iso")).lower()
    size = _hole_size(op["size"], kind, std)
    faces = [r for r in resolve_faces(m, op.get("on", "top")) if r["type"] == "plane"]
    if not faces:
        raise SwError("孔只能打在平面上", "SELECTOR_EMPTY", "换一个平面选择器")
    face = max(faces, key=lambda r: r["area"])
    shift = (0.0, 0.0)
    if op.get("origin") in ("center", "corner"):            # [V3.10] 从面中心 / 左下角算
        ij = [i for i in range(3) if i != dominant_axis(face["normal"])]
        shift = tuple(round((face["box"][i] + face["box"][i + 3]) / 2 / MM if op["origin"] == "center" else face["box"][i] / MM, 4) for i in ij)
    pts = [map_point_to_model([p[0] + shift[0], p[1] + shift[1]] if len(p) == 2 else p, face["point"], face["normal"]) for p in _hole_points(op)]
    for p, u in zip(pts, _hole_points(op)):
        q = floats(try_call(face["_obj"], "GetClosestPointOn", *p))
        if q and math.dist(q[:3], p) > 1e-5:
            raise SwError(f"孔位 {[round(v, 3) for v in u]} 不在所选的面上", "INVALID_RECIPE",
                          "检查坐标写法：在 Top 面写 [X,Z]，Front 写 [X,Y]，Right 写 [Y,Z]；或换一个面")
    through = bool(op.get("through_all"))
    depth = -1.0 if through else float(op["depth"]) * MM
    fast = int(op.get("fastener") or HOLE_FASTENERS[std][kind])
    box = part_box(m)
    diag = math.dist(box[:3], box[3:6]) + MM if box else 1.0

    def make(end, d):
        m.ClearSelection2(True)
        x, y, z = pts[0]
        # 孔打在点选的位置上，所以这里必须按坐标选面，不能直接选面对象
        if not call(m.Extension, "SelectByID2", "", "FACE", x, y, z, False, 0, nothing(), 0):
            select_records(m, [face], "FACE", 0)
        return call(fm, "HoleWizard5", HOLE_KINDS[kind], HOLE_STANDARDS[std], fast, size, end, -1.0, d, -1.0,
                    -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0,
                    "", False, True, True, True, True, False)
    tries = [("贯穿", lambda: make(1, depth)), ("按零件对角线深度", lambda: make(0, diag))] if through else \
        [("盲孔", lambda: make(0, depth))]
    f, _, how = _new_solid(self, f"异形孔 {kind} {size}", tries,
                           f"确认孔库里有 {std} {size}（hole_sizes 可查常用规格）、面是平的、孔没有超出面；"
                           "也可用 hole_pattern 模板（草图切除，不依赖孔库）", want=-1)
    self.ctx.__dict__.setdefault("hole_mouth", {})[op.get("id")] = [[v / MM for v in p] for p in pts]
    try:
        data = try_call(f, "GetDefinition") if kind == "tapped" else None
        if data is not None and op.get("thread") != "none" and getattr(data, "CosmeticThreadType", None) == 0:      # [V3.7] 孔库默认没带装饰螺纹线时补上
            try_call(data, "AccessSelections", m, nothing())
            data.CosmeticThreadType = 1
            if not try_call(f, "ModifyDefinition", data, m, nothing()):
                try_call(data, "ReleaseSelectionAccess")
        if kind == "tapped" and not through:
            data = try_call(f, "GetDefinition")
            cur = getattr(data, "ThreadDepth", None) if data is not None else None
            want = min(float(op["thread_depth"]) * MM if "thread_depth" in op else (cur or 0), depth * THREAD_SHARE)
            if cur is not None and abs(cur - want) > 1e-7:
                try_call(data, "AccessSelections", m, nothing())
                data.ThreadDepth = want
                if not try_call(f, "ModifyDefinition", data, m, nothing()):
                    try_call(data, "ReleaseSelectionAccess")
                    self.warnings.append(f"{op.get('id') or '螺纹孔'}：螺纹深度没有改成 {want / MM:g} mm，请核对")
        sub, sk, xf = _hole_position_sketch(self, f, pts[0])
        local = [xf._pt(p, xf.m2s) for p in pts]
        first = min(try_call(sk, "GetSketchPoints2"), key=lambda p: math.dist((float(p.X), float(p.Y)), local[0][:2]))
        if len(local) > 1 or math.dist((float(first.X), float(first.Y)), local[0][:2]) > 1e-7:
            m.ClearSelection2(True)
            call(sub, "Select2", False, 0)
            call(m, "EditSketch")
            sm = m.SketchManager
            try:
                sm.AddToDB = True                      # 不捕捉，点落在给定坐标
                call(first, "SetCoords", local[0][0], local[0][1], 0.0)
                for q in local[1:]:
                    call(sm, "CreatePoint", q[0], q[1], 0.0)
            finally:
                sm.AddToDB = False
                call(sm, "InsertSketch", True)
        got = len(try_call(sk, "GetSketchPoints2") or ())
        if got != len(pts):
            raise SwError(f"孔位数量不对：要 {len(pts)} 个，草图里有 {got} 个点", "FEATURE_FAILED")
    except Exception:
        delete_feature_obj(m, f, absorbed=True)
        raise
    check_hole_walls(self, op, f, [([v / MM for v in p], None) for p in pts])
    self.ctx.__dict__.setdefault("hole_cuts", {})[op.get("id")] = sorted({round(c["r"], 4) for x in (try_call(f, "GetFaces") or ())[:12] if (c := cylinder_info(x))}) if getattr(self, "guard", False) else []
    self.log(f"标准孔 {self._name(f, op)}：{std} {kind} {size} × {len(pts)}，"
             f"{'通孔' if through else '深 ' + format(op['depth'], 'g')}（{how}）")


# ---------------- 筋 ----------------
def _need_sketch(op, sketches, label):
    sk = op.get("sketch", "last")
    if (sk == "last" and not sketches) or (sk != "last" and sk not in sketches):
        raise ValueError(f"{label}.sketch 引用了不存在的草图 {sk!r}")


def _check_rib(op, sketches, planes, ids):
    _need_sketch(op, sketches, "rib")
    _posnum(op, "thickness")
    if op.get("side", "both") not in ("both", "one", "other"):
        raise ValueError("rib.side 应为 both / one / other")


@builder_op("rib", check=_check_rib)
def _op_rib(self, op):
    m, fm = self.model, self.model.FeatureManager
    _, sname = self._sketch_ref(op)
    t, side = float(op["thickness"]) * MM, op.get("side", "both")
    norm = bool(op.get("normal_to_sketch", False))

    def make(flip, nrm):
        select_feature(m, sname)
        return call(fm, "InsertRib", side == "both", side == "other", t, 0, flip, False, False, 0.0, nrm, False)
    flip0 = bool(op.get("flip", False))
    tries = [(f"flip={fl} normal={nr}", lambda fl=fl, nr=nr: make(fl, nr)) for nr in (norm,) for fl in (flip0, not flip0)]
    f, dv, how = _new_solid(self, "筋", tries, "筋的草图应是一条开口线，两端延长后能碰到实体；草图面要穿过零件", want=1)
    self.log(f"筋 {self._name(f, op)}：厚 {op['thickness']}，加料 {dv:.0f} mm³（{how}）")


# ---------------- 拔模 ----------------
def _check_draft(op, sketches, planes, ids):
    a = op.get("angle")
    if not _num(a) or not 0 < a < 60:
        raise ValueError("draft.angle 必须在 (0, 60)")
    validate_face_spec(op.get("faces"), "draft.faces")
    ne = op.get("neutral")
    if not _plane_known(ne, planes):
        validate_face_spec(ne, "draft.neutral")
    if op.get("taper", "in") not in ("in", "out"):
        raise ValueError("draft.taper 应为 in（体积变小）或 out（体积变大）")


@builder_op("draft", check=_check_draft)
def _op_draft(self, op):
    m, fm = self.model, self.model.FeatureManager
    faces = resolve_faces(m, op["faces"])
    ang = float(op["angle"]) * DEG
    ne = op["neutral"]
    is_face = isinstance(ne, dict) or str(ne).strip().lower() in FACE_ALIASES or str(ne).strip() in FACE_ALIASES
    if is_face:
        nf = [r for r in resolve_faces(m, ne) if r["type"] == "plane"]
        if not nf:
            raise SwError("中性面必须是平面", "SELECTOR_EMPTY", "换一个平面选择器")
        neutral = max(nf, key=lambda r: r["area"])

    def make(flip):
        m.ClearSelection2(True)
        if is_face:
            select_records(m, [neutral], "FACE", 1)
        elif not call(self.sess.resolve_plane(m, self.ctx, ne), "Select2", False, 1):
            raise SwError(f"无法选中中性面 {ne}", "FEATURE_FAILED")
        select_records(m, faces, "FACE", 2, append=True)
        return call(fm, "InsertMultiFaceDraft", ang, flip, False, 0, False, False)
    want = -1 if op.get("taper", "in") == "in" else 1
    f, dv, how = _new_solid(self, "拔模", [("正向", lambda: make(False)), ("反向", lambda: make(True))],
                            "拔模面要与中性面相交；带圆角的边先拔模再倒圆；减小角度再试", want=want)
    self.log(f"拔模 {self._name(f, op)}：{op['angle']}° × {len(faces)} 个面，体积 {dv:+.0f} mm³（{how}）")


# ---------------- 线性阵列 ----------------
_DIR_PLANES = {"X": ["Front", "Top"], "Y": ["Front", "Right"], "Z": ["Top", "Right"]}


def _check_dir(d, ids, label):
    if isinstance(d, dict):
        if set(d) != {"edge"}:
            raise ValueError(f"{label} 为对象时只能是 {{\"edge\": 边选择器}}")
        validate_edge_spec(d["edge"], f"{label}.edge")
    elif not (isinstance(d, str) and (d.upper().lstrip("+-") in _DIR_PLANES or d in ids)):
        raise ValueError(f"{label} 应为 X/-X/Y/-Y/Z/-Z、基准轴 id 或 {{\"edge\":选择器}}")


def _check_lpattern(op, sketches, planes, ids):
    refs = op.get("features") or op.get("bodies")
    if not isinstance(refs, list) or not refs or bool(op.get("features")) == bool(op.get("bodies")):
        raise ValueError("linear_pattern 需要 features:[特征 id] 或 bodies:[生成实体的特征 id]，二选一")
    for r in refs:
        if r not in ids:
            raise ValueError(f"linear_pattern 引用了不存在的特征 id {r!r}")
    for k, need in (("", True), ("2", "direction2" in op)):
        if not need:
            continue
        _check_dir(op.get("direction" + k), ids, "linear_pattern.direction" + k)
        n = op.get("count" + k)
        if not isinstance(n, int) or isinstance(n, bool) or n < 2:
            raise ValueError(f"linear_pattern.count{k} 必须是 ≥2 的整数")
        _posnum(op, "spacing" + k)
    check_skip(op, op["count"], op["count2"] if "direction2" in op else 1)


def check_skip(op, count, count2=1):
    """[V3.9] skip：阵列里不要的位置，从 1 数起，1 是原来的那个。双向阵列写 [第几列, 第几行]。返回 [(i, j)]。"""
    sk = op.get("skip")
    if sk is None:
        return []
    if not isinstance(sk, list) or not sk:
        raise ValueError("skip 应为数组，如 [3,5]；双向阵列写 [[2,1],[3,2]]")
    out = []
    for v in sk:
        p = v if isinstance(v, list) else [v, 1]
        if len(p) != 2 or any(not isinstance(x, int) or isinstance(x, bool) for x in p) or not (1 <= p[0] <= count and 1 <= p[1] <= count2):
            raise ValueError(f"skip 里的 {v!r} 超出范围（1~{count}" + (f"，1~{count2}" if count2 > 1 else "") + "）")
        if count2 > 1 and not isinstance(v, list):
            raise ValueError("双向阵列的 skip 要写 [第几列, 第几行]")
        if tuple(p) == (1, 1):
            raise ValueError("skip 不能包含第 1 个（那是原来的特征）")
        out.append(tuple(p))
    if len(set(out)) != len(out) or len(out) >= count * count2 - 1:
        raise ValueError("skip 有重复，或者把阵列全跳过了")
    return out


def apply_skip(self, f, flat, n, total, v0):
    """[V3.9] 把跳过的位置写进阵列特征，读回数量并按体积核对：跳过后的变化量应等于剩下个数的比例。"""
    m = self.model
    dv = volume(m) - v0
    d = call(f, "GetDefinition")
    call(d, "AccessSelections", m, nothing())
    try:
        d.SkippedItemArray = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_I4, flat) if HAVE_COM else list(flat)
        done = call(f, "ModifyDefinition", d, m, nothing())
    except Exception:
        try_call(d, "ReleaseSelectionAccess")
        raise
    got = try_call(call(f, "GetDefinition"), "GetSkippedItemCount")
    dv2 = volume(m) - v0
    if not done or got != n:
        delete_feature_obj(m, f, absorbed=False)
        raise SwError(f"阵列跳过没有生效：要跳过 {n} 个，读回 {got}", "FEATURE_FAILED", "不用 skip 时阵列是好的；也可以改成分开的几个特征")
    want = dv * (total - 1 - n) / (total - 1)
    if abs(dv2 - want) > abs(dv) * 0.02:
        self.warnings.append(f"跳过 {n} 个之后，体积变化 {dv2 / MM ** 3:.1f}，按个数算应为 {want / MM ** 3:.1f} mm³：各个位置切到的材料不一样多，请看图确认跳过的位置")


def _dir_ref(self, d):
    """返回 (要选的对象, 是否需要反向)。X/Y/Z 用两基准面交线建的基准轴，读轴的实际方向决定要不要反向。"""
    m = self.model
    if isinstance(d, dict):
        e = resolve_edges(m, d["edge"])[0]
        if e["type"] != "line":
            raise SwError("阵列方向要选直边", "INVALID_RECIPE")
        return e, False
    key = d.upper().lstrip("+-")
    if key not in _DIR_PLANES or d in self.ctx.features:
        return self._feature_by_id(d), False
    aid = "主轴线" if key == "Y" else f"方向轴{key}"
    if aid not in self.ctx.features:
        _op_axis(self, {"op": "axis", "id": aid, "planes": _DIR_PLANES[key]})
    ax = self._feature_by_id(aid)
    spec = try_call(ax, "GetSpecificFeature2")
    p = floats(try_call(spec, "GetRefAxisParams")) if spec is not None else None
    sign = 1.0
    if p and len(p) >= 6:
        sign = 1.0 if p["XYZ".index(key) + 3] - p["XYZ".index(key)] >= 0 else -1.0
    return ax, (sign < 0) != d.startswith("-")


@builder_op("linear_pattern", check=_check_lpattern)
def _op_linear_pattern(self, op):
    m, fm = self.model, self.model.FeatureManager
    two = "direction2" in op
    dirs = [_dir_ref(self, op["direction"])] + ([_dir_ref(self, op["direction2"])] if two else [])
    by_body = bool(op.get("bodies"))
    refs = [self._feature_by_id(r) for r in (op.get("bodies") or op.get("features"))]
    n1, n2 = int(op["count"]), int(op["count2"]) if two else 1
    s1, s2 = float(op["spacing"]) * MM, float(op["spacing2"]) * MM if two else 0.0
    nb = len(_bodies(m))

    def make():
        m.ClearSelection2(True)
        for k, (o, _) in enumerate(dirs):
            if isinstance(o, dict):
                select_records(m, [o], "EDGE", 1 + k, "mid", append=True)
            elif not call(o, "Select2", True, 1 + k):
                raise SwError("无法选中阵列方向", "FEATURE_FAILED")
        if by_body:
            data = try_call(m.SelectionManager, "CreateSelectData")
            if data is not None:
                data.Mark = 256
            bodies = [b for r in refs for b in _feature_bodies(r)]
            call(m.Extension, "MultiSelect2", arr_disp(bodies), True, data if data is not None else nothing())
        else:
            for r in refs:
                if not call(r, "Select2", True, 4):
                    raise SwError("无法选中要阵列的特征", "FEATURE_FAILED")
        fl = [bool(f) for _, f in dirs] + [False]
        return call(fm, "FeatureLinearPattern5", n1, s1, n2, s2, fl[0], fl[1], "", "", bool(op.get("geometry")), False, False, False,
                    False, False, False, False, False, False, 0.0, 0.0, False, False)
    skip, v0 = check_skip(op, n1, n2), volume(m)
    f, dv, _ = _new_solid(self, "线性阵列", [("FeatureLinearPattern5", make)],
                          "检查阵列后的特征是否还在零件上、间距是否正确；方向反了在 direction 前加负号")
    if skip:
        apply_skip(self, f, [v for p in skip for v in p], len(skip), n1 * n2, v0)
        dv = (volume(m) - v0) / MM ** 3
    if by_body and len(_bodies(m)) != nb + (n1 * n2 - 1 - len(skip)) * len(refs):
        self.warnings.append(f"线性阵列后实体数为 {len(_bodies(m))}，可能有实体相连")
    check_copy_walls(self, op, f)
    self.log(f"线性阵列 {self._name(f, op)}：{n1}×{n2}{f"，跳过 {len(skip)} 个" if skip else ""}，体积 {dv:+.0f} mm³")


# ---------------- 角度基准面 / 面上基准面 / 参考点 ----------------
def plane_is_ext(op) -> bool:
    return "angle" in op or "mid" in op or isinstance(op.get("base"), dict)


def check_plane_ext(op, planes, ids):
    if "mid" in op:                                         # [V3.9] 两个面的中间面
        return check_plane_mid(op, planes)
    b = op.get("base", "Top")
    if isinstance(b, dict):
        if set(b) != {"face"}:
            raise ValueError("plane.base 为对象时只能是 {\"face\": 选择器}")
        validate_face_spec(b["face"], "plane.base.face")
    elif not _plane_known(b, planes):
        raise ValueError(f"base={b!r} 不是已知基准面")
    if "angle" in op:
        if not _num(op["angle"]) or not 0 < abs(op["angle"]) < 180:
            raise ValueError("plane.angle 必须在 (-180, 180) 且不为 0")
        ax = op.get("axis")
        if isinstance(ax, dict):
            if set(ax) != {"edge"}:
                raise ValueError("plane.axis 为对象时只能是 {\"edge\": 边选择器}")
            validate_edge_spec(ax["edge"], "plane.axis.edge")
        elif ax not in ids:
            raise ValueError("带 angle 的 plane 需要 axis：前面 axis 操作的 id，或 {\"edge\": 边选择器}")
    elif not _num(op.get("offset", 0)):
        raise ValueError("plane.offset 应为数字")


def _plane_ext(self, op):
    if "mid" in op:
        return plane_mid(self, op)
    m, fm = self.model, self.model.FeatureManager
    b = op.get("base", "Top")
    m.ClearSelection2(True)
    if isinstance(b, dict):
        fc = [r for r in resolve_faces(m, b["face"]) if r["type"] == "plane"]
        if not fc:
            raise SwError("plane.base 所选面不是平面", "SELECTOR_EMPTY")
        select_records(m, [max(fc, key=lambda r: r["area"])], "FACE", 0)
    else:
        call(self.sess.resolve_plane(m, self.ctx, b), "Select2", False, 0)
    if "angle" in op:
        ax, a = op["axis"], float(op["angle"])
        if isinstance(ax, dict):
            select_records(m, resolve_edges(m, ax["edge"])[:1], "EDGE", 1, "mid", append=True)
        else:
            call(self._feature_by_id(ax), "Select2", True, 1)
        f = call(fm, "InsertRefPlane", 16 | (SW_REFPLANE_FLIP if a < 0 else 0), abs(a) * DEG, 4, 0.0, 0, 0.0)
        desc = f"与 {b if isinstance(b, str) else '所选面'} 夹角 {a:g}°"
    else:
        off = float(op.get("offset", 0))
        opts = 4 if off == 0 else SW_REFPLANE_DISTANCE | (SW_REFPLANE_FLIP if off < 0 else 0)
        f = call(fm, "InsertRefPlane", opts, abs(off) * MM, 0, 0.0, 0, 0.0)
        desc = f"在所选面上偏移 {off:g}"
    m.ClearSelection2(True)
    if f is None:
        raise SwError("创建基准面失败", "FEATURE_FAILED", "角度基准面的轴必须平行于 base 平面或在其上")
    self.ctx.planes[op["id"]] = self._name(f, op)
    self.log(f"基准面 {self.ctx.planes[op['id']]}：{desc}")


Builder._plane_ext = _plane_ext


def _check_ref_point(op, sketches, planes, ids):
    if not op.get("id"):
        raise ValueError("ref_point 需要 id")
    if ("face" in op) == ("edge" in op):
        raise ValueError("ref_point 需要 face（面中心）或 edge（边上一点）二选一")
    if "face" in op:
        validate_face_spec(op["face"], "ref_point.face")
    else:
        validate_edge_spec(op["edge"], "ref_point.edge")
        if "percent" in op and not (_num(op["percent"]) and 0 <= op["percent"] <= 100):
            raise ValueError("ref_point.percent 应在 0~100")
        if "distance" in op and not _num(op["distance"]):
            raise ValueError("ref_point.distance 应为数字")


@builder_op("ref_point", check=_check_ref_point)
def _op_ref_point(self, op):
    m, fm = self.model, self.model.FeatureManager
    before = feature_count(m)
    if "face" in op:
        select_records(m, resolve_faces(m, op["face"])[:1], "FACE", 0)
        args = (4, 0, 0.0, 1)
    else:
        select_records(m, resolve_edges(m, op["edge"])[:1], "EDGE", 0, "mid")
        args = (2, 0, float(op["distance"]) * MM, 1) if "distance" in op else (2, 1, float(op.get("percent", 50)), 1)
    try_call(fm, "InsertReferencePoint", *args)
    m.ClearSelection2(True)
    f = _new_feature_after(m, before, ())
    if f is None:
        raise SwError("创建参考点失败", "FEATURE_FAILED")
    self.log(f"参考点 {self._name(f, op)}")


# ---------------- 钣金 ----------------
def _is_sheet_metal(m) -> bool:
    return any(try_call(b, "IsSheetMetal") for b in _bodies(m))


def _need_sheet(m, label):
    if not _is_sheet_metal(m):
        raise SwError(f"{label}只能用在钣金件上", "WRONG_DOC_TYPE", "先用 base_flange 建钣金基体；普通实体不能直接折弯")


def _check_base_flange(op, sketches, planes, ids):
    _need_sketch(op, sketches, "base_flange")
    _posnum(op, "thickness")
    if "radius" in op:
        _posnum(op, "radius")
    if "depth" in op:
        _posnum(op, "depth")
    k = op.get("k_factor", 0.44)
    if not _num(k) or not 0 < k <= 1:
        raise ValueError("base_flange.k_factor 应在 (0, 1]")


@builder_op("base_flange", check=_check_base_flange)
def _op_base_flange(self, op):
    m, fm = self.model, self.model.FeatureManager
    _, sname = self._sketch_ref(op)
    t = float(op["thickness"]) * MM
    r, k = float(op.get("radius", op["thickness"])) * MM, float(op.get("k_factor", 0.44))
    sk = try_call(find_feature(m, sname), "GetSpecificFeature2")
    cs = list(try_call(sk, "GetSketchContours") or ()) if sk is not None else []
    if cs and "depth" not in op and not all(try_call(c, "IsClosed") for c in cs):
        raise SwError("开口轮廓的基体法兰需要 depth（拉伸长度）", "INVALID_RECIPE", "加 depth，或把草图画成闭合轮廓")
    base = bool(_bodies(m))

    def make():
        pcba = call(fm, "CreateCustomBendAllowance")
        pcba.Type = 2                                       # K 因子
        pcba.KFactor = k
        select_feature(m, sname)
        # 第 9 个参数 DirToUse 必须为 1，为 0 时不生成特征
        return call(fm, "InsertSheetMetalBaseFlange2", t, bool(op.get("reverse", False)), r,
                    float(op.get("depth", 0)) * MM, 0.0, False, 0, 0, 1, pcba, False, 0, 0.0, 0.0, 0.5, True,
                    base, True, True)
    f, dv, _ = _new_solid(self, "基体法兰", [("InsertSheetMetalBaseFlange2", make)],
                          "草图应只有一个轮廓；开口轮廓各线首尾相接；折弯半径不要大于边长", want=1)
    self.log(f"钣金基体 {self._name(f, op)}：板厚 {op['thickness']}，折弯半径 {r / MM:g}，K={k:g}，体积 {dv:.0f} mm³")


def _check_edge_flange(op, sketches, planes, ids):
    validate_edge_spec(op.get("edge"), "edge_flange.edge")
    _posnum(op, "length")
    a = op.get("angle", 90)
    if not _num(a) or not 0 < a < 180:
        raise ValueError("edge_flange.angle 必须在 (0, 180)")
    if "radius" in op:
        _posnum(op, "radius")
    if op.get("position", "material_inside") not in ("material_inside", "material_outside", "bend_outside"):
        raise ValueError("edge_flange.position 应为 material_inside / material_outside / bend_outside")


@builder_op("edge_flange", check=_check_edge_flange)
def _op_edge_flange(self, op):
    m, fm = self.model, self.model.FeatureManager
    _need_sheet(m, "边线法兰")
    e = resolve_edges(m, op["edge"])
    if len(e) != 1 or e[0]["type"] != "line":
        raise SwError(f"边线法兰一次选一条直边，现在选中 {len(e)} 条", "INVALID_RECIPE", "用 {\"near\":[x,y,z]} 指定那条边")
    edge, L, ang = e[0], float(op["length"]) * MM, float(op.get("angle", 90)) * DEG
    pos = {"material_inside": 1, "material_outside": 2, "bend_outside": 3}[op.get("position", "material_inside")]

    def make(flip):
        select_records(m, [edge], "EDGE", 0, "mid")
        obj = try_call(m.SelectionManager, "GetSelectedObject6", 1, -1) or edge["_obj"]
        sf = call(m, "InsertSketchForEdgeFlange", obj, ang, flip)
        if sf is None:
            raise SwError("无法为边线法兰建草图", "FEATURE_FAILED", "选钣金外侧的直边")
        call(sf, "Select2", False, 0)
        call(m, "EditSketch")
        sk, sm = call(m, "GetActiveSketch2"), m.SketchManager
        try:
            call(obj, "Select4", False, nothing())
            call(sm, "SketchUseEdge", False)
            ln = (try_call(sk, "GetSketchSegments") or [None])[0]
            if ln is None:
                raise SwError("边线没有投影到法兰草图", "FEATURE_FAILED")
            a, b = call(ln, "GetStartPoint2"), call(ln, "GetEndPoint2")
            ax, ay, bx, by = float(a.X), float(a.Y), float(b.X), float(b.Y)
            sm.AddToDB = True
            call(sm, "CreateLine", ax, ay, 0.0, ax, ay + L, 0.0)
            call(sm, "CreateLine", ax, ay + L, 0.0, bx, by + L, 0.0)
            call(sm, "CreateLine", bx, by + L, 0.0, bx, by, 0.0)
        finally:
            sm.AddToDB = False
            call(sm, "InsertSketch", True)
        opt = (0 if "radius" in op else 1) | (2 if flip else 0)
        return call(fm, "InsertSheetMetalEdgeFlange2", arr_disp([obj]), arr_disp([sk]), opt, ang,
                    float(op.get("radius", 0)) * MM, pos, L, 1, 0.5, 0.0, 0.0, 1, nothing())
    fl = bool(op.get("flip", False))
    f, dv, _ = _new_solid(self, "边线法兰", [("法兰", lambda: make(fl))],
                          "选钣金外侧直边；方向反了加 \"flip\":true；长度要大于板厚加折弯半径", want=1)
    self.log(f"边线法兰 {self._name(f, op)}：长 {op['length']}，{op.get('angle', 90)}°，体积 {dv:+.0f} mm³")


def _check_sketched_bend(op, sketches, planes, ids):
    _need_sketch(op, sketches, "sketched_bend")
    a = op.get("angle", 90)
    if not _num(a) or not 0 < a < 180:
        raise ValueError("sketched_bend.angle 必须在 (0, 180)")
    if "radius" in op:
        _posnum(op, "radius")


@builder_op("sketched_bend", check=_check_sketched_bend)
def _op_sketched_bend(self, op):
    m, fm = self.model, self.model.FeatureManager
    _need_sheet(m, "草图折弯")
    _, sname = self._sketch_ref(op)
    before, b0 = feature_count(m), part_box(m)
    d = call(fm, "CreateDefinition", 35)
    d.BendAngle = float(op.get("angle", 90)) * DEG
    d.UseDefaultBendRadius = "radius" not in op
    if "radius" in op:
        d.BendRadius = float(op["radius"]) * MM
    d.ReverseDirection = bool(op.get("reverse", False))
    select_feature(m, sname)
    f = try_call(fm, "CreateFeature", d)
    m.ClearSelection2(True)
    if f is None or feature_count(m) <= before:
        raise SwError("草图折弯失败", "FEATURE_FAILED", "草图应是画在钣金平面上、横穿整块板的一条直线")
    b1 = part_box(m)
    if b0 and b1 and math.dist(b0, b1) < 1e-7:
        delete_feature_obj(m, f, absorbed=False)
        raise SwError("折弯后外形没有变化，已撤销", "FEATURE_FAILED", "检查折弯线位置")
    self.log(f"草图折弯 {self._name(f, op)}：{op.get('angle', 90)}°，折后外形 "
             f"{[round((b1[i + 3] - b1[i]) / MM, 2) for i in range(3)] if b1 else '未知'}（哪一侧固定由 SolidWorks 决定，请看截图）")


def _flat_feature(m):
    fo = try_call(m.FeatureManager, "GetFlatPatternFolder")
    fs = list(try_call(fo, "GetFlatPatterns") or ()) if fo is not None else []
    if not fs:
        raise SwError("这个零件没有展开图特征", "WRONG_DOC_TYPE", "只有钣金件（base_flange 建的）可以展开")
    return fs[0]


def set_flat(m, flat: bool) -> dict:
    f = _flat_feature(m)
    st = 1 if flat else 0                                   # 解除压缩 = 展开
    call(f, "SetSuppression2", st, 1, nothing())
    try_call(m, "EditRebuild3")
    s = try_call(f, "IsSuppressed2", 1, nothing())
    s = s[0] if isinstance(s, (tuple, list)) else s
    if s is not None and bool(s) == flat:
        raise SwError(f"{'展开' if flat else '折回'}没有生效", "FEATURE_FAILED")
    b = part_box(m)
    return {"flat": flat, "feature": fname(f),
            "size_mm": [round((b[i + 3] - b[i]) / MM, 3) for i in range(3)] if b else None}


@builder_op("flat_pattern")
def _op_flat_pattern(self, op):
    r = set_flat(self.model, bool(op.get("flat", True)))
    self.log(f"钣金{'展开' if r['flat'] else '折回'}：外形 {r['size_mm']}")


@session_method
def sheet_metal_action(self, action, filename, include, preview):
    t0 = time.time()
    m, ctx, _ = self.active_doc((1,))
    _need_sheet(m, "展开图")
    if action in ("flatten", "fold"):
        r = set_flat(m, action == "flatten")
        return self.doc_result(m, ctx, {"sheet_metal": r}, preview, t0)
    ext = ".dwg" if action == "export_dwg" else ".dxf"
    path = try_call(m, "GetPathName") or ""
    if not path:                                            # 导出接口从零件文件读取，必须先存盘
        target = self.out_path(ctx.name, ".SLDPRT")
        if target.exists():
            target = self.out_path(f"{ctx.name}_{time.strftime('%H%M%S')}", ".SLDPRT")
        self._save_as(m, target, as_copy=False)
        self.rekey(m, ctx)
        path = str(target)
    elif try_call(m, "GetSaveFlag"):
        self.backup(m)
        try_call(m, "Save3", 1, byref_int(), byref_int())
    out = self.out_path(filename or f"{ctx.name}_展开", ext)
    if out.exists():
        raise SwError(f"文件已存在：{out}", "FILE_EXISTS", "换文件名")
    export_flat(m, path, out, include)
    return self.doc_result(m, ctx, {"file": str(out), "part": path, "include": include}, preview, t0)


@mcp_tool
async def sheet_metal(action: str = "flatten", filename: str | None = None, include: list[str] | None = None,
                      preview: bool = True):
    """钣金展开与下料图（当前零件必须是钣金件，用配方里的 base_flange / edge_flange / sketched_bend 建）。
    action: flatten 展开并返回展开尺寸；fold 折回；export_dxf / export_dwg 导出展开轮廓（会先把零件存盘）。
    include 可含 "bend_lines"（折弯线）、"sketches"（草图），默认带折弯线。"""
    if action not in ("flatten", "fold", "export_dxf", "export_dwg"):
        return SwError(f"未知 action {action}", "INVALID_RECIPE", "flatten / fold / export_dxf / export_dwg").to_dict()
    inc = ["bend_lines"] if include is None else list(include)
    return _with_preview(await _job("sheet_metal", lambda: SESSION.sheet_metal_action(action, filename, inc, preview)))


# ---------------- 孔规格查询 ----------------
def _hole_library_sizes(kind, std):
    """读 Toolbox 自带的孔库 swbrowser.sldedb（SQLite，只读）。exe 没带 sqlite3 时返回 None。"""
    try:
        import sqlite3
        import winreg
    except ImportError:
        return None
    dirs = []
    try:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                root = winreg.OpenKey(hive, r"Software\SolidWorks")
            except OSError:
                continue
            i = 0
            while True:
                try:
                    y = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                for sub, val, tail in (("General", "Toolbox Data Location", "lang"),
                                       ("Setup", "SolidWorks Folder", r"Toolbox\data utilities\lang")):
                    try:
                        with winreg.OpenKey(root, rf"{y}\{sub}") as k:
                            dirs.append((y, Path(winreg.QueryValueEx(k, val)[0]) / tail))
                    except OSError:
                        pass
    except Exception:  # noqa: BLE001
        return None
    pre = {"iso": "ISO", "gb": "GB", "din": "DIN", "ansi_metric": "AM", "jis": "JIS", "ansi_inch": "AI"}[std]
    code = HOLE_FASTENERS[std][kind]
    for _, d in sorted(dirs, key=lambda t: t[0], reverse=True):
        for f in sorted(d.glob("*/swbrowser.sldedb"), key=lambda p: p.parent.name.lower() != "english"):
            try:
                con = sqlite3.connect(f"{f.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
                try:
                    con.row_factory = sqlite3.Row
                    tabs = {r[0].lower(): r[0] for r in con.execute("select name from sqlite_master where type='table'")}
                    for t in (f"{pre}_Type_Holes", f"{pre}_TYPE_BS"):
                        if t.lower() not in tabs:
                            continue
                        for r in con.execute(f'select * from "{tabs[t.lower()]}"'):
                            r = {k.lower(): r[k] for k in r.keys()}
                            if int(r.get("swconst_enum_value") or -1) != code:
                                continue
                            dt = tabs.get(f"{pre}_{r.get('datatable')}".lower())
                            if dt:
                                return {"library": str(f), "type": r.get("name"),
                                        "sizes": [str(q["Size"]) for q in con.execute(f'select * from "{dt}"') if q["Size"]]}
                finally:
                    con.close()
            except Exception as e:  # noqa: BLE001
                log.debug("读孔库 %s 失败：%s", f, e)
    return None


@mcp_tool
async def hole_sizes(kind: str = "tapped", size: str | None = None, standard: str = "iso") -> dict:
    """查异形孔向导（配方 hole_wizard）能用的规格。kind: tapped/clearance/counterbore/countersink/drill；standard: iso/gb/din/ansi_metric/jis/ansi_inch。
    能读到本机 SolidWorks 孔库时列出库里的全部规格，读不到时给内置的 M2~M12 常用值；给 size（如 M6）返回底孔、过孔、沉头孔尺寸。"""
    k = HOLE_KIND_CN.get(kind, kind)
    std = str(standard).lower()
    if k not in HOLE_KINDS or std not in HOLE_STANDARDS:
        return SwError("kind 或 standard 不对", "INVALID_RECIPE",
                       f"kind={sorted(HOLE_KINDS)}，standard={sorted(HOLE_STANDARDS)}").to_dict()
    res = {"success": True, "kind": k, "standard": std}
    lib = await asyncio.to_thread(_hole_library_sizes, k, std)
    if lib:
        res.update(source="本机 SolidWorks 孔库", **lib)
    else:
        res.update(source="内置常用规格（没有读到本机孔库，实际能用的以 SolidWorks 为准）",
                   sizes=[f"M{d:g}" for d in sorted(SOCKET_SCREWS)] if k != "drill" else "任意直径，如 6.5")
    if size:
        s = _hole_size(size, k, std)
        res["size"] = s
        mt = re.match(r"M(\d+(?:\.\d+)?)", s)
        row = SOCKET_SCREWS.get(float(mt.group(1))) if mt else None
        if row:
            res["dimensions_mm"] = {"pitch": row[0], "tap_drill": row[7], "clearance_hole": row[5], "counterbore_diameter": row[6],
                                    "head_diameter": row[1], "head_height": row[2]}
        if lib:
            res["in_library"] = s.replace(" ", "").lower() in {x.replace(" ", "").lower() for x in lib["sizes"]}
    return res
