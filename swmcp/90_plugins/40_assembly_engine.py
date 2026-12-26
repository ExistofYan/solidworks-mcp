# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.4 装配引擎】按精确矩阵插入 → 读回核对位置 → 用基准轴/基准面加真实配合 → 逐条检查位置有没有被配合带跑 → 验证
#
# 布局（layout）格式，每个零部件一项：
#   {"inst":"刚轮","path":"D:\\...\\刚轮.SLDPRT","pos":[x,y,z],"rotate":{"axis":"X","deg":180},
#    "fixed":false,"host":"壳体",                         host：跟随哪个零件（螺钉、键），不求解配合，直接固定/锁定
#    "mate":{"to":"壳体","datum":"Top","to_datum":"刚轮安装面","distance":0,"axis":true,"lock_rotation":true}}
# datum/to_datum 可写 Front/Top/Right 或零件里命名的基准面。零件没有“主轴线”时自动改用 Front/Right 两个面对齐。

POS_TOL = 0.01        # mm，配合后允许的位置偏差
MATE_NAMES = {"coincident": 0, "concentric": 1, "perpendicular": 2, "parallel": 3, "tangent": 4, "distance": 5, "angle": 6,
              "gear": 10, "lock": 16}
CONSTRAINED = {1: "未知", 2: "欠定义", 3: "完全定义", 4: "过定义", 5: "不可解", 6: "无效解"}


def rotation_rows(rotate) -> list:
    """{"axis":"X|Y|Z","deg":角度} 或它们的列表 → 9 位旋转（SolidWorks 行向量约定：第 i 行 = 零件第 i 轴在装配体中的方向）。"""
    R = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    for r in ([rotate] if isinstance(rotate, dict) else (rotate or [])):
        ax = str(r.get("axis", "")).upper()
        if ax not in ("X", "Y", "Z") or not _num(r.get("deg")):
            raise ValueError("rotate 应为 {\"axis\":\"X|Y|Z\",\"deg\":角度}")
        c, s_ = math.cos(r["deg"] * DEG), math.sin(r["deg"] * DEG)
        Q = {"X": [[1, 0, 0], [0, c, s_], [0, -s_, c]], "Y": [[c, 0, -s_], [0, 1, 0], [s_, 0, c]],
             "Z": [[c, s_, 0], [-s_, c, 0], [0, 0, 1]]}[ax]
        R = [[sum(R[i][k] * Q[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return [round(v, 12) for row in R for v in row]


def layout_matrix(q: dict) -> list:
    return [float(v) for v in q["rot"]] + [float(v) * MM for v in q["pos"]] + [1.0, 0.0, 0.0, 0.0]


def normalize_layout(items) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise SwError("layout 应为非空列表", "INVALID_RECIPE", "每项 {inst, path, pos, rotate?, mate?}")
    out, seen, errs = [], set(), []
    for i, q in enumerate(items):
        try:
            if not isinstance(q, dict) or not q.get("path"):
                raise ValueError("缺少 path")
            inst = str(q.get("inst") or f"{Path(str(q['path'])).stem}#{i + 1}")
            if inst in seen:
                raise ValueError(f"实例名 {inst} 重复")
            pos = q.get("pos", [0, 0, 0])
            if not isinstance(pos, (list, tuple)) or len(pos) != 3 or not all(_num(v) for v in pos):
                raise ValueError("pos 应为 [x,y,z]（mm）")
            rot = q.get("rot") or rotation_rows(q.get("rotate"))
            if len(rot) != 9 or not all(_num(v) for v in rot):
                raise ValueError("rot 应为 9 个数字")
            mate = q.get("mate")
            for ref in [(mate or {}).get("to"), q.get("host")]:
                if ref and ref not in seen:
                    raise ValueError(f"引用的 {ref} 必须排在前面")
            seen.add(inst)
            out.append({"inst": inst, "part": q.get("part") or inst, "path": str(q["path"]), "pos": [float(v) for v in pos],
                        "rot": [float(v) for v in rot], "mate": mate, "host": q.get("host"), "group": q.get("group"),
                        "fixed": bool(q.get("fixed", i == 0))})
        except ValueError as e:
            errs.append(f"layout[{i}]：{e}")
    if errs:
        raise SwError("；".join(errs[:8]), "INVALID_RECIPE", "按提示修正布局")
    return out


@session_method
def asm_new(self, name: str):
    app = self.connect()
    asm = call(app, "NewDocument", self.find_template_kind(app, SW_DOC_ASM), 0, 0.0, 0.0)
    if asm is None:
        raise SwError("新建装配体失败", "COM_ERROR", "检查装配体模板")
    if CFG.thread_style == "cosmetic":                       # 只画装饰螺纹线时，装配体也要打开着色显示才看得见
        show_threads(asm)
    ctx = self.ctx_for(asm)
    ctx.name, ctx.foreign = safe_name(name), False
    return asm, ctx


@session_method
def asm_preload(self, paths) -> None:
    """插入前把零件读进内存。先关掉“打开即显示窗口”，25 个零件不用弹 25 个窗口。"""
    app = self.app
    hidden = False
    try:
        call(app, "DocumentVisible", False, SW_DOC_PART)
        hidden = True
    except Exception:
        pass
    try:
        for p in paths:
            if not Path(p).is_file():
                raise SwError(f"文件不存在：{p}", "FILE_NOT_FOUND", "先把缺的零件建好")
            if try_call(app, "GetOpenDocumentByName", str(p)) is None:
                d = try_call(app, "OpenDoc6", str(p), DOC_EXT.get(Path(p).suffix.lower(), 1), SW_SAVE_SILENT, "", byref_int(), byref_int())
                if d is None:
                    raise SwError(f"无法打开 {p}", "OPEN_FAILED", "检查零件文件是否损坏")
    finally:
        if hidden:
            try_call(app, "DocumentVisible", True, SW_DOC_PART)


@session_method
@timed("插入零部件")
def asm_insert(self, asm, items: list[dict]) -> dict:
    """插入全部零部件并读回矩阵核对。返回 {inst: {"name","ok","error_mm"}}。"""
    self.asm_preload(sorted({q["path"] for q in items}))
    self.activate(asm)
    comps = None
    if HAVE_COM:
        names = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_BSTR, [q["path"] for q in items])
        csys = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_BSTR, ["" for _ in items])
    else:
        names, csys = [q["path"] for q in items], ["" for _ in items]
    before = len(try_call(asm, "GetComponents", True) or ())
    got = try_call(asm, "AddComponents3", names, arr_r8([v for q in items for v in layout_matrix(q)]), csys)
    got = list(got) if got else []
    if len(got) == len(items) and all(c is not None for c in got):
        comps = got
    elif len(try_call(asm, "GetComponents", True) or ()) > before:
        raise SwError("批量插入只成功了一部分，已停止", "FEATURE_FAILED", "关闭这个装配体后重新运行装配步骤")
    if comps is None:                                       # 老版本没有 AddComponents3：逐个插入，再写矩阵
        comps = []
        for q in items:
            x, y, z = [v * MM for v in q["pos"]]
            c = try_call(asm, "AddComponent5", q["path"], 0, "", False, "", x, y, z)
            if c is None:
                c = try_call(asm, "AddComponent4", q["path"], "", x, y, z)
            if c is None:
                raise SwError(f"插入 {Path(q['path']).name} 失败", "FEATURE_FAILED", "检查文件能否单独打开")
            comps.append(c)
    out = {}
    for q, c in zip(items, comps):
        want = layout_matrix(q)
        have = self.component_matrix(c)
        if have is None or matrix_deviation(have, want)[0] > 1e-3 or matrix_deviation(have, want)[1] > 1e-4:
            self.asm_fix(asm, c, False)
            self.set_component_matrix(c, want)
            have = self.component_matrix(c)
        dev = matrix_deviation(have, want) if have else (None, None)
        out[q["inst"]] = {"name": str(getattr(c, "Name2", "")), "error_mm": None if dev[0] is None else round(dev[0], 5),
                          "ok": dev[0] is not None and dev[0] <= POS_TOL and dev[1] <= 1e-3}
    try_call(asm, "ResolveAllLightWeightComponents", False)  # 轻化零件读不到实体和基准面
    for q, c in zip(items, comps):
        self.asm_fix(asm, c, q["fixed"])
    return out


@session_method
def asm_fix(self, asm, comp, fixed: bool) -> None:
    now = try_call(comp, "IsFixed")
    if now is not None and bool(now) == bool(fixed):
        return
    asm.ClearSelection2(True)
    ok = try_call(comp, "Select4", False, nothing(), False)
    if not ok:
        ok = try_call(asm.Extension, "SelectByID2", f"{getattr(comp, 'Name2', '')}@{Path(call(asm, 'GetTitle')).stem}", "COMPONENT",
                      0.0, 0.0, 0.0, False, 0, nothing(), 0)
    try_call(asm, "FixComponent" if fixed else "UnfixComponent")
    asm.ClearSelection2(True)


@session_method
def asm_fix_many(self, asm, comps: list) -> None:
    """一次选中多个零部件后固定（几十个螺钉只调用一次），没成功的再逐个补。"""
    asm.ClearSelection2(True)
    for c in comps:
        try_call(c, "Select4", True, nothing(), False)
    try_call(asm, "FixComponent")
    asm.ClearSelection2(True)
    for c in comps:
        self.asm_fix(asm, c, True)


def _component_planes(comp) -> list:
    out, f, guard = [], try_call(comp, "FirstFeature"), 0
    while f is not None and guard < 5000 and len(out) < 3:
        guard += 1
        if call(f, "GetTypeName2") == "RefPlane":
            out.append(f)
        f = try_call(f, "GetNextFeature")
    return out


@session_method
def asm_datum(self, comp, name: str):
    """零部件里的基准面/基准轴特征；默认三基准面按顺序取，不依赖中英文名称。找不到返回 None。"""
    idx = _plane_index(str(name))
    if idx is not None:
        pl = _component_planes(comp)
        return pl[idx] if len(pl) == 3 else None
    return try_call(comp, "FeatureByName", str(name))


def mate_features(asm) -> list:
    """装配体“配合”文件夹里的全部配合特征。先看特征树末尾（配合文件夹通常在那里），避免每次遍历整棵树。"""
    group = None
    for k in range(4):
        f = try_call(asm, "FeatureByPositionReverse", k)
        if f is not None and try_call(f, "GetTypeName2") == "MateGroup":
            group = f
            break
    if group is None:
        group = next((f for f in iter_features(asm) if call(f, "GetTypeName2") == "MateGroup"), None)
    out, sf = [], try_call(group, "GetFirstSubFeature") if group is not None else None
    while sf is not None and len(out) < 5000:
        out.append(sf)
        sf = try_call(sf, "GetNextSubFeature")
    return out


@session_method
@timed("配合求解")
def asm_mate(self, asm, a, b, kind: str, distance: float = 0.0, angle: float = 0.0, align: int = 2, flip: bool = False,
             gear=(1.0, 1.0)):
    """在两个特征之间加一个配合。返回 (是否成功, SolidWorks 错误码)。"""
    code = None
    for mark in (1, 0):
        asm.ClearSelection2(True)
        if not call(a, "Select2", False, mark) or not call(b, "Select2", True, mark):
            asm.ClearSelection2(True)
            return False, "无法选中基准"
        err = byref_int()
        d, g = distance * MM, angle * DEG
        mate = try_call(asm, "AddMate5", MATE_NAMES[kind], align, flip, d, d, d, float(gear[0]), float(gear[1]), g, g, g,
                        False, False, 0, err)
        code = getattr(err, "value", None) if err is not None else None
        asm.ClearSelection2(True)
        if mate is not None:
            return True, code
    return False, code


@session_method
def asm_mate_instance(self, asm, items: dict, names: dict, inst: str) -> dict:
    """给一个零部件加配合：同轴 → 轴向 → 防转。每加一条就读回位置，被带跑的配合会撤销并换写法；最后仍不行就固定在正确位置。"""
    q = items[inst]
    comp = self._component(asm, names[inst])
    want = layout_matrix(q)
    res = {"inst": inst, "mates": [], "failed": [], "fallback_fixed": False}

    def check():
        got = self.component_matrix(comp)
        dev = matrix_deviation(got, want) if got else (1e9, 1)
        return dev[0] <= POS_TOL and dev[1] <= 1e-3

    def attempt(label, tries):
        """tries：[[(a, b, 类型, 距离)…], …]，一组里的配合必须全部成功；第一组成功就停。"""
        why = None
        for group in tries:
            n0, ok = len(mate_features(asm)), True
            for a, b, kind, dist in group:
                if a is None or b is None:
                    ok, why = False, "找不到基准"
                    break
                good = False
                for flip in ((False, True) if kind == "distance" else (False,)):
                    n1 = len(mate_features(asm))
                    made, code = self.asm_mate(asm, a, b, kind, distance=dist, flip=flip)
                    if made and check():
                        good = True
                        break
                    why = "配合后位置偏移" if made else f"错误码 {code}"
                    self._asm_undo_mates(asm, n1)
                    self.set_component_matrix(comp, want)
                if not good:
                    ok = False
                    break
            if ok:
                res["mates"].append(label + "（" + "+".join(g[2] for g in group) + "）")
                return True
            self._asm_undo_mates(asm, n0)
            self.set_component_matrix(comp, want)
        res["failed"].append(f"{label}：{why}")
        return False

    mate = q.get("mate")
    if q.get("mates"):
        _explicit_mates(self, asm, items, names, inst, comp, res, check, want)
    elif mate:
        parent = self._component(asm, names[mate["to"]])
        pf, cf = [self.asm_datum(c, n) for c in (parent,) for n in ("Front", "Right")], [self.asm_datum(comp, n) for n in ("Front", "Right")]
        axis_ok = True
        locked = False
        if mate.get("axis", True):
            own = mate.get("to_axis") or mate.get("axis_name")      # [V3.14] 不在中心线上的零件：指定对哪根孔轴
            ax = (self.asm_datum(parent, mate.get("to_axis") or "主轴线"), self.asm_datum(comp, mate.get("axis_name") or "主轴线"))
            tries = []
            if ax[0] is not None and ax[1] is not None:
                tries += [[(ax[0], ax[1], "coincident", 0.0)], [(ax[0], ax[1], "concentric", 0.0)]]
            if not own:
                tries.append([(pf[0], cf[0], "coincident", 0.0), (pf[1], cf[1], "coincident", 0.0)])
            axis_ok = attempt("同轴", tries)
            locked = axis_ok and "+" in res["mates"][-1]       # 用两个面对齐时已经同时防转
        dist = float(mate.get("distance") or 0)
        da, db = self.asm_datum(parent, mate.get("to_datum") or "Top"), self.asm_datum(comp, mate.get("datum") or "Top")
        ax_ok = attempt("轴向", [[(da, db, "distance" if abs(dist) > 1e-9 else "coincident", abs(dist))]])
        rot_ok = True
        if mate.get("lock_rotation", True) and not locked:
            rot_ok = attempt("防转", [[(pf[0], cf[0], "parallel", 0.0)], [(pf[1], cf[1], "parallel", 0.0)]])
        if not (axis_ok and ax_ok and rot_ok):
            res["fallback_fixed"] = True
    elif q.get("host") and q.get("lock_to_host"):
        host = self._component(asm, names[q["host"]])
        if not attempt("锁定", [[(self.asm_datum(host, "Top"), self.asm_datum(comp, "Top"), "lock", 0.0)]]):
            res["fallback_fixed"] = True
    elif not q["fixed"] and not q.get("no_fallback"):
        res["fixed_fastener"] = True
        self.asm_fix(asm, comp, True)
    if res["fallback_fixed"]:
        self.set_component_matrix(comp, want)
        self.asm_fix(asm, comp, True)
    res["position_ok"] = check()
    return res


MATE_KIND = {"axis": ("coincident", "concentric"), "plane": ("coincident",), "lock": ("parallel",), "angle": ("angle",)}


def mate_name(inst: str, label: str) -> str:
    return f"M_{inst.replace('#', '_')}_{label}"


def _explicit_mates(self, asm, items, names, inst, comp, res, check, want):
    """[V3.5] 按清单逐条加命名配合。失败就记下来，不会退回“固定”，免得把问题藏起来。
    同名配合已经存在时跳过，所以断点续做不会重复添加。"""
    q = items[inst]
    have = {fname(f) for f in mate_features(asm)}
    for t in q["mates"]:
        name = mate_name(inst, t["label"])
        if name in have:
            res["mates"].append(t["label"] + "（已有）")
            continue
        a = self.asm_datum(self._component(asm, names[t["a"][0]]), t["a"][1])
        b = self.asm_datum(comp, t["b"])
        if a is None or b is None:
            res["failed"].append(f"{t['label']}：找不到基准 {t['a'][0]}/{t['a'][1]}" if a is None else f"{t['label']}：找不到基准 {inst}/{t['b']}")
            continue
        dist, done, why = float(t.get("distance") or 0), False, None
        kinds = ("distance",) if t["kind"] == "plane" and abs(dist) > 1e-9 else MATE_KIND[t["kind"]]
        for kind in kinds:
            for flip in ((False, True) if kind == "distance" else (False,)):
                made, code = self.asm_mate(asm, a, b, kind, distance=abs(dist), flip=flip)
                f = last_mate(asm) if made else None
                if made and f is not None:
                    actual = rename_feature(f, name)
                    if check():
                        have.add(actual)
                        done = True
                        break
                    why = "配合后位置偏移"
                    delete_feature_obj(asm, f, absorbed=False)
                    self.set_component_matrix(comp, want)
                else:
                    why = f"错误码 {code}"
            if done:
                break
        if done:
            res["mates"].append(f"{t['label']}（{kind}）")
        else:
            res["failed"].append(f"{t['label']}：{why}")


def last_mate(asm):
    f = try_call(asm.Extension, "GetLastFeatureAdded")
    if f is not None and str(call(f, "GetTypeName2")).startswith("Mate") and call(f, "GetTypeName2") != "MateGroup":
        return f
    mf = mate_features(asm)
    return mf[-1] if mf else None


@session_method
def _asm_undo_mates(self, asm, keep: int) -> None:
    for f in reversed(mate_features(asm)[keep:]):
        delete_feature_obj(asm, f, absorbed=False)


@session_method
@timed("干涉检测")
def asm_interference(self, asm, inst_of: dict, expected=(), contact_mm3: float = 0.5) -> dict:
    """干涉检查并分类：expected 是允许重叠的零件对（螺纹连接），体积很小的算接触误差，其余为需要处理的干涉。"""
    mgr = None
    try:
        mgr = asm.InterferenceDetectionManager
    except Exception:
        pass
    if mgr is None:
        return {"checked": False, "reason": "此版本不支持干涉检查接口"}
    for attr, val in (("TreatCoincidenceAsInterference", False), ("IncludeMultibodyPartInterferences", False),
                      ("TreatSubAssembliesAsComponents", False), ("IgnoreHiddenBodies", True)):
        try:
            setattr(mgr, attr, val)
        except Exception:
            pass
    exp = ExpectedPairs(expected, {n: [i, i.split("#")[0], n.split("/")[-1].rsplit("-", 1)[0], n] for n, i in inst_of.items()})
    res: dict = {"checked": True, "unexpected": [], "thread_engagement": 0, "contact": 0}
    try:
        found = call(mgr, "GetInterferences") or ()          # 检测失败要报“未验证”，不能当成零干涉
    except Exception as e:  # noqa: BLE001
        return {"checked": False, "reason": f"干涉检测失败：{err_text(e)[:200]}"}
    for it in found:
        names = [str(getattr(c, "Name2", "?")) for c in (getattr(it, "Components", None) or ())]
        insts = [inst_of.get(n, n) for n in names]
        try:
            vol = float(it.Volume) / MM ** 3
        except Exception:
            vol = None
        if exp.match(names):
            res["thread_engagement"] += 1
        elif vol is not None and vol < contact_mm3:
            res["contact"] += 1
        else:
            res["unexpected"].append({"components": insts, "volume_mm3": None if vol is None else round(vol, 3)})
    try_call(mgr, "Done")
    res["total"] = len(found)
    return res


@session_method
def asm_validate(self, asm, items: dict, names: dict, expected=(), distances=(), motion: bool = False) -> dict:
    """装配验证六项：1 全部插入 2 都有实体 3 配合无错误 4 自由度 5 干涉 6 关键距离。"""
    self.rebuild(asm)
    comps = {str(getattr(c, "Name2", "")): c for c in (try_call(asm, "GetComponents", True) or ())}
    inst_of = {n: i for i, n in names.items()}
    checks, mats = [], {}

    def add(name, ok, **kw):
        checks.append({"name": name, "ok": ok, **kw})
    missing = [i for i, n in names.items() if n not in comps] + [i for i in items if i not in names]
    add("零部件全部插入", not missing and len(comps) == len(items), expect=len(items), got=len(comps), missing=missing)
    empty_, moved, under, over, unread = [], [], [], [], []
    for inst, n in names.items():
        c = comps.get(n)
        if c is None:
            continue
        b = try_call(c, "GetBodies2", 0) or try_call(c, "GetBodies3", 0, byref_int())
        if not b:
            empty_.append(inst)
        m = self.component_matrix(c)
        mats[inst] = m
        dev = matrix_deviation(m, layout_matrix(items[inst])) if m else (None, None)
        if dev[0] is None or dev[0] > POS_TOL or dev[1] > 1e-3:
            moved.append({"inst": inst, "error_mm": None if dev[0] is None else round(dev[0], 4)})
        st = None if try_call(c, "IsFixed") else try_call(c, "GetConstrainedStatus")
        if st in (None, 1) and not try_call(c, "IsFixed"):
            unread.append(inst)
        if st == 2:
            under.append(inst)
        elif st in (4, 5, 6):
            over.append({"inst": inst, "status": CONSTRAINED[st]})
    add("每个零部件都有实体", not empty_, empty=empty_)
    add("位置与设计一致", not moved, tolerance_mm=POS_TOL, moved=moved)
    bad = []
    mf = mate_features(asm)
    for f in mf:
        code = try_call(f, "GetErrorCode2", byref_int()) if HAVE_COM else None
        if code is None:
            code = try_call(f, "GetErrorCode")
        if isinstance(code, (tuple, list)):
            code = code[0]
        if isinstance(code, int) and not isinstance(code, bool) and code > 0:
            bad.append({"mate": fname(f), "error_code": code, "meaning": "过定义" if code == 46 else None})
    add("配合没有错误", not bad and not over, mates=len(mf), errors=bad, over_defined=over)
    add("自由度", (motion or not under) and not unread, under_defined=under, unreadable=unread,
        note="运动用途：输入轴、输出法兰保留转动自由度属正常" if motion else "静态装配应全部完全定义或固定")
    inter = self.asm_interference(asm, inst_of, expected)
    add("没有意外干涉", bool(inter.get("checked")) and not inter.get("unexpected"), **inter)
    rows = []
    for d in distances or ():
        ma, mb = mats.get(d["a"][0]), mats.get(d["b"][0])
        if ma is None or mb is None:
            rows.append({"name": d["name"], "ok": False, "error": "缺少零部件"})
            continue
        val = (mb[10] + mb[4] * d["b"][1] * MM - ma[10] - ma[4] * d["a"][1] * MM) / MM
        rows.append({"name": d["name"], "value": round(val, 4), "expect": d["expect"],
                     "ok": abs(val - d["expect"]) <= d.get("tol", 0.02)})
    if rows:
        add("关键距离", all(r["ok"] for r in rows), items=rows)
    return {"ok": all(c["ok"] for c in checks), "checks": checks}
