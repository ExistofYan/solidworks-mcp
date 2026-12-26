# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】打开/激活任意文档
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Documents:  # [模块化]
    """初始化、通用文档"""  # [模块化]

    def __init__(self):
        super().__init__()
        self.backed_up: dict[str, str] = {}
        self.templates: dict[int, str] = {}

    # ---- generic documents ----
    def active_doc(self, kinds=(1, 2, 3)):
        app = self.connect(launch=False)
        model = app.ActiveDoc
        if model is None:
            raise SwError("当前没有打开的文档", "NO_ACTIVE_PART", "先 open_document 或新建")
        t = call(model, "GetType")
        if t not in kinds:
            raise SwError(f"当前文档是{DOC_KINDS.get(t, '其他')}，此操作需要{'或'.join(DOC_KINDS[k] for k in kinds)}",
                          "WRONG_DOC_TYPE", "用 open_document 打开或切换到正确类型的文档")
        return model, self.ctx_for(model), t

    def find_template_kind(self, app, kind: int) -> str:
        if kind == 1:
            return self.find_template(app)
        if self.templates.get(kind) and Path(self.templates[kind]).is_file():
            return self.templates[kind]
        cands = [try_call(app, "GetDocumentTemplate", kind, "", 0, 0.0, 0.0),
                 try_call(app, "GetUserPreferenceStringValue", TEMPLATE_PREF[kind])]
        for c in cands:
            if c and Path(str(c)).is_file():
                self.templates[kind] = str(c)
                self._remember_default(app, kind, str(c))
                return str(c)
        root = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "SOLIDWORKS"
        hits = sorted(root.glob(f"SOLIDWORKS*/templates/{TEMPLATE_GLOB[kind]}"), reverse=True)
        if hits:
            self.templates[kind] = str(hits[0])
            self._remember_default(app, kind, str(hits[0]))
            return str(hits[0])
        raise SwError(f"找不到{DOC_KINDS[kind]}模板", "TEMPLATE_NOT_FOUND", "在 SolidWorks 选项→默认模板里设置")

    def open_doc(self, path: str, read_only: bool = False, configuration: str = "", lightweight: bool = False):
        p = Path(str(path)).expanduser()
        if not p.is_file():
            raise SwError(f"文件不存在：{path}", "FILE_NOT_FOUND", "检查路径（是装有 SolidWorks 那台电脑上的路径）")
        t = DOC_EXT.get(p.suffix.lower())
        if p.suffix.lower() in IMPORT_EXT:                   # [V3.8] STEP / IGES / Parasolid / SAT
            model, ctx, t, info = self.import_file(p)
            ctx.import_info = info
            return model, ctx, t
        if t is None:
            raise SwError(f"不支持的文件类型 {p.suffix}", "WRONG_DOC_TYPE", "支持 .SLDPRT / .SLDASM / .SLDDRW，以及 .step .igs .x_t .x_b .sat")
        app = self.connect()
        model = try_call(app, "GetOpenDocumentByName", str(p))
        if model is None:
            err, warn = byref_int(), byref_int()
            opts = SW_SAVE_SILENT | (2 if read_only else 0) | (64 | 128 if lightweight and t == SW_DOC_ASM else 0)   # [V3.8] 只读、轻化
            model = try_call(app, "OpenDoc6", str(p), t, opts, str(configuration or ""), err, warn)
            if model is None and not (read_only or lightweight or configuration):
                model = try_call(app, "OpenDoc", str(p), t)
            if model is None:
                code = getattr(err, "value", None) if err is not None else None
                raise SwError(f"无法打开 {p}", "OPEN_FAILED", f"SolidWorks 错误码 {code}；检查文件是否损坏或版本过高")
        self.activate(model)
        model = app.ActiveDoc or model
        if configuration and t != SW_DOC_DRW and self.active_configuration(model) != configuration:
            self.show_configuration(model, configuration)
        ctx = self.ctx_for(model)
        ctx.path = str(p)
        return model, ctx, t

    def activate(self, model):
        title = call(model, "GetTitle")
        if try_call(self.app, "ActivateDoc3", title, False, 0, byref_int()) is None:
            try_call(self.app, "ActivateDoc2", title, False, byref_int())

    def backup(self, model) -> str | None:
        path = try_call(model, "GetPathName") or ""
        if not path or path in self.backed_up:
            return self.backed_up.get(path)
        src = Path(path)
        if not src.is_file():
            return None
        dst_dir = CFG.output_dir / "backups"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"{src.stem}_{time.strftime('%Y%m%d_%H%M%S')}{src.suffix}"
        shutil.copy2(src, dst)
        self.backed_up[path] = str(dst)
        log.info("已备份 %s → %s", src, dst)
        return str(dst)

    def screenshot(self, view: str, width: int, height: int):
        model, ctx, t = self.active_doc()
        return self._snap(model, ctx, view, width, height)

    def rebuild(self, model):
        if try_call(model, "EditRebuild3") is None:
            try_call(model, "ForceRebuild3", False)

    def doc_result(self, model, ctx, extra: dict, preview: bool, t0: float):
        self.rebuild(model)
        try_call(model, "ViewZoomtofit2")
        res = {"success": True, "document": call(model, "GetTitle"),
               "type": DOC_KINDS.get(try_call(model, "GetType"), "其他"), **extra}
        if try_call(model, "GetType") != SW_DOC_DRW:
            res["model"] = self.summary(model, ctx)
        img = None
        if preview:
            try:
                data, fmt, path = self._snap(model, ctx, "isometric", *CFG.preview_size)
                img = (data, fmt)
                res["preview_file"] = path
            except Exception as e:  # noqa: BLE001
                res["preview_error"] = err_text(e)
        res["elapsed_ms"] = int((time.time() - t0) * 1000)
        return res, img
