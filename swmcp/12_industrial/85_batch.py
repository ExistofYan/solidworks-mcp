# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】批量处理
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def batch_names(files) -> dict:
    """[V3.8 修正] 每个源文件的输出名。同名的零件和装配体、不同文件夹里的同名文件，以前会互相覆盖。"""
    groups: dict[str, list] = {}
    for f in dict.fromkeys(files):
        groups.setdefault(safe_name(Path(f).stem).lower(), []).append(f)
    out, used = {}, set()
    for same in groups.values():
        for f in same:
            p = Path(f)
            name = safe_name(p.stem)
            if len(same) > 1:
                kinds = [Path(x).suffix.lower() for x in same]
                name += "_" + p.suffix.lower().lstrip(".") if kinds.count(p.suffix.lower()) == 1 else f"_{safe_name(p.parent.name) or 'root'}_{p.suffix.lower().lstrip('.')}"
            base, k = name, 2
            while name.lower() in used:
                name, k = f"{base}_{k}", k + 1
            used.add(name.lower())
            out[f] = name
    return out


class _V3Batch:  # [模块化]
    """批量处理"""  # [模块化]

    # ---- F: batch ----
    def batch(self, files, action, formats, values, sheet, projection):
        app = self.connect()
        out_dir = save_folder() / f"batch_{time.strftime('%Y%m%d_%H%M%S')}"
        ensure_folder(out_dir)
        results, manifest = [], []
        stem_of = batch_names(files[:500])
        for f in files[:500]:
            t0 = time.time()
            p = Path(f)
            opened = []
            try:
                was_open = try_call(app, "GetOpenDocumentByName", str(p)) is not None
                model, ctx, t = self.open_doc(str(p), read_only=action == "package" and not was_open)
                if not was_open:
                    opened.append(call(model, "GetTitle"))
                outs = []
                if action == "export":
                    for fmt in formats or ["step"]:
                        fl = str(fmt).lower()
                        if fl not in MODEL_FORMATS:
                            raise SwError(f"批量导出只支持 {sorted(MODEL_FORMATS)}", "INVALID_RECIPE", "")
                        if t == SW_DOC_DRW:
                            raise SwError("工程图不能导出 3D 格式", "WRONG_DOC_TYPE", "")
                        target = out_dir / (stem_of[f] + EXPORT_EXT[fl])
                        self._save_as(model, target, as_copy=True)
                        outs.append(str(target))
                elif action == "drawing_pdf":
                    if t == SW_DOC_DRW:
                        drw = model
                    else:
                        drw, dctx, _ = self.make_drawing(model, ctx, t, sheet, projection, None, None, True)
                        opened.append(call(drw, "GetTitle"))
                    target = out_dir / (stem_of[f] + ".PDF")
                    self._save_as(drw, target, as_copy=True)
                    outs.append(str(target))
                elif action == "package":                    # [V3.8] 制造资料包
                    pk = self.package_one(model, ctx, t, p, out_dir / stem_of[f], stem_of[f], formats, sheet, projection, opened)
                    manifest.append(pk)
                    outs = [x["file"] for x in pk["files"]]
                    if pk["warnings"]:
                        results.append({"file": str(p), "success": True, "outputs": outs, "warnings": pk["warnings"], "ms": int((time.time() - t0) * 1000)})
                        continue
                elif action == "set_properties":
                    if not isinstance(values, dict) or not values:
                        raise SwError("set_properties 需要 values", "INVALID_RECIPE", "")
                    bk = self.backup(model)
                    self.props_set(model, values)
                    before = p.stat().st_mtime
                    r = try_call(model, "Save3", 1, byref_int(), byref_int())
                    if not (p.stat().st_mtime > before or r):
                        raise SwError("保存失败", "SAVE_FAILED", "")
                    outs.append(f"已写入并保存（备份 {bk}）")
                else:
                    raise SwError(f"未知 action {action}", "INVALID_RECIPE", "export / drawing_pdf / set_properties / package")
                results.append({"file": str(p), "success": True, "outputs": outs,
                                "ms": int((time.time() - t0) * 1000)})
            except SwError as e:
                results.append({"file": str(p), "success": False, "code": e.code, "error": str(e)})
            except Exception as e:  # noqa: BLE001
                results.append({"file": str(p), "success": False, "code": "COM_ERROR", "error": err_text(e)})
            finally:
                for title in reversed(opened):
                    try_call(app, "CloseDoc", title)
                    self.parts.pop(title, None)
        ok = sum(1 for r in results if r["success"])
        if action == "package" and manifest:
            (out_dir / "manifest.json").write_text(json.dumps(_jsonable({
                "generator": f"sw_mcp_server {__version__}", "created": time.strftime("%Y-%m-%d %H:%M:%S"), "parts": manifest,
                "failed": [r for r in results if not r["success"]]}), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"success": ok == len(results), "total": len(results), "succeeded": ok,
                "failed": len(results) - ok, "output_dir": str(out_dir), "results": results}
