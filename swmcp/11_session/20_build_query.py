# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 会话（连接、文档、保存、截图、尺寸……）】建模入口、模型查询
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _SessionBuild:  # [模块化]
    """建模入口、模型查询"""  # [模块化]

    # ---- build ----
    def drop_failed(self, title):
        """关掉上一次没建成的零件。只关本服务自己新建、从没保存过、失败之后也没人动过的那一个。"""
        ctx, mark = self.parts.get(title), getattr(self, "failed_mark", None)
        if ctx is None or ctx.foreign or ctx.saved_path or not mark or mark[0] != title or len(ctx.ops) != mark[1]:
            return
        model = next((d for d in (try_call(self.app, "GetDocuments") or ()) if try_call(d, "GetTitle") == title), None)
        if model is not None and feature_count(model) == mark[2]:
            try_call(self.app, "CloseDoc", title)
            self.parts.pop(title, None)

    def check_save_targets(self, ops) -> None:
        """[V3.11] 要存的文件已经存在时，开工前就说，不要等整个零件建完才失败。"""
        for o in ops:
            if o["op"] == "save" and not o.get("overwrite"):
                ts = [self.out_path(o["filename"], ".SLDPRT")] + [self.out_path(o["filename"], EXPORT_EXT[str(f).lower()]) for f in o.get("export") or []]
                exist = [str(t) for t in ts if t.exists()]
                if exist:
                    raise SwError(f"文件已存在：{exist}", "FILE_EXISTS", "换文件名；要覆盖自己刚建的文件，在 patch 同层写 \"overwrite\":true。用户原来的文件要先问用户", step=str(o.get("id") or "save"))

    def build(self, rec: dict, ops: list[dict], on_error: str, preview: bool = True):
        t0 = time.time()
        self.check_save_targets(ops)
        self.connect()
        model, ctx = self.new_part(rec.get("name"))
        b = Builder(self, model, ctx, [f"新建零件 {ctx.title}"])
        b.guard = True                                       # [V3.10] 每个孔打完实测孔壁
        b.warnings += getattr(ops, "notes", [])
        try:
            with self.fast_mode(model):
                steps = b.run(ops)
        except SwError as e:
            e.extra["document"] = ctx.title
            self.failed_mark = (ctx.title, len(ctx.ops), feature_count(model))
            if on_error == "close":
                try_call(self.app, "CloseDoc", ctx.title)
                self.parts.pop(ctx.title, None)
                e.extra["closed"] = True
            raise
        return self._result(model, ctx, b, steps, t0, preview)

    def apply(self, ops_raw, dry_run: bool, preview: bool = True, on_error: str = "keep"):
        t0 = time.time()
        model, ctx = self.active_part()
        ops = normalize_ops(ops_raw, ctx.sketches.keys(), set(ctx.planes), ctx.ids, history=ctx.ops, known=ctx.in_sync and not ctx.foreign)
        if dry_run:
            return {"success": True, "dry_run": True, "expanded_ops": ops}, None
        froze = freeze_note(self.app, model)                 # [V3.8] 冻结栏开着时，被冻结的特征改不动
        ck = self.rollback_checkpoint(model, ctx) if on_error == "rollback" else None
        b = Builder(self, model, ctx, [])
        b.guard = True
        b.warnings += ops.notes
        if froze:
            b.warnings.append(froze)
        try:
            with self.fast_mode(model):
                steps = b.run(ops)
        except SwError as e:
            e.extra["document"] = ctx.title
            if froze:
                e.extra["freeze_bar"] = froze
            if ck:
                e.extra["rollback"] = self.rollback_to(model, ctx, ck)
            raise
        if ck and ck["file"]:
            try:
                Path(ck["file"]).unlink()
            except OSError:
                pass
        return self._result(model, ctx, b, steps, t0, preview)

    def _result(self, model, ctx, b: Builder, steps, t0, preview):
        t_build = time.time()
        self.finish_view(model, view=not preview)            # 要截图时，转等轴测和缩放留给截图做一次就够
        res = {"success": True, "document": ctx.title, "steps": steps, "model": self.summary(model, ctx),
               "saved": b.saved, "warnings": b.warnings, "logs": b.logs,
               "timing_ms": {"modeling": int((t_build - t0) * 1000), "steps": b.timing}}
        if getattr(b, "changes", None):                      # [V3.13] edit_feature、edit_hole 实际改了什么（改前、改后都从模型读）
            res["changes"] = b.changes
        img = None
        if preview:
            t1 = time.time()
            try:
                data, fmt, path = self._snap(model, ctx, "isometric", *CFG.preview_size)
                img = (data, fmt)
                res["preview_file"] = path
            except Exception as e:  # noqa: BLE001
                res["preview_error"] = err_text(e)
            res["timing_ms"]["preview"] = int((time.time() - t1) * 1000)
        res["timing_ms"]["total"] = int((time.time() - t0) * 1000)
        return res, img

    def finish_view(self, model, view=True):
        if try_call(model, "EditRebuild3") is None:
            try_call(model, "ForceRebuild3", False)
        if not view:
            return
        try_call(model, "ShowNamedView2", "", VIEWS["isometric"])
        try_call(model, "ViewZoomtofit2")

    # ---- query ----
    def summary(self, model, ctx: PartCtx | None = None) -> dict:
        box = part_box(model) or floats(try_call(model, "GetBox", 0))
        mp = mass_props(model)
        feats, errs = [], []
        for f in user_features(model):
            feats.append({"name": fname(f), "type": call(f, "GetTypeName2")})
            code = try_call(f, "GetErrorCode")
            if isinstance(code, int) and not isinstance(code, bool) and code not in (0, -1):
                errs.append({"feature": fname(f), "error_code": code})
        d = {"features": feats[:200], "feature_count": len(feats)}
        if errs:
            d["feature_errors"] = errs
        nb = len(try_call(model, "GetBodies2", 0, False) or ())
        if nb > 1:                                           # [V3.15] 一个零件里有几块实体
            d["solid_bodies"] = nb
        if box:
            d["box_mm"] = [round(v / MM, 4) for v in box]
            d["size_mm"] = {"X": round((box[3] - box[0]) / MM, 4), "Y": round((box[4] - box[1]) / MM, 4),
                            "Z": round((box[5] - box[2]) / MM, 4)}
        if mp:
            d["volume_mm3"] = round(mp["volume"] / MM ** 3, 3)
            d["surface_area_mm2"] = round(mp["area"] / MM ** 2, 3)
            d["mass_kg"] = None if mp.get("mass_invalid") else round(mp["mass"], 6)
            if mp.get("mass_invalid"):
                d["mass_problem"] = mp["mass_invalid"]
            d["center_of_mass_mm"] = [round(v / MM, 4) for v in (mp["com"] or [])]
            if mp["density"]:
                d["density_kg_m3"] = round(mp["density"], 2)
        mat = None
        try:
            mat = str(model.MaterialIdName or "")
        except Exception:
            pass
        d["material"] = (mat.split("|")[1] if mat and "|" in mat else mat) or "未设置（默认密度 1000 kg/m³）"
        ww = try_call(model.Extension, "GetWhatsWrongCount")
        if ww is not None:
            d["errors_and_warnings"] = int(ww)
        return d

    def query_geometry(self, kind: str, selector, limit: int) -> dict:
        model, _ = self.active_part()
        if kind == "faces":
            recs = face_records(model)
            sel = resolve_faces(model, selector, recs) if selector else recs
            items = [face_public(r) for r in sel]
        elif kind == "edges":
            recs = edge_records(model)
            sel = _filter_edges(model, selector, recs) if selector else recs
            items = [edge_public(r) for r in sel]
        else:
            raise SwError("kind 应为 faces 或 edges", "INVALID_RECIPE")
        return {"success": True, "kind": kind, "total": len(items), "items": items[:max(1, limit)],
                "truncated": len(items) > limit}
