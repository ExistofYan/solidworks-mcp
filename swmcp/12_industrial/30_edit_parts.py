# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】改已有零件：尺寸、方程式、配置、压缩
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Edit:  # [模块化]
    """改已有零件"""  # [模块化]

    # ---- B: edit existing parts ----
    def open_document(self, path: str, preview: bool, read_only=False, configuration=None, lightweight=False):
        t0 = time.time()
        model, ctx, t = self.open_doc(path, bool(read_only), configuration or "", bool(lightweight))
        extra = {"path": str(path)}
        if Path(str(path)).suffix.lower() in IMPORT_EXT:     # [V3.8]
            extra.update(ctx.import_info)
        else:
            extra["read_only"] = bool(try_call(model, "IsOpenedReadOnly", default=False))
            if read_only and not extra["read_only"]:
                extra["warnings"] = ["文件之前已经以可编辑方式打开，这次没有变成只读"]
            if t != SW_DOC_DRW:
                extra["configuration"] = self.active_configuration(model) or None
        fz = freeze_note(self.app, model)
        if fz:
            extra.setdefault("warnings", []).append(fz)
        if t == SW_DOC_ASM:
            extra["components"] = self._components(model, top=True)[:100]
        if t in (1, 2):
            extra["dimension_count"] = len(model_dims(model))
        return self.doc_result(model, ctx, extra, preview, t0)

    def all_dims(self, model, t):
        return drawing_dims(model) if t == SW_DOC_DRW else model_dims(model)

    def find_dimensions(self, flt: dict) -> dict:
        model, ctx, t = self.active_doc()
        dims = self.all_dims(model, t)
        sel = filter_dims(dims, flt.get("value"), flt.get("kind"), flt.get("feature"), flt.get("name_contains"),
                          float(flt.get("tolerance", 0.01)))
        return {"success": True, "document": ctx.title, "total": len(dims), "matched": len(sel),
                "dimensions": [dim_public(d) for d in sel[:200]]}

    def _resolve_change(self, dims, ch: dict):
        if not isinstance(ch, dict) or "value" not in ch or not _num(ch["value"]):
            raise SwError(f"修改项格式错误：{ch}", "INVALID_RECIPE", "每项需要 value，以及 name 或 match")
        if ch.get("name"):
            n = str(ch["name"]).lower()
            hits = [d for d in dims if d["name"].lower() == n] or [d for d in dims if d["name"].lower().startswith(n + "@")]
        elif isinstance(ch.get("match"), dict):
            m = ch["match"]
            hits = filter_dims(dims, m.get("value"), m.get("kind"), m.get("feature"), m.get("name_contains"),
                               float(m.get("tolerance", 0.01)))
        else:
            raise SwError(f"修改项需要 name 或 match：{ch}", "INVALID_RECIPE", "")
        if not hits:
            raise SwError(f"找不到尺寸：{ch}", "DIMENSION_NOT_FOUND", "先用 find_dimensions 查看可用尺寸",
                          candidates=[dim_public(d) for d in dims[:60]])
        if len(hits) > 1 and not ch.get("all"):
            raise SwError(f"匹配到 {len(hits)} 个尺寸，无法确定改哪个：{ch}", "AMBIGUOUS_DIMENSION",
                          "用 name 精确指定，或加 feature 缩小范围；确实要全改时加 \"all\": true",
                          candidates=[dim_public(d) for d in hits[:30]])
        return hits

    def set_dimensions(self, changes: list, preview: bool):
        t0 = time.time()
        model, ctx, t = self.active_doc((1, 2))
        dims = model_dims(model)
        plan = []
        for ch in changes:
            cfgs = self._change_configs(model, ch)
            for d in self._resolve_change(dims, ch):
                plan.append((d, float(ch["value"]), cfgs))
        bk = self.backup(model)
        errs0 = {fname(f) for f in user_features(model) if _feature_error(f)[0]}
        old = [self._dim_values(d, c) for d, _, c in plan]
        codes = [write_dimension(d["_dim"], v * (DEG if d["kind"] == "angle" else MM), c) for d, v, c in plan]
        self.rebuild(model)
        done, bad = [], []
        for (d, v, c), o, code in zip(plan, old, codes):     # [V3.8 修正] 重建后读回真实值再下结论
            now = self._dim_values(d, c)
            row = {"name": d["name"], "kind": d["kind"], "old": o[0] if c is None else dict(zip(c, o)),
                   "new": now[0] if c is None else dict(zip(c, now)), "unit": d["unit"]}
            if c is not None:
                row["configurations"] = c
            if any(abs(n - v) > max(1e-6, abs(v) * 1e-9) for n in now):
                row.update(requested=v, reason=SET_VALUE_REASON.get(code) or dim_refusal(d["_dim"]))
                bad.append(row)
            done.append(row)
        if bad:                                              # 有一个没改成就整批退回，不留下改了一半的模型
            for (d, _, c), o in zip(plan, old):
                k = DEG if d["kind"] == "angle" else MM
                for n, val in ([(None, o[0])] if c is None else list(zip(c, o))):
                    write_dimension(d["_dim"], val * k, None if n is None else [n])
            self.rebuild(model)
            back = all(abs(a - b) <= max(1e-6, abs(b) * 1e-9) for (d, _, c), o in zip(plan, old) for a, b in zip(self._dim_values(d, c), o))
            raise SwError(f"{len(bad)} 个尺寸没有改成：" + "；".join(f"{r['name']} 要求 {r['requested']:g}，实际 {r['new']}" for r in bad[:5]),
                          "DIMENSION_NOT_CHANGED", bad[0]["reason"], failed=bad, rolled_back=back, backup=bk)
        ctx.in_sync = False
        extra = {"changed": done, "backup": bk}
        errs = [fname(f) for f in user_features(model) if _feature_error(f)[0] and fname(f) not in errs0]
        if errs:
            extra["warnings"] = [f"尺寸已改，但这些特征因此报错：{errs[:20]}。用 document_tools(action='diagnose') 查看，或把尺寸改回 old"]
        return self.doc_result(model, ctx, extra, preview, t0)

    def _change_configs(self, model, ch):
        """[V3.8] configurations：不写 = 按 SolidWorks 默认；"all" 或配置名列表 = 只改这些配置。"""
        c = ch.get("configurations")
        if c is None:
            return None
        names = [str(n) for n in (try_call(model, "GetConfigurationNames") or ())]
        if c == "all":
            return names
        c = [c] if isinstance(c, str) else c
        if not isinstance(c, list) or not c or not all(isinstance(x, str) for x in c):
            raise SwError(f"configurations 应为配置名列表或 \"all\"：{c}", "INVALID_RECIPE", "")
        miss = [x for x in c if x not in names]
        if miss:
            raise SwError(f"没有配置 {miss}", "DIMENSION_NOT_FOUND", f"现有 {names[:40]}")
        return c

    @staticmethod
    def _dim_values(d, configs) -> list[float]:
        k = DEG if d["kind"] == "angle" else MM
        if configs is None:
            return [round(float(d["_dim"].SystemValue) / k, 6)]
        v = try_call(d["_dim"], "GetSystemValue3", 3, arr_bstr(configs))
        v = floats(v) if isinstance(v, (list, tuple)) else None
        if not v or len(v) != len(configs):
            v = [float(call(d["_dim"], "GetSystemValue2", c)) for c in configs]
        return [round(x / k, 6) for x in v]

    def equations(self, action: str, name, expression, index):
        model, ctx, t = self.active_doc((1, 2))
        mgr = call(model, "GetEquationMgr")

        def listing():
            n = int(try_call(mgr, "GetCount", default=0) or 0)
            out = []
            for i in range(n):
                eq = str(prop_get(mgr, "Equation", i))
                val = None
                try:
                    val = float(prop_get(mgr, "Value", i))
                except Exception:
                    pass
                out.append({"index": i, "equation": eq, "value": val,
                            "global_variable": eq.strip().startswith('"') and "@" not in eq.split("=")[0]})
            return out
        if action == "list":
            return {"success": True, "equations": listing()}
        if action in ("set", "delete") and index is None:
            if not name:
                raise SwError("需要 name 或 index", "INVALID_RECIPE", "")
            for e in listing():
                lhs = e["equation"].split("=")[0].strip().strip('"')
                if lhs.lower() == str(name).strip('"').lower():
                    index = e["index"]
                    break
            if index is None:
                raise SwError(f"找不到方程式/全局变量 {name}", "DIMENSION_NOT_FOUND", "先 equations(action='list')")
        self.backup(model)
        if action == "delete":
            call(mgr, "Delete", int(index))
        else:
            if expression is None:
                raise SwError("需要 expression", "INVALID_RECIPE", "如 300、\"L\"*2 或完整方程式")
            expr = str(expression)
            if "=" not in expr:
                if not name:
                    raise SwError("expression 不含 = 时需要 name", "INVALID_RECIPE", "")
                expr = f'"{str(name).strip(chr(34))}" = {expr}'
            if action not in ("set", "add"):
                raise SwError(f"未知 action {action}", "INVALID_RECIPE", "list/add/set/delete")
            flat = lambda s: re.sub(r"\s+", "", str(s)).lower()
            old = listing()
            before = old[int(index)]["equation"] if action == "set" and int(index) < len(old) else None
            if action == "set" and before is None:
                raise SwError(f"没有序号 {index} 的方程式", "DIMENSION_NOT_FOUND", "先 equations(action='list')")

            def add_at(pos, text):
                r = try_call(mgr, "Add2", pos, text, True)
                if not isinstance(r, int) or r < 0:
                    r = try_call(mgr, "Add3", pos, text, True, 2, nothing())
                return isinstance(r, int) and r >= 0

            # [V3.8 修正] 以前返回 -1（被拒绝）也当成功，而且“修改”是先删旧式子再加新式子，新式子不行时旧式子就没了
            ok = True
            if action == "add":
                ok = add_at(-1, expr)
            else:
                r = try_call(mgr, "SetEquationAndConfigurationOption", int(index), expr, 2, nothing())   # 原地改，不删旧的
                if not isinstance(r, int) or r < 0:
                    call(mgr, "Delete", int(index))
                    ok = add_at(int(index), expr)
            now = [e["equation"] for e in listing()]
            ok = ok and any(flat(e) == flat(expr) for e in now)
            if not ok:
                if before is not None and not any(flat(e) == flat(before) for e in now):
                    if flat(expr) in [flat(e) for e in now] or len(now) >= len(old):
                        call(mgr, "Delete", int(index))
                    add_at(int(index), before)
                kept = [e["equation"] for e in listing()]
                try_call(mgr, "EvaluateAll")
                self.rebuild(model)
                raise SwError(f"SolidWorks 不接受这个方程式：{expr}", "FEATURE_FAILED", "检查变量名和尺寸名是否存在、引号是否成对",
                              original_kept=before is None or any(flat(e) == flat(before) for e in kept), equations=kept)
        try_call(mgr, "EvaluateAll")
        self.rebuild(model)
        ctx.in_sync = False
        return {"success": True, "equations": listing(), "model": self.summary(model, ctx)}

    @staticmethod
    def active_configuration(model) -> str:
        try:
            return str(model.ConfigurationManager.ActiveConfiguration.Name)
        except Exception:
            return ""

    def show_configuration(self, model, name: str) -> None:
        """[V3.8 修正] 切换后读回当前配置名。ShowConfiguration2 有时返回成功但其实没有切换。"""
        names = [str(n) for n in (try_call(model, "GetConfigurationNames") or ())]
        if name not in names:
            raise SwError(f"没有配置 {name}", "DIMENSION_NOT_FOUND", f"现有 {names[:40]}")
        try_call(model, "ShowConfiguration2", name)
        now = self.active_configuration(model)
        if now != name:
            raise SwError(f"切换到配置 {name} 失败，当前仍是 {now or '（读不到）'}", "FEATURE_FAILED", "查看 SolidWorks 是否有对话框，或该配置能否手动打开")

    def configurations(self, action: str, name):
        model, ctx, t = self.active_doc((1, 2))

        def state():
            names = list(try_call(model, "GetConfigurationNames") or [])
            act = None
            try:
                act = str(model.ConfigurationManager.ActiveConfiguration.Name)
            except Exception:
                pass
            return {"configurations": names, "active": act}
        if action == "list":
            return {"success": True, **state()}
        if not name:
            raise SwError("需要 name", "INVALID_RECIPE", "")
        if action == "add":
            self.backup(model)
            r = try_call(model.ConfigurationManager, "AddConfiguration2", name, "", "", 0, "", "", True)
            if r is None:
                r = try_call(model, "AddConfiguration3", name, "", "", 0)
            if not r:
                raise SwError(f"新建配置 {name} 失败", "FEATURE_FAILED", "名称可能已存在")
        elif action == "activate":
            self.show_configuration(model, name)
        elif action == "delete":                            # [V3.6]
            st = state()
            if name not in st["configurations"]:
                raise SwError(f"没有配置 {name}", "DIMENSION_NOT_FOUND", f"现有 {st['configurations']}")
            if name == st["active"]:
                raise SwError(f"{name} 是当前配置，不能删", "INVALID_RECIPE", "先 activate 另一个配置")
            self.backup(model)
            try_call(model, "DeleteConfiguration2", name)
            if name in state()["configurations"]:
                raise SwError(f"删除配置 {name} 失败", "FEATURE_FAILED", "可能有派生配置或被其他文件使用")
        else:
            raise SwError(f"未知 action {action}", "INVALID_RECIPE", "list/add/activate/delete")
        self.rebuild(model)
        return {"success": True, **state()}

    def suppress_features(self, names, ftype, suppress: bool):
        model, ctx, t = self.active_doc((1, 2))
        targets = []
        for f in user_features(model):
            n, ty = fname(f), call(f, "GetTypeName2")
            if (names and (n in names or ctx.features.get(n) in names or any(ctx.features.get(x) == n for x in names))) \
                    or (ftype and ty.lower() == str(ftype).lower()):
                targets.append(f)
        if names:
            for x in names:
                mapped = ctx.features.get(x, x)
                if not any(fname(f) in (x, mapped) for f in targets):
                    raise SwError(f"找不到特征 {x}", "DIMENSION_NOT_FOUND", "用 get_model_info 查看特征名")
        if not targets:
            raise SwError("没有匹配的特征", "DIMENSION_NOT_FOUND", "按名称（names）或类型（type，如 Fillet、Chamfer）指定")
        self.backup(model)
        done = []
        for f in targets:
            ok = try_call(f, "SetSuppression2", 0 if suppress else 1, 2, nothing())
            if not ok:
                model.ClearSelection2(True)
                call(f, "Select2", False, 0)
                ok = try_call(model, "EditSuppress2" if suppress else "EditUnsuppress2")
            done.append({"feature": fname(f), "ok": bool(ok)})
        self.rebuild(model)
        ctx.in_sync = False
        return {"success": all(d["ok"] for d in done), "results": done, "model": self.summary(model, ctx)}
