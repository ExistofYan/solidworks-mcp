# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.6 工程图标注】剖视图、局部放大图、追加视图、尺寸、自动尺寸、注释、形位公差、基准、粗糙度、中心标记、明细表、球标、比例、图纸格式、检查
#
# 只有一个工具 drawing_edit(items=[…])，像配方一样一次提交多项；某一项失败不影响其余各项，结果逐项返回。
#
# 点的写法（所有 attach / center / of / line 通用）：
#   [x, y]      图纸坐标，mm，原点在图纸左下角
#   [x, y, z]   零件模型坐标，mm，自动按所在视图换算到图纸上（建模时知道的坐标可以直接用，推荐）
# 视图的写法：create_drawing 建的视图用 front / top / side / iso，也可写特征树里的视图名（如 工程图视图1、剖面视图 A-A）。
#
# 剖视线换算到视图草图坐标、剖视图先解除对齐再移动、形位公差写入后回读、明细表要用视图锚点等做法参考了
# solidworks-mcp-python 2.2.0（MIT，Copyright (c) 2025 ESPO Corporation），代码按本项目结构重写；许可全文见 docs\第三方许可.txt。

DRAW_ITEMS = ("section", "detail", "view", "dim", "auto_dim", "note", "gtol", "datum", "finish", "center_marks",
              "center_line", "bom", "balloons", "move_view", "sheet_scale", "sheet_format", "title_block", "delete", "check", "add_sheet", "activate_sheet", "import_annotations")
# 形位公差：名称 → (真机用过的符号代码或 None, 旧接口的数字代号)
GTOL_TYPES = {"straightness": (None, 14), "flatness": ("<IGTOL-FLAT>", 15), "roundness": (None, 16),
              "cylindricity": (None, 17), "profile_line": (None, 18), "profile_surface": ("<IGTOL-SPROF>", 19),
              "angularity": (None, 20), "perpendicularity": ("<IGTOL-PERP>", 21), "parallelism": ("<IGTOL-PARA>", 22),
              "position": ("<IGTOL-POSI>", 23), "concentricity": ("<IGTOL-CONC>", 24), "symmetry": (None, 13),
              "circular_runout": (None, 25), "total_runout": (None, 26)}
GTOL_CN = {"直线度": "straightness", "平面度": "flatness", "圆度": "roundness", "圆柱度": "cylindricity",
           "线轮廓度": "profile_line", "面轮廓度": "profile_surface", "倾斜度": "angularity", "垂直度": "perpendicularity",
           "平行度": "parallelism", "位置度": "position", "同轴度": "concentricity", "同心度": "concentricity",
           "对称度": "symmetry", "圆跳动": "circular_runout", "全跳动": "total_runout"}
GTOL_NEED_DATUM = {"angularity", "perpendicularity", "parallelism", "concentricity", "symmetry", "circular_runout", "total_runout"}
GTOL_NO_DATUM = {"straightness", "flatness", "roundness", "cylindricity"}
GTOL_MOD = {None: ("", 0), "none": ("", 0), "mmc": ("<MOD-MMC>", 1), "lmc": ("<MOD-LMC>", 3)}
DRAW_DIMS = {"horizontal": "AddHorizontalDimension2", "vertical": "AddVerticalDimension2", "aligned": "AddDimension2",
             "angle": "AddDimension2", "radius": "AddRadialDimension2", "diameter": "AddDiameterDimension2"}
BOM_TYPES = {"parts_only": 1, "top_level": 2, "indented": 3}
BALLOON_LAYOUTS = {"square": 1, "circle": 2, "top": 3, "bottom": 4, "right": 5, "left": 6}


def _check_draw_items(items):
    probs = []

    def pt(v, name, opt=False):
        if v is None and opt:
            return
        _pt(v, name)

    def xy(v, name):
        if v is not None:
            _pt(v, name, False)
    for i, it in enumerate(items):
        try:
            if not isinstance(it, dict) or it.get("do") not in DRAW_ITEMS:
                raise ValueError(f"do 应为 {list(DRAW_ITEMS)}")
            d = it["do"]
            if d in ("section", "detail", "center_marks", "auto_dim", "bom", "balloons", "move_view", "delete") and not it.get("view"):
                raise ValueError("需要 view")
            xy(it.get("at"), "at（图纸坐标 [x,y]）")
            if d == "section":
                if it.get("line") is not None:
                    if not isinstance(it["line"], list) or len(it["line"]) != 2:
                        raise ValueError("line 应为两个点")
                    [pt(p, "line[]") for p in it["line"]]
                elif it.get("direction", "vertical") not in ("vertical", "horizontal"):
                    raise ValueError("direction 应为 vertical（竖直剖切线）或 horizontal")
                pt(it.get("through"), "through", True)
            elif d == "detail":
                pt(it.get("center"), "center")
                _posnum(it, "radius")
                _scale_pair(it.get("scale", "2:1"))
            elif d == "dim":
                if it.get("type", "aligned") not in DRAW_DIMS:
                    raise ValueError(f"type 应为 {sorted(DRAW_DIMS)}")
                of = it.get("of")
                n = (1, 1) if it.get("type") in ("radius", "diameter") else (2, 2) if it.get("type") == "angle" else (1, 2)
                if not isinstance(of, list) or not n[0] <= len(of) <= n[1]:
                    raise ValueError(f"of 需要 {n[0]}~{n[1]} 个点（点在要标注的边或顶点上）")
                [pt(p, "of[]") for p in of]
            elif d == "auto_dim":
                if it.get("scheme", "baseline") not in ("baseline", "chain"):
                    raise ValueError("scheme 应为 baseline 或 chain")
            elif d == "note":
                if not isinstance(it.get("text"), str) or not it["text"].strip():
                    raise ValueError("需要 text")
                pt(it.get("attach"), "attach", True)
            elif d == "gtol":
                t = GTOL_CN.get(it.get("type"), it.get("type"))
                if t not in GTOL_TYPES:
                    raise ValueError(f"type 应为 {sorted(GTOL_TYPES)}")
                _posnum(it, "tol")
                if it.get("modifier") not in GTOL_MOD:
                    raise ValueError("modifier 应为 mmc / lmc / none")
                dt = it.get("datums") or []
                if not isinstance(dt, list) or len(dt) > 3 or not all(isinstance(x, str) and re.fullmatch(r"[A-Z](-[A-Z])?", x) for x in dt):
                    raise ValueError("datums 最多 3 个大写字母，如 [\"A\",\"B\"]；公共基准写 \"A-B\"")
                if t in GTOL_NEED_DATUM and not dt:
                    raise ValueError(f"{t} 必须有基准 datums")
                if t in GTOL_NO_DATUM and dt:
                    raise ValueError(f"{t} 是形状公差，不能带基准")
                pt(it.get("attach"), "attach", True)
            elif d == "datum":
                if not isinstance(it.get("label"), str) or not re.fullmatch(r"[A-Z]", it["label"]):
                    raise ValueError("label 应为一个大写字母")
                pt(it.get("attach"), "attach")
            elif d == "finish":
                if not _num(it.get("ra")) and not it.get("text"):
                    raise ValueError("需要 ra（如 3.2）或 text（如 \"Rz 12.5\"）")
                pt(it.get("attach"), "attach", True)
            elif d == "center_line":
                if not isinstance(it.get("of"), list) or len(it["of"]) != 2:
                    raise ValueError("of 需要两条边上的点（中心线画在两边中间）")
                [pt(p, "of[]") for p in it["of"]]
            elif d == "activate_sheet" and not (isinstance(it.get("name"), str) and it["name"].strip()):
                raise ValueError("需要 name（图纸名）")
            elif d == "add_sheet":
                if str(it.get("size", "A3")).upper() not in GB_PAPER_ENUM:
                    raise ValueError(f"size 应为 {sorted(GB_PAPER_ENUM)}")
                if it.get("scale"):
                    _scale_pair(it["scale"])
            elif d == "bom" and it.get("type", "parts_only") not in BOM_TYPES:
                raise ValueError(f"type 应为 {sorted(BOM_TYPES)}")
            elif d == "balloons" and it.get("layout", "square") not in BALLOON_LAYOUTS:
                raise ValueError(f"layout 应为 {sorted(BALLOON_LAYOUTS)}")
            elif d == "move_view":
                if it.get("at") is None and it.get("scale") is None:
                    raise ValueError("需要 at（新位置）或 scale（新比例，如 \"2:1\"，写 \"sheet\" 表示跟图纸一致）")
                if it.get("scale") not in (None, "sheet"):
                    _scale_pair(it["scale"])
            elif d == "import_annotations":                 # [V3.9]
                ty = it.get("types")
                if ty is not None and (not isinstance(ty, list) or not ty or any(x not in IMPORT_ANN for x in ty)):
                    raise ValueError(f"types 应为 {sorted(IMPORT_ANN)} 的数组")
            elif d == "sheet_scale":
                _scale_pair(it.get("scale"))
            elif d == "sheet_format" and not (it.get("path") or it.get("sheet")):
                raise ValueError("需要 path（.slddrt 完整路径）或 sheet（A4~A0）")
            elif d == "title_block" and not isinstance(it.get("values"), dict):
                raise ValueError("需要 values，如 {\"代号\":\"XX-01\"}")
            elif d == "view" and it.get("orientation", "iso") not in VIEW_NAMES and not str(it.get("orientation")).startswith("*"):
                raise ValueError(f"orientation 应为 {sorted(VIEW_NAMES)} 或 *开头的命名视图")
            if any(isinstance(it.get(k), (list, tuple)) and len(it[k]) == 3 and all(_num(v) for v in it[k])
                   for k in ("attach", "center", "through")) and not it.get("view"):
                raise ValueError("用模型坐标 [x,y,z] 时要写 view")
        except ValueError as e:
            probs.append(f"items[{i}] ({it.get('do') if isinstance(it, dict) else '?'}): {e}")
    if probs:
        raise RecipeError(probs)


def _scale_pair(s):
    mt = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:：]\s*(\d+(?:\.\d+)?)\s*", str(s))
    if not mt or float(mt.group(1)) <= 0 or float(mt.group(2)) <= 0:
        raise ValueError(f"比例 {s!r} 格式不对，应如 2:1")
    return float(mt.group(1)), float(mt.group(2))


class _DrawEditor:
    def __init__(self, sess, drw, ctx):
        self.s, self.app, self.d, self.ctx = sess, sess.app, drw, ctx
        self.warn: list[str] = []
        self.mu = call(self.app, "GetMathUtility")

    # ---- 视图、坐标 ----
    def views(self) -> list:
        out, v, guard = [], try_call(self.d, "GetFirstView"), 0
        v = try_call(v, "GetNextView") if v is not None else None      # 第一个是图纸本身
        while v is not None and guard < 200:
            guard += 1
            out.append(v)
            v = try_call(v, "GetNextView")
        return out

    def view(self, key):
        vs = self.views()
        want = (getattr(self.ctx, "view_keys", None) or {}).get(key, key)
        for v in vs:
            if fname(v) == want:
                return v
        names = [n.lower() for n in VIEW_NAMES.get({"side": "left"}.get(key, key), [])] + \
                ([n.lower() for n in VIEW_NAMES["right"]] if key == "side" else [])
        for v in vs:
            if str(try_call(v, "GetOrientationName") or "").lower() in names:
                return v
        hit = [v for v in vs if str(key) in fname(v)]
        if len(hit) == 1:
            return hit[0]
        raise SwError(f"图纸上没有视图 {key!r}", "DIMENSION_NOT_FOUND", "用 candidates 里的名称，或 front/top/side/iso",
                      candidates=[fname(v) for v in vs])

    def sheet_pt(self, p, view=None):
        """任意写法的点 → 图纸坐标（m）。"""
        if len(p) == 2:
            return float(p[0]) * MM, float(p[1]) * MM
        if view is None:
            raise SwError("模型坐标需要指定 view", "INVALID_RECIPE")
        mp = call(self.mu, "CreatePoint", arr_r8([float(v) * MM for v in p]))
        q = floats(call(mp, "MultiplyTransform", view.ModelToViewTransform).ArrayData)
        return q[0], q[1]

    def view_pt(self, view, xy):
        """图纸坐标（m）→ 该视图草图里的坐标（m）。"""
        sk = call(view, "GetSketch")
        mp = call(self.mu, "CreatePoint", arr_r8([xy[0], xy[1], 0.0]))
        q = floats(call(mp, "MultiplyTransform", sk.ModelToSketchTransform).ArrayData)
        return q[0], q[1]

    def sheet(self) -> dict:
        sh = call(self.d, "GetCurrentSheet")
        p = list(try_call(sh, "GetProperties2") or [])
        if len(p) < 7:
            raise SwError("读不到图纸大小", "COM_ERROR")
        w, h = float(p[5]) / MM, float(p[6]) / MM
        return {"obj": sh, "name": str(try_call(sh, "GetName") or ""), "paper": int(p[0]), "scale": (float(p[2]), float(p[3])),
                "first_angle": bool(p[4]), "w": w, "h": h}

    def boxes(self, skip=()) -> list:
        """图上已占用的区域（mm）：各视图、标题栏、表格。"""
        sh = self.sheet()
        out = [(sh["w"] - 190.0, 0.0, sh["w"], 66.0)] if sh["w"] >= 250 else [(0.0, 0.0, sh["w"], 66.0)]
        for v in self.views():
            if fname(v) not in skip:
                o = self.s._outline_mm(v)
                if o:
                    out.append(tuple(o))
        for v in [try_call(self.d, "GetFirstView")] + self.views():
            for t in (try_call(v, "GetTableAnnotations") or ()):
                b = self.table_box(t)
                if b:
                    out.append(b)
        return out

    @staticmethod
    def table_box(t):
        """表格外框（mm）：锚点位置 + 列宽行高。"""
        try:
            an = call(t, "GetAnnotation")
            x, y = (v / MM for v in floats(call(an, "GetPosition"))[:2])
            w = sum(float(call(t, "GetColumnWidth", i)) for i in range(int(t.ColumnCount))) / MM
            h = sum(float(call(t, "GetRowHeight", i)) for i in range(int(t.RowCount))) / MM
            a = int(t.AnchorType)
            x0 = x - w if a in (2, 4) else x
            y0 = y - h if a in (1, 2) else y
            return (x0, y0, x0 + w, y0 + h)
        except Exception:  # noqa: BLE001
            return None

    def free_spot(self, w, h, near, skip=(), gap=8.0):
        """离 near 最近、放得下 w×h 且不压任何视图/标题栏/表格的中心点；放不下返回 None。"""
        sh, occ = self.sheet(), self.boxes(skip)
        best = None
        step = 5.0
        x = 25.0 + w / 2 + 2
        while x <= sh["w"] - 7 - w / 2:
            y = 7.0 + h / 2
            while y <= sh["h"] - 7 - h / 2:
                r = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
                d = math.hypot(x - near[0], y - near[1])
                if (best is None or d < best[0]) and not any(_rects_overlap(r, b, gap) for b in occ):
                    best = (d, x, y)
                y += step
            x += step
        return best[1:] if best else None

    def pick(self, xy, append=False, kinds=("EDGE", "SILHOUETTE", "VERTEX")):
        if not append:
            self.d.ClearSelection2(True)
        for k in kinds:
            if try_call(self.d.Extension, "SelectByID2", "", k, xy[0], xy[1], 0.0, append, 0, nothing(), 0):
                return k
        raise SwError(f"图纸 [{xy[0] / MM:.1f}, {xy[1] / MM:.1f}] 处没有选到边线", "SELECTOR_EMPTY",
                      "点要落在视图里看得见的边线上；用模型坐标时检查那条边在这个视图里是否可见")

    def place(self, ann_owner, at):
        an = try_call(ann_owner, "GetAnnotation")
        if an is not None and at is not None:
            if not try_call(an, "SetPosition2", at[0], at[1], 0.0):
                try_call(an, "SetPosition", at[0], at[1], 0.0)
        return an

    def text_at(self, it, xy, dx=15.0, dy=12.0):
        """标注文字位置：给了 at 用 at，否则在指引点旁边。"""
        if it.get("at"):
            return float(it["at"][0]) * MM, float(it["at"][1]) * MM
        return (xy[0] + dx * MM, xy[1] + dy * MM) if xy else (30 * MM, 30 * MM)

    def next_label(self):
        used = set()
        for v in self.views():
            used |= set(re.findall(r"(?<![A-Za-z])([A-Z])(?![a-z])", fname(v)))
        return next((c for c in "ABCDEFGHJKLMNPQRSTUVWXYZ" if c not in used), "Z")

    def settle(self, v, target_mm, unalign):
        """把视图中心移到 target；剖视图默认与父视图对齐，指定位置时要先解除对齐。"""
        if unalign:
            try_call(v, "RemoveAlignment")
        self.s._move_view(v, target_mm)
        o = self.s._outline_mm(v)
        return bool(o) and abs((o[0] + o[2]) / 2 - target_mm[0]) < 1.5 and abs((o[1] + o[3]) / 2 - target_mm[1]) < 1.5

    # ---- 各项 ----
    def do_section(self, it):
        v = self.view(it["view"])
        o = self.s._outline_mm(v)
        if it.get("line"):
            a, b = (self.sheet_pt(p, v) for p in it["line"])
        else:
            c = self.sheet_pt(it["through"], v) if it.get("through") else ((o[0] + o[2]) / 2 * MM, (o[1] + o[3]) / 2 * MM)
            ext = 6 * MM
            a, b = ((c[0], o[3] * MM + ext), (c[0], o[1] * MM - ext)) if it.get("direction", "vertical") == "vertical" else \
                ((o[0] * MM - ext, c[1]), (o[2] * MM + ext, c[1]))
        vertical = abs(a[0] - b[0]) < abs(a[1] - b[1])
        lo, hi = (min(a[0], b[0]) / MM, min(a[1], b[1]) / MM), (max(a[0], b[0]) / MM, max(a[1], b[1]) / MM)
        if hi[0] < o[0] or lo[0] > o[2] or hi[1] < o[1] or lo[1] > o[3]:
            raise SwError("剖切线没有穿过这个视图", "INVALID_RECIPE", f"视图范围（mm）{[round(x, 1) for x in o]}")
        label = it.get("label") or self.next_label()
        w, h = o[2] - o[0], o[3] - o[1]
        near = tuple(it["at"]) if it.get("at") else ((o[2] + w / 2 + 25, (o[1] + o[3]) / 2) if vertical else
                                                     ((o[0] + o[2]) / 2, o[1] - h / 2 - 25))
        call(self.d, "ActivateView", fname(v))
        p, q = self.view_pt(v, a), self.view_pt(v, b)
        ln = call(self.d.SketchManager, "CreateLine", p[0], p[1], 0.0, q[0], q[1], 0.0)
        if ln is None:
            raise SwError("剖切线画不出来", "FEATURE_FAILED")
        self.d.ClearSelection2(True)
        call(ln, "Select4", False, nothing())
        opt = 4 if it.get("reverse") else 0
        nv = try_call(self.d, "CreateSectionViewAt5", near[0] * MM, near[1] * MM, 0.0, label, opt, empty(), 0.0)
        if nv is None:
            self.d.ClearSelection2(True)
            call(ln, "Select4", False, nothing())
            try_call(self.d, "EditDelete")
            raise SwError("剖视图创建失败", "FEATURE_FAILED", "剖切线要完全穿过零件")
        res = {"view": fname(nv), "label": label}
        self._auto_place(nv, near, it, res, keep="y" if vertical else "x")
        return res

    def _auto_place(self, nv, near, it, res, keep=None):
        o = self.s._outline_mm(nv)
        if not o:
            return
        if it.get("at"):
            if not self.settle(nv, near, True):
                self.warn.append(f"{fname(nv)} 没有放到指定位置")
        else:
            w, h, me = o[2] - o[0], o[3] - o[1], (fname(nv),)
            c = ((o[0] + o[2]) / 2, (o[1] + o[3]) / 2)
            sh = self.sheet()
            bad = any(_rects_overlap(o, b, 3.0) for b in self.boxes(me)) or not _inside(o, (25, 5, sh["w"] - 5, sh["h"] - 5))
            if bad:
                t = self.free_spot(w, h, c, me)
                if t is None:
                    self.warn.append(f"图纸上没有空位放 {fname(nv)}，请换更大图幅重新出图，或用 sheet_scale 缩小比例")
                else:
                    self.settle(nv, t, keep is not None)
                    if keep is not None:
                        res["aligned"] = False
        o = self.s._outline_mm(nv)
        res["outline_mm"] = [round(x, 1) for x in o] if o else None

    def do_detail(self, it):
        v = self.view(it["view"])
        c = self.sheet_pt(it["center"], v)
        o = self.s._outline_mm(v)
        if not (o[0] - 2 <= c[0] / MM <= o[2] + 2 and o[1] - 2 <= c[1] / MM <= o[3] + 2):
            raise SwError("局部放大的圆心不在这个视图里", "INVALID_RECIPE", f"视图范围（mm）{[round(x, 1) for x in o]}")
        r = float(it["radius"])                                     # 图纸上的半径
        n, m = _scale_pair(it.get("scale", "2:1"))
        label = it.get("label") or self.next_label()
        call(self.d, "ActivateView", fname(v))
        p = self.view_pt(v, c)
        q = self.view_pt(v, (c[0] + r * MM, c[1]))
        cir = call(self.d.SketchManager, "CreateCircleByRadius", p[0], p[1], 0.0, math.dist(p, q))
        self.d.ClearSelection2(True)
        if cir is None or not call(cir, "Select4", False, nothing()):
            raise SwError("局部放大的圆画不出来", "FEATURE_FAILED")
        near = tuple(it["at"]) if it.get("at") else (o[2] + 40, o[3])
        nv = try_call(self.d, "CreateDetailViewAt4", near[0] * MM, near[1] * MM, 0.0, 0, n, m, label, 1, False, False, False, 0)
        if nv is None:
            self.d.ClearSelection2(True)
            call(cir, "Select4", False, nothing())
            try_call(self.d, "EditDelete")
            raise SwError("局部放大图创建失败", "FEATURE_FAILED")
        res = {"view": fname(nv), "label": label, "scale": f"{n:g}:{m:g}"}
        self._auto_place(nv, near, it, res)
        return res

    def do_view(self, it):
        path = it.get("model")
        if not path:
            v0 = self.views()
            doc = v0[0].ReferencedDocument if v0 else None
            path = try_call(doc, "GetPathName") if doc is not None else None
        if not path:
            raise SwError("不知道要放哪个模型", "INVALID_RECIPE", "给 model（零件或装配体路径）")
        if not Path(str(path)).is_file():
            raise SwError(f"文件不存在：{path}", "FILE_NOT_FOUND")
        ori = it.get("orientation", "iso")
        sh = self.sheet()
        near = tuple(it["at"]) if it.get("at") else (sh["w"] * 0.75, sh["h"] * 0.7)
        nv = None
        for nm in VIEW_NAMES.get(ori, [ori]):
            nv = try_call(self.d, "CreateDrawViewFromModelView3", str(path), nm, near[0] * MM, near[1] * MM, 0.0)
            if nv is not None:
                break
        if nv is None:
            raise SwError(f"视图 {ori} 创建失败", "FEATURE_FAILED")
        if it.get("scale"):
            n, m = _scale_pair(it["scale"])
            nv.UseSheetScale = False
            nv.ScaleRatio = arr_r8([n, m])
        res = {"view": fname(nv)}
        if ori in ("front", "top", "side", "iso"):          # 之后可以直接用这个简称指到它
            keys = dict(getattr(self.ctx, "view_keys", None) or {})
            keys.setdefault(ori, fname(nv))
            self.ctx.view_keys = keys
        if it.get("exploded"):
            if not try_call(nv, "ShowExploded", True):
                self.warn.append("视图没有显示成爆炸状态：先在装配体里用 assembly_edit 建爆炸图并保存")
            else:
                res["exploded"] = True
        self._auto_place(nv, near, it, res)
        return res

    def do_dim(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        pts = [self.sheet_pt(p, v) for p in it["of"]]
        for k, p in enumerate(pts):
            self.pick(p, append=k > 0)
        t = it.get("type", "aligned")
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if it.get("at"):
            at = self.text_at(it, c)
        else:
            o = self.s._outline_mm(v) if v is not None else None
            if t == "horizontal" and o:
                at = (c[0], (o[3] + 10) * MM if c[1] / MM > (o[1] + o[3]) / 2 else (o[1] - 10) * MM)
            elif t == "vertical" and o:
                at = ((o[2] + 10) * MM if c[0] / MM > (o[0] + o[2]) / 2 else (o[0] - 10) * MM, c[1])
            else:
                at = (c[0] + 14 * MM, c[1] + 12 * MM)
        with _quiet_dim_input(self.app):
            dd = try_call(self.d, DRAW_DIMS[t], at[0], at[1], 0.0)
        self.d.ClearSelection2(True)
        if dd is None or dd is False:
            raise SwError(f"{t} 尺寸标不上", "FEATURE_FAILED", "检查点是否在合适的边线上：直径/半径要圆弧边，角度要两条不平行的边")
        rec = dim_record(dd, fname(v) if v is not None else "")
        res = {"dimension": dim_public(rec) if rec else None}
        if it.get("expect") is not None and rec and abs(rec["value"] - float(it["expect"])) > 0.01:
            self.warn.append(f"尺寸实测 {rec['value']}，与预期 {it['expect']} 不同，可能选错了边")
        if it.get("prefix"):
            try_call(dd, "SetText", 1, str(it["prefix"]))
        return res

    def do_auto_dim(self, it):
        v = self.view(it["view"])
        n0 = int(try_call(v, "GetDisplayDimensionCount") or 0)
        name = fname(v)
        call(self.d, "ActivateView", name)
        self.d.ClearSelection2(True)
        try_call(self.d.Extension, "SelectByID2", name, "DRAWINGVIEW", 0.0, 0.0, 0.0, False, 0, nothing(), 0)
        k = {"baseline": 1, "chain": 3}[it.get("scheme", "baseline")]
        st = try_call(self.d, "AutoDimension", 1, k, 1, k, 1)
        self.d.ClearSelection2(True)
        n1 = int(try_call(self.view(name), "GetDisplayDimensionCount") or 0)
        if n1 <= n0:
            raise SwError(f"自动标注没有加上尺寸（状态 {st}）", "FEATURE_FAILED", "改用 dim 逐条标")
        self.warn.append(f"{name} 自动标注了 {n1 - n0} 条尺寸，会有重复和多余的，需要人工挑选")
        return {"added": n1 - n0}

    def do_note(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        at0 = None
        if it.get("attach"):
            at0 = self.sheet_pt(it["attach"], v)
            self.pick(at0)
        else:
            self.d.ClearSelection2(True)
            try_call(self.d, "EditSheet")
        n = try_call(self.d, "InsertNote", it["text"])
        self.d.ClearSelection2(True)
        if n is None:
            raise SwError("注释没有加上", "FEATURE_FAILED")
        an = self.place(n, self.text_at(it, at0))
        if it.get("height") and an is not None:
            tf = try_call(an, "GetTextFormat", 0)
            if tf is not None:
                tf.CharHeight = float(it["height"]) * MM
                try_call(an, "SetTextFormat", 0, False, tf)
        return {"text": try_call(n, "GetText") or it["text"]}

    def do_gtol(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        t = GTOL_CN.get(it["type"], it["type"])
        code, num = GTOL_TYPES[t]
        at0 = None
        if it.get("attach"):
            at0 = self.sheet_pt(it["attach"], v)
            self.pick(at0)
        else:
            self.d.ClearSelection2(True)
        g = try_call(self.d, "InsertGtol")
        self.d.ClearSelection2(True)
        if g is None:
            raise SwError("形位公差框没有加上", "FEATURE_FAILED")
        ds = ([str(x) for x in it.get("datums") or []] + ["", "", ""])[:3]
        dia = bool(it.get("diameter", False))
        ms, mn = GTOL_MOD[it.get("modifier")]
        if code:
            try_call(g, "SetFrameSymbols2", 1, code, dia, ms, False, "", "", "", "")
        else:
            try_call(g, "SetFrameSymbols", 1, num, dia, mn, False, 0, 0, 0, 0)
        txt = f"{float(it['tol']):g}"
        try_call(g, "SetFrameValues", 1, txt, "", ds[0], ds[1], ds[2])
        got = [str(x) for x in (try_call(g, "GetFrameValues", 1) or ())]
        syms = list(try_call(g, "GetFrameSymbols", 1) or ())
        sym_ok = not syms or not isinstance(syms[0], (int, float)) or int(syms[0]) == num
        if not got or got[0] != txt or got[2:5] != ds or not sym_ok:
            an = try_call(g, "GetAnnotation")
            if an is not None and try_call(an, "Select3", False, nothing()):
                try_call(self.d, "EditDelete")
            raise SwError(f"形位公差没有写进去，回读为 {got}、符号 {syms[:1]}", "FEATURE_FAILED", "可改用 note 写文字说明")
        self.place(g, self.text_at(it, at0))
        return {"type": t, "tol": txt, "datums": [x for x in ds if x], "attached": at0 is not None}

    def do_datum(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        at0 = self.sheet_pt(it["attach"], v)
        self.pick(at0, kinds=("EDGE", "SILHOUETTE"))
        g = try_call(self.d, "InsertDatumTag2")
        self.d.ClearSelection2(True)
        if g is None:
            raise SwError("基准符号没有加上", "FEATURE_FAILED")
        try_call(g, "SetLabel", it["label"])
        self.place(g, self.text_at(it, at0, 8.0, -12.0))
        got = str(try_call(g, "GetLabel") or "")
        if got != it["label"]:
            raise SwError(f"基准字母写成了 {got!r}", "FEATURE_FAILED")
        return {"label": got}

    def do_finish(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        at0 = None
        if it.get("attach"):
            at0 = self.sheet_pt(it["attach"], v)
            self.pick(at0, kinds=("EDGE", "SILHOUETTE"))
        else:
            self.d.ClearSelection2(True)
        txt = it.get("text") or f"Ra {float(it['ra']):g}"
        typ = {"machined": 1, "any": 0, "not_machined": 2}.get(it.get("process", "machined"), 1)
        x, y = self.text_at(it, at0, 0.0, 0.0) if at0 and not it.get("at") else self.text_at(it, at0)
        # 引线样式 0：没有另给位置时符号直接落在边线上；给了 at 就用折弯引线
        s = try_call(self.d.Extension, "InsertSurfaceFinishSymbol3", typ, 2 if at0 and it.get("at") else 0, x, y, 0.0, 0, 1,
                     "", "", "", "", txt, "", "")
        self.d.ClearSelection2(True)
        if s is None:
            raise SwError("粗糙度符号没有加上", "FEATURE_FAILED")
        shown = [str(try_call(s, "GetTextAtIndex", i) or "") for i in range(int(try_call(s, "GetTextCount") or 0))]
        if not any(txt.replace(" ", "") in t.replace(" ", "") for t in shown + ["".join(shown)]):
            try_call(s, "SetText", 5, txt)
            if str(try_call(s, "GetText", 5) or "") != txt:
                self.warn.append(f"粗糙度符号已加，但没读到文字 {txt}，请在图上确认")
        return {"text": txt, "attached": at0 is not None}

    def do_center_marks(self, it):
        v = self.view(it["view"])
        n0 = len(try_call(v, "GetCenterMarks") or ())
        ty = (1 if it.get("holes", True) else 0) | (2 if it.get("fillets") else 0) | (4 if it.get("slots", True) else 0)
        try_call(v, "AutoInsertCenterMarks2", ty, 2, True, True, True, 0.0, 0.0, True, False, 0.0)
        n = len(try_call(self.view(fname(v)), "GetCenterMarks") or ()) - n0
        if n <= 0:
            self.warn.append(f"{fname(v)} 没有加上中心标记（这个视图里可能没有正对着的孔）")
        return {"added": max(n, 0)}

    def do_center_line(self, it):
        v = self.view(it["view"]) if it.get("view") else None
        for k, p in enumerate(it["of"]):
            self.pick(self.sheet_pt(p, v), append=k > 0, kinds=("EDGE", "SILHOUETTE"))
        r = try_call(self.d, "InsertCenterLine2")
        self.d.ClearSelection2(True)
        if r is None:
            raise SwError("中心线没有加上", "FEATURE_FAILED", "两个点要在平行的两条边上")
        return {}

    def do_bom(self, it):
        v = self.view(it["view"])
        tpl = it.get("template")
        if not tpl:
            for folder in str(try_call(self.app, "GetUserPreferenceStringValue", 22) or "").split(";"):
                p = Path(folder) / "bom-standard.sldbomtbt"
                if folder and p.is_file():
                    tpl = str(p)
                    break
        elif not Path(str(tpl)).is_file():
            raise SwError(f"明细表模板不存在：{tpl}", "FILE_NOT_FOUND")
        ty = BOM_TYPES[it.get("type", "parts_only")]
        sh = self.sheet()
        cfg = str(getattr(v, "ReferencedConfiguration", "") or "")
        x, y = it["at"] if it.get("at") else (sh["w"] - 5, 5 + 56)
        # 默认贴在标题栏上方，右下角为锚点，按国标自下而上
        t = try_call(v, "InsertBomTable4", False, x * MM, y * MM, 4, ty, cfg, str(tpl or ""), False, 1 if ty == 3 else 0, False)
        if t is None:
            raise SwError("明细表没有插入", "FEATURE_FAILED", "明细表要选装配体的视图；也可给 template（.sldbomtbt）")
        b = self.table_box(t)
        if b and not _inside(b, (0, 0, sh["w"], sh["h"])):
            self.warn.append(f"明细表超出图纸范围 {[round(q, 1) for q in b]}，请用 at 指定位置或换大图幅")
        elif b:
            for ov in self.views():
                o = self.s._outline_mm(ov)
                if o and _rects_overlap(o, b):
                    self.warn.append(f"明细表压住了视图 {fname(ov)}，用 move_view 挪开视图，或用 at 指定明细表位置")
        return {"rows": int(getattr(t, "RowCount", 0) or 0), "box_mm": [round(q, 1) for q in b] if b else None}

    def do_balloons(self, it):
        v = self.view(it["view"])
        self.d.ClearSelection2(True)
        try_call(self.d.Extension, "SelectByID2", fname(v), "DRAWINGVIEW", 0.0, 0.0, 0.0, False, 0, nothing(), 0)
        o = call(self.d, "CreateAutoBalloonOptions")
        o.Layout = BALLOON_LAYOUTS[it.get("layout", "square")]
        o.IgnoreMultiple = True
        o.Style = 1
        ns = list(try_call(self.d, "AutoBalloon5", o) or ())
        self.d.ClearSelection2(True)
        if not ns:
            raise SwError("球标没有加上", "FEATURE_FAILED", "球标要加在装配体视图上，建议先插入明细表 bom")
        return {"count": len(ns), "items": [str(try_call(n, "GetText") or "") for n in ns]}

    def do_move_view(self, it):
        v = self.view(it["view"])
        out = {"view": fname(v)}
        if it.get("scale") is not None:                     # [V3.9] 单个视图的比例，读回来核对
            use = it["scale"] == "sheet"
            sc = self.sheet()["scale"] if use else _scale_pair(it["scale"])
            v.UseSheetScale = 1 if use else 0
            if not use:
                v.ScaleRatio = arr_r8(sc)
            self.s.rebuild(self.d)
            v = self.view(it["view"])
            got = floats(prop(v, "ScaleRatio"))
            if not got or abs(got[0] / got[1] - sc[0] / sc[1]) > 1e-9:
                raise SwError(f"视图比例没有改成 {sc[0]:g}:{sc[1]:g}，读回 {got}", "FEATURE_FAILED", "从属视图（投影、剖视）可能跟着父视图，先改父视图")
            out["scale"] = f"{sc[0]:g}:{sc[1]:g}"
        if it.get("at") is None:
            return out
        if not self.settle(v, tuple(it["at"]), bool(it.get("break_alignment", False))):
            raise SwError("视图没有移到指定位置", "FEATURE_FAILED", "有对齐关系的视图加 \"break_alignment\":true")
        return out

    def do_import_annotations(self, it):
        return import_annotations(self, it)

    def do_delete(self, it):
        v = self.view(it["view"])
        name = fname(v)
        self.d.ClearSelection2(True)
        try_call(self.d.Extension, "SelectByID2", name, "DRAWINGVIEW", 0.0, 0.0, 0.0, False, 0, nothing(), 0)
        try_call(self.d.Extension, "DeleteSelection2", 0)
        if name in [fname(x) for x in self.views()]:
            raise SwError(f"视图 {name} 没有删掉", "FEATURE_FAILED")
        return {"deleted": name}

    def do_sheet_scale(self, it):
        n, m = _scale_pair(it["scale"])
        try_call(self.sheet()["obj"], "SetScale", n, m, True, False)
        self.s.rebuild(self.d)
        got = self.sheet()["scale"]
        if abs(got[0] / got[1] - n / m) > 1e-9:
            raise SwError(f"图纸比例没有改成 {n:g}:{m:g}，现在是 {got[0]:g}:{got[1]:g}", "FEATURE_FAILED")
        return {"scale": f"{got[0]:g}:{got[1]:g}"}

    def do_sheet_format(self, it):
        sh = self.sheet()
        size = str(it.get("sheet") or "").upper()
        if size and size not in GB_PAPER_ENUM:
            raise SwError(f"图幅 {size} 不认识", "INVALID_RECIPE", f"可用 {sorted(GB_PAPER_ENUM)}")
        if not size:
            size = next((k for k in GB_PAPER_ENUM if abs(gb_frame(k)["width"] - sh["w"]) < 1 and abs(gb_frame(k)["height"] - sh["h"]) < 1), None)
        path = self.s._find_sheet_format(size or "A3", it.get("path"))
        if not path:
            raise SwError(f"本机没有找到 {size} 的图纸格式", "FILE_NOT_FOUND", "用 path 给出 .slddrt 的完整路径")
        fr = gb_frame(size) if size else {"width": sh["w"], "height": sh["h"]}
        paper = GB_PAPER_ENUM[size] if size else sh["paper"]
        before = sorted(fname(v) for v in self.views())
        ok = try_call(self.d, "SetupSheet5", sh["name"], paper, 12, sh["scale"][0], sh["scale"][1], sh["first_angle"], path,
                      fr["width"] * MM, fr["height"] * MM, "默认", True)
        self.s.rebuild(self.d)
        if not ok:
            raise SwError(f"SolidWorks 不接受图纸格式 {path}", "FEATURE_FAILED")
        if sorted(fname(v) for v in self.views()) != before:
            raise SwError("换图纸格式后视图变了", "FEATURE_FAILED", "用 undo 撤销")
        return {"format": path, "sheet": size}

    def do_title_block(self, it):
        self.s.props_set(self.d, {str(k): str(v) for k, v in it["values"].items()})
        return {"properties": self.s.props_get(self.d)}

    def do_check(self, it):
        return self.report()

    def do_activate_sheet(self, it):
        n = str(it["name"])
        names = [str(x) for x in (try_call(self.d, "GetSheetNames") or ())]
        if n not in names:
            raise SwError(f"没有图纸 {n}", "INVALID_RECIPE", f"现有 {names}")
        call(self.d, "ActivateSheet", n)
        if self.sheet()["name"] != n:
            raise SwError(f"没有切换到图纸 {n}", "FEATURE_FAILED")
        return {"active_sheet": n}

    def do_add_sheet(self, it):
        """[V3.8] 加一张图纸：图框和标题栏与 create_drawing 用同一套（公司/国标图纸格式，没有就自绘）。"""
        cur, names = self.sheet(), [str(x) for x in (try_call(self.d, "GetSheetNames") or ())]
        n = str(it.get("name") or f"图纸{len(names) + 1}")
        if n in names:
            raise SwError(f"已经有图纸 {n}", "INVALID_RECIPE", "换一个名字")
        size = str(it.get("size") or "A3").upper()
        fr, (a, b) = gb_frame(size), _scale_pair(it["scale"]) if it.get("scale") else cur["scale"]
        path = self.s._find_sheet_format(size, it.get("path"))
        ok = call(self.d, "NewSheet4", n, GB_PAPER_ENUM[size], 12 if path else 13, a, b, cur["first_angle"], path or "", fr["width"] * MM, fr["height"] * MM, "默认",
                  0.0, 0.0, 0.0, 0.0, 0, 0)
        now = [str(x) for x in (try_call(self.d, "GetSheetNames") or ())]
        if n not in now:
            raise SwError(f"图纸 {n} 没有加上", "FEATURE_FAILED", "" if ok else "SolidWorks 返回失败")
        self.do_activate_sheet({"name": n})
        if not path:
            p = self.s.props_get(self.d)
            self.s._draw_gb_frame(self.d, fr, {"name": p.get("名称", ""), "code": p.get("代号", ""), "material": p.get("材料", ""), "weight": p.get("重量", ""), "scale": f"{a:g}:{b:g}",
                                               "designer": p.get("设计", ""), "company": p.get("单位名称", ""), "date": p.get("日期") or time.strftime("%Y-%m-%d")})
        return {"sheet": n, "size": size, "format": path or "按 GB/T 14689 自绘", "sheets": now}

    def report(self) -> dict:
        """图面检查：视图出界、互相重叠、压标题栏、悬空标注、没有尺寸的视图。"""
        sh, bad, rows = self.sheet(), [], []
        vs = [(fname(v), v, self.s._outline_mm(v)) for v in self.views()]
        for n, v, o in vs:
            nd = int(try_call(v, "GetDisplayDimensionCount") or 0)
            rows.append({"view": n, "outline_mm": [round(x, 1) for x in o] if o else None, "dimensions": nd})
            if o and not _inside(o, (0, 0, sh["w"], sh["h"])):
                bad.append(f"{n} 超出图纸")
            if o and sh["w"] >= 250 and _rects_overlap(o, (sh["w"] - 185, 5, sh["w"] - 5, 61)):
                bad.append(f"{n} 压住标题栏")
            for a in (try_call(v, "GetAnnotations") or ()):
                if try_call(a, "IsDangling"):
                    bad.append(f"{n} 有悬空的标注")
                    break
        for i in range(len(vs)):
            for j in range(i + 1, len(vs)):
                if vs[i][2] and vs[j][2] and _rects_overlap(vs[i][2], vs[j][2]):
                    bad.append(f"{vs[i][0]} 与 {vs[j][0]} 重叠")
        total = sum(r["dimensions"] for r in rows)
        if vs and total == 0:
            bad.append("整张图没有尺寸")
        return {"sheet": sh["name"], "sheets": [str(x) for x in (try_call(self.d, "GetSheetNames") or ())], "sheet_mm": [sh["w"], sh["h"]], "scale": f"{sh['scale'][0]:g}:{sh['scale'][1]:g}", "views": rows,
                "dimension_count": total, "problems": bad}


@contextmanager
def _quiet_dim_input(app):
    """标尺寸时不弹数值输入框，做完恢复用户设置。"""
    pid = SwConst.get("swInputDimValOnCreate", 10)
    old = try_call(app, "GetUserPreferenceToggle", pid)
    try_call(app, "SetUserPreferenceToggle", pid, False)
    try:
        yield
    finally:
        if old:
            try_call(app, "SetUserPreferenceToggle", pid, True)


@session_method
def drawing_edit_items(self, items, save_as, export, preview):
    t0 = time.time()
    drw, ctx, _ = self.active_doc((3,))
    ed = _DrawEditor(self, drw, ctx)
    out = []
    for i, it in enumerate(items):
        w0 = len(ed.warn)
        try:
            if it.get("on_sheet") and ed.sheet()["name"] != it["on_sheet"]:
                ed.do_activate_sheet({"name": it["on_sheet"]})
            r = {"index": i, "do": it["do"], "success": True, **(getattr(ed, "do_" + it["do"])(it) or {})}
        except SwError as e:
            r = {"index": i, "do": it["do"], **e.to_dict()}
        except Exception as e:  # noqa: BLE001
            r = {"index": i, "do": it["do"], "success": False, "code": "COM_ERROR", "error": err_text(e)}
        finally:
            try_call(drw, "ClearSelection2", True)
        if ed.warn[w0:]:
            r["warnings"] = ed.warn[w0:]
        out.append(r)
    try_call(drw, "EditSheet")
    files = []
    if save_as:
        target = self.out_path(save_as, ".SLDDRW")
        if target.exists():
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名", results=out)
        self._save_as(drw, target, as_copy=False)
        self.rekey(drw, ctx)
        files.append(str(target))
    for fmt in export or []:
        f = str(fmt).lower()
        target = self.out_path(save_as or ctx.name, EXPORT_EXT[f])
        self._save_as(drw, target, as_copy=True)
        files.append(str(target))
    self.rebuild(drw)
    res, img = self.doc_result(drw, ctx, {"results": out, "report": ed.report(), "files": files}, preview, t0)
    res["success"] = all(r["success"] for r in out)
    if not res["success"]:
        res.update(code="PARTIAL_FAILED", error="；".join(f"第 {r['index']} 项 {r['do']}：{r.get('error')}" for r in out if not r["success"])[:600],
                   hint="成功的各项已经在图上，只改失败的那几项重发")
    return res, img


@mcp_tool
async def drawing_edit(items: list | str, save_as: str | None = None, export: list[str] | None = None, preview: bool = True):
    """给当前工程图加视图和标注，一次提交多项（先 create_drawing 出三视图，再用它补细节）。items 每项 {"do":…}：
    section 剖视 {view,direction:"vertical|horizontal",through?|line?,at?,label?}；detail 局部放大 {view,center,radius,scale,at?}；view 追加视图 {orientation,scale?,at?,exploded?}；
    dim 尺寸 {view,type:"horizontal|vertical|aligned|angle|radius|diameter",of:[点],at?,expect?}；auto_dim {view,scheme}；note {text,at,attach?}；
    gtol 形位公差 {view,type:"position|flatness|…或中文名",tol,diameter?,modifier?,datums?,attach,at?}；datum 基准 {view,label,attach,at?}；finish 粗糙度 {view,ra,attach,at?}；
    center_marks {view}；center_line {view,of:[点,点]}；bom 明细表 {view,type,at?}；balloons 球标 {view,layout}；
    move_view {view,at?,scale?:"2:1|sheet"}；import_annotations 把零件里的尺寸带到图上 {view?,types:["dims_marked|dims|gtol|datums|notes|finish|threads|hole_callouts"]}；
    delete / sheet_scale / sheet_format / title_block / check；
    add_sheet 加图纸 {name?,size:"A3",scale?}（加完自动切过去），activate_sheet {name}；任一项加 "on_sheet":"图纸2" 表示画在哪张图纸上（不写为当前图纸）。
    点写 [x,y] 是图纸坐标 mm，写 [x,y,z] 是零件模型坐标 mm（自动换算，推荐）。view 用 front/top/side/iso 或视图名。
    返回逐项结果和图面检查 report（出界、重叠、压标题栏、悬空标注）。export 可含 pdf/dwg/dxf。"""
    try:
        its = parse_json_arg(items, "items")
        if not isinstance(its, list) or not its:
            raise RecipeError(["items 必须是非空数组"])
        _check_draw_items(its)
        for f in export or []:
            if str(f).lower() not in DRAWING_FORMATS:
                raise RecipeError([f"工程图只能导出 {sorted(DRAWING_FORMATS)}"])
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("drawing_edit", lambda: SESSION.drawing_edit_items(its, save_as, export, preview),
                                    max(CFG.job_timeout, 20 * len(its))))
