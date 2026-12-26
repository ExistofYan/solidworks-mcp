# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 会话（连接、文档、保存、截图、尺寸……）】连接 SolidWorks、文档管理
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# SolidWorks session (used only from the COM worker thread)
# --------------------------------------------------------------------------
class _SessionCore:  # [模块化]
    """初始化、连接、文档"""  # [模块化]

    def __init__(self):
        self.app = None
        self.parts: dict[str, PartCtx] = {}
        self.template_path: str | None = None
        self.facecount_ok: bool | None = None

    # ---- connect ----
    def connect(self, launch: bool = True):
        if self.app is not None:
            try:
                call(self.app, "RevisionNumber")
                return self.app
            except Exception:
                self.app = None
        if not HAVE_COM:
            raise SwError("当前环境没有 pywin32 或不是 Windows，无法连接 SolidWorks", "SW_CONNECT_FAILED",
                          "在装有 SolidWorks 的 Windows 上运行：pip install pywin32")
        try:
            app = win32com.client.GetActiveObject("SldWorks.Application")
        except Exception:
            if not launch:
                raise SwError("SolidWorks 未运行", "SW_CONNECT_FAILED", "调用 open_solidworks 启动")
            log.info("SolidWorks 未运行，正在启动……")
            try:
                app = win32com.client.Dispatch("SldWorks.Application")
            except Exception as e:
                raise SwError(f"无法启动 SolidWorks：{err_text(e)}", "SW_CONNECT_FAILED",
                              "确认 SolidWorks 已安装并激活，且本服务运行在已登录的桌面会话中（不能作为 Windows 服务）")
            deadline = time.time() + 180
            while time.time() < deadline:
                try:
                    if app.StartupProcessCompleted:
                        break
                except Exception:
                    break  # older versions lack this property
                time.sleep(1.0)
        app = fast_obj(app)                                 # [V3.7 提速] 之后拿到的所有对象都走快速调用
        for attr, val in (("Visible", True), ("UserControl", True)):
            try:
                setattr(app, attr, val)
            except Exception:
                pass
        self.app = app
        log.info("已连接 SolidWorks，版本 %s", try_call(app, "RevisionNumber"))
        return app

    @contextmanager
    def busy(self):
        """CommandInProgress=True speeds up batches of API calls."""
        try:
            self.app.CommandInProgress = True
        except Exception:
            pass
        try:
            yield
        finally:
            try:
                self.app.CommandInProgress = False
            except Exception:
                pass

    @contextmanager
    def fast_mode(self, model):
        """V2 speed-up: turn off graphics refresh and feature-tree refresh while modeling, restore afterwards."""
        restore = []
        if CFG.fast_mode:
            try:
                view = model.ActiveView
            except Exception:
                view = None
            fm = model.FeatureManager
            sm = getattr(model, "SketchManager", None)
            for obj, attr in ((view, "EnableGraphicsUpdate"), (fm, "EnableFeatureTree"),
                              (fm, "EnableFeatureTreeWindow"), (sm, "DisplayWhenAdded")):
                if obj is None:
                    continue
                try:
                    setattr(obj, attr, False)
                    restore.append((obj, attr))
                except Exception:
                    pass
        try:
            with self.busy():
                yield
        finally:
            for obj, attr in restore:
                try:
                    setattr(obj, attr, True)
                except Exception:
                    pass

    @staticmethod
    def _remember_default(app, kind: int, path: str):
        """If SolidWorks has no valid default template, write the one we found so a manual "New" no longer prompts."""
        pref = {1: 8, 2: 9, 3: 10}[kind]
        cur = try_call(app, "GetUserPreferenceStringValue", pref)
        if not cur or not Path(str(cur)).is_file():
            if try_call(app, "SetUserPreferenceStringValue", pref, path):
                log.info("已把默认%s模板设为 %s", {1: "零件", 2: "装配体", 3: "工程图"}[kind], path)

    def prewarm(self):
        """Run in the background at startup: launch/connect SolidWorks and resolve the template, so the first build doesn't wait."""
        t0 = time.time()
        app = self.connect(launch=True)
        self.find_template(app)
        for kind in (2, 3):
            try:
                self.find_template_kind(app, kind)
            except Exception:
                pass
        log.info("预热完成：SolidWorks 已就绪，模板 %s（%.1fs）", self.template_path, time.time() - t0)
        return True

    # ---- documents ----
    def find_template(self, app) -> str:
        if self.template_path and Path(self.template_path).is_file():
            return self.template_path
        cands = []
        if CFG.template:
            cands.append(CFG.template)
        cands.append(try_call(app, "GetDocumentTemplate", SW_DOC_PART, "", 0, 0.0, 0.0))
        cands.append(try_call(app, "GetUserPreferenceStringValue", SW_DEFAULT_TEMPLATE_PART))
        for c in cands:
            if c and Path(str(c)).is_file():
                self.template_path = str(c)
                self._remember_default(app, 1, self.template_path)
                return self.template_path
        roots = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "SOLIDWORKS"]
        for root in roots:
            hits = sorted(root.glob("SOLIDWORKS*/templates/*.prtdot"), reverse=True)
            if hits:
                self.template_path = str(hits[0])
                self._remember_default(app, 1, self.template_path)
                return self.template_path
        raise SwError("找不到零件模板 (.prtdot)", "TEMPLATE_NOT_FOUND",
                      "在 SolidWorks 选项→默认模板中设置零件模板，或启动参数加 --template 路径")

    def new_part(self, name: str | None = None):
        app = self.connect()
        tpl = self.find_template(app)
        model = call(app, "NewDocument", tpl, 0, 0.0, 0.0)
        if model is None:
            raise SwError("新建零件失败", "COM_ERROR", f"检查模板 {tpl} 是否可用")
        title = call(model, "GetTitle")
        ctx = PartCtx(title)
        if name:
            ctx.name = safe_name(name)
        self.parts[title] = ctx
        log.info("新建零件 %s（模板 %s）", title, tpl)
        return model, ctx

    def active_part(self):
        app = self.connect(launch=False)
        model = app.ActiveDoc
        if model is None or call(model, "GetType") != SW_DOC_PART:
            raise SwError("当前没有打开的零件", "NO_ACTIVE_PART", "先 build_part / create_standard_part / new_part")
        return model, self.ctx_for(model)

    def ctx_for(self, model) -> PartCtx:
        title = call(model, "GetTitle")
        if title not in self.parts:
            self.parts[title] = PartCtx(title, foreign=True)
        return self.parts[title]

    def rekey(self, model, ctx: PartCtx):
        new = call(model, "GetTitle")
        if new != ctx.title:
            self.parts.pop(ctx.title, None)
            ctx.title = new
            self.parts[new] = ctx

    def resolve_plane(self, model, ctx: PartCtx, name):
        if isinstance(name, str) and name in ctx.planes:
            return find_feature(model, ctx.planes[name])
        idx = _plane_index(str(name))
        if idx is None:
            raise SwError(f"未知基准面 {name!r}", "INVALID_RECIPE", "用 Front/Top/Right 或自建 plane 的 id")
        std = getattr(ctx, "std_names", None)               # [V3.7 提速] 三个默认基准面的名字记住，不再每次从头找
        if std:
            try:
                f = call(model, "FeatureByName", std[idx])
                if f is not None:
                    return f
            except Exception:
                pass
        planes = std_planes(model)
        ctx.std_names = [fname(p) for p in planes]
        return planes[idx]
