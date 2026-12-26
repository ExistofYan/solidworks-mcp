# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 打开、导入、导出、制造资料包、剖切截图、实体检查】
#
# 导入：open_document 直接写 .step/.stp/.igs/.iges/.x_t/.x_b/.sat 的路径。导入后检查有没有实体，只有曲面时明确说明。
# 导出：export_part 可选 STEP 版本（写完读文件头核对）、STL 精度、配置；改过的软件选项和配置导出后恢复。
# 资料包：batch_process(action="package")，每个文件一个子文件夹（STEP、PDF、钣金展开 DXF、BOM），外加 manifest.json（质量、材料、每个文件的 SHA-256）。

IMPORT_EXT = {".step", ".stp", ".igs", ".iges", ".x_t", ".x_b", ".sat"}
KNOWN_SUFFIXES |= IMPORT_EXT
STEP_AP_WORDS = {203: "CONFIG_CONTROL_DESIGN", 214: "AUTOMOTIVE_DESIGN", 242: "AP242"}
PREF_STEP_AP, PREF_STL_QUALITY, PREF_STL_DEV, PREF_STL_ANG = 75, 78, 2, 3


@session_method
def import_file(self, p: Path):
    """用 SolidWorks 自带转换器打开中间格式文件。返回 (文档, 上下文, 类型, 说明)。"""
    app = self.connect()
    data = try_call(app, "GetImportFileData", str(p))
    err = byref_int()
    m = try_call(app, "LoadFile4", str(p), "r", data if data is not None else nothing(), err)
    code = getattr(err, "value", None) if err is not None else None
    if m is None:
        raise SwError(f"导入失败：{p}", "OPEN_FAILED", f"SolidWorks 错误码 {code}；检查文件是否完整、是否有对话框在等待")
    self.activate(m)
    m = app.ActiveDoc or m
    t, ctx = int(call(m, "GetType")), self.ctx_for(m)
    ctx.name = p.stem
    info = {"imported_from": str(p), "note": "导入的零件没有特征历史，只能在上面继续加特征；还没有存成 SolidWorks 文件，用 save_document(as_copy_name=…) 保存"}
    if t == SW_DOC_PART:
        solid, sheet = len(_bodies(m)), len(try_call(m, "GetBodies2", 1, False) or ())
        info.update(solid_bodies=solid, surface_bodies=sheet)
        if not solid:
            info["warning"] = f"只得到 {sheet} 个曲面、没有实体，不能直接当零件用（体积和质量为 0）" if sheet else "文件里没有任何实体或曲面"
        elif sheet:
            info["warning"] = f"另有 {sheet} 个没有缝合成实体的曲面"
    return m, ctx, t, info


@contextmanager
def export_prefs(app, ints: dict, doubles: dict | None = None):
    """临时改 SolidWorks 选项：改完读回确认，结束后恢复原值。"""
    old = []
    try:
        for kind, vals in (("Integer", ints), ("Double", doubles or {})):
            for pid, v in vals.items():
                was = call(app, f"GetUserPreference{kind}Value", pid)
                old.append((kind, pid, was))
                call(app, f"SetUserPreference{kind}Value", pid, v)
                got = call(app, f"GetUserPreference{kind}Value", pid)
                if abs(got - v) > 1e-9 + abs(v) * 1e-6:
                    raise SwError(f"SolidWorks 没有接受导出选项 {pid}={v}（现在是 {got}）", "SAVE_FAILED", "数值可能超出允许范围")
        yield
    finally:
        for kind, pid, was in reversed(old):
            try_call(app, f"SetUserPreference{kind}Value", pid, was)


def step_schema(path) -> str:
    """STEP 文件头里写的标准名称。"""
    with open(path, "rb") as fh:
        head = fh.read(16384).decode("latin-1", "replace")
    m = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", head)
    return m.group(1) if m else ""


def _stl_prefs(q):
    if isinstance(q, str) and q.lower() in ("coarse", "fine", "粗糙", "精细"):
        return {PREF_STL_QUALITY: 1 if q.lower() in ("coarse", "粗糙") else 2}, {}
    if isinstance(q, dict) and q and set(q) <= {"deviation_mm", "angle_deg"} and all(_num(v) and v > 0 for v in q.values()):
        d = {}
        if "deviation_mm" in q:
            d[PREF_STL_DEV] = q["deviation_mm"] * MM
        if "angle_deg" in q:
            d[PREF_STL_ANG] = q["angle_deg"] * DEG
        return {PREF_STL_QUALITY: 3}, d
    raise SwError('stl_quality 应为 "coarse"、"fine" 或 {"deviation_mm":0.02,"angle_deg":5}', "INVALID_RECIPE", "")


@session_method
def export_with_options(self, fmt, filename, overwrite, step_ap, stl_quality, configuration):
    model, ctx, t = self.active_doc()
    f = str(fmt).lower()
    ints, dbl, back, res = {}, {}, None, None
    if step_ap is not None:
        if f not in ("step", "stp") or step_ap not in STEP_AP_WORDS:
            raise SwError("step_ap 只用于 step，可选 203 / 214 / 242", "INVALID_RECIPE", "")
        ints[PREF_STEP_AP] = step_ap
    if stl_quality is not None:
        if f != "stl":
            raise SwError("stl_quality 只用于 stl", "INVALID_RECIPE", "")
        a, dbl = _stl_prefs(stl_quality)
        ints.update(a)
    if configuration:
        if t == SW_DOC_DRW:
            raise SwError("工程图没有配置", "WRONG_DOC_TYPE", "")
        now = self.active_configuration(model)
        if now != configuration:
            self.show_configuration(model, configuration)
            back = now
    try:
        with export_prefs(self.app, ints, dbl):
            res = self.export(model, ctx, fmt, filename or (f"{ctx.name}_{configuration}" if configuration else None), overwrite)
    finally:
        if back:
            self.show_configuration(model, back)
    p = Path(res["file"])
    res["size_kb"] = round(p.stat().st_size / 1024, 1)
    if configuration:
        res["configuration"] = configuration
    if f in ("step", "stp"):
        res["schema"] = step_schema(p)
        if step_ap and STEP_AP_WORDS[step_ap] not in res["schema"].upper():
            raise SwError(f"要求 AP{step_ap}，但文件头写的是 {res['schema'] or '（读不到）'}", "SAVE_FAILED", "文件已写出，请核对 SolidWorks 的 STEP 导出选项", file=str(p))
    return res


def pdf_all_sheets(app, model, path: Path):
    """多张图纸的工程图导出 PDF 时，指定导出全部图纸。返回 ExportPdfData 或 None。"""
    if path.suffix.lower() != ".pdf" or try_call(model, "GetType") != SW_DOC_DRW or len(try_call(model, "GetSheetNames") or ()) < 2:
        return None
    d = try_call(app, "GetExportFileData", 1)
    if d is None or not try_call(d, "SetSheets", 1, nothing()):
        raise SwError("不能指定导出全部图纸", "SAVE_FAILED", "SolidWorks 的 PDF 导出接口没有响应")
    return d


# ---------------- 引用关系 ----------------
@session_method
def references_of(self, files: list) -> dict:
    app, rows, users = self.connect(), [], {}
    for f in files:
        try:
            refs = file_references(app, f["path"])
            rows.append({"path": f["path"], "references": refs, "missing": [r["path"] for r in refs if not r["exists"]]})
            for r in refs:
                users.setdefault(os.path.normcase(r["path"]), []).append(f["path"])
        except Exception as e:  # noqa: BLE001
            rows.append({"path": f["path"], "error": err_text(e)[:160]})
    return {"rows": rows, "users": users}


# ---------------- 制造资料包 ----------------
def sha256_of(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def export_flat(m, path: str, out: Path, include) -> None:
    opt = 1 | (4 if "bend_lines" in include else 0) | (8 if "sketches" in include else 0)
    call(m, "ExportToDWG2", str(out), path, 1, True, empty(), False, False, opt, empty())
    if not out.is_file() or out.stat().st_size == 0:
        raise SwError("展开图没有写出文件", "SAVE_FAILED", "先 sheet_metal(action='flatten') 看能否展开")


@session_method
def package_one(self, model, ctx, t, p: Path, out: Path, stem: str, formats, sheet, projection, opened: list) -> dict:
    """一个零件或装配体的制造资料。原文件只读不改。"""
    if t == SW_DOC_DRW:
        raise SwError("package 只处理零件和装配体", "WRONG_DOC_TYPE", "工程图会跟着同名模型一起导出 PDF")
    out.mkdir(parents=True, exist_ok=True)
    row: dict = {"source": str(p), "source_sha256": sha256_of(p), "type": DOC_KINDS[t], "files": [], "warnings": []}
    s = self.summary(model, ctx)
    row.update({k: s.get(k) for k in ("material", "mass_kg", "volume_mm3", "size_mm", "feature_errors") if s.get(k) is not None})
    if t == SW_DOC_PART and not _material_id(model):
        row["warnings"].append("没有设置材料，质量按默认密度算，不能用")
    if s.get("feature_errors"):
        row["warnings"].append("模型有报错的特征")
    row["properties"] = self.props_get(model)

    def add(path, kind, **k):
        row["files"].append({"kind": kind, "file": f"{out.name}/{Path(path).name}", "sha256": sha256_of(path), "size": Path(path).stat().st_size, **k})
    for fmt in formats or ["step"]:
        fl = str(fmt).lower()
        if fl not in MODEL_FORMATS:
            raise SwError(f"资料包的模型格式只支持 {sorted(MODEL_FORMATS)}", "INVALID_RECIPE", "")
        q = out / (stem + EXPORT_EXT[fl])
        self._save_as(model, q, as_copy=True)
        add(q, fl, **({"schema": step_schema(q)} if fl in ("step", "stp") else {}))
    if t == SW_DOC_PART and _is_sheet_metal(model):
        try:
            q = out / f"{stem}_展开.DXF"
            export_flat(model, str(p), q, ["bend_lines"])
            add(q, "flat_dxf")
        except Exception as e:  # noqa: BLE001
            row["warnings"].append(f"钣金展开图没有导出：{str(e)[:160]}")
    if t == SW_DOC_ASM:
        b = self.export_bom(None, False, None, target=out / f"{stem}_BOM.csv")
        add(b["file"], "bom", rows=b["rows"])
    try:
        own = next((x for x in (p.with_suffix(".SLDDRW"), p.with_suffix(".slddrw")) if x.is_file()), None)
        if own:
            was = try_call(self.app, "GetOpenDocumentByName", str(own)) is not None
            drw, _, _ = self.open_doc(str(own), read_only=True)
        else:
            was = False
            drw, _, _ = self.make_drawing(model, ctx, t, sheet, projection, None, None, True)
            row["warnings"].append("没有找到同名工程图，PDF 是自动出的三视图，没有公差和技术要求，加工前要人工审核")
        if not was:
            opened.append(call(drw, "GetTitle"))
        q = out / (stem + ".PDF")
        self._save_as(drw, q, as_copy=True)
        add(q, "drawing_pdf", drawing=str(own) if own else "自动生成")
    except Exception as e:  # noqa: BLE001
        row["warnings"].append(f"工程图 PDF 没有导出：{str(e)[:160]}")
    return row


# ---------------- 剖切截图 ----------------
def check_section(sec):
    if not isinstance(sec, dict) or not isinstance(sec.get("plane"), str) or set(sec) - {"plane", "offset", "reverse"} or not _num(sec.get("offset", 0)) \
            or not isinstance(sec.get("reverse", False), bool):
        raise SwError('section 应为 {"plane":"Front|Top|Right 或自建面 id","offset":mm,"reverse":false}', "INVALID_RECIPE", "")
    return sec


@contextmanager
def section_view(model, plane, offset_mm: float = 0.0, reverse: bool = False):
    """临时打开剖切显示，结束后一定关掉。不改模型。"""
    mv = model.ModelViewManager
    try:
        d = call(mv, "CreateSectionViewData")
        d.FirstPlane = plane
        d.FirstOffset = float(offset_mm) * MM
        if reverse:
            d.FirstReverseDirection = True
        if not call(mv, "CreateSectionView", d):
            raise SwError("剖面没有生成", "FEATURE_FAILED", "剖切面要穿过实体，检查 plane 和 offset")
        yield
    finally:
        try_call(mv, "RemoveSectionView")


@session_method
def section_screenshot(self, view, width, height, sec):
    model, ctx, t = self.active_doc((1, 2))
    n = sec["plane"]
    pl = self.resolve_plane(model, ctx, n) if _plane_index(n) is not None or n in ctx.planes else find_feature(model, n)
    with section_view(model, pl, float(sec.get("offset", 0)), bool(sec.get("reverse", False))):
        return self._snap(model, ctx, view, width, height)


# ---------------- 实体检查 ----------------
FAULT_NAMES = {1: "实体损坏", 2: "标识无效", 3: "实体内外翻转", 4: "区域不一致", 11: "边曲线超差", 13: "边的顶点相碰", 21: "面自相交", 24: "面之间不一致", 25: "几何自相交", 26: "几何退化",
               27: "壳体错误", 28: "壳体拓扑错误", 29: "壳体相交", 30: "不光滑", 31: "超出允许大小", 32: "检查没有跑成"}


def check_bodies(model) -> dict:
    """SolidWorks 自带的实体检查（和“评估 → 检查”相同）。接口不能用时 ok 为 None，不算通过。"""
    rows, bad = [], 0
    try:
        bodies = _bodies(model)
        for i, b in enumerate(bodies):
            fe = prop(b, "Check3")
            n = int(prop(fe, "Count"))
            r = {"body": str(getattr(b, "Name", "") or i), "faults": n}
            if n:
                codes = [int(prop_get(fe, "ErrorCode", k)) for k in range(min(n, 20))]
                r["codes"] = [{"code": c, "meaning": FAULT_NAMES.get(c)} for c in codes]
                bad += n
            rows.append(r)
    except Exception as e:  # noqa: BLE001
        return {"name": "实体几何检查", "ok": None, "note": f"没有检查成：{err_text(e)[:160]}"}
    return {"name": "实体几何检查", "ok": bad == 0, "bodies": rows}


# ---------------- 冻结栏、恢复 ----------------
def freeze_note(app, model) -> str | None:
    """冻结栏开着时，它上面的特征改不动，SolidWorks 也不报错。有这种情况时返回一句说明。"""
    try:
        f = call(model.FeatureManager, "GetFreezeLocation") if try_call(model, "GetType") == SW_DOC_PART else None
        n = fname(f) if f is not None else ""
    except Exception:
        return None
    if not n:
        return None
    return f"冻结栏停在 {n}：它和它上面的特征不会更新，尺寸改了也不生效。用户同意后用 document_tools(action='recover', value='unfreeze') 解除"


@session_method
def recover_document(self, value) -> dict:
    """把可能卡住的状态恢复正常。只做不改模型的动作；解除冻结、退回栏移到最后要写 value。"""
    app, did, left = self.connect(launch=False), [], []
    try:
        if app.CommandInProgress:
            app.CommandInProgress = False
            did.append("清除“命令执行中”标志")
    except Exception:
        pass
    m, ctx, t = self.active_doc()
    try_call(m, "ClearSelection2", True)
    if try_call(m, "GetActiveSketch2") is not None:
        call(m.SketchManager, "InsertSketch", True)
        did.append("退出打开着的草图")
        if try_call(m, "GetActiveSketch2") is not None:
            left.append("草图还开着，请在 SolidWorks 里手动退出")
    try:
        m.SketchManager.AddToDB = False
    except Exception:
        pass
    for obj, attr, n in ((getattr(m, "ActiveView", None), "EnableGraphicsUpdate", "图形刷新"), (m.FeatureManager, "EnableFeatureTree", "特征树刷新"),
                         (m.FeatureManager, "EnableFeatureTreeWindow", "特征树窗口")):
        try:
            if obj is not None and not getattr(obj, attr):
                setattr(obj, attr, True)
                did.append(f"打开{n}")
        except Exception:
            pass
    if value == "unfreeze":
        call(m.FeatureManager, "EditFreeze2", 4, "", True, True)     # 移到最上面 = 全部解冻
        did.append("解除冻结" if not freeze_note(app, m) else "尝试解除冻结，没有成功")
    elif value == "rollback_end":
        ok = call(m.FeatureManager, "EditRollback", 1, "")
        did.append("退回栏移到最后" if ok else "尝试移动退回栏，没有成功")
    self.rebuild(m)
    try_call(m, "GraphicsRedraw2")
    fz = freeze_note(app, m)
    if fz:
        left.append(fz)
    rolled = [fname(f) for f in user_features(m) if try_call(f, "IsRolledBack")] if t != SW_DOC_DRW else []
    if rolled:
        left.append(f"退回栏没有在最后，{len(rolled)} 个特征没有计算：{rolled[:10]}。用户同意后用 value='rollback_end'")
    try:
        dlg = sw_dialogs() if HAVE_COM and os.name == "nt" else []
    except Exception:  # noqa: BLE001
        dlg = []
    if dlg:
        left.append("SolidWorks 有对话框在等待，需要用户处理")
    return {"success": not left, "document": ctx.title, "done": did, "needs_attention": left, "open_dialogs": dlg,
            **({} if not left else {"code": "PARTIAL_FAILED", "error": "还有状态没有恢复", "hint": "按 needs_attention 逐条处理"})}


@session_method
def activate_document(self, title: str) -> dict:
    app = self.connect(launch=False)
    docs = [(str(try_call(d, "GetTitle") or ""), str(try_call(d, "GetPathName") or ""), d) for d in (try_call(app, "GetDocuments") or ())]
    q = str(title).strip().lower()
    hit = [x for x in docs if x[0].lower() == q or (x[1] and x[1].lower() == q)] or [x for x in docs if Path(x[0]).stem.lower() == q or (x[1] and Path(x[1]).name.lower() == q)]
    if len(hit) != 1:
        raise SwError(f"打开的文档里{'没有' if not hit else '有多个'} {title}", "FILE_NOT_FOUND", "写 list_documents 里的完整标题", candidates=[x[0] for x in docs][:60])
    self.activate(hit[0][2])
    now = str(try_call(app.ActiveDoc, "GetTitle") or "")
    if now != hit[0][0]:
        raise SwError(f"没有切换到 {hit[0][0]}，当前是 {now}", "COM_ERROR", "可能有对话框挡住")
    return {"success": True, "active_document": now, "path": hit[0][1] or None}


@selftest_case
def _st_v38_files(check):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.step"
        p.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (( 'AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }' ));\nENDSEC;", encoding="latin-1")
        check("STEP 文件头：读出标准名称", "AUTOMOTIVE_DESIGN" in step_schema(p))
        check("SHA-256 计算", len(sha256_of(p)) == 64)
        (Path(d) / "b.sldprt").write_text("x")
        check("查找文件：写 step 类型不再报错", [f["name"] for f in find_files_py(d, "*", ["step"])] == ["a.step"])
    n = batch_names([r"D:\a\轴.SLDPRT", r"D:\a\轴.SLDASM", r"D:\b\轴.SLDPRT", r"D:\a\盖.SLDPRT"] if os.name == "nt" else ["/a/轴.SLDPRT", "/a/轴.SLDASM", "/b/轴.SLDPRT", "/a/盖.SLDPRT"])
    check("批量导出：同名文件的输出名不重复", len(set(n.values())) == 4 and "盖" in n.values())
    check("STL 精度参数", _stl_prefs("fine") == ({78: 2}, {}) and _raises(_stl_prefs, "best"))
    check("剖切参数", check_section({"plane": "Front", "offset": 3}) and _raises(check_section, {"offset": 3}))
