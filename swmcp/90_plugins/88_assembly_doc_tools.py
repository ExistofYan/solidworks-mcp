# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.6 装配编辑与文档工具】往已有装配体插入零件、爆炸图、零部件阵列、镜像、替换、固定/柔性/显隐/压缩；测量；单位、模板、改名、实体另存、材料清单、诊断、打包
#
# 三个工具：
#   assembly_edit(items=[…])   一次提交多项，某一项失败不影响其余各项
#   measure(a, b)              量一个对象或两个对象之间的距离、角度
#   document_tools(action, …)  当前文档的杂项操作
# 零部件名写 list_components 返回的名称；可用通配符一次选多个，如 "螺钉*"。
#
# 爆炸步骤和零部件阵列的选择标记（零部件 1、方向 2）、镜像零部件的参数、测量前先选中对象再计算等做法参考了
# solidworks-mcp-python 2.2.0（MIT，Copyright (c) 2025 ESPO Corporation），代码按本项目结构重写；许可全文见 docs\第三方许可.txt。

ASM_ITEMS = ("insert", "explode", "show_explode", "delete_explode", "linear_pattern", "circular_pattern", "mirror", "replace", "state", "delete")
ASM_STATE_KEYS = ("fixed", "flexible", "visible", "transparent", "suppressed", "exclude_from_bom", "configuration")
AXIS_PLANE = {"X": "Right", "Y": "Top", "Z": "Front"}          # 垂直于该方向的默认基准面
AXIS_PAIR = {"X": ("Front", "Top"), "Y": ("Front", "Right"), "Z": ("Top", "Right")}   # 交线平行于该方向的两个面
UNIT_SYSTEMS = {"mmgs": 5, "mm": 5, "毫米": 5, "cgs": 1, "mks": 2, "m": 2, "ips": 3, "inch": 3, "英寸": 3}
UNIT_NAMES = {5: "mmgs", 1: "cgs", 2: "mks", 3: "ips", 4: "custom"}
TEMPLATE_EXT = {1: ".prtdot", 2: ".asmdot", 3: ".drwdot"}
DOC_ACTIONS = ("info", "units", "save_template", "rename", "save_body", "materials", "features", "diagnose", "pack", "activate", "recover", "body", "rollback")
# SolidWorks 特征错误码（swFeatureError_e）里常见的几类
FEATURE_ERRORS = {1: "未知错误", 10: "圆角没有封闭环", 11: "圆角找不到面", 12: "圆角半径无效", 13: "圆角找不到边（上游特征改变后边没了）",
                  14: "圆角处几何不允许", 15: "圆角半径太小", 16: "圆角无法延伸", 17: "圆角半径把相邻面吃掉了", 18: "圆角半径太大",
                  19: "圆角半径太大", 30: "拉伸结果分成了不相连的几块", 31: "拉伸找不到终止面", 32: "拉伸几何条件不成立",
                  33: "切除轮廓既有开口又有封闭", 34: "切除轮廓无效", 35: "开口切除轮廓无效", 36: "凸台轮廓既有开口又有封闭",
                  37: "凸台轮廓无效（不封闭或自相交）", 38: "配合的边无效", 39: "配合的面无效", 41: "配合对象无效", 43: "配合的几何丢失",
                  45: "配合对象失效", 46: "配合过定义", 47: "配合定义不完整", 48: "配合损坏", 51: "草图外部参考丢失"}
MATE_TYPES.update({"lock": 16, "锁定": 16})


def _names_list(v) -> list:
    v = [v] if isinstance(v, str) else v
    if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
        raise ValueError("components 应为零部件名或名称数组")
    return v


def _axis_word(v, extra="") -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"方向应为 X / Y / Z（反向加负号）{extra}")
    return v.strip()


def _is_xyz(v: str) -> bool:
    return v.upper().lstrip("+-") in AXIS_PLANE and len(v) <= 2


def _check_asm_items(items):
    probs = []
    for i, it in enumerate(items):
        try:
            if not isinstance(it, dict) or it.get("do") not in ASM_ITEMS:
                raise ValueError(f"do 应为 {' / '.join(ASM_ITEMS)}")
            d = it["do"]
            if d in ("linear_pattern", "circular_pattern", "mirror", "state", "delete"):
                _names_list(it.get("components"))
            if d == "insert":
                if not it.get("path") and not it.get("layout"):
                    raise ValueError("需要 path（零件文件）或 layout（多件）")
                normalize_layout(it.get("layout") or [{k: it[k] for k in ("path", "pos", "rotate", "fixed", "inst") if k in it}])
            elif d == "explode":
                if not isinstance(it.get("replace", False), bool):
                    raise ValueError("replace 应为 true/false")
                for k, s in enumerate(it.get("steps") or []):
                    if not isinstance(s, dict):
                        raise ValueError(f"steps[{k}] 应为对象")
                    _names_list(s.get("components"))
                    if not _is_xyz(_axis_word(s.get("direction"))):
                        raise ValueError(f"steps[{k}].direction 应为 X/Y/Z 或 -X/-Y/-Z")
                    _posnum(s, "distance")
            elif d == "delete_explode":
                if it.get("steps") is not None:
                    _names_list(it["steps"])
            elif d in ("linear_pattern", "circular_pattern"):
                _axis_word(it.get("axis"), "，或装配体里基准轴的名称")
                n = it.get("count")
                if not isinstance(n, int) or isinstance(n, bool) or n < 2:
                    raise ValueError("count 应为 ≥2 的整数（含原件）")
                if d == "linear_pattern":
                    _posnum(it, "spacing")
                elif not _num(it.get("angle", 360)) or not 0 < abs(it.get("angle", 360)) <= 360:
                    raise ValueError("angle 应在 0~360（总角度，360 表示均布一圈）")
            elif d == "mirror":
                if not isinstance(it.get("plane"), str):
                    raise ValueError("需要 plane（Front/Top/Right 或装配体里基准面的名称）")
                if it.get("orientation", 0) not in (0, 1, 2, 3):
                    raise ValueError("orientation 为 0~3")
            elif d == "replace":
                if not isinstance(it.get("component"), str) or not isinstance(it.get("path"), str):
                    raise ValueError("需要 component 和 path")
            elif d == "state":
                if not any(k in it for k in ASM_STATE_KEYS):
                    raise ValueError(f"至少给一项：{'/'.join(ASM_STATE_KEYS)}")
                for k in ASM_STATE_KEYS[:-1]:
                    if k in it and not isinstance(it[k], bool):
                        raise ValueError(f"{k} 应为 true/false")
        except (ValueError, KeyError, SwError) as e:
            probs.append(f"items[{i}]：{e}")
    if probs:
        raise RecipeError(probs)


class _AsmEditor:
    """一次 assembly_edit 调用的执行者。"""

    def __init__(self, sess, asm, ctx):
        self.s, self.a, self.ctx, self.warn = sess, asm, ctx, []

    def names(self) -> list:
        return [str(getattr(c, "Name2", "")) for c in (try_call(self.a, "GetComponents", True) or ())]

    def comps(self, spec) -> list:
        out, seen = [], set()
        for n in ([spec] if isinstance(spec, str) else spec):
            if "*" in n or "?" in n:
                hit = [c for c in (try_call(self.a, "GetComponents", True) or ())
                       if fnmatch.fnmatchcase(str(getattr(c, "Name2", "")), n)]
                if not hit:
                    raise SwError(f"没有名称符合 {n} 的零部件", "COMPONENT_NOT_FOUND", "用 list_components 查看名称", candidates=self.names()[:60])
            else:
                hit = [self.s._component(self.a, n)]
            for c in hit:
                k = str(getattr(c, "Name2", ""))
                if k not in seen:
                    seen.add(k)
                    out.append(c)
        return out

    def pick(self, comps, mark=0, append=False):
        data = nothing()
        if mark:
            data = call(self.a.SelectionManager, "CreateSelectData")
            data.Mark = mark
        for k, c in enumerate(comps):
            if not call(c, "Select4", append or k > 0, data, False):
                raise SwError(f"无法选中 {getattr(c, 'Name2', '?')}", "COM_ERROR", "零部件可能被压缩，先 state suppressed=false")

    def clear(self):
        self.a.ClearSelection2(True)

    def plane(self, name):
        idx = _plane_index(name)
        return std_planes(self.a)[idx] if idx is not None else find_feature(self.a, name)

    def axis(self, word):
        """返回 (基准轴特征, 是否反向)。X/Y/Z 时在装配体里建两基准面的交线，按轴的实际方向决定要不要反向。"""
        if not _is_xyz(word):
            return find_feature(self.a, word), False
        key, want = word.upper().lstrip("+-"), f"阵列轴{word.upper().lstrip('+-')}"
        ax = next((f for f in iter_features(self.a) if fname(f) == want), None)
        if ax is None:
            before = feature_count(self.a)
            self.clear()
            for k, p in enumerate(AXIS_PAIR[key]):
                if not call(self.plane(p), "Select2", k > 0, 0):
                    raise SwError(f"无法选中基准面 {p}", "COM_ERROR")
            try_call(self.a, "InsertAxis2", True)
            ax = _new_feature_after(self.a, before, ("RefAxis",))
            self.clear()
            if ax is None:
                raise SwError(f"装配体里建不出 {key} 方向的基准轴", "FEATURE_FAILED", "先手动给出已有基准轴的名称")
            rename_feature(ax, want)
        spec = try_call(ax, "GetSpecificFeature2")
        p = floats(try_call(spec, "GetRefAxisParams")) if spec is not None else None
        k = "XYZ".index(key)
        neg = bool(p and len(p) >= 6 and p[k + 3] - p[k] < 0)
        return ax, neg != word.startswith("-")

    def added(self, before, want, label):
        new = [n for n in self.names() if n not in before]
        if len(new) != want:
            raise SwError(f"{label}后新增 {len(new)} 个零部件，应为 {want} 个", "FEATURE_FAILED", "用 list_components 核对，必要时撤销后重做", added=new)
        return new

    # ---- 各项 ----
    def do_insert(self, it):
        lay = normalize_layout(it.get("layout") or [{**{k: it[k] for k in ("path", "pos", "rotate", "inst") if k in it},
                                                     "fixed": it.get("fixed", False)}])
        r = self.s.asm_insert(self.a, lay)
        bad = [k for k, v in r.items() if not v["ok"]]
        if bad:
            raise SwError(f"零件已插入，但位置没有到位：{bad}", "FEATURE_FAILED", "用 list_components 查看后删掉重插", inserted=r)
        return {"inserted": r}

    def views(self) -> list:
        return [str(v) for v in (try_call(self.a, "GetExplodedViewNames") or ())]

    def do_explode(self, it):
        box = lambda: [round(v / MM, 2) for v in (floats(try_call(self.a, "GetBox", 0)) or [])]
        gone = self._clear_explode() if it.get("replace") else 0
        b0, v0 = box(), self.views()
        if not it.get("steps"):
            if not call(self.a, "AutoExplode"):
                raise SwError("自动爆炸失败", "FEATURE_FAILED", "改用 steps 逐步写明零部件、方向和距离")
        else:
            if v0 and self.explode_steps():
                self.warn.append(f"当前配置已有爆炸图 {v0}，新步骤加在后面。要重做就加 replace=true")
            if not v0 and not call(self.a, "CreateExplodedView"):
                raise SwError("新建爆炸图失败", "FEATURE_FAILED", "确认装配体当前配置没有处在编辑状态")
            cfg = self.a.ConfigurationManager.ActiveConfiguration
            for k, s in enumerate(it["steps"]):
                self.clear()
                self.pick(self.comps(s["components"]), 1)
                w = s["direction"].strip().upper()
                if not call(self.plane(AXIS_PLANE[w.lstrip("+-")]), "Select2", True, 2):
                    raise SwError("无法选中爆炸方向", "COM_ERROR")
                step = call(cfg, "AddExplodeStep2", float(s["distance"]) * MM, 2, w.startswith("-"), 0.0, 0, False, False, False, byref_int())
                self.clear()
                if step is None:
                    raise SwError(f"爆炸第 {k + 1} 步被拒绝", "FEATURE_FAILED", "检查这一步的零部件是否固定在子装配里", done_steps=k)
        v1 = self.views()
        if not v1:
            raise SwError("没有生成爆炸图", "FEATURE_FAILED")
        try_call(self.a, "ShowExploded2", True, v1[-1])
        b1 = box()
        if it.get("steps") and b0 and b0 == b1:
            self.warn.append("爆炸前后外形尺寸没变，核对方向和距离")
        if not it.get("show", True):
            try_call(self.a, "ShowExploded2", False, v1[-1])
        return {"exploded_view": v1[-1], "steps": len(it.get("steps") or []) or "auto", "box_before_mm": b0, "box_after_mm": b1,
                "all_steps": self.explode_steps(), **({"replaced_steps": gone} if gone else {})}

    def explode_steps(self) -> list:
        """[V3.14] 当前配置里爆炸图的全部步骤名。"""
        cfg = self.a.ConfigurationManager.ActiveConfiguration
        n = try_call(cfg, "GetNumberOfExplodeSteps") or 0
        return [str(getattr(s, "Name", "")) for s in (try_call(cfg, "GetExplodeStep", i) for i in range(int(n))) if s is not None]

    def _clear_explode(self, only=None) -> int:
        """删掉爆炸步骤（only=None 全部），读回步骤数确认。删之前先收起，零部件回到装配位置。"""
        cfg = self.a.ConfigurationManager.ActiveConfiguration
        have = self.explode_steps()
        lost = [n for n in only or () if n not in have]
        if lost:
            raise SwError(f"没有这些爆炸步骤：{lost}", "FEATURE_FAILED", f"现有步骤：{have}")
        for v in self.views():
            try_call(self.a, "ShowExploded2", False, v)
        todo = list(only or have)
        for n in reversed(todo):
            try_call(cfg, "DeleteExplodeStep", n)
        left = [n for n in self.explode_steps() if n in todo]
        if left:
            raise SwError(f"这些爆炸步骤没有删掉：{left}", "FEATURE_FAILED", "在 SolidWorks 的配置栏里右键爆炸视图删除", done_steps=len(todo) - len(left))
        return len(todo)

    def do_delete_explode(self, it):
        if not self.views():
            return {"deleted_steps": 0, "note": "当前配置本来就没有爆炸图"}
        only = it.get("steps")
        n = self._clear_explode([only] if isinstance(only, str) else only)
        if not only:                                         # 步骤删光后空的爆炸视图也删掉
            for v in self.views():
                self.clear()
                if try_call(self.a.Extension, "SelectByID2", v, "EXPLODEDVIEWS", 0.0, 0.0, 0.0, False, 0, nothing(), 0):
                    try_call(self.a, "EditDelete")
                self.clear()
        r = {"deleted_steps": n, "left_steps": self.explode_steps(), "exploded_views": self.views()}
        if not only and r["exploded_views"]:
            r["note"] = "步骤已经删光，零部件都在装配位置；配置栏里留着一个空的爆炸视图，不影响使用，下次 explode 会接着用它"
        return r

    def do_show_explode(self, it):
        v = self.views()
        if not v:
            raise SwError("这个配置没有爆炸图", "FEATURE_FAILED", "先 explode")
        name = it.get("name") or v[-1]
        show = bool(it.get("show", True))
        if not call(self.a, "ShowExploded2", show, name):
            raise SwError(f"无法{'展开' if show else '收起'}爆炸图 {name}", "FEATURE_FAILED", f"可用：{v}")
        return {"exploded_view": name, "shown": show}

    def _pattern(self, it, circular):
        before, seeds = self.names(), self.comps(it["components"])
        ax, rev = self.axis(it["axis"])
        self.clear()
        self.pick(seeds, 1)                                 # 定义对象从选择集读取：原件标记 1，方向轴标记 2
        if not call(ax, "Select2", True, 2):
            raise SwError("无法选中阵列轴", "COM_ERROR")
        fm = self.a.FeatureManager
        n = int(it["count"])
        d = call(fm, "CreateDefinition", SwConst.get("swFmLocalCirPattern", 109) if circular else SwConst.get("swFmLocalLPattern", 108))
        if d is None:
            raise SwError("这个版本不支持创建零部件阵列", "COM_ERROR")
        if circular:
            ang = float(it.get("angle", 360))
            full = abs(abs(ang) - 360.0) < 1e-9
            d.TotalInstances = n
            d.EqualSpacing = full                           # 整圈均布时 Spacing 是总角度，否则是相邻两件的夹角
            d.Spacing = math.tau if full else abs(ang) * DEG / (n - 1)
            d.ReverseDirection = rev != (ang < 0)
        else:
            d.D1TotalInstances = n
            d.D1Spacing = float(it["spacing"]) * MM
            d.D1ReverseDirection = rev
        f = call(fm, "CreateFeature", d)
        self.clear()
        if f is None:
            raise SwError("零部件阵列失败", "FEATURE_FAILED", "检查阵列轴和原件；原件不能是另一个阵列的实例")
        if it.get("id"):
            rename_feature(f, str(it["id"]))
        return {"feature": fname(f), "added": self.added(before, (n - 1) * len(seeds), "阵列")}

    def do_linear_pattern(self, it):
        return self._pattern(it, False)

    def do_circular_pattern(self, it):
        return self._pattern(it, True)

    def do_mirror(self, it):
        before, comps = self.names(), self.comps(it["components"])
        pl = self.plane(it["plane"])
        spec = try_call(pl, "GetSpecificFeature2")
        ori = [int(it.get("orientation", 0))] * len(comps)
        ori = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_I4, ori) if HAVE_COM else ori
        self.clear()
        call(self.a, "MirrorComponents3", spec if spec is not None else pl, arr_disp(comps), ori, False, arr_disp([]), False,
             arr_disp([]), 0, "", "", 0, False, False, False)
        return {"plane": it["plane"], "added": self.added(before, len(comps), "镜像")}

    def do_replace(self, it):
        p = Path(it["path"])
        if not p.is_file():
            raise SwError(f"文件不存在：{p}", "FILE_NOT_FOUND")
        c = self.comps(it["component"])[0]
        old, before = str(try_call(c, "GetPathName") or ""), self.names()
        nerr = len(self.mate_errors())
        self.clear()
        self.pick([c])
        ok = call(self.a, "ReplaceComponents2", str(p), str(it.get("configuration", "")), bool(it.get("all", False)), 0, True)
        self.clear()
        now = [str(getattr(x, "Name2", "")) for x in (try_call(self.a, "GetComponents", True) or ())
               if os.path.normcase(str(try_call(x, "GetPathName") or "")) == os.path.normcase(str(p))]
        if not ok or not now:
            raise SwError(f"替换 {it['component']} 失败", "FEATURE_FAILED", "新文件不能与当前装配体同名，且要能单独打开")
        self.s.rebuild(self.a)
        bad = self.mate_errors()
        if len(bad) > nerr:
            self.warn.append(f"替换后有配合失效：{bad[:10]}，需要重新加配合")
        return {"from": old, "to": str(p), "replaced": now, "components_before": len(before), "components_after": len(self.names()), "mate_errors": bad[:20]}

    def mate_errors(self) -> list:
        out = []
        for f in mate_features(self.a):
            e, w = _feature_error(f)
            if e:
                out.append({"mate": fname(f), "error_code": e, "meaning": FEATURE_ERRORS.get(e)})
        return out

    def do_state(self, it):
        rows = []
        for c in self.comps(it["components"]):
            nm = str(getattr(c, "Name2", ""))
            if "suppressed" in it:                          # 先解除压缩，其他状态才读得到
                call(c, "SetSuppression2", 0 if it["suppressed"] else 2)
            if it.get("configuration"):
                c.ReferencedConfiguration = str(it["configuration"])
            if "fixed" in it:
                self.s.asm_fix(self.a, c, it["fixed"])
            if "visible" in it:
                c.Visible = 1 if it["visible"] else 0
            if "exclude_from_bom" in it:
                c.ExcludeFromBOM = it["exclude_from_bom"]
            if "transparent" in it:
                self.clear()
                self.pick([c])
                call(self.a, "SetComponentTransparent", it["transparent"])
                self.clear()
            if "flexible" in it:
                self.clear()
                self.pick([c])
                cfg = str(getattr(c, "ReferencedConfiguration", "") or "")
                ok = call(self.a, "CompConfigProperties5", int(try_call(c, "GetSuppression2", default=2) or 0), 1 if it["flexible"] else 0,
                          int(getattr(c, "Visible", 1) or 0) == 1, bool(cfg), cfg, bool(getattr(c, "ExcludeFromBOM", False)),
                          bool(try_call(c, "IsEnvelope", default=False)))
                self.clear()
                if not ok:
                    raise SwError(f"{nm} 不能设为{'柔性' if it['flexible'] else '刚性'}", "FEATURE_FAILED", "只有子装配体能设为柔性")
            row = {"component": nm, "fixed": bool(try_call(c, "IsFixed")), "visible": int(getattr(c, "Visible", -1)) == 1,
                   "suppressed": try_call(c, "GetSuppression2") == 0, "configuration": str(getattr(c, "ReferencedConfiguration", "") or "")}
            wrong = [k for k in ("fixed", "visible", "suppressed", "configuration")
                     if k in it and row[k] != it[k] and not (row["suppressed"] and k in ("fixed", "visible"))]
            if wrong:
                self.warn.append(f"{nm} 的 {'、'.join(wrong)} 没有改成要求的值")
            rows.append(row)
        return {"components": rows[:60], "count": len(rows)}

    def do_delete(self, it):
        cs = self.comps(it["components"])
        gone = [str(getattr(c, "Name2", "")) for c in cs]
        self.clear()
        self.pick(cs)
        try_call(self.a.Extension, "DeleteSelection2", 0)
        self.clear()
        left = [n for n in gone if n in self.names()]
        if left:
            raise SwError(f"没有删掉：{left}", "FEATURE_FAILED", "阵列或镜像出来的实例要删对应的阵列特征")
        return {"deleted": gone}


def _feature_error(f) -> tuple:
    """(错误码, 是否只是警告)。"""
    warn = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False) if HAVE_COM else None
    code = try_call(f, "GetErrorCode2", warn) if HAVE_COM else None
    if isinstance(code, (tuple, list)):
        return int(code[0] or 0), bool(code[1]) if len(code) > 1 else False
    if code is None:
        code = try_call(f, "GetErrorCode")
    ok = isinstance(code, int) and not isinstance(code, bool) and code > 0
    return (code if ok else 0), bool(getattr(warn, "value", False))


@session_method
def assembly_edit_items(self, items, save_as, preview):
    t0 = time.time()
    asm, ctx, _ = self.active_doc((SW_DOC_ASM,))
    self.backup(asm)
    ed, out = _AsmEditor(self, asm, ctx), []
    for i, it in enumerate(items):
        w0 = len(ed.warn)
        try:
            r = {"index": i, "do": it["do"], "success": True, **(getattr(ed, "do_" + it["do"])(it) or {})}
        except SwError as e:
            r = {"index": i, "do": it["do"], **e.to_dict()}
        except Exception as e:  # noqa: BLE001
            r = {"index": i, "do": it["do"], "success": False, "code": "COM_ERROR", "error": err_text(e)}
        finally:
            try_call(asm, "ClearSelection2", True)
        if ed.warn[w0:]:
            r["warnings"] = ed.warn[w0:]
        out.append(r)
    saved = None
    if save_as:
        target = self.out_path(save_as, ".SLDASM")
        if target.exists():
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名", results=out)
        self.rebuild(asm)
        self._save_as(asm, target, as_copy=False)
        self.rekey(asm, ctx)
        saved = str(target)
    res, img = self.doc_result(asm, ctx, {"results": out, "component_count": len(ed.names()), "saved": saved}, preview, t0)
    res["success"] = all(r["success"] for r in out)
    if not res["success"]:
        res.update(code="PARTIAL_FAILED", error="；".join(f"第 {r['index']} 项 {r['do']}：{r.get('error')}" for r in out if not r["success"])[:600],
                   hint="成功的各项已经生效，只改失败的那几项重发")
    return res, img


@mcp_tool
async def assembly_edit(items: list | str, save_as: str | None = None, preview: bool = True):
    """改当前装配体，一次提交多项。items 每项 {"do":…}：
    insert 往已有装配体加零件 {path,pos:[x,y,z],rotate?:{axis,deg},fixed?} 或 {layout:[…]}；
    explode 爆炸图 {steps:[{components:["端盖-1","螺钉*"],direction:"Y|-Y|X…",distance}]}，不写 steps 为自动爆炸；已有爆炸图要重做加 replace:true；
    show_explode {show:false} 收起；delete_explode 删掉爆炸图（{steps:["爆炸步骤1"]} 只删这几步），undo 管不到爆炸图，用它撤；
    linear_pattern {components,axis:"X|-X|…|基准轴名",count,spacing}；circular_pattern {components,axis:"Y",count,angle?}（count 都含原件）；
    mirror {components,plane}；replace {component,path,all?} 换零件并尽量保留配合；delete {components}；
    state {components,fixed?,flexible?,visible?,transparent?,suppressed?,exclude_from_bom?,configuration?}。
    delete_mate {mates:["同心1"]}；edit_mate {mate,value?|suppressed?} 改距离/角度配合的数值；move {components,translate:[x,y,z]|to:[x,y,z],rotate?:{axis,deg}}
    移动未固定的零部件，重建后被配合拉回会报错。配合清单用 inspect_model(what="mates")。
    components 可用通配符 "螺钉*"。配合仍用 add_mates，干涉用 check_interference。"""
    try:
        its = parse_json_arg(items, "items")
        if not isinstance(its, list) or not its:
            raise RecipeError(["items 必须是非空数组"])
        _check_asm_items(its)
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("assembly_edit", lambda: SESSION.assembly_edit_items(its, save_as, preview),
                                    max(CFG.job_timeout, 30 * len(its))))


# ---- 测量 ----
MEASURE_FIELDS = (("Distance", "distance_mm", 1 / MM), ("NormalDistance", "normal_distance_mm", 1 / MM),
                  ("CenterDistance", "center_distance_mm", 1 / MM), ("Angle", "angle_deg", 1 / DEG),
                  ("DeltaX", "delta_x_mm", 1 / MM), ("DeltaY", "delta_y_mm", 1 / MM), ("DeltaZ", "delta_z_mm", 1 / MM),
                  ("Radius", "radius_mm", 1 / MM), ("Diameter", "diameter_mm", 1 / MM), ("Length", "length_mm", 1 / MM),
                  ("ArcLength", "arc_length_mm", 1 / MM), ("Area", "area_mm2", 1 / MM ** 2), ("Perimeter", "perimeter_mm", 1 / MM))


def _check_measure(spec, name):
    if isinstance(spec, str):
        spec = {"feature": spec}
    if not isinstance(spec, dict) or sum(k in spec for k in ("face", "edge", "plane", "feature")) != 1:
        raise RecipeError([f'{name} 应写成 {{"face":选择器}}、{{"edge":选择器}}、{{"plane":"Top"}} 或 {{"feature":"基准面或轴的名称"}}，装配体里再加 "component"'])
    return spec


class _CompGeometry:
    """让面/边选择器在装配体里只看一个零部件的实体（of_face 等组合选择器也能用）。"""

    def __init__(self, comp):
        self._c = comp

    def GetBodies2(self, *_):
        return try_call(self._c, "GetBodies2", 0) or try_call(self._c, "GetBodies3", 0, byref_int())


@session_method
def _measure_pick(self, m, ctx, spec, append):
    if spec.get("component"):
        comp = self._component(m, str(spec["component"]))
        if "edge" in spec:
            return select_records(m, _one(resolve_edges(_CompGeometry(comp), spec["edge"]), spec), "EDGE", 0, "mid", append=append)
        if "feature" in spec:
            f = self.asm_datum(comp, spec["feature"])
            if f is None:
                raise SwError(f"{spec['component']} 里没有 {spec['feature']}", "SELECTOR_EMPTY")
            return self._select_entity(m, ("feature", f), 0, append)
        return self._select_entity(m, self._mate_entity(m, spec), 0, append)
    if "plane" in spec or "feature" in spec:
        n = spec.get("plane") or spec["feature"]
        f = self.resolve_plane(m, ctx, n) if _plane_index(str(n)) is not None or n in ctx.planes else find_feature(m, ctx.features.get(n, n))
        if not call(f, "Select2", append, 0):
            raise SwError(f"无法选中 {n}", "COM_ERROR")
    elif "edge" in spec:
        select_records(m, _one(resolve_edges(m, spec["edge"]), spec), "EDGE", 0, "mid", append=append)
    else:
        select_records(m, _one(resolve_faces(m, spec["face"]), spec), "FACE", 0, append=append)


def _one(recs, spec) -> list:
    if len(recs) != 1:
        raise SwError(f"测量对象 {spec} 选到 {len(recs)} 个，必须唯一", "SELECTOR_EMPTY", "加 near / radius / index 等条件缩到一个，可先 query_geometry")
    return recs


@session_method
def measure_entities(self, a, b):
    m, ctx, t = self.active_doc((1, 2))
    if t == SW_DOC_ASM and not all(s.get("component") or "plane" in s or "feature" in s for s in (a, b) if s):
        raise SwError("装配体里量面和边要写 component", "INVALID_RECIPE")
    m.ClearSelection2(True)
    try:
        self._measure_pick(m, ctx, a, False)
        if b:
            self._measure_pick(m, ctx, b, True)
        ms = call(m.Extension, "CreateMeasure")
        if ms is None or not call(ms, "Calculate", None):   # 传空表示量当前选中的对象
            raise SwError("SolidWorks 测量失败", "COM_ERROR", "换一个面或边，或改用 query_geometry 读坐标")
        out = {}
        for prop, key, k in MEASURE_FIELDS:
            v = getattr(ms, prop, None)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v != -1:      # −1 表示不适用
                out[key] = round(v * k, 6)
        if b:
            for prop, key in (("IsParallel", "parallel"), ("IsPerpendicular", "perpendicular"), ("IsIntersect", "intersect")):
                v = getattr(ms, prop, None)
                if isinstance(v, bool):
                    out[key] = v
    finally:
        m.ClearSelection2(True)
    if not out:
        raise SwError("这两个对象没有可用的测量结果", "FEATURE_FAILED", "换一个面或边")
    return {"success": True, "document": ctx.title, "a": a, "b": b, "measure": out}


@mcp_tool
async def measure(a: dict | str, b: dict | str | None = None) -> dict:
    """测量（SolidWorks 自带测量，单位 mm、°）。只给 a：量面积、半径、长度；给 a 和 b：量距离、中心距、角度、XYZ 差、是否平行。
    对象写法：{"face":选择器}、{"edge":选择器}、{"plane":"Top"}、{"feature":"基准面或基准轴名"}；选择器与配方相同，必须只选中一个。
    装配体里再加 "component":"轴-1"。例：measure({"face":"top"},{"face":"bottom"}) 量总高。
    壁厚、间隙用射线（只写 a）：{"ray":{"from":[0,50,0],"dir":"-Y"}}、{"rays":[…]}，或 {"fan":{"center":[0,10,0],"axis":"Y","count":36}} 在一个截面里向四周量；
    返回每条射线穿过的材料厚度 walls_mm、空隙 gaps_mm 和最小/最大壁厚（只代表这些射线经过的位置）。"""
    try:
        q = parse_json_arg(a, "a") if isinstance(a, str) and a.strip()[:1] == "{" else a
        if isinstance(q, dict) and any(k in q for k in RAY_KEYS):       # [V3.9]
            if b is not None or sum(k in q for k in RAY_KEYS) != 1 or set(q) - {*RAY_KEYS, "component"}:
                raise RecipeError(["射线测量只写 a，ray / rays / fan 三选一，装配体里再加 component"])
            try:
                ray_list(q)
            except ValueError as e:
                raise RecipeError([str(e)])
            return await _job("measure", lambda: SESSION.measure_rays(q))
        a = _check_measure(parse_json_arg(a, "a") if isinstance(a, str) and a.strip()[:1] == "{" else a, "a")
        if b is not None:
            b = _check_measure(parse_json_arg(b, "b") if isinstance(b, str) and b.strip()[:1] == "{" else b, "b")
    except SwError as e:
        return e.to_dict()
    return await _job("measure", lambda: SESSION.measure_entities(a, b))


# ---- 文档杂项 ----
def parse_sldmat(text: str) -> list:
    """材料库 .sldmat 的分类与材料名：[(分类, 材料)]。只用正则，不解析外部实体。"""
    esc = {"&lt;": "<", "&gt;": ">", "&quot;": '"', "&apos;": "'", "&amp;": "&"}
    out, cls = [], ""
    for m in re.finditer(r"<(classification|material)\b[^>]*?\bname\s*=\s*(\"[^\"]*\"|'[^']*')", text):
        n = re.sub("|".join(esc), lambda k: esc[k.group()], m.group(2)[1:-1]).strip()
        if m.group(1) == "classification":
            cls = n
        elif n:
            out.append((cls, n))
    return out


def read_sldmat(path) -> list:
    raw = Path(path).read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return parse_sldmat(raw.decode(enc, "replace"))


@session_method
def document_action(self, action, name, new_name, filename, value, preview):
    t0 = time.time()
    if action == "materials":
        app, out, dbs = self.connect(), [], []
        for db in (try_call(app, "GetMaterialDatabases") or ()):
            try:
                rows = read_sldmat(db)
            except OSError:
                continue
            dbs.append({"database": str(db), "count": len(rows)})
            out += [{"material": n, "class": c, "database": Path(str(db)).stem} for c, n in rows if not name or name.lower() in f"{c} {n}".lower()]
        if not dbs:
            raise SwError("读不到材料库文件", "FILE_NOT_FOUND", "在 SolidWorks 选项→文件位置→材质数据库里检查路径")
        return {"success": True, "databases": dbs, "matched": len(out), "materials": out[:150], "truncated": len(out) > 150}
    if action == "activate":                                 # [V3.8]
        return self.activate_document(name)
    if action == "recover":
        return self.recover_document(value)
    m, ctx, t = self.active_doc()
    ext = m.Extension
    if action == "body":                                     # [V3.9]
        return self.body_action(m, ctx, name, new_name, value)
    if action == "rollback":
        return self.rollback_bar(m, ctx, name, value)
    if action == "info":
        dirty = try_call(m, "GetSaveFlag")
        r = {"path": try_call(m, "GetPathName") or None, "unsaved_changes": None if dirty is None else bool(dirty),
             "units": UNIT_NAMES.get(try_call(ext, "GetUserPreferenceInteger", 263, 0))}
        if t == 1:
            r["bodies"] = [{"index": i, "name": str(getattr(b, "Name", "") or "")} for i, b in enumerate(_bodies(m))]
        return self.doc_result(m, ctx, r, preview, t0)
    if action == "units":
        k = UNIT_SYSTEMS[value]
        self.backup(m)
        call(ext, "SetUserPreferenceInteger", 263, 0, k)
        got = try_call(ext, "GetUserPreferenceInteger", 263, 0)
        if got != k:
            raise SwError("单位没有改成功", "COM_ERROR")
        return {"success": True, "document": ctx.title, "units": UNIT_NAMES[got], "note": "只改显示单位，几何不变；本服务的参数始终按 mm 写"}
    if action == "save_template":
        target = self.out_path(filename or f"{ctx.name}_模板", TEMPLATE_EXT[t])
        if target.exists():
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名")
        self._save_as(m, target, as_copy=True)
        return {"success": True, "template": str(target), "note": "要设为默认模板，请在 SolidWorks 选项→默认模板里选它，本工具不改软件选项"}
    if action == "rename":
        f = find_feature(m, ctx.features.get(name, name))
        old = fname(f)
        if any(fname(x) == new_name for x in iter_features(m)):
            raise SwError(f"已经有叫 {new_name} 的特征", "INVALID_RECIPE", "换一个名字")
        self.backup(m)
        if rename_feature(f, new_name) != new_name:
            raise SwError(f"{old} 改名失败", "FEATURE_FAILED", "名称不能含 @ / 等字符")
        for d in (ctx.features, ctx.planes):
            for k, v in list(d.items()):
                if v == old:
                    d[k] = new_name
        return {"success": True, "from": old, "to": new_name}
    if action == "features":
        rows = []
        for f in user_features(m):
            e, w = _feature_error(f)
            r = {"name": fname(f), "type": call(f, "GetTypeName2"), "suppressed": bool(try_call(f, "IsSuppressed", default=False))}
            feature_faces(f, r["type"], r)
            if e:
                r.update(error_code=e, meaning=FEATURE_ERRORS.get(e), warning_only=w)
            rows.append(r)
        if name:
            rows = [r for r in rows if name.lower() in f"{r['name']} {r['type']}".lower()]
        return {"success": True, "document": ctx.title, "count": len(rows), "features": rows[:400]}
    if action == "diagnose":
        call(m, "ForceRebuild3", False)
        rows = []
        for f in user_features(m) + (mate_features(m) if t == SW_DOC_ASM else []):
            e, w = _feature_error(f)
            if e and not any(r["name"] == fname(f) for r in rows):
                rows.append({"name": fname(f), "type": call(f, "GetTypeName2"), "error_code": e, "meaning": FEATURE_ERRORS.get(e), "warning_only": w})
        total = try_call(ext, "GetWhatsWrongCount")
        return {"success": True, "document": ctx.title, "problem_count": total, "problems": rows,
                "clean": not rows and not total,
                "hint": None if not rows else "从最靠前的一个修起，后面的报错常常是它引起的"}
    if action == "save_body":
        bodies = _bodies(m)
        hit = [b for i, b in enumerate(bodies) if name in (None, "", str(i), str(getattr(b, "Name", "")))]
        if len(hit) != 1:
            raise SwError(f"要另存的实体不唯一（匹配到 {len(hit)} 个）", "SELECTOR_EMPTY", "name 写实体名或序号",
                          bodies=[{"index": i, "name": str(getattr(b, "Name", ""))} for i, b in enumerate(bodies)])
        target = self.out_path(filename or f"{ctx.name}_{getattr(hit[0], 'Name', '实体')}", ".SLDPRT")
        if target.exists():
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名")
        m.ClearSelection2(True)
        data = call(m.SelectionManager, "CreateSelectData")
        if not call(hit[0], "Select2", False, data):
            raise SwError("无法选中实体", "COM_ERROR")
        call(m, "SaveToFile3", str(target), SW_SAVE_SILENT, 1, False, "", byref_int(), byref_int())
        self.activate(m)
        m.ClearSelection2(True)
        if not target.is_file():
            raise SwError("实体没有另存成功", "SAVE_FAILED", "先 save_document 保存本零件再试")
        return {"success": True, "file": str(target), "note": "新零件与原零件保持链接，原零件改了它也会变"}
    return self.pack_document(m, ctx, filename)


@session_method
def pack_document(self, m, ctx, folder):
    """打包：把文档和它引用的全部文件复制到一个新文件夹，引用指向新副本。原文件不动。"""
    path = str(try_call(m, "GetPathName") or "")
    if not path:
        raise SwError("文档还没有保存过", "SAVE_FAILED", "先 save_document")
    dst = self.out_path(folder or f"打包_{Path(path).stem}_{time.strftime('%m%d_%H%M%S')}", "")
    if dst.exists():
        raise SwError(f"文件夹已存在：{dst}", "FILE_EXISTS", "换名称")
    dst.mkdir(parents=True)
    dep = [str(x) for x in (try_call(m, "GetDependencies2", True, True, False) or ())]
    src = {os.path.normcase(p): p for p in [path] + dep[1::2]}
    lost = [p for p in src.values() if not Path(p).is_file()]
    warn = [f"引用的文件找不到，没有打包：{lost[:20]}"] if lost else []
    if try_call(m, "GetSaveFlag"):
        warn.append("文档有未保存的修改，打包的是磁盘上最后一次保存的内容")
    how, pg = "pack_and_go", try_call(m.Extension, "GetPackAndGo")
    if pg is not None:
        for k in ("IncludeDrawings", "FlattenToSingleFolder", "IncludeSuppressed"):
            try:
                setattr(pg, k, True)
            except Exception:  # noqa: BLE001
                pass
        try_call(pg, "SetSaveToName", True, str(dst))
        try_call(m.Extension, "SavePackAndGo", pg)
    have = lambda: {p.name.lower() for p in dst.rglob("*") if p.is_file()}
    miss = [p for p in src.values() if p not in lost and Path(p).name.lower() not in have()]
    if miss:                                                # 自带打包没有写全时直接复制，同文件夹内的副本会被优先引用
        how = "copy" if len(miss) == len(src) - len(lost) else "pack_and_go+copy"
        for p in miss:
            if (dst / Path(p).name).exists():
                warn.append(f"有重名文件，未复制：{p}")
                continue
            shutil.copy2(p, dst / Path(p).name)
        warn.append("部分文件按直接复制处理，打开新文件夹里的装配体前先关掉原装配体")
    files = sorted(str(p.relative_to(dst)) for p in dst.rglob("*") if p.is_file())
    return {"success": True, "folder": str(dst), "method": how, "file_count": len(files), "referenced": len(src), "files": files[:300], "warnings": warn}


@mcp_tool
async def document_tools(action: str = "info", name: str | None = None, new_name: str | None = None, filename: str | None = None,
                         value: str | None = None, preview: bool = False):
    """当前文档的其他操作，action：
    info 路径、单位、实体列表、是否有未存修改；units 改显示单位（value=mmgs/cgs/mks/ips）；features 列特征树含压缩、报错、面数（name 可过滤，no_geometry 表示这个特征没有留下任何面）；
    diagnose 强制重建并逐条说明报错；rename 特征改名（name→new_name）；save_body 把一个实体另存为零件（name=实体名或序号，filename）；
    save_template 存为模板（filename）；materials 列本机材料库（name 关键字，如 "钢"）；
    pack 打包：把装配体/工程图连同全部引用文件复制到新文件夹（filename=文件夹名），原文件不动；
    activate 切换到另一个已打开的文档（name=标题，没保存过的也可以）；recover 清理卡住的状态（选择、没退出的草图、刷新开关）并报告对话框、冻结栏、退回栏；
    value="unfreeze" 解除冻结，value="rollback_end" 退回栏移到最后，这两项会让特征重新计算，先征得用户同意；
    body 实体显示/隐藏/改名（name=实体名或序号，value=show/hide，new_name）；rollback 移动退回栏（value=end/before/after，name=特征），看完要移回 end。"""
    try:
        if action not in DOC_ACTIONS:
            raise RecipeError([f"action 应为 {' / '.join(DOC_ACTIONS)}"])
        if action == "units":
            value = str(value or "").lower()
            if value not in UNIT_SYSTEMS:
                raise RecipeError(["units 需要 value：mmgs / cgs / mks / ips"])
        if action == "activate" and not name:
            raise RecipeError(["activate 需要 name（文档标题）"])
        if action == "recover" and value not in (None, "unfreeze", "rollback_end"):
            raise RecipeError(["recover 的 value 只能是 unfreeze 或 rollback_end"])
        if action == "body" and (name in (None, "") or value not in (None, "show", "hide") or not (value or new_name)):
            raise RecipeError(["body 需要 name（实体名或序号），以及 value=show/hide 或 new_name"])
        if action == "rollback" and (value not in ROLL_TO or (value != "end" and not name)):
            raise RecipeError(["rollback 需要 value：end，或 before / after 加 name（特征名）"])
        if action == "rename" and not (name and new_name):
            raise RecipeError(["rename 需要 name 和 new_name"])
    except SwError as e:
        return e.to_dict()
    r = await _job("document_tools", lambda: SESSION.document_action(action, name, new_name, filename, value, preview),
                   max(CFG.job_timeout, 600 if action in ("pack", "diagnose") else 0))
    return _with_preview(r) if isinstance(r, tuple) else r
