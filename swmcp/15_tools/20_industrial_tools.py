# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【MCP 工具（44 个）】工业工具：文件、装配、工程图、BOM、批量、减速机
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# ---------------- V3 tools: industrial scenarios ----------------
async def tolerance_lookup(size: float, code: str) -> dict:
    """查 ISO 286 / GB/T 1800 公差：单个公差带（如 "H7"、"g6"、"JS8"）或配合（如 "H7/g6"）。
    返回上下偏差（mm）、公差等级，配合还返回最大/最小间隙与配合类型。不需要 SolidWorks。"""
    try:
        return {"success": True, **fit_lookup(float(size), code)}
    except ValueError as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "尺寸 0~500 mm；代号如 H7、g6、H7/k6"}


async def open_document(path: str, preview: bool = True, read_only: bool = False, configuration: str | None = None, lightweight: bool = False):
    """打开已有的零件/装配体/工程图文件（装有 SolidWorks 那台电脑上的路径），返回特征/零部件概况和截图。
    也能直接打开 .step/.stp/.igs/.iges/.x_t/.x_b/.sat（导入后说明有几个实体、几个曲面）。
    只看不改用 read_only=true；configuration 指定打开哪个配置；大装配体 lightweight=true 轻化打开（更快，但不能查完整干涉）。"""
    return _with_preview(await _job("open_document", lambda: SESSION.open_document(path, preview, read_only, configuration, lightweight), max(CFG.job_timeout, 900)))


async def find_dimensions(value: float | None = None, kind: str | None = None, feature: str | None = None,
                          name_contains: str | None = None, tolerance: float = 0.01) -> dict:
    """在当前零件/装配体/工程图中查找尺寸。value 按数值（mm 或 °）匹配；kind: linear/diameter/radius/angle；
    feature 按所属特征名过滤。用于“把 Φ20 的孔改成 22”这类请求的第一步。"""
    flt = {"value": value, "kind": kind, "feature": feature, "name_contains": name_contains, "tolerance": tolerance}
    return await _job("find_dimensions", lambda: SESSION.find_dimensions(flt))


async def set_dimensions(changes: list | str, preview: bool = True):
    """批量修改尺寸并重建。changes: [{"name":"D1@凸台-拉伸1","value":15}] 或
    [{"match":{"value":20,"kind":"diameter"},"value":22}]。任一条找不到或有歧义则整批不改，并返回候选。
    修改前自动备份原文件；重建后读回真实值，有一个没改成就整批退回并说明原因。
    只改某些配置（系列规格）：每项加 "configurations":["A","B"] 或 "all"。"""
    try:
        ch = parse_json_arg(changes, "changes")
        if not isinstance(ch, list) or not ch:
            raise RecipeError(["changes 必须是非空数组"])
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("set_dimensions", lambda: SESSION.set_dimensions(ch, preview)))


async def equations(action: str = "list", name: str | None = None, expression: str | None = None,
                    index: int | None = None) -> dict:
    """方程式与全局变量：action=list/add/set/delete。例：set name="L" expression="300"；
    add expression='"D1@草图1" = "L" / 2'。"""
    return await _job("equations", lambda: SESSION.equations(action, name, expression, index))


async def configurations(action: str = "list", name: str | None = None) -> dict:
    """配置：action=list/add/activate/delete（不能删当前配置）。"""
    return await _job("configurations", lambda: SESSION.configurations(action, name))


async def suppress_features(names: list[str] | None = None, type: str | None = None, suppress: bool = True) -> dict:
    """按特征名（names）或类型（type，如 Fillet、Chamfer、Cut）压缩或解除压缩（suppress=false）特征。"""
    return await _job("suppress_features", lambda: SESSION.suppress_features(names or [], type, suppress))


async def properties(action: str = "get", values: dict | list | str | None = None, configuration: str = "",
                     path: str | None = None) -> dict:
    """读写自定义属性（标题栏、BOM 用）：action=get/set/delete（delete 时 values 写属性名数组）；values 如 {"代号":"XX-001","名称":"法兰盘","设计":"张三"}。
    configuration 为空表示文件级属性；path 为空表示当前文档。写入后用 save_document 存盘。"""
    try:
        vals = values if action == "delete" and isinstance(values, str) and values.strip()[:1] not in "[{" else parse_json_arg(values, "values") if values is not None else None
    except SwError as e:
        return e.to_dict()
    return await _job("properties", lambda: SESSION.properties(action, vals, configuration, path))


async def save_document(as_copy_name: str | None = None, overwrite_original: bool = False) -> dict:
    """保存当前文档：overwrite_original=true 保存回原文件（先自动备份）；否则另存副本，as_copy_name 写文件名（存到现在的存放文件夹）或完整路径。"""
    return await _job("save_document", lambda: SESSION.save_document(as_copy_name, overwrite_original))


async def create_assembly(components: list | str | None = None, directory: str | None = None, pattern: str = "*",
                          recursive: bool = False, name: str = "装配体", mates: list | str | None = None,
                          save_as: str | None = None, preview: bool = True):
    """把多个零件（或一个目录下的零件）合成装配体，自动排开、固定第一个零件，可同时加配合。
    components: ["D:/a.SLDPRT", {"path":"D:/b.SLDPRT","count":4}]；或 directory+pattern（如 "*.sldprt"）+recursive。
    mates 语法同 add_mates。零部件名按 “文件名-序号”（如 底座-1）。"""
    try:
        comps = parse_json_arg(components, "components") if components is not None else None
        mts = parse_json_arg(mates, "mates") if mates is not None else None
    except SwError as e:
        return e.to_dict()
    n = sum(1 for _ in (comps or [])) + (50 if directory else 0)
    return _with_preview(await _job("create_assembly", lambda: SESSION.create_assembly(
        comps, directory, pattern, recursive, name, mts, save_as, preview), max(CFG.job_timeout, 20 * n)))


async def add_mates(mates: list | str, preview: bool = True):
    """给当前装配体加配合。mates: [{"type":"concentric","a":{"component":"轴-1","face":{"type":"cylinder"}},
    "b":{"component":"轴承-1","face":{"type":"cylinder","radius":12.5}}},
    {"type":"coincident","a":{"component":"盖板-1","face":"bottom"},"b":{"component":"底座-1","face":"top"}},
    {"type":"distance","distance":5,...}, {"type":"coincident","a":{"component":"x-1","plane":"Top"},...}]。
    type: coincident/concentric/distance/angle/parallel/perpendicular/tangent/lock；align: closest/aligned/anti_aligned。
    同心时 "lock_rotation":true 锁定旋转。齿轮 {"type":"gear","a":…,"b":…,"ratio":[a齿数,b齿数],"reverse"?}；
    居中 {"type":"width","width":[面,面],"tab":[面,面]}；对称 {"type":"symmetric","a":…,"b":…,"plane":{"plane":"Front"}}。
    加完会重建并读错误码；引起过定义等错误的那条会撤掉，并在结果里说明。"""
    try:
        mts = parse_json_arg(mates, "mates")
        if not isinstance(mts, list) or not mts:
            raise RecipeError(["mates 必须是非空数组"])
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("add_mates", lambda: SESSION.add_mates(mts, preview)))


async def list_components(top_level_only: bool = False) -> dict:
    """列出当前装配体的零部件：名称、文件路径、配置、是否固定、是否压缩。"""
    return await _job("list_components", lambda: SESSION.list_components(top_level_only))


async def check_interference(clearance_pairs: list | str | None = None, expected: list | str | None = None) -> dict:
    """对当前装配体做干涉检查，返回干涉的零部件对与干涉体积。检查没跑成时返回 NOT_CHECKED，不会当成 0 处干涉。
    clearance_pairs 查最小间隙：[["转子-1","壳体-1",0.5]]（最后一个数是要求的最小间隙 mm，可省略）。
    expected 是允许重叠的零件对（过盈、螺纹连接）：[["螺钉*","壳体"]]，单独列出，不算干涉。零部件名、文件名、任务里的编号或中文名、通配符都认；
    没对上的写在 expected_not_used。返回 maybe_threads 时，确认是螺纹就把里面的 pairs 写进 expected。"""
    try:
        cp, ex = [parse_json_arg(v, n) or [] if v is not None else [] for v, n in ((clearance_pairs, "clearance_pairs"), (expected, "expected"))]
        for p in cp:
            if not isinstance(p, list) or not 2 <= len(p) <= 3 or not all(isinstance(x, str) for x in p[:2]) or (len(p) == 3 and not _num(p[2])):
                raise RecipeError(["clearance_pairs 每项为 [零部件A, 零部件B, 最小间隙mm?]"])
        for p in ex:
            if not isinstance(p, list) or len(p) != 2 or not all(isinstance(x, str) for x in p):
                raise RecipeError(["expected 每项为 [零部件A, 零部件B]"])
    except SwError as e:
        return e.to_dict()
    return await _job("check_interference", lambda: SESSION.check_interference(cp, ex), max(CFG.job_timeout, 600))


async def create_drawing(source: str | None = None, sheet: str = "auto", projection: str = "first",
                         views: list[str] | None = None, scale: str | None = None, import_dimensions: bool = True,
                         frame: str = "auto", sheet_format: str | None = None, title: dict | str | None = None,
                         save_as: str | None = None, export: list[str] | None = None, preview: bool = True):
    """生成符合国标的工程图（当前零件/装配体，或 source 指定的文件）：
    - 图幅 sheet：auto（默认，按零件大小自动选 A4~A0 和 GB/T 14690 标准比例）或 A4/A3/A2/A1/A0；
    - 图框和标题栏：frame=auto 优先用公司/SolidWorks 的 GB 图纸格式（.slddrt，可用 sheet_format 指定），
      找不到就按 GB/T 14689 和 GB/T 10609.1 自绘图框与标题栏；frame="gb" 强制自绘；
    - 视图：默认主视图 + 俯视图 + 左视图（第一角投影，长对正、高平齐、宽相等）+ 等轴测图，
      位置和比例按实际轮廓计算、间距统一、避开标题栏；views 可选 front/top/side/iso；
    - 尺寸：导入模型尺寸后自动排布，文字移到视图外并逐个避让，不重叠、不压视图和标题栏；等轴测图上不标尺寸；
    - 标题栏 title：{"name","code","designer","company","material"}，没给的取模型属性/材料/质量。
    export 可含 pdf/dwg/dxf。之后可用 set_tolerances 加公差。"""
    try:
        tt = parse_json_arg(title, "title") if title is not None else None
    except SwError as e:
        return e.to_dict()
    return _with_preview(await _job("create_drawing", lambda: SESSION.create_drawing(
        source, sheet, projection, views, scale, import_dimensions, save_as, export, preview, frame,
        sheet_format, tt)))


async def set_tolerances(items: list | str) -> dict:
    """按尺寸数值给当前工程图（或零件）的尺寸加公差，同值尺寸全部应用。items 例：
    [{"value":50,"kind":"diameter","fit":"H7"}, {"value":30,"fit":"g6"}, {"value":100,"symmetric":0.05},
     {"value":12,"upper":0,"lower":-0.1}]。fit 的偏差按 ISO 286 计算后写入，并在尺寸后加代号。"""
    try:
        its = parse_json_arg(items, "items")
        if not isinstance(its, list) or not its:
            raise RecipeError(["items 必须是非空数组"])
    except SwError as e:
        return e.to_dict()
    return await _job("set_tolerances", lambda: SESSION.set_tolerances(its))


async def export_bom(filename: str | None = None, top_level_only: bool = False,
                     columns: list[str] | None = None) -> dict:
    """导出当前装配体 BOM 为 CSV（Excel 可直接打开）：按文件+配置汇总数量，含代号、名称、材料、单重、总重；
    columns 可加任意自定义属性名作为列。"""
    return await _job("export_bom", lambda: SESSION.export_bom(filename, top_level_only, columns))


async def find_files(directory: str | None = None, pattern: str = "*", types: list[str] | None = None,
                     recursive: bool = True, references: bool = False, uses: str | None = None, filters: dict | str | None = None) -> dict:
    """在目录中查找 SolidWorks 文件（.SLDPRT/.SLDASM/.SLDDRW），pattern 支持通配符（多个用 ; 分隔），
    types 可选 part/assembly/drawing，也可写 step/x_t 等扩展名，["all"] 是全部文件。directory 不写就查现在的存放文件夹，recursive=false 不查子文件夹。
    filters 筛选：{"contains":"轴;法兰"（都要有）,"exclude":"旧","after":"2026-12-01","before":"昨天","min_kb":10,"max_kb":5000,"sort":"time|name|size","desc":true,"limit":20}；时间也可写 7天、今天、本月。
    references=true 同时列出每个文件引用的文件和找不到的引用；uses="某零件路径" 只返回用到它的装配体和工程图（改零件前先查影响范围）。都不用打开文件。"""
    try:
        files = await asyncio.to_thread(find_files_py, directory, pattern, types or (["assembly", "drawing", "part"] if uses else None), recursive, 2000,
                                        parse_json_arg(filters, "filters") if filters is not None else None)
        if references or uses:                               # [V3.8]
            fs = [f for f in files if Path(f["path"]).suffix.lower() in DOC_EXT][:500]
            r = await _job("find_files", lambda: SESSION.references_of(fs), max(CFG.job_timeout, 600))
            if "rows" not in r:
                return r
            bad = [x for x in r["rows"] if x.get("error")]
            res = {"success": not bad, "checked": len(fs), "truncated": len(files) > len(fs)}
            if bad:
                res.update(code="PARTIAL_FAILED", error=f"{len(bad)} 个文件读不到引用", hint="结果可能不完整", unreadable=bad[:50])
            if uses:
                key = os.path.normcase(str(Path(uses)))
                hit = [u for k, v in r["users"].items() if k == key or (Path(uses).name == uses and os.path.basename(k) == os.path.normcase(uses)) for u in v]
                return {**res, "uses": uses, "count": len(hit), "used_by": hit}
            by = {x["path"]: x for x in r["rows"]}
            return {**res, "count": len(files), "files": [{**f, **{k: v for k, v in by.get(f["path"], {}).items() if k != "path"}} for f in files]}
        return {"success": True, "count": len(files), "directory": files.root, "files": files, "truncated": files.partial or files.matched > len(files),
                **({"matched": files.matched} if files.matched > len(files) else {})}
    except SwError as e:
        return e.to_dict()


async def batch_process(action: str, files: list[str] | None = None, directory: str | None = None,
                        pattern: str = "*", recursive: bool = False, formats: list[str] | None = None,
                        values: dict | None = None, sheet: str = "A3", projection: str = "first") -> dict:
    """批量处理文件：action=export（导出 step/stl/x_t）、drawing_pdf（出图并导出 PDF）、
    set_properties（批量写属性并保存，先备份）、package（制造资料包：每件一个文件夹，含 STEP、工程图 PDF、钣金展开 DXF、装配体 BOM，
    外加 manifest.json 记录质量、材料和每个文件的 SHA-256；有同名工程图就用它，没有则自动出图并提示要人工审核；原文件只读不改）。files 或 directory+pattern 二选一，最多 500 个。
    单个文件失败不影响其他文件，返回逐个结果和输出目录。"""
    try:
        lst = list(files or [])
        if directory:
            lst += [f["path"] for f in find_files_py(directory, pattern, None, recursive)]
        if not lst:
            raise SwError("没有要处理的文件", "FILE_NOT_FOUND", "给 files 或 directory")
    except SwError as e:
        return e.to_dict()
    timeout = min(max(CFG.job_timeout, 90 * len(lst)), 3 * 3600)
    return await _job("batch_process", lambda: SESSION.batch(lst, action, formats, values, sheet, projection), timeout)


async def reducer_design(type: str, ratio: float | None = None, module: float | None = None,
                         pitch_diameter: float | None = None, planets: int | None = None, sun_teeth: int | None = None,
                         planet_teeth: int | None = None, pins: int | None = None,
                         pin_circle_diameter: float | None = None, pin_diameter: float | None = None,
                         eccentricity: float | None = None, max_error: float = 0.03) -> dict:
    """机器人关节减速器设计计算（不需要 SolidWorks）。type:
    planetary（行星，需 ratio、module、planets，可选 sun_teeth/planet_teeth）：按同心/装配/邻接条件搜索齿数，给出多组备选、
      中心距和每个行星轮的装配相位；
    harmonic（谐波，需 ratio 及 pitch_diameter 或 module）：柔轮/刚轮齿数、模数（按 GB/T 1357 取标准值）、
      变形量、柔轮与凸轮经验尺寸；
    cycloid（单级摆线，需 pins 或 ratio，及 pin_circle_diameter）：针齿径、偏心距、短幅系数校验、第二片摆线轮位姿；
    rv（MRV 整机，两级）：等同 harmonic_engineer(params={"topology":"rv",…})，参数更全，优先用那个。"""
    try:
        if str(type).strip().lower() in ("rv", "mrv"):
            q = {"ratio": ratio, "gear_module": module, "sun_teeth": sun_teeth, "planet_teeth": planet_teeth, "pins": pins, "pin_circle_diameter": pin_circle_diameter, "pin_diameter": pin_diameter, "eccentricity": eccentricity}
            return await harmonic_engineer({"topology": "rv", **{k: v for k, v in q.items() if v is not None}})
        t = {"谐波": "harmonic", "行星": "planetary", "摆线": "cycloid"}.get(type, type)
        if ASK["on"]:                                        # [V3.15] 关键的数不填默认值
            given = {"ratio": ratio, "module": module, "pitch_diameter": pitch_diameter, "planets": planets, "sun_teeth": sun_teeth, "planet_teeth": planet_teeth, "pins": pins,
                     "pin_circle_diameter": pin_circle_diameter, "pin_diameter": pin_diameter, "eccentricity": eccentricity}
            todo = build_reducer_questions(t, given)
            first = [q for q in todo if q["key"] in {"planetary": ("ratio", "module", "planets"), "harmonic": ("ratio", "pitch_diameter"), "cycloid": ("pins", "pin_circle_diameter")}.get(t, ())]
            if first:
                raise need_answers(todo)
        else:
            todo = []
        if t == "planetary":
            res = planetary_design(ratio, module or 1.0, planets or 3, sun_teeth, planet_teeth, max_error)
        elif t == "harmonic":
            res = harmonic_design(ratio or 100, pitch_diameter, module)
        elif t == "cycloid":
            res = cycloid_design(pins, int(ratio) if ratio else None, pin_circle_diameter, pin_diameter, eccentricity)
        else:
            raise ValueError("type 应为 planetary / harmonic / cycloid / rv")
        return {"success": True, "type": t, **res, **({"questions": todo, "next": "questions 里的数还没有定，问过工程师再 build_reducer"} if todo else {})}
    except SwError as e:
        return e.to_dict()
    except ValueError as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "调整参数后重试"}


async def build_reducer(type: str, params: dict | str | None = None, name: str | None = None, preview: bool = True):
    """一键生成整台减速器：自动设计 → 逐个建零件并存到同一文件夹 → 新建装配体并按相位/偏心定位 → 保存。
    type=planetary params{ratio,module,planets,face_width,sun_bore,planet_bore,ring_outer_diameter,...}
    type=harmonic  params{ratio,pitch_diameter 或 module,cup_length,tooth_width,outer_diameter,input_bore,...}
    type=cycloid   params{pins 或 ratio,pin_circle_diameter,pin_diameter,eccentricity,disc_thickness,...}（单级示意）
    type=rv        MRV 整机：转给 harmonic_run(job=name, params={"topology":"rv",…}) 后台建，返回任务名，用 job_status 看进度。
    返回设计参数、文件夹、全部文件路径和装配体截图。参数含义同 reducer_design。
    有没给的尺寸就不建，返回 NEED_PARAMS 和 questions，拿去问工程师。"""
    try:
        prm = parse_json_arg(params, "params") or {}
        if not isinstance(prm, dict):
            raise RecipeError(["params 必须是对象"])
        qs = build_reducer_questions({"谐波": "harmonic", "行星": "planetary", "摆线": "cycloid"}.get(type, type), prm) if ASK["on"] else []
        if qs:
            raise need_answers(qs)
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "先用 reducer_design 试算参数"}
    if str(type).strip().lower() in ("rv", "mrv"):
        return await harmonic_run(name or "MRV", {**prm, "topology": "rv"})

    def job():
        try:
            return SESSION.build_reducer(type, prm, name, preview)
        except ValueError as e:
            raise SwError(str(e), "INVALID_RECIPE", "先用 reducer_design 试算参数")
    return _with_preview(await _job("build_reducer", job, max(CFG.job_timeout, 900)))
