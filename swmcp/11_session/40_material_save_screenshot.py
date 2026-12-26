# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 会话（连接、文档、保存、截图、尺寸……）】材料、保存导出、截图
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _SessionFiles:  # [模块化]
    """材料、保存导出、截图"""  # [模块化]

    # ---- material ----
    def set_material(self, model, name: str, database: str | None = None) -> dict:
        cfg = ""
        try:
            cfg = str(model.ConfigurationManager.ActiveConfiguration.Name)
        except Exception:
            pass
        dbs = [d for d in (database, "SOLIDWORKS Materials", "solidworks materials.sldmat", "") if d is not None]
        for db in dbs:
            try_call(model, "SetMaterialPropertyName2", cfg, db, name)
            try:
                mid = str(model.MaterialIdName or "")
            except Exception:
                mid = ""
            if name.lower() in mid.lower():
                mp = mass_props(model)
                return {"material": name, "database": db, "density_kg_m3": round(mp["density"], 2) if mp else None}
        raise SwError(f"材料库中没有 {name!r}", "MATERIAL_NOT_FOUND",
                      "换成本机材料库里的名称（中文版如“普通碳钢”“1060 合金”“6061 合金”“AISI 1045 钢，冷拔”）")

    # ---- save / export ----
    def out_path(self, filename: str, ext: str) -> Path:
        """[V3.12] 文件名、子文件夹\\文件名、完整路径都可以；只写文件名就存到 save_folder()。文件夹没有就新建。"""
        folder, stem = split_target(filename)
        base = resolve_folder(folder) if folder else save_folder()
        ensure_folder(base)
        target = base / (safe_name(stem) + ext)
        if len(str(target)) > 250:                           # Windows 和 SolidWorks 的路径上限是 260
            raise SwError(f"路径太长（{len(str(target))} 个字符）", "INVALID_PATH", "缩短文件夹或文件名，总长不超过 250")
        return target

    def _save_as(self, model, path: Path, as_copy: bool):
        before = path.stat().st_mtime if path.exists() else None
        opts = SW_SAVE_SILENT | (SW_SAVE_COPY if as_copy else 0)
        errs = []
        keep_old_copy(path)                                  # [V3.12]

        def fresh():
            return path.exists() and (before is None or path.stat().st_mtime > before)
        try:
            data = pdf_all_sheets(self.app, model, path)     # [V3.8] 多张图纸时导出全部
            call(model.Extension, "SaveAs", str(path), 0, opts, data if data is not None else nothing(), byref_int(), byref_int())
        except Exception as e:
            errs.append(err_text(e))
        if not fresh():
            try:
                call(model, "SaveAs3", str(path), 0, opts)
            except Exception as e:
                errs.append(err_text(e))
        if not fresh():
            raise SwError(f"保存失败：{path}", "SAVE_FAILED", "查看 SolidWorks 是否有弹窗、磁盘是否可写", attempts=errs)
        WRITTEN.add(os.path.normcase(str(path)))

    def save(self, model, ctx: PartCtx, filename: str, export: list, overwrite: bool) -> dict:
        SAVE["backups"].clear()
        main = self.out_path(filename, ".SLDPRT")
        targets = [main] + [self.out_path(filename, EXPORT_EXT[str(f).lower()]) for f in export]
        if not overwrite:
            exist = [str(t) for t in targets if t.exists()]
            if exist:
                raise SwError(f"文件已存在：{exist}", "FILE_EXISTS", "换文件名，或 overwrite=true")
        self._save_as(model, main, as_copy=False)
        files = [str(main)]
        for t in targets[1:]:
            self._save_as(model, t, as_copy=True)
            files.append(str(t))
        self.rekey(model, ctx)
        ctx.saved_path = str(main)
        recipe_path = main.with_suffix(".recipe.json")
        recipe_path.write_text(json.dumps(self.recipe_of(ctx), ensure_ascii=False, indent=2), encoding="utf-8")
        files.append(str(recipe_path))
        return {"success": True, "files": files, **({"replaced_backup": list(SAVE["backups"])} if SAVE["backups"] else {})}

    def export(self, model, ctx, fmt: str, filename: str | None, overwrite: bool) -> dict:
        ext = EXPORT_EXT.get(fmt.lower())
        if not ext:
            raise SwError(f"不支持的格式 {fmt}", "INVALID_RECIPE", f"可用 {sorted(set(EXPORT_EXT))}")
        is_drw = try_call(model, "GetType") == SW_DOC_DRW
        if fmt.lower() in DRAWING_FORMATS and not is_drw:
            raise SwError(f"{fmt.upper()} 需要工程图", "WRONG_DOC_TYPE", "先 create_drawing，再导出 PDF/DWG/DXF")
        if fmt.lower() in MODEL_FORMATS and is_drw:
            raise SwError(f"工程图不能导出 {fmt}", "WRONG_DOC_TYPE", "切换到零件或装配体再导出")
        path = self.out_path(filename or ctx.name, ext)
        if path.exists() and not overwrite:
            raise SwError(f"文件已存在：{path}", "FILE_EXISTS", "换文件名，或 overwrite=true")
        SAVE["backups"].clear()
        self._save_as(model, path, as_copy=True)
        return {"success": True, "file": str(path), **({"replaced_backup": list(SAVE["backups"])} if SAVE["backups"] else {})}

    @staticmethod
    def recipe_of(ctx: PartCtx) -> dict:
        return {"name": ctx.name, "material": getattr(ctx, "material", None), "ops": ctx.ops,
                "in_sync": ctx.in_sync, "generator": f"sw_mcp_server {__version__}"}

    # ---- screenshot ----
    def screenshot(self, view: str, width: int, height: int) -> tuple[bytes, str, str]:
        model, ctx = self.active_part()
        return self._snap(model, ctx, view, width, height)

    def _snap(self, model, ctx, view: str, width: int, height: int, aim=None) -> tuple[bytes, str, str]:
        vid = VIEWS.get(view.lower())
        if vid is None:
            raise SwError(f"未知视角 {view}", "INVALID_RECIPE", f"可用 {list(VIEWS)}")
        if try_call(model, "GetType") != SW_DOC_DRW:
            self.ensure_preview_quality(model)
            try_call(model, "ShowNamedView2", "", vid)
        if aim is not None:                                 # [V3.9] 对准某处或从某方向看
            aim(model)
        else:
            try_call(model, "ViewZoomtofit2")
        try_call(model, "GraphicsRedraw2")
        snap_dir = CFG.output_dir / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{safe_name(ctx.name)}_{view}_{time.strftime('%Y%m%d_%H%M%S')}"
        bmp = snap_dir / (stem + ".bmp")
        if try_call(model, "SaveBMP", str(bmp), int(width), int(height)) and bmp.exists():
            png = bmp_to_png(bmp.read_bytes())
            out = snap_dir / (stem + ".png")
            out.write_bytes(png)
            try:
                bmp.unlink()
            except Exception:
                pass
            return png, "png", str(out)
        jpg = snap_dir / (stem + ".jpg")
        self._save_as(model, jpg, as_copy=True)
        return jpg.read_bytes(), "jpeg", str(jpg)
