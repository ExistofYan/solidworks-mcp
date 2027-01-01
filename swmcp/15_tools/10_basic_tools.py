# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【MCP 工具（44 个）】基础工具：连接、建模、查询、外观、保存
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# MCP tools
# --------------------------------------------------------------------------
async def server_status(detail: bool = False, verify: str | None = None, only: list[str] | None = None) -> dict:
    """查看服务状态：SDK 版本、SolidWorks 是否已连接及版本、正在执行的任务、输出目录、SolidWorks 当前弹出的对话框。不会启动 SolidWorks。
    detail=true 另外返回：哪些功能在这台电脑上现场验证过（verified / not_verified）、可用的配方操作和模板、支持的格式、冻结栏状态，以及启动以来各工具的调用次数、失败次数和用时。
    向用户说某功能“已验证”之前先看这里。
    verify="start" 在这台电脑上跑现场验证（自建小零件，逐项和手算答案比较，不碰用户的文件；期间别的操作会被挡住，先问用户现在能不能跑），
    verify="status" 看进度和结果，verify="cancel" 做完当前这项就停；only=["dimension","assembly"] 只跑几项。"""
    if verify:
        return await asyncio.to_thread(onsite_action, str(verify), only)

    def job():
        info = {"connected": False}
        try:
            app = SESSION.connect(launch=False)
            info = {"connected": True, "revision": try_call(app, "RevisionNumber"),
                    "active_document": try_call(app.ActiveDoc, "GetTitle") if app.ActiveDoc else None}
            m = app.ActiveDoc
            if m is not None:
                info["unsaved_changes"] = bool(try_call(m, "GetSaveFlag"))
                fz = freeze_note(app, m)
                if fz:
                    info["freeze_bar"] = fz
            if detail:
                info["program"] = str(try_call(app, "GetExecutablePath") or "") or None
                info["window"] = main_window_state(app)
        except SwError as e:
            info["reason"] = str(e)
        return info
    base = {"success": True, "server_version": __version__, "mcp_sdk": SDK_FLAVOR, "transport": CFG.transport,
            "com_available": HAVE_COM, "output_dir": str(CFG.output_dir), "save_folder": str(save_folder()), "worker": WORKER.status(),
            "dialog_guard": {"enabled": GUARD is not None, "recent": GUARD.events[-10:] if GUARD else [], "problem": GUARD.problem if GUARD else None}}
    if HAVE_COM and os.name == "nt":                         # [V3.8] 忙的时候最需要知道是不是有对话框在等
        try:
            base["open_dialogs"] = sw_dialogs()
        except Exception as e:  # noqa: BLE001
            base["open_dialogs_error"] = err_text(e)[:160]
    base["time_split"] = time_split()                         # [V3.16] 问“为什么慢”时直接看
    if onsite_running():
        base["onsite_verify"] = onsite_progress()
    if detail:
        base["session_totals"] = session_totals()
        base["verification"] = verified_state()
        base["capabilities"] = {"tools": [f.__name__ for f in TOOLS], "recipe_ops": sorted(OP_NAMES), "templates": sorted(TEMPLATE_NAMES), "export_formats": sorted(set(EXPORT_EXT)),
                                "import_formats": sorted(IMPORT_EXT)}
    if WORKER.status()["busy"]:
        base["solidworks"] = {"note": "工作线程正忙，跳过连接检查"}
        return base
    base["solidworks"] = await _job("server_status", job, 30)
    if detail and "window" in base["solidworks"]:
        w = base["solidworks"].pop("window")
        base["dialog_guard"].update(w)
    return base


async def open_solidworks() -> dict:
    """启动或连接 SolidWorks（未运行时自动启动，最多等待 180 秒），窗口可见。"""
    def job():
        app = SESSION.connect(launch=True)
        return {"success": True, "revision": try_call(app, "RevisionNumber")}
    return await _job("open_solidworks", job, 240)


async def restart_solidworks(confirm: bool = False) -> dict:
    """强制重启 SolidWorks（卡死/崩溃时用）。会丢失所有未保存的工作：必须先征得用户同意，再传 confirm=true。"""
    if not confirm:
        return {"success": False, "code": "NOT_CONFIRMED", "error": "未确认",
                "hint": "这会关闭 SolidWorks 并丢失未保存的工作。先问用户，同意后再以 confirm=true 调用。"}
    WORKER._check_stuck(0.001)  # if the worker is stuck, switch to a new thread first
    return await _job("restart_solidworks", SESSION.restart, 300)


async def new_part(name: str | None = None) -> dict:
    """新建一个空白零件文档（一般不需要单独调用，build_part 会自动新建）。"""
    def job():
        model, ctx = SESSION.new_part(name)
        return {"success": True, "document": ctx.title}
    return await _job("new_part", job)


def _with_preview(out):
    """Worker result (dict, image) -> MCP return value: image + JSON in one go, so the AI needs no separate screenshot call."""
    if isinstance(out, dict):        # error dict
        return out
    res, img = out
    res = slim_result(res)
    if img and MCPImage is not None:
        return [MCPImage(data=img[0], format=img[1]), res]
    return res


async def _build_parts(recipe: dict, dry_run: bool, preview: bool):
    """[V3.11] 一次提交多个零件：先把全部配方查一遍，再逐个建。一个失败不影响其他的。"""
    if "parts" in recipe:
        todo = split_parts(recipe)
        qs = [q for r in todo for q in ops_questions(r["ops"], str(r["name"]))] if ASK["on"] else []
        if qs:                                               # [V3.15] 有没给的数就先问全，一个都不建
            raise need_answers(qs)
        PARTS_LEFT.update(parts=[], opts={})
    else:
        todo = PARTS_LEFT["parts"]
        PARTS_LEFT["parts"] = []
        if not todo:
            return {"success": False, "code": "NOTHING_LEFT", "error": "没有还没建的零件", "hint": "一次提交多个零件写 recipe={\"parts\":[…]}"}
    done, images, t0 = [], [], time.time()
    for k, rec in enumerate(todo):
        if done and time.time() - t0 > PARTS_BUDGET:
            PARTS_LEFT.update(parts=todo[k:])
            break
        try:
            rec = with_folder(rec)
            r2, ops = normalize_recipe(rec)
        except SwError as e:
            remember_recipe(rec)
            done.append(part_brief(rec, e.to_dict()))
            continue
        if dry_run:
            done.append({"name": rec["name"], "success": True, "dry_run": True, "op_count": len(ops), **({"warnings": ops.notes} if ops.notes else {})})
            continue
        remember_recipe(rec)
        out = await _job("build_part", lambda r2=r2, ops=ops: SESSION.build(r2, ops, "close", preview))
        res, img = (out, None) if isinstance(out, dict) else out
        note_material(res, rec)
        done.append(part_brief(rec, res))
        if img and MCPImage is not None:
            images.append(MCPImage(data=img[0], format=img[1]))
        if res.get("code") in ("SW_CONNECT_FAILED", "TIMEOUT"):      # 再建下去也是同样的结果
            PARTS_LEFT.update(parts=todo[k + 1:])
            break
    left = [p["name"] for p in PARTS_LEFT["parts"]]
    bad = [d["name"] for d in done if not d.get("success")]
    res = {"success": not bad, "parts": done, "total_s": round(time.time() - t0, 1)}
    if bad:
        res.update(code="PARTIAL_FAILED", failed=bad, hint="成功的已经保存，只改失败的那几个：每个 parts 里的 hint 写了怎么改")
    if left:
        res.update(remaining=left, next="还有零件没建，马上再调用 build_part(recipe={\"continue\":true})")
    return [*images, res] if images else res


async def build_part(recipe: dict | str, dry_run: bool = False, on_error: str = "keep", preview: bool = True):
    """新建零件并一次性执行整份 Recipe（JSON：{"name","material"?,"ops":[...]}），长度 mm、角度 °。
    成功时一次性返回：模型摘要（尺寸/体积/质量/特征）+ 等轴测截图 + 保存结果 + 每步耗时，
    不需要再单独调用 get_model_info / screenshot。语法速查见服务说明；高级用法见 get_recipe_reference。
    dry_run=true 只校验不建模；on_error="close" 失败时关闭残缺零件；preview=false 不截图（更快）。
    存到指定文件夹：配方最外层写 "folder":"D:\\项目\\轴"（没有就新建，parts 也能写）；只写文件名就存到 folder_tools 设置的位置。
    多个零件一次提交：recipe={"parts":[配方1,配方2,…]}，逐个建好并自动保存，返回每个的尺寸和文件；有 remaining 就再调用 recipe={"continue":true}。
    失败或要小改时不用重发整份配方，只发改动：recipe={"patch":{"ops[3]":{"depth":8},"孔草图":{"origin":"center"}}}，键是第几步（从 0 数）或步骤 id，
    只写要改的字段；写 null 删掉这一步。"""
    patched = False
    try:
        recipe = parse_json_arg(recipe, "recipe")
        if isinstance(recipe, dict) and ("parts" in recipe or recipe.get("continue")):
            return await _build_parts(recipe, dry_run, preview)
        patched = isinstance(recipe, dict) and "patch" in recipe
        recipe = with_folder(patch_recipe(recipe) if patched else recipe)
        if isinstance(recipe, dict) and recipe.get("ops") and not dry_run:
            remember_recipe(recipe)
        ask_ops(recipe.get("ops") if isinstance(recipe, dict) else None)       # [V3.15] 没给的尺寸先问
        rec, ops = normalize_recipe(recipe)
    except SwError as e:
        return patch_hint(e.to_dict())
    if dry_run:
        return {"success": True, "dry_run": True, "op_count": len(ops), "expanded_ops": ops, **({"warnings": ops.notes} if ops.notes else {})}
    old = LAST_BUILD["failed_doc"] if patched else None
    LAST_BUILD["failed_doc"] = None

    def job():
        if old:
            SESSION.drop_failed(old)
        return SESSION.build(rec, ops, on_error, preview)
    out = await _job("build_part", job)
    if isinstance(out, dict) and out.get("success") is False:
        LAST_BUILD["failed_doc"] = None if out.get("closed") else out.get("document")
        patch_hint(out)
    return _with_preview(note_material(out, recipe))


async def apply_operations(ops: list | str, dry_run: bool = False, preview: bool = True, on_error: str = "keep"):
    """在当前打开的零件上追加执行 ops（语法同 Recipe 的 ops），可引用之前创建的草图/特征/基准面 id。
    同样一次性返回模型摘要和截图。on_error="rollback"：任何一步失败就把这一批全部撤掉，并核对是否回到执行前。"""
    try:
        ops = parse_json_arg(ops, "ops")
        if on_error not in ("keep", "rollback"):
            raise RecipeError(["on_error 应为 keep 或 rollback"])
        ask_ops(ops)
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("apply_operations", lambda: SESSION.apply(ops, dry_run, preview, on_error)))


async def create_standard_part(kind: str, params: dict | str | None = None, material: str | None = None,
                               save_as: str | None = None, export: list[str] | None = None, preview: bool = True):
    """一键生成标准件或整件物体（最快的方式）。kind:
    机械件 box / cylinder / tube / plate_with_holes / flange / stepped_shaft / l_bracket / hex_prism；
    整件物体（带圆角和配色）toy_car / mug / table。
    没给的尺寸不会自动补：返回 NEED_PARAMS 和 questions，拿去问工程师。
    params 为模板参数（mm），例如 toy_car: {"length":200,"body_color":"蓝"}；
    flange: {"outer_diameter":120,"thickness":12,"bore_diameter":40,"pcd":90,"bolt_count":6,"bolt_diameter":11}（要螺纹孔就把 bolt_diameter 换成 "thread":"M10"）。
    save_as 给出文件名或完整路径（D:\\项目\\法兰）时保存，export 可含 step/stl/iges/x_t。一次性返回模型摘要与截图。"""
    try:
        params = parse_json_arg(params, "params") or {}
        if not isinstance(params, dict):
            raise RecipeError(["params 必须是对象"])
        ask_template(kind, params)
        ops = [dict({"op": "template", "name": kind}, **params)]
        if save_as:
            ops.append({"op": "save", "filename": save_as, "export": export or []})
        rec = {"name": split_target(save_as)[1] if save_as else kind, "material": material, "ops": ops}
        rec, nops = normalize_recipe(rec)
    except SwError as e:
        return e.to_dict()
    return _with_preview(note_material(await _job("create_standard_part", lambda: SESSION.build(rec, nops, "keep", preview)), rec))


async def get_recipe_reference(topic: str | None = None) -> str:
    """查少用的写法，一次查一个专题：打孔、螺纹、草图、特征（扫描、放样、阵列、螺旋、终止方式）、外观、标准件、工程图、装配、检查、钣金、减速机、错误、改模型；写工具名就返回这个工具的完整说明。
    不写 topic 返回配方基本语法和示例；topic="全部" 返回所有内容。常用写法服务说明里已经有，写普通零件前不用查。"""
    if not topic:
        return BASIC_REFERENCE + "\n\n其他写法按专题查：" + "、".join(GUIDE_TOPICS)
    if str(topic).strip() in ("全部", "all"):
        return FULL_INSTRUCTIONS + "\n\n" + FULL_REFERENCE
    return topic_text(topic) or f"没有专题 {topic!r}，可以查：" + "、".join(GUIDE_TOPICS)


async def get_model_info() -> dict:
    """当前零件的特征列表、包围盒与外形尺寸、体积、表面积、质量、重心、材料、出错特征数。用于建模后自检。"""
    def job():
        model, ctx, t = SESSION.active_doc((1, 2))
        return {"success": True, "document": ctx.title, "type": DOC_KINDS[t], **SESSION.summary(model, ctx)}
    return await _job("get_model_info", job)


async def query_geometry(kind: str = "faces", selector: Any = None, limit: int = 60) -> dict:
    """列出当前零件的面（kind="faces"）或边（kind="edges"），可用选择器过滤（语法同 Recipe）。
    返回序号、类型、法向、点坐标、面积/长度、半径，用于写 index/near 选择器。"""
    def job():
        sel = parse_json_arg(selector, "selector") if isinstance(selector, str) and selector.strip().startswith(("{", "[")) else selector
        return SESSION.query_geometry(kind, sel, int(limit))
    return await _job("query_geometry", job)


async def list_dimensions() -> dict:
    """列出当前零件各特征的尺寸全名与当前值（如 "D1@base_body"），供 set_dimension 使用。"""
    return await _job("list_dimensions", SESSION.list_dimensions)


async def set_dimension(name: str, value: float, unit: str = "mm") -> dict:
    """按尺寸全名修改数值并重建（unit: "mm" 或 "deg"）。只适合改拉伸深度等特征尺寸；改形状请改配方后重建。"""
    if unit not in ("mm", "deg"):
        return {"success": False, "code": "INVALID_RECIPE", "error": "unit 应为 mm 或 deg", "hint": ""}
    return await _job("set_dimension", lambda: SESSION.set_dimension(name, float(value), unit))


async def set_material(name: str, database: str = "SOLIDWORKS Materials") -> dict:
    """给当前零件设置材料（名称须与本机材料库一致，中文版如“普通碳钢”“6061 合金”）。"""
    def job():
        model, ctx = SESSION.active_part()
        res = SESSION.set_material(model, name, database)
        ctx.material = res["material"]
        ctx.ops.append({"op": "material", "name": res["material"]})
        return {"success": True, **res, "model": SESSION.summary(model, ctx)}
    return await _job("set_material", job)


async def undo(steps: int = 1) -> dict:
    """撤销最近 N 步操作（零件、装配体、工程图都可以），返回撤销前后的特征数量。"""
    return await _job("undo", lambda: SESSION.undo(max(1, int(steps))))


async def delete_feature(name: str, children: bool = False) -> dict:
    """按名称删除特征（连同其吸收的草图），零件和装配体都可以。名称见 get_model_info。
    有别的特征依赖它时先返回 HAS_DEPENDENTS 和清单，用户同意一起删才加 children=true。"""
    return await _job("delete_feature", lambda: SESSION.delete_feature(name, children))


async def set_appearance(name: str, color: str | None = None, target: dict | str | None = "part",
                         texture: dict | str | None = None, transparency: float | None = None, preview: bool = True):
    """给当前零件（或其中的特征/面/实体）赋予真实质感外观：抛光金、拉丝不锈钢、镜面铬、阳极氧化（可配色）、钢琴黑、
    透明玻璃、碳纤维、自发光等预设，或 "auto"（按材料），或 .p2m 路径/外观库关键词。
    target: "part" | {"feature": id或[id…]} | {"faces": 选择器} | {"body": "last"|序号}。
    texture: {"pattern":"wavy_stripes|stripes|knurl|carbon_weave","period","amplitude","waves","angle","color2","scale_mm"}。"""
    try:
        tgt = target if target in (None, "part") else parse_json_arg(target, "target")
        op = {"op": "appearance", "name": name, "target": tgt or "part"}
        if color is not None:
            op["color"] = color
        if texture:
            op["texture"] = parse_json_arg(texture, "texture")
        if transparency is not None:
            op["transparency"] = transparency
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("set_appearance", lambda: SESSION.apply([op], False, preview)))


async def render_view(view: str = "isometric", width: int = 1600, height: int = 1200, realview: bool = True,
                      shadows: bool = True, ambient_occlusion: bool = True, quality: str = "ultra",
                      scene: str | None = None, perspective: bool | None = None, save_as: str | None = None, overwrite: bool = False):
    """出一张高质量效果图并直接返回：打开 RealView、阴影、环境光遮蔽，提高曲面显示精度，可选场景
    （studio/white/reflective/dark/factory/outdoor 或 .p2s 路径）。阴影/环境光遮蔽是 SolidWorks 系统设置，会保留。
    save_as 把图存到指定位置：文件名（存到现在的存放文件夹）或完整路径 D:\\项目\\总装效果图。不写只留在 snapshots 里。"""
    def job():
        target = picture_target(save_as, overwrite)
        model, ctx, _t = SESSION.active_doc()
        if try_call(model, "GetType") == SW_DOC_DRW:
            raise SwError("工程图不需要效果图", "WRONG_DOC_TYPE", "先激活零件或装配体")
        res = SESSION.set_display(model, realview=realview, shadows=shadows, ambient_occlusion=ambient_occlusion,
                                  quality=quality, scene=scene, perspective=perspective)
        data, fmt, path = SESSION._snap(model, ctx, view, width, height)
        return data, fmt, {"success": True, "view": view, "file": place_picture(path, target), **res}
    try:
        render_quality_num(quality)
    except ValueError as e:
        return SwError(str(e), "INVALID_RECIPE").to_dict()
    res = await _job("render_view", job, 180)
    if isinstance(res, dict):
        return res
    data, fmt, meta = res
    if MCPImage is None:
        return meta
    return [MCPImage(data=data, format=fmt), meta]


async def list_appearances(query: str | None = None, limit: int = 40) -> dict:
    """列出外观预设，并搜索本机 SolidWorks 外观库（.p2m）与场景库（.p2s）。query 为英文关键词，如 gold / brushed / chrome。"""
    def job():
        SESSION.connect()
        presets = [{"key": k, "name": v[0], "aliases": v[9][:4],
                    "library_file": (lambda f: f.name if f else None)(SESSION.find_appearance_file(k, k))}
                   for k, v in APPEARANCE_PRESETS.items()]
        files = SESSION._library("Materials", ".p2m")
        scenes = SESSION._library("scenes", ".p2s")
        q = (query or "").lower()
        hits = [str(f) for f in files if not q or q in f.stem.lower()][:max(1, limit)]
        return {"success": True, "presets": presets, "library_count": len(files), "matches": hits,
                "scenes": [f.stem for f in scenes][:60],
                "hint": "appearance.name 可写预设中文名、key、或 matches 里的完整路径"}
    return await _job("list_appearances", job, 120)


async def screenshot(view: str = "isometric", width: int = 1024, height: int = 768, section: dict | str | None = None,
                     focus: dict | str | None = None, direction: str | list | None = None, save_as: str | None = None, overwrite: bool = False):
    """截取当前零件图片并直接返回给你查看（用于外观自检）。
    view: isometric/front/back/left/right/top/bottom/trimetric/dimetric。
    section 剖开看内部：{"plane":"Front|Top|Right 或自建基准面","offset":0,"reverse":false}，只影响这张图，不改模型。
    focus 放大看某处：{"feature":"id"} / {"body":"名称"} / {"component":"轴-1"} / {"face":选择器} / {"box":[x1,y1,z1,x2,y2,z2]}；
    direction 从哪个方向看过来："Y"、"-X" 或 [1,0.5,1]（代替 view）。
    save_as 把图存到指定位置：文件名（存到现在的存放文件夹）或完整路径 D:\\项目\\轴承处局部。"""
    try:
        sec = check_section(parse_json_arg(section, "section")) if section else None
        focus = parse_json_arg(focus, "focus") if focus else None
        if isinstance(direction, str) and direction.strip()[:1] == "[":
            direction = parse_json_arg(direction, "direction")
        check_aim(focus, direction)
    except SwError as e:
        return e.to_dict()
    aimed = bool(focus) or direction is not None

    def job():
        target = picture_target(save_as, overwrite)
        if aimed:
            data, fmt, path = SESSION.aimed_screenshot(view, width, height, sec, focus, direction)
        else:
            data, fmt, path = SESSION.section_screenshot(view, width, height, sec) if sec else SESSION.screenshot(view, width, height)
        return data, fmt, place_picture(path, target)
    res = await _job("screenshot", job, None if aimed else 120)
    if isinstance(res, dict):
        return res
    data, fmt, path = res
    meta = {"success": True, "view": view, "file": path, **({"section": sec} if sec else {}), **({"focus": focus} if focus else {}), **({"direction": direction} if direction is not None else {})}
    if MCPImage is None:
        return meta
    return [MCPImage(data=data, format=fmt), meta]


async def save_part(filename: str, export: list[str] | None = None, overwrite: bool = False) -> dict:
    """保存当前零件为 SLDPRT（文件名，或完整路径 D:\\项目\\轴，文件夹没有就新建），可同时导出 step/stl/iges/x_t；
    同名 .recipe.json 一并保存。默认不覆盖已有文件。"""
    def job():
        model, ctx = SESSION.active_part()
        for f in export or []:
            if str(f).lower() not in EXPORT_EXT:
                raise SwError(f"不支持导出格式 {f}", "INVALID_RECIPE", f"可用 {sorted(set(EXPORT_EXT))}")
        return SESSION.save(model, ctx, filename, export or [], overwrite)
    return await _job("save_part", job)


async def export_part(format: str = "step", filename: str | None = None, overwrite: bool = False, step_ap: int | None = None,
                      stl_quality: str | dict | None = None, configuration: str | None = None) -> dict:
    """导出当前文档（不改变当前文档）：零件/装配体 → step / stl / iges / x_t / sat / 3mf；工程图 → pdf（多张图纸全部导出）/ dwg / dxf。
    step_ap=203/214/242 指定 STEP 版本（导出后读文件头核对）；stl_quality="coarse|fine" 或 {"deviation_mm":0.02,"angle_deg":5}；
    configuration 导出指定配置。改过的软件选项和配置导出后恢复。"""
    try:
        q = parse_json_arg(stl_quality, "stl_quality") if isinstance(stl_quality, str) and stl_quality.strip()[:1] == "{" else stl_quality
    except SwError as e:
        return e.to_dict()
    return await _job("export_part", lambda: SESSION.export_with_options(format, filename, overwrite, step_ap, q, configuration), max(CFG.job_timeout, 600))


async def get_part_recipe() -> dict:
    """返回当前零件累计的 Recipe（模板已展开）。修改零件时：取回 → 修改 → build_part 重建。"""
    def job():
        model, ctx = SESSION.active_part()
        rec = SwSession.recipe_of(ctx)
        note = None
        if ctx.foreign:
            note = "该零件不是本服务创建的，没有配方。要修改它用 modify_part"
        elif not ctx.in_sync:
            note = "之后有过 set_dimension/undo/delete 等手动修改，配方可能与模型不一致"
        return {"success": True, "document": ctx.title, "recipe": rec, "note": note}
    return await _job("get_part_recipe", job)


async def list_documents() -> dict:
    """列出 SolidWorks 中打开的文档及当前活动文档。"""
    return await _job("list_documents", SESSION.list_documents)


async def close_document(title: str | None = None, save: bool = False, discard: bool = False) -> dict:
    """关闭文档（默认当前活动文档，零件、装配体、工程图都可以）。save=true 先保存：存过的存回原处，没存过的存到现在的存放文件夹。
    有未保存修改又没写 save 时返回 UNSAVED_CHANGES，不会关；用户同意丢弃才加 discard=true。"""
    return await _job("close_document", lambda: SESSION.close_document(title, save, discard))


# ---- [V3.14] 图片存到指定位置 ----
def picture_target(save_as, overwrite: bool) -> tuple[Path, bool] | None:
    """截图之前先把目标位置算好、查重名，免得白截一次。"""
    if save_as in (None, ""):
        return None
    base = SESSION.out_path(str(save_as), "")
    if not overwrite:
        have = [str(base) + e for e in (".png", ".jpg") if Path(str(base) + e).exists()]
        if have:
            raise SwError(f"文件已存在：{have[0]}", "FILE_EXISTS", "换文件名，或 overwrite=true")
    return base


def place_picture(path: str, target) -> str:
    """snapshots 里的图复制到指定位置，返回最终路径。"""
    if target is None:
        return path
    dst = Path(str(target) + Path(path).suffix)
    keep_old_copy(dst)
    shutil.copyfile(path, dst)
    WRITTEN.add(os.path.normcase(str(dst)))
    return str(dst)
