# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】自定义属性
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Properties:  # [模块化]
    """自定义属性"""  # [模块化]

    # ---- custom properties ----
    @staticmethod
    def _cpm(model, config: str = ""):
        return prop_get(model.Extension, "CustomPropertyManager", config or "")

    @staticmethod
    def _cp_get(cpm, name: str):
        if HAVE_COM:
            for meth, nb in (("Get6", 2), ("Get5", 1), ("Get4", 0)):
                try:
                    outs = [byref_str(), byref_str()] + [byref_bool() for _ in range(nb)]
                    call(cpm, meth, name, False, *outs)
                    return outs[1].value or outs[0].value
                except Exception:
                    continue
            return try_call(cpm, "Get", name)
        return call(cpm, "Get", name)

    def props_get(self, model, config=""):
        cpm = self._cpm(model, config)
        names = list(try_call(cpm, "GetNames") or [])
        return {n: self._cp_get(cpm, n) for n in names}

    def props_set(self, model, values: dict, config=""):
        cpm = self._cpm(model, config)
        for k, v in values.items():
            r = try_call(cpm, "Add3", str(k), 30, str(v), 2)
            if r is None:
                r = try_call(cpm, "Set2", str(k), str(v))
            if r is None:
                r = try_call(cpm, "Set", str(k), str(v))
            if r is None:
                raise SwError(f"写入属性 {k} 失败", "FEATURE_FAILED", "")

    def properties(self, action: str, values, config: str, path):
        if path:
            model, ctx, t = self.open_doc(path)
        else:
            model, ctx, t = self.active_doc()
        if action == "set":
            if not isinstance(values, dict) or not values:
                raise SwError("values 必须是 {属性名: 值}", "INVALID_RECIPE", "")
            self.backup(model)
            self.props_set(model, values, config)
        elif action == "delete":                             # [V3.8]
            names = list(values) if isinstance(values, (list, dict)) else [values] if isinstance(values, str) and values else []
            have = self.props_get(model, config)
            miss = [n for n in names if n not in have]
            if not names or miss:
                raise SwError(f"没有这些属性：{miss}" if miss else "delete 需要 values：要删的属性名数组", "INVALID_RECIPE", f"现有 {list(have)[:60]}")
            self.backup(model)
            codes = {n: try_call(self._cpm(model, config), "Delete2", str(n)) for n in names}
            left = [n for n in names if n in self.props_get(model, config)]
            if left:
                raise SwError(f"这些属性没有删掉：{left}", "FEATURE_FAILED", "可能链接到父零件或被设计表控制" if any(codes[n] == 2 for n in left) else "")
        elif action != "get":
            raise SwError(f"未知 action {action}", "INVALID_RECIPE", "get/set/delete")
        return {"success": True, "document": call(model, "GetTitle"), "configuration": config or "(文件)",
                "properties": self.props_get(model, config),
                "note": "已写入内存，需 save_document 才会存盘" if action != "get" else None}

    def save_document(self, as_copy_name, overwrite_original: bool):
        model, ctx, t = self.active_doc()
        if overwrite_original:
            path = try_call(model, "GetPathName") or ""
            if not path:
                raise SwError("新文档没有原始路径", "INVALID_RECIPE", "用 as_copy_name 另存到输出目录")
            bk = self.backup(model)
            before = Path(path).stat().st_mtime
            r = try_call(model, "Save3", 1, byref_int(), byref_int())
            if not (Path(path).stat().st_mtime > before or r):
                raise SwError(f"保存失败：{path}", "SAVE_FAILED", "查看 SolidWorks 是否有弹窗或文件只读")
            return {"success": True, "file": path, "backup": bk}
        name = as_copy_name or ctx.name
        target = self.out_path(name, EXT_OF[t])
        if target.exists():
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名")
        self._save_as(model, target, as_copy=True)
        return {"success": True, "file": str(target)}
