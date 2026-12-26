# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.13] modify_part：在现有零件的副本上修改，一次做完：存副本 → 改 → 检查 → 列出改了什么 → 找出还在用原件的装配体和工程图
# 原件从头到尾只读。任何一步失败，副本关闭并删除。读法在 9D_read_existing.py，修改步骤在 9E_edit_existing.py。
# ---- 以上为模块说明 ----

MODIFY_SECTIONS = ("features", "mass", "bodies", "dimensions", "properties", "settings", "holes")
USED_BY_LIMIT = 300


def copy_name(src: Path, folder: Path) -> str:
    """没指定名字时：支架_改、支架_改2……SolidWorks 不能同时打开两个同名文件，所以副本不能和原件同名。"""
    stem = re.sub(r"_改\d*$", "", src.stem)
    k = 1
    while (folder / f"{stem}_改{k if k > 1 else ''}{src.suffix.upper()}").exists():
        k += 1
    return f"{stem}_改{k if k > 1 else ''}"


@session_method
def look_at_part(self, m, ctx, limit: int = 80) -> dict:
    """改之前先看懂：特征设置、孔、外形、质量。只读。"""
    d = self.read_sections(m, ctx, 1, ("settings", "holes"))
    s = self.summary(m, ctx)
    res = {"document": ctx.title, "path": str(try_call(m, "GetPathName") or "") or None, "configuration": self.active_configuration(m) or None,
           **{k: s[k] for k in ("size_mm", "box_mm", "volume_mm3", "mass_kg", "material") if s.get(k) is not None}, "bodies": len(_bodies(m)),
           "features": (d.get("settings") or [])[:limit], "holes": (d.get("holes") or [])[:limit]}
    n = len(d.get("settings") or [])
    if n > limit:
        res["truncated"] = f"共 {n} 个特征，只列前 {limit} 个；全部用 inspect_model(what=[\"settings\"], filename=\"\") 存成文件"
    if d.get("errors"):
        res["errors"] = d["errors"]
    if any(x.get("error") for x in d.get("settings") or []):
        res["warning"] = "这个零件原来就有报错的特征，见 features 里的 error"
    cfg = try_call(m, "GetConfigurationNames") or ()
    if len(cfg) > 1:
        res["configurations"] = [str(c) for c in cfg]
    return res


def diff_settings(a: list, b: list) -> list:
    """两次读到的特征设置，只留变了的。尺寸变化在 dimensions 里，这里不重复。"""
    x, y = ({r["name"]: r.get("settings") or {} for r in q} for q in (a, b))
    return [{"feature": n, "changed": c} for n in x if n in y and (c := {k: [x[n].get(k), y[n].get(k)] for k in dict.fromkeys([*x[n], *y[n]]) if x[n].get(k) != y[n].get(k)})]


def diff_holes(a: list, b: list) -> dict:
    """孔清单的差别：少了哪些、多了哪些（挪动的孔会各出现一次）。"""
    def flat(rows):
        return [(tuple(round(v, 2) + 0.0 for v in p), r["diameter"], json.dumps({k: v for k, v in r.items() if k in ("steps", "length", "axis")}, sort_keys=True, ensure_ascii=False)) for r in rows for p in r["at"]]
    x, y = flat(a), flat(b)
    gone, new = [h for h in x if h not in y], [h for h in y if h not in x]
    return {k: [{"at": list(p), "diameter": d} for p, d, _ in v[:40]] for k, v in (("before", gone), ("after", new)) if v}


@session_method
def _state_for_diff(self, m, ctx) -> dict:
    d = self.read_sections(m, ctx, 1, MODIFY_SECTIONS)
    s = self.summary(m, ctx)
    d.update(material=s.get("material"), box_mm=s.get("box_mm"), size_mm=list(s["size_mm"].values()) if s.get("size_mm") else None)
    return d


def part_diff(a: dict, b: dict) -> dict:
    d = compare_data(a, b)
    s, h = diff_settings(a.get("settings") or [], b.get("settings") or []), diff_holes(a.get("holes") or [], b.get("holes") or [])
    return {**d, **({"settings": s} if s else {}), **({"holes": h} if h else {})}


@session_method
def users_of(self, src: Path) -> dict:
    """原件所在文件夹（含子文件夹）里，哪些装配体和工程图在用它。"""
    files = find_files_py(str(src.parent), "*", ["assembly", "drawing"], True, USED_BY_LIMIT)
    r = self.references_of(list(files))
    key = os.path.normcase(str(src))
    hit = [u for k, v in r["users"].items() if os.path.normcase(k) == key for u in v]
    return {"searched": str(src.parent), "files_checked": len(files), "still_use_original": hit, **({"incomplete": True} if files.partial or files.matched > len(files) or any(x.get("error") for x in r["rows"]) else {})}


@session_method
def modify_copy(self, path, dimensions, ops, save_as, used_by: bool, preview: bool):
    t0, app = time.time(), self.connect()
    back = app.ActiveDoc
    if path:
        src = Path(str(path)).expanduser()
        if not src.is_file():
            raise SwError(f"文件不存在：{path}", "FILE_NOT_FOUND", "用 find_files 在装 SolidWorks 的电脑上找")
        if src.suffix.lower() != ".sldprt":
            raise SwError(f"modify_part 只改零件（.SLDPRT）：{src.name}", "WRONG_DOC_TYPE", "STEP 等文件先 open_document 导入再用 apply_operations 加工；装配体用 assembly_edit")
    else:
        m0, _ = self.active_part()
        src = Path(str(try_call(m0, "GetPathName") or ""))
        if not src.is_file():
            raise SwError("当前零件还没有存过盘", "INVALID_RECIPE", "刚建的零件直接用 build_part 的 patch 或 apply_operations 改；要留原样先 save_part")
    live = try_call(app, "GetOpenDocumentByName", str(src))
    if not dimensions and not ops:                           # 只看不改
        m, ctx, _ = self.open_doc(str(src), read_only=live is None)
        return {"success": True, **self.look_at_part(m, ctx), "note": "只读查看，没有修改"}, None
    if save_as:
        folder, _ = split_target(save_as)
        target = self.out_path(save_as if folder else str(src.parent / save_as) if _can_write(src.parent) else save_as, ".SLDPRT")
    else:
        folder = src.parent if _can_write(src.parent) else save_folder()
        target = self.out_path(str(folder / copy_name(src, folder)), ".SLDPRT")
    if os.path.normcase(str(target)) == os.path.normcase(str(src)):
        raise SwError("副本不能和原件是同一个文件", "FILE_EXISTS", "换个名字。用户明确要改原件时：open_document → apply_operations / set_dimensions → save_document(overwrite_original=true)")
    if target.exists():
        raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "save_as 换个名字，或不写，会自动取名")
    if any(str(try_call(d, "GetTitle") or "").lower() in (target.name.lower(), target.stem.lower()) for d in (try_call(app, "GetDocuments") or ())):
        raise SwError(f"SolidWorks 里已经开着同名的文件 {target.name}", "FILE_EXISTS", "save_as 换个名字：SolidWorks 不能同时打开两个同名文件")
    unsaved = live is not None and not try_call(live, "IsOpenedReadOnly") and bool(try_call(live, "GetSaveFlag"))
    notes, m, title = [], None, None
    if unsaved:
        self._save_as(live, target, as_copy=True)
        notes.append("原件开着并且有没保存的修改，副本里包含这些修改；原件没有动")
    else:
        shutil.copyfile(src, target)
    mark = (src.stat().st_mtime_ns, src.stat().st_size)
    try:
        m, ctx, _ = self.open_doc(str(target))
        title = str(call(m, "GetTitle"))
        if try_call(m, "IsOpenedReadOnly"):
            raise SwError(f"副本是只读打开的：{target}", "SAVE_FAILED", "检查文件夹权限")
        self.backed_up[str(try_call(m, "GetPathName"))] = None      # 副本不用再备份一次，原件就是备份
        self.rebuild(m)
        a, errs0, ops_out = self._state_for_diff(m, ctx), feature_errors(m), {}
        if dimensions:
            self.set_dimensions(dimensions, False)
        if ops:
            ops_out = self.apply(ops, False, preview=False)[0]
        m = app.ActiveDoc
        if str(call(m, "GetTitle")) != title:
            raise SwError("修改过程中当前文档变了，没有保存", "COM_ERROR", "修改期间不要在 SolidWorks 里切换窗口")
        self.rebuild(m)
        new = {n: FEATURE_ERRORS.get(c, f"错误码 {c}") for n, c in feature_errors(m).items() if n not in errs0}
        if new:
            raise SwError("改了以后出现错误：" + "；".join(f"{n}：{t}" for n, t in list(new.items())[:6]), "FEATURE_FAILED", "后面的特征依赖原来的形状或尺寸；换个数值，或把这些特征一起改", feature_errors=new)
        b = self._state_for_diff(m, ctx)
        if not b.get("bodies"):
            raise SwError("改完后零件里没有实体了", "FEATURE_FAILED", "检查切除的范围")
        diff = part_diff(a, b)
        if not diff:
            raise SwError("执行完了，但零件和原件没有任何差别，没有保存副本", "FEATURE_FAILED", "检查要改的特征或尺寸是不是找对了")
        if not try_call(m, "Save3", 1, byref_int(), byref_int()) or try_call(m, "GetSaveFlag"):
            raise SwError(f"副本没有保存成功：{target}", "SAVE_FAILED", "看 SolidWorks 有没有弹窗，检查磁盘空间")
        WRITTEN.add(os.path.normcase(str(target)))
        ctx.saved_path = str(target)
    except Exception as e:
        self._drop_copy(title, target, back)
        if not isinstance(e, SwError):
            raise SwError(f"修改时出错：{err_text(e)}", "COM_ERROR", "原件没有动，副本已删除", trace=traceback.format_exc()[-1200:]) from e
        e.extra.update(copy_deleted=not target.exists(), original_untouched=(src.stat().st_mtime_ns, src.stat().st_size) == mark)
        raise
    if (src.stat().st_mtime_ns, src.stat().st_size) != mark:
        notes.append("原件的文件时间在修改期间变了，可能有别人同时在保存，请核对")
    warn = list(ops_out.get("warnings") or [])
    if len(a.get("bodies") or ()) != len(b["bodies"]):
        warn.append(f"实体从 {len(a.get('bodies') or ())} 个变成 {len(b['bodies'])} 个，请看图确认")
    if errs0:
        warn.append(f"原件里本来就有报错的特征：{list(errs0)[:10]}，没有处理")
    unread = {**(a.get("errors") or {}), **(b.get("errors") or {})}
    if unread:
        warn.append(f"这些内容没有读到，不能确认有没有变：{list(unread)}")
    extra = {"file": str(target), "original": str(src), "original_untouched": True, "differences": diff, "warnings": warn}
    if notes:
        extra["notes"] = notes
    if used_by:
        try:
            u = self.users_of(src)
            extra["used_by"] = u
            if u["still_use_original"]:
                extra["used_by"]["note"] = "这些文件还在用原来的零件，没有自动替换"
        except Exception as e:  # noqa: BLE001
            extra["used_by"] = {"error": str(e)[:200], "note": "没有查成，不能说没有装配体在用"}
    return self.doc_result(m, ctx, extra, preview, t0)


def _can_write(folder: Path) -> bool:
    """原件旁边能不能放副本：权限、系统文件夹、网络位置都按存盘规则查。"""
    try:
        ensure_folder(resolve_folder(str(folder)), probe=True)
        return True
    except SwError:
        return False


@session_method
def _drop_copy(self, title, target: Path, back) -> None:
    """关掉并删除没改成的副本，回到原来的文档。只动这次自己建的文件。"""
    d = try_call(self.app, "GetOpenDocumentByName", str(target))
    t = str(call(d, "GetTitle")) if d is not None else title
    if t:
        try_call(self.app, "CloseDoc", t)
        self.parts.pop(t, None)
    try:
        target.unlink(missing_ok=True)
    except OSError as e:
        log.warning("副本没有删掉：%s（%s）", target, e)
    try:
        if back is not None and try_call(back, "GetTitle"):
            self.activate(back)
    except Exception:  # noqa: BLE001
        pass


@mcp_tool
async def modify_part(path: str | None = None, dimensions: list | str | None = None, ops: list | str | None = None, save_as: str | None = None, used_by: bool = True, preview: bool = True):
    """改现有零件（工程师自己画的也行），原件不动：自动存副本、修改、检查，返回 differences（尺寸、孔、特征设置、体积哪些变了）和还在用原件的装配体、工程图。失败时副本自动删除。
    path 原零件的完整路径，不写就用当前打开的零件。先不写 dimensions 和 ops 调一次：只读查看，返回每个特征的设置和尺寸、每个孔的位置，用来对上用户说的“左边那排孔”。
    dimensions 改尺寸，写法同 set_dimensions：[{"name":"D1@切除-拉伸1","value":15}]。先改尺寸，再做 ops。
    ops 写法同 build_part，常用：{"op":"edit_feature","feature":"切除-拉伸1","set":{"end":"through_all"}}（圆角 radius/add_edges，异形孔 size:"M8"，阵列 count/spacing）；
      {"op":"edit_hole","at":[x,y,z],"move":[5,0,0]} 或 "to"、"diameter"；也可以 cut、fillet、hole_pattern 加新的。写法查 get_recipe_reference("改现有零件")。
    save_as 副本的名字或完整路径，不写就叫“原名_改”，放在原件旁边。"""
    try:
        dm = parse_json_arg(dimensions, "dimensions") if dimensions is not None else None
        op = parse_json_arg(ops, "ops") if ops is not None else None
        for k, v in (("dimensions", dm), ("ops", op)):
            if v is not None and not isinstance(v, list):
                raise RecipeError([f"{k} 必须是数组"])
        if any(isinstance(o, dict) and o.get("op") == "save" for o in op or ()):
            raise RecipeError(["ops 里不用写 save，改完会自动存副本；要导出再调用 export_part"])
        ask_ops(op)
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("modify_part", lambda: SESSION.modify_copy(path, dm, op, save_as, used_by, preview), max(CFG.job_timeout, 900)))
