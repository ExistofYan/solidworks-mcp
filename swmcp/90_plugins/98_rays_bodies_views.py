# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.9 测量、检查、显示】射线量壁厚、拔模检查、对着某处截图、实体显隐改名、退回栏、标注清单、会话统计
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
# 这里没有新工具，都是给原有工具加的写法：measure、validate_model、screenshot、document_tools、inspect_model、job_status、server_status。

# ---------------- 射线：壁厚、间隙 ----------------
RAY_KEYS = ("ray", "rays", "fan")
AXIS_VEC = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def ray_dir(v) -> list:
    if isinstance(v, str):
        k = v.strip().upper()
        s = AXIS_VEC.get(k.lstrip("+-"))
        if s is None or len(k.lstrip("+-")) != len(k) - (k[:1] in "+-"):
            raise ValueError(f"dir {v!r} 应为 X/-X/Y/-Y/Z/-Z 或 [x,y,z]")
        return [-a if k[0] == "-" else a for a in s]
    d = _pt(v, "dir")
    if len(d) != 3 or v_len(d) < 1e-9:
        raise ValueError("dir 应为不为零的 [x,y,z]")
    return v_norm(d)


def ray_list(spec) -> list:
    """ray / rays / fan 统一成 [(起点 mm, 单位方向)]。"""
    def one(r):
        if not isinstance(r, dict) or set(r) != {"from", "dir"} or len(_pt(r["from"], "from")) != 3:
            raise ValueError('射线写成 {"from":[x,y,z],"dir":"-Y" 或 [x,y,z]}')
        return [float(x) for x in r["from"]], ray_dir(r["dir"])
    if "ray" in spec:
        return [one(spec["ray"])]
    if "rays" in spec:
        if not isinstance(spec["rays"], list) or not 1 <= len(spec["rays"]) <= 500:
            raise ValueError("rays 应为 1~500 条射线")
        return [one(r) for r in spec["rays"]]
    f = spec["fan"]
    if not isinstance(f, dict) or set(f) - {"center", "axis", "count", "start_angle"} or len(_pt(f.get("center"), "fan.center")) != 3 \
            or f.get("axis", "Y") not in AXIS_VEC or not _num(f.get("start_angle", 0)):
        raise ValueError('fan 写成 {"center":[x,y,z],"axis":"Y","count":36}：在垂直于 axis 的截面里向四周发射线')
    n = f.get("count", 36)
    if not isinstance(n, int) or isinstance(n, bool) or not 3 <= n <= 360:
        raise ValueError("fan.count 应为 3~360")
    i, j = _AXC[f.get("axis", "Y")]
    out = []
    for k in range(n):
        a, d = float(f.get("start_angle", 0)) * DEG + 2 * math.pi * k / n, [0.0, 0.0, 0.0]
        d[i], d[j] = math.cos(a), math.sin(a)
        out.append(([float(x) for x in f["center"]], d))
    return out


def ray_segments(hits, eps=1e-4) -> dict:
    """hits：[(离起点距离 mm, 进入/穿出 +1/-1/0)]。返回材料段（壁厚）、空隙段。进出不成对时标 ambiguous，不硬算。"""
    pts: list = []
    for t, s in sorted(hits):
        if pts and abs(pts[-1][0] - t) < eps and (pts[-1][1] == s or not s or not pts[-1][1]):
            pts[-1] = (pts[-1][0], pts[-1][1] or s)         # 打在两个面的公共边上会报两次
            continue
        pts.append((t, s))
    res = {"hits_mm": [round(t, 4) for t, _ in pts], "walls_mm": [], "gaps_mm": []}
    if any(not s for _, s in pts) or any(a[1] == b[1] for a, b in zip(pts, pts[1:])):
        res["ambiguous"] = True
        return res
    if pts and pts[0][1] < 0:
        res["starts_inside"] = True
        res["first_exit_mm"] = round(pts[0][0], 4)
        pts = pts[1:]
    for a, b in zip(pts, pts[1:]):
        w = round(b[0] - a[0], 4)
        res["walls_mm" if a[1] > 0 else "gaps_mm"].append(w)
    if pts and pts[-1][1] > 0:
        res["ambiguous"] = True
    return res


@session_method
def measure_rays(self, spec):
    m, ctx, t = self.active_doc((1, 2))
    rays, inv = ray_list(spec), None
    if spec.get("component"):
        comp = self._component(m, str(spec["component"]))
        bodies = list(_CompGeometry(comp).GetBodies2() or ())
        inv = self.component_matrix(comp)
        if inv is None:
            raise SwError("读不到零部件位置", "COM_ERROR")
    elif t == SW_DOC_ASM:
        raise SwError("装配体里射线测量要写 component", "INVALID_RECIPE")
    else:
        bodies = _bodies(m)
    if not bodies:
        raise SwError("没有实体可以量", "NO_ACTIVE_PART")
    o, d = [], []
    for p, v in rays:
        q = [x * MM for x in p]
        if inv:                                             # 装配坐标 → 零部件坐标：先减平移，再乘旋转的转置
            w = v_sub(q, inv[9:12])
            q = [sum(w[k] * inv[3 * i + k] for k in range(3)) / (inv[12] if len(inv) > 12 and inv[12] else 1.0) for i in range(3)]
            v = [sum(v[k] * inv[3 * i + k] for k in range(3)) for i in range(3)]
        o += q
        d += list(v)
    args = (arr_disp(bodies), arr_r8(o), arr_r8(d), 1 | 4, 1e-7, 1e-7)          # 选项：法向 1、进出标志 4；命中半径和偏移 0.1 μm
    n = try_call(m.Extension, "RayIntersections", *args, True)
    if n is None:
        n = call(m, "RayIntersections", *args)
    raw = floats(try_call(m, "GetRayIntersectionsPoints") or ()) if n else []
    if n and len(raw) != 9 * int(n):
        raise SwError(f"射线结果长度不对：{len(raw)} 个数，应为 9×{n}", "COM_ERROR")
    per: dict = {}
    for k in range(0, len(raw), 9):
        b, r, kind, p, nv = int(raw[k]), int(raw[k + 1]), int(raw[k + 2]), raw[k + 3:k + 6], raw[k + 6:k + 9]
        u = d[3 * r:3 * r + 3]
        dist = sum((x - y) * z for x, y, z in zip(p, o[3 * r:3 * r + 3], u)) / MM
        dot = sum(x * y for x, y in zip(nv, u))
        s = 1 if kind & 16 and not kind & 32 else -1 if kind & 32 and not kind & 16 else (-1 if dot > 1e-6 else 1 if dot < -1e-6 else 0)
        if dist > -1e-6:
            per.setdefault(r, {}).setdefault(b, []).append((dist, s))
    rows, walls, odd = [], [], 0
    for i, (p, v) in enumerate(rays):
        if i not in per and len(rays) > 20:                 # 射线多时，没打中的只报数量
            continue
        for b, hs in sorted(per.get(i, {}).items()) or [(None, [])]:
            seg = ray_segments(hs)
            odd += bool(seg.get("ambiguous"))
            walls += [(w, i) for w in seg["walls_mm"]] if not seg.get("ambiguous") else []
            rows.append({"ray": i, "from": [round(x, 4) for x in p], "dir": [round(x, 6) for x in v], **({} if b is None or len(bodies) == 1 else {"body": b}), **seg})
    res = {"success": True, "document": ctx.title, "rays": len(rays), "hit_rays": len(per), "missed_rays": len(rays) - len(per), "results": rows[:400], "truncated": len(rows) > 400}
    if walls:
        lo, hi = min(walls), max(walls)
        res["thickness_mm"] = {"min": lo[0], "min_ray": lo[1], "max": hi[0], "max_ray": hi[1]}
    if odd:
        res["note"] = f"{odd} 条射线擦过边或面，进出不成对，没有计入壁厚；把起点稍微挪开再量"
    if not per:
        res["note"] = "没有打到实体，检查起点和方向"
    return res


# ---------------- 拔模检查 ----------------
def face_draft(r, pull) -> tuple:
    """(最小拔模角°, 最大拔模角°, 是否抽样)。平面按法向算，其余按显示三角形的顶点法向抽样。取不到时返回 None。"""
    def ang(n):
        return math.degrees(math.asin(max(-1.0, min(1.0, sum(a * b for a, b in zip(v_norm(n), pull))))))
    if r["type"] == "plane":
        return (ang(r["normal"]), ang(r["normal"]), False) if r["normal"] else None
    ns = floats(try_call(r["_obj"], "GetTessNorms") or ())
    if len(ns) < 9:
        return None
    a = [ang(ns[k:k + 3]) for k in range(0, len(ns) - 2, 3) if v_len(ns[k:k + 3]) > 1e-9]
    return (min(a), max(a), True) if a else None


def check_draft_spec(d) -> dict:
    if not isinstance(d, dict) or set(d) - {"pull", "min_deg", "faces"} or not _num(d.get("min_deg", 1)) or not 0 < d.get("min_deg", 1) < 45:
        raise RecipeError(['expect.draft 应为 {"pull":"Y","min_deg":1,"faces":选择器（可省略）}'])
    try:
        ray_dir(d.get("pull", "Y"))
        if d.get("faces") is not None:
            validate_face_spec(d["faces"], "expect.draft.faces")
    except ValueError as e:
        raise RecipeError([str(e)])
    return d


def draft_check(model, d) -> dict:
    """侧壁沿开模方向的拔模角。只看每个面自己的倾斜，不判断倒扣，也不判断分型面选得对不对。"""
    pull, need = ray_dir(d.get("pull", "Y")), float(d.get("min_deg", 1))
    recs = resolve_faces(model, d["faces"]) if d.get("faces") is not None else face_records(model)
    bad, partly, unknown, sampled = [], [], [], 0
    for r in recs:
        g = face_draft(r, pull)
        if g is None:
            unknown.append(r["index"])
            continue
        lo, hi, smp = g
        sampled += smp
        if lo > need - 1e-6 or hi < -need + 1e-6:
            continue
        pub = {"face": r["index"], "type": r["type"], "draft_deg": [round(lo, 3), round(hi, 3)] if smp else round(lo, 3), "near": [round(x / MM, 3) for x in r["point"]]}
        (bad if max(abs(lo), abs(hi)) < need - 1e-6 else partly).append(pub)
    return {"name": f"拔模角 ≥ {need:g}°（开模方向 {d.get('pull', 'Y')}）", "ok": not bad and not partly and not unknown, "faces_checked": len(recs), "no_draft": bad[:40], "no_draft_count": len(bad),
            "partly_low": partly[:40], "not_readable": unknown[:40],
            "note": f"平面按法向精确计算；{sampled} 个曲面按显示三角形抽样。partly_low 是同一个面上有一段拔模不够（横放的圆柱必然有）。没有检查倒扣"}


# ---------------- 截图：对着某处、从某方向看 ----------------
def check_aim(focus, direction):
    if focus is not None:
        if not isinstance(focus, dict) or len(focus) != 1 or next(iter(focus)) not in ("feature", "body", "component", "face", "box"):
            raise RecipeError(['focus 应为 {"feature":"特征 id 或名称"} / {"body":"实体名或序号"} / {"component":"轴-1"} / {"face":选择器} / {"box":[x1,y1,z1,x2,y2,z2]}'])
        try:
            if "face" in focus:
                validate_face_spec(focus["face"], "focus.face")
            if "box" in focus and (not isinstance(focus["box"], list) or len(focus["box"]) != 6 or not all(_num(v) for v in focus["box"])):
                raise ValueError("focus.box 应为 6 个数（mm）")
        except ValueError as e:
            raise RecipeError([str(e)])
    if direction is not None:
        try:
            ray_dir(direction)
        except ValueError as e:
            raise RecipeError([str(e)])


def _union(boxes):
    bs = [b for b in boxes if b and len(b) == 6]
    return [min(b[i] for b in bs) for i in range(3)] + [max(b[i] for b in bs) for i in range(3, 6)] if bs else None


def find_body(model, key):
    """按名称或序号找实体，隐藏的也算。"""
    bs = list(try_call(model, "GetBodies2", SW_SOLID_BODY, False) or ())
    hit = [b for i, b in enumerate(bs) if str(key) == str(getattr(b, "Name", ""))] or [b for i, b in enumerate(bs) if str(key) == str(i)]
    if len(hit) != 1:
        raise SwError(f"实体 {key!r} 找到 {len(hit)} 个", "SELECTOR_EMPTY", "写实体名或序号", bodies=[{"index": i, "name": str(getattr(b, "Name", ""))} for i, b in enumerate(bs)])
    return hit[0]


def focus_box(self, m, ctx, focus):
    k, v = next(iter(focus.items()))
    if k == "box":
        a, b = v[:3], v[3:]
        bx = [min(x, y) * MM for x, y in zip(a, b)] + [max(x, y) * MM for x, y in zip(a, b)]
    elif k == "component":
        bx = floats(try_call(self._component(m, str(v)), "GetBox", False, False))
    elif k == "body":
        bx = floats(try_call(find_body(m, v), "GetBodyBox"))
    elif k == "face":
        bx = _union(floats(try_call(r["_obj"], "GetBox")) for r in resolve_faces(m, v))
    else:
        f = find_feature(m, ctx.features.get(str(v), str(v)))
        bx = _union(floats(try_call(x, "GetBox")) for x in (try_call(f, "GetFaces") or ()))
    if not bx or len(bx) != 6 or v_len(v_sub(bx[3:], bx[:3])) < 1e-9:
        raise SwError(f"{focus} 没有范围可以对准", "SELECTOR_EMPTY", "草图、基准面这类没有面的特征不能用，改写 box")
    return bx


def view_matrix(to_viewer) -> list:
    """从 to_viewer 方向看过来的视图矩阵（16 个数）。Y 朝上；正上、正下看时 -Z / +Z 朝上。"""
    b = v_norm(to_viewer)
    up = [0.0, 1.0, 0.0] if abs(b[1]) < 0.999 else [0.0, 0.0, -1.0 if b[1] > 0 else 1.0]
    r = v_norm([up[1] * b[2] - up[2] * b[1], up[2] * b[0] - up[0] * b[2], up[0] * b[1] - up[1] * b[0]])
    u = [b[1] * r[2] - b[2] * r[1], b[2] * r[0] - b[0] * r[2], b[0] * r[1] - b[1] * r[0]]
    return [x for i in range(3) for x in (r[i], u[i], b[i])] + [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]


@session_method
def aimed_screenshot(self, view, width, height, sec, focus, direction):
    m, ctx, t = self.active_doc((1, 2))
    box = focus_box(self, m, ctx, focus) if focus else None

    def aim(model):
        if direction is not None:
            mv, a = prop(model, "ActiveView"), view_matrix(ray_dir(direction))
            mv.Orientation3 = call(call(self.app, "GetMathUtility"), "CreateTransform", arr_r8(a))
            got = floats(mv.Orientation3.ArrayData)[:9]
            if max(abs(x - y) for x, y in zip(got, a)) > 1e-3:
                raise SwError("视角没有转到指定方向", "COM_ERROR", "改用 view 里的标准视角")
        if box:
            pad = [0.15 * max(b - a, 0.2 * v_len(v_sub(box[3:], box[:3]))) for a, b in zip(box[:3], box[3:])]
            call(model, "ViewZoomTo2", *[x - p for x, p in zip(box[:3], pad)], *[x + p for x, p in zip(box[3:], pad)])
        else:
            try_call(model, "ViewZoomtofit2")
    if not sec:
        return self._snap(m, ctx, view, width, height, aim)
    n = sec["plane"]
    pl = self.resolve_plane(m, ctx, n) if _plane_index(n) is not None or n in ctx.planes else find_feature(m, n)
    with section_view(m, pl, float(sec.get("offset", 0)), bool(sec.get("reverse", False))):
        return self._snap(m, ctx, view, width, height, aim)


# ---------------- 文档：实体、退回栏 ----------------
@session_method
def body_action(self, m, ctx, name, new_name, value) -> dict:
    """实体改名、显示、隐藏。隐藏的实体仍算体积和质量，但选择器看不到它的面和边。"""
    b = find_body(m, name)
    old = str(getattr(b, "Name", ""))
    did = {}
    if value in ("show", "hide"):
        call(b, "HideBody", value == "hide")
        b = find_body(m, old)
        if bool(b.Visible) != (value == "show"):
            raise SwError(f"实体 {old} 没有{'显示' if value == 'show' else '隐藏'}", "FEATURE_FAILED")
        did["visible"] = value == "show"
    if new_name:
        if any(str(getattr(x, "Name", "")) == new_name for x in (try_call(m, "GetBodies2", SW_SOLID_BODY, False) or ())):
            raise SwError(f"已经有叫 {new_name} 的实体", "INVALID_RECIPE", "换一个名字")
        self.backup(m)
        b.Name = new_name
        if str(find_body(m, new_name).Name) != new_name:
            raise SwError("实体改名没有成功", "FEATURE_FAILED")
        did["name"] = new_name
    try_call(m, "GraphicsRedraw2")
    hidden = [str(x.Name) for x in (try_call(m, "GetBodies2", SW_SOLID_BODY, False) or ()) if not x.Visible]
    return {"success": True, "document": ctx.title, "body": old, **did, "hidden_bodies": hidden,
            **({"note": "隐藏的实体仍算体积和质量，但面、边选择器选不到它；要修改它先 value=\"show\""} if hidden else {})}


ROLL_TO = {"end": 1, "before": 3, "after": 4}


@session_method
def rollback_bar(self, m, ctx, name, value) -> dict:
    """移动退回栏，移完逐个特征核对。"""
    f = None
    if value != "end":
        f = find_feature(m, ctx.features.get(name, ctx.sketches.get(name, name)))
        name = fname(f)
    if not call(m.FeatureManager, "EditRollback", ROLL_TO[value], name if f is not None else ""):
        raise SwError("退回栏没有移动", "FEATURE_FAILED", "被别的特征吸收的草图不能当位置，改写用它的那个特征")
    fs = user_features(m)
    rolled = [fname(x) for x in fs if try_call(x, "IsRolledBack")]
    if value == "end":
        ok = not rolled
    else:
        mine = [bool(try_call(x, "IsRolledBack")) for x in fs if fname(x) == name]
        ok = bool(mine) and mine[0] == (value == "before") or (value == "after" and not rolled)
    if not ok:
        raise SwError("退回栏的位置不对", "FEATURE_FAILED", "用 value=\"end\" 移到最后", rolled_back=rolled[:40])
    return {"success": True, "document": ctx.title, "rolled_back": rolled, "volume_mm3": round(volume(m) / MM ** 3, 3),
            **({"note": "现在是退回状态：新加的特征会插在这里；看完或加完用 action=\"rollback\", value=\"end\" 移回最后再保存"} if rolled else {})}


# 会增减材料、正常情况下一定有自己的面的特征类型；一个面都没有说明它没起作用，或后来被切光了
SOLID_FEATURES = {"Boss", "BossThin", "Cut", "CutThin", "Extrusion", "ICE", "Revolution", "RevolutionThin", "RevCut", "RevCutThin", "Fillet", "Chamfer", "Shell", "Rib",
                  "HoleWzd", "Blend", "BlendCut", "Sweep", "SweepCut", "Dome", "SweepThread"}


def feature_faces(f, kind, row) -> None:
    n = try_call(f, "GetFaceCount")
    if isinstance(n, int) and not isinstance(n, bool):
        row["faces"] = n
        if n == 0 and kind in SOLID_FEATURES and not row.get("suppressed") and not try_call(f, "IsRolledBack"):
            row["no_geometry"] = True


# ---------------- 标注清单 ----------------
ANN_TYPES = {1: "cosmetic_thread", 2: "datum", 3: "datum_target", 4: "dimension", 5: "gtol", 6: "note", 7: "surface_finish", 8: "weld", 12: "block", 13: "center_mark", 14: "table",
             15: "center_line", 18: "revision_cloud"}


def annotation_row(a) -> dict:
    k = int(call(a, "GetType"))
    r = {"type": ANN_TYPES.get(k, f"type_{k}"), "name": str(try_call(a, "GetName") or "")}
    o = try_call(a, "GetSpecificAnnotation")
    if o is not None:
        if k == 6:
            r["text"] = str(try_call(o, "GetText") or "")
        elif k == 2:
            r["text"] = str(try_call(o, "GetLabel") or "")
        elif k == 4:
            d = try_call(o, "GetDimension2", 0)
            if d is not None:
                r["dimension"] = str(getattr(d, "FullName", "") or "")
                v = getattr(d, "Value", None)
                if _num(v):
                    r["value"] = round(float(v), 6)
        elif k == 5:
            r["frame"] = [str(x) for x in (try_call(o, "GetFrameValues", 1) or ()) if str(x)]
        elif k in (3, 7, 8):
            r["text"] = " ".join(str(try_call(o, "GetTextAtIndex", i) or "") for i in range(int(try_call(o, "GetTextCount") or 0))).strip()
        elif k == 1:
            r["text"] = str(getattr(o, "ThreadCallout", "") or "")
    p = floats(try_call(a, "GetPosition"))
    if p:
        r["position_mm"] = _mm(p, 3)
    if try_call(a, "IsDangling"):
        r["dangling"] = True
    return r


def _in_annotations(self, m, ctx, t):
    rows = []
    if t == SW_DOC_DRW:
        v = try_call(m, "GetFirstView")
        while v is not None and len(rows) < 5000:
            rows += [{"view": fname(v), **annotation_row(a)} for a in (try_call(v, "GetAnnotations") or ())]
            v = try_call(v, "GetNextView")
        return rows
    return [annotation_row(a) for a in (try_call(m.Extension, "GetAnnotations") or ())]


# ---------------- 工程图：导入模型标注 ----------------
IMPORT_ANN = {"dims_marked": 32768, "dims": 8, "tolerances": 16777216, "gtol": 32, "datums": 2, "notes": 64, "finish": 128, "threads": 1, "hole_callouts": 1048576}


def import_annotations(ed, it) -> dict:
    """ed 是工程图编辑器。把零件里的尺寸和标注带到图上，按图上标注数量的变化核对。"""
    kinds = it.get("types") or ["dims_marked"]
    flags = 0
    for k in kinds:
        flags |= IMPORT_ANN[k]

    def count():
        return sum(len(try_call(v, "GetAnnotations") or ()) for v in ed.views())
    n0, one = count(), it.get("view")
    ed.d.ClearSelection2(True)
    if one:
        name = fname(ed.view(one))
        call(ed.d, "ActivateView", name)
        call(ed.d.Extension, "SelectByID2", name, "DRAWINGVIEW", 0.0, 0.0, 0.0, False, 0, nothing(), 0)
    got = try_call(ed.d, "InsertModelAnnotations3", 0, flags, not one, True, False, False)        # 来源：整个模型；不重复插入同一尺寸；不含隐藏特征
    ed.d.ClearSelection2(True)
    ed.s.rebuild(ed.d)
    n1 = count()
    if n1 <= n0:
        raise SwError(f"没有带进任何标注（接口返回 {len(got or ())} 项）", "FEATURE_FAILED",
                      "模型里可能没有标为“为工程图标记”的尺寸，types 改写 [\"dims\"]；或者图上已经有了")
    ed.warn.append(f"从模型带进 {n1 - n0} 个标注，位置是自动排的，请检查有没有压线")
    return {"added": n1 - n0, "types": kinds}


# ---------------- 任务清单、会话统计 ----------------
TOOL_STATS: dict = {}


def note_tool(name, seconds, result) -> None:
    s = TOOL_STATS.setdefault(name, {"calls": 0, "failed": 0, "seconds": 0.0})
    r = result[0] if isinstance(result, tuple) and result else result
    s["calls"] += 1
    s["seconds"] += seconds
    if isinstance(r, dict) and r.get("success") is False:
        s["failed"] += 1
        s["last_error"] = {k: str(r.get(k))[:160] for k in ("code", "error") if r.get(k)}


def session_totals() -> dict:
    rows = {k: {**v, "seconds": round(v["seconds"], 1)} for k, v in sorted(TOOL_STATS.items(), key=lambda q: -q[1]["seconds"])}
    return {"calls": sum(v["calls"] for v in rows.values()), "failed": sum(v["failed"] for v in rows.values()),
            "seconds": round(sum(v["seconds"] for v in rows.values()), 1), "time_split": time_split(), "by_tool": rows, "note": "从服务启动算起，只统计要操作 SolidWorks 的调用"}


def list_jobs() -> dict:
    root, rows = CFG.output_dir / "jobs", []
    names = {p.name for p in root.glob("*") if (p / "manifest.json").is_file()} if root.is_dir() else set()
    for n in sorted(names | set(JOBS)):
        try:
            d = job_summary(n)
            rows.append({k: d.get(k) for k in ("job", "running", "ok", "progress", "elapsed_s", "parts", "folder") if d.get(k) is not None}
                        | {"failed": [x["part"] for x in d.get("failed", [])]})
        except Exception as e:  # noqa: BLE001
            rows.append({"job": n, "error": str(e)[:160]})
    return {"success": True, "count": len(rows), "jobs": rows, "hint": "写 job 名看详情"}


# ---------------- 自测 ----------------
@selftest_case
def _st_v39_inspect(check):
    check("V3.9 射线：双层壁", ray_segments([(10, 1), (12, -1), (30, 1), (32.5, -1)]) == {"hits_mm": [10, 12, 30, 32.5], "walls_mm": [2, 2.5], "gaps_mm": [18]})
    s = ray_segments([(3, -1), (8, 1), (9, -1)])
    check("V3.9 射线：起点在材料里", s.get("starts_inside") and s["walls_mm"] == [1] and s["gaps_mm"] == [] and s["first_exit_mm"] == 3)
    check("V3.9 射线：公共边算一次，擦边不算壁厚", ray_segments([(1, 1), (1.00001, 1), (4, -1)])["walls_mm"] == [3] and ray_segments([(1, 1)]).get("ambiguous") and ray_segments([(1, 1), (2, 0), (3, -1)]).get("ambiguous"))
    f = ray_list({"fan": {"center": [0, 5, 0], "axis": "Y", "count": 4}})
    check("V3.9 射线：截面扇形", len(f) == 4 and all(abs(d[1]) < 1e-12 for _, d in f) and abs(f[1][1][2] - 1) < 1e-12 and ray_dir("-Y") == [0, -1, 0])
    a = view_matrix([0, 0, 1])
    check("V3.9 视角矩阵", [round(x, 9) + 0.0 for x in a[:9]] == [1, 0, 0, 0, 1, 0, 0, 0, 1])
    b = view_matrix([1, 1, 1])
    cols = [[b[i], b[3 + i], b[6 + i]] for i in range(3)]
    check("V3.9 视角矩阵正交右手", all(abs(sum(x * y for x, y in zip(cols[i], cols[j])) - (i == j)) < 1e-12 for i in range(3) for j in range(3)) and cols[1][1] > 0
          and abs(cols[0][1] * cols[1][2] - cols[0][2] * cols[1][1] - cols[2][0]) < 1e-12)
