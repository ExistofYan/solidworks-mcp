# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 会话（连接、文档、保存、截图、尺寸……）】尺寸、撤销删除、重启
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
SET_VALUE_REASON = {1: "SolidWorks 拒绝了这个值", 2: "这个值无效", 3: "这是从动尺寸，由别的尺寸决定", 4: "模型没有载入", 5: "所在特征被冻结"}


def write_dimension(dim, value_si: float, configs=None) -> int | None:
    """[V3.8] 写尺寸（系统单位）。configs：None 按 SolidWorks 默认（与以前相同），"all" 全部配置，或配置名列表。返回状态码，0 为成功。"""
    if configs is None:
        try:
            dim.SystemValue = value_si
            return None
        except Exception:
            configs = "all"
    if configs == "all":
        return call(dim, "SetSystemValue3", value_si, 2, nothing())
    return call(dim, "SetSystemValue3", value_si, 3, arr_bstr(configs))


def dim_refusal(dim) -> str:
    """尺寸改不动时，尽量说明原因。"""
    try:
        if int(dim.DrivenState) == 1:
            return "这是从动尺寸，由别的尺寸或几何决定，改驱动它的那个尺寸"
    except Exception:
        pass
    try:
        if bool(dim.ReadOnly):
            return "这个尺寸是只读的（可能由方程式、设计表控制，或特征被冻结）"
    except Exception:
        pass
    return "可能由方程式或设计表控制，用 equations(action='list') 查看"


class _SessionEdit:  # [模块化]
    """尺寸、撤销删除、重启"""  # [模块化]

    # ---- dimensions ----
    def list_dimensions(self) -> dict:
        model, _ = self.active_part()
        out = []
        for f in user_features(model):
            d = try_call(f, "GetFirstDisplayDimension")
            guard = 0
            while d is not None and guard < 500:
                guard += 1
                dim = try_call(d, "GetDimension2", 0) or try_call(d, "GetDimension")
                if dim is not None:
                    try:
                        val = float(dim.SystemValue)
                        angular = try_call(d, "GetType") == 3
                        out.append({"name": str(dim.FullName), "feature": fname(f),
                                    "value": round(val / (DEG if angular else MM), 6),
                                    "unit": "deg" if angular else "mm"})
                    except Exception:
                        pass
                d = try_call(f, "GetNextDisplayDimension", d)
        return {"success": True, "dimensions": out}

    def set_dimension(self, name: str, value: float, unit: str) -> dict:
        model, ctx = self.active_part()
        p = try_call(model, "Parameter", name)
        if p is None:
            raise SwError(f"找不到尺寸 {name!r}", "INVALID_RECIPE", "先用 list_dimensions 获取准确的尺寸全名")
        k = DEG if unit == "deg" else MM
        old = float(p.SystemValue) / k
        write_dimension(p, value * k)
        call(model, "ForceRebuild3", False)
        p = try_call(model, "Parameter", name) or p
        real = float(p.SystemValue) / k                      # [V3.8 修正] 重建后读回真实值，以前直接返回请求值
        if abs(real - value) > max(1e-6, abs(value) * 1e-9):
            raise SwError(f"尺寸 {name} 没有改成 {value:g}，现在是 {round(real, 6):g}", "DIMENSION_NOT_CHANGED", dim_refusal(p),
                          name=name, old=round(old, 6), requested=value, actual=round(real, 6), unit=unit)
        ctx.in_sync = False
        return {"success": True, "name": name, "old": round(old, 6), "new": round(real, 6), "unit": unit,
                "model": self.summary(model, ctx),
                "note": "配方与模型已不同步；若之后要改配方重建，请把此修改也写进配方"}

    # ---- undo / delete ----
    def undo(self, steps: int) -> dict:
        model, ctx, t = self.active_doc()                    # [V3.8] 装配体、工程图也能撤销
        before = feature_count(model)
        call(model, "EditUndo2", int(steps))
        after = feature_count(model)
        ctx.__dict__.pop("threaded", None)       # 哪些孔攻过丝要重新认
        ctx.in_sync = False
        res = {"success": True, "document": ctx.title, "type": DOC_KINDS.get(t), "requested_steps": int(steps),
               "features_before": before, "features_after": after}
        if before == after:
            res["note"] = "特征数量没变：撤销的可能是改尺寸、外观这类操作，也可能没有可撤销的内容，请核对"
        if t == SW_DOC_ASM and try_call(model, "GetExplodedViewNames"):
            res["explode_note"] = "撤销管不到爆炸图；要去掉用 assembly_edit 的 delete_explode，要重做用 explode 加 replace=true"   # [V3.14]
        if t != SW_DOC_DRW:
            res["model"] = self.summary(model, ctx)
        return res

    def delete_feature(self, name: str, children: bool = False) -> dict:
        model, ctx, t = self.active_doc((1, 2))
        f = find_feature(model, ctx.features.get(name, name))
        real = fname(f)
        own = {fname(s) for s in sub_features(f)}
        deps = [n for n in feature_children(f) if n not in own and n != real]
        if deps and not children:                            # [V3.8 修正] 以前会不提示就把依赖它的特征一起删掉
            raise SwError(f"有 {len(deps)} 个特征依赖 {real}：{deps[:20]}", "HAS_DEPENDENTS",
                          "确认要一起删就加 children=true；只想暂时去掉可以用 suppress_features", dependents=deps[:100])
        before = {fname(x) for x in iter_features(model)}
        self.backup(model)
        delete_feature_obj(model, f, absorbed=True, children=children)
        now = {fname(x) for x in iter_features(model)}
        if real in now:
            raise SwError(f"特征 {real} 没有删掉", "FEATURE_FAILED", "它可能被锁定或属于别的特征，用 document_tools(action='diagnose') 查看")
        self.rebuild(model)
        ctx.__dict__.pop("threaded", None)
        ctx.in_sync = False
        return {"success": True, "deleted": sorted(before - now), "model": self.summary(model, ctx)}

    # ---- documents / restart ----
    def list_documents(self) -> dict:
        app = self.connect(launch=False)
        docs = try_call(app, "GetDocuments") or ()
        kinds = {1: "part", 2: "assembly", 3: "drawing"}
        out = [{"title": try_call(d, "GetTitle"), "path": try_call(d, "GetPathName"),
                "type": kinds.get(try_call(d, "GetType"), "other")} for d in docs]
        act = app.ActiveDoc
        return {"success": True, "documents": out, "active": try_call(act, "GetTitle") if act else None}

    def close_document(self, title: str | None, save: bool, discard: bool = False) -> dict:
        app = self.connect(launch=False)
        if title:
            model = None
            for d in (try_call(app, "GetDocuments") or ()):
                if try_call(d, "GetTitle") == title:
                    model = d
            if model is None:
                raise SwError(f"没有打开的文档 {title!r}", "NO_ACTIVE_PART", "用 list_documents 查看")
        else:
            model, _, _ = self.active_doc()                  # [V3.8] 不写 title 时，装配体、工程图也能关
        ctx = self.ctx_for(model)
        kind = try_call(model, "GetType")
        saved = None
        if save:
            if kind == SW_DOC_PART:
                saved = self.save_before_close(model, ctx)
            else:                                            # 输出目录里的文件存回原处；别处的原文件不动，另存一份到输出目录
                self.activate(model)
                path = Path(str(try_call(model, "GetPathName") or ""))
                own = str(path) not in ("", ".") and path.resolve().is_relative_to(CFG.output_dir.resolve())
                saved = self.save_document(None if own else f"{Path(ctx.name).stem}_{time.strftime('%Y%m%d_%H%M%S')}", own)
        elif not discard and try_call(model, "GetSaveFlag"):   # [V3.8 修正] 以前不提示就丢掉未保存的修改
            raise SwError(f"{call(model, 'GetTitle')} 有未保存的修改，没有关闭", "UNSAVED_CHANGES",
                          "要保存就加 save=true；用户同意丢弃才加 discard=true", document=call(model, "GetTitle"),
                          path=try_call(model, "GetPathName") or None)
        t = call(model, "GetTitle")
        call(app, "CloseDoc", t)
        still = [try_call(d, "GetTitle") for d in (try_call(app, "GetDocuments") or ())]
        if t in still:
            raise SwError(f"{t} 没有关掉", "COM_ERROR", "可能有对话框挡住，或者它还被打开的装配体、工程图使用")
        self.parts.pop(t, None)
        return {"success": True, "closed": t, "saved": saved, "discarded": bool(discard and not save)}

    def save_before_close(self, model, ctx) -> dict:
        """[V3.12] 存过的存回原处；没存过的存到现在的存放文件夹。默认输出目录以外有同名文件时换个名字，不覆盖。"""
        if ctx.saved_path and not ctx.foreign:
            return self.save(model, ctx, ctx.saved_path, [], overwrite=True)
        t = self.out_path(ctx.name, ".SLDPRT")
        inside = t.resolve().is_relative_to(CFG.output_dir.resolve())
        return self.save(model, ctx, ctx.name if inside or not t.exists() else f"{ctx.name}_{time.strftime('%Y%m%d_%H%M%S')}", [], overwrite=inside)

    def restart(self) -> dict:
        if self.app is not None:
            try_call(self.app, "ExitApp")
            self.app = None
        time.sleep(5)
        if os.name == "nt":
            subprocess.run(["taskkill", "/IM", "SLDWORKS.exe", "/F"], capture_output=True)
            time.sleep(3)
        self.parts.clear()
        app = self.connect(launch=True)
        return {"success": True, "revision": try_call(app, "RevisionNumber")}
