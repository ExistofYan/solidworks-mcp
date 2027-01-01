# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【让 AI 少读少写（V3.16）】工具一个不少，功能不变，只减少每一步要读、要写的字：
#   1 工具说明：发给 AI 的是下面的短版，完整说明（函数自己的文档）用 get_recipe_reference("工具名") 查，相关专题里也会带上
#   2 参数表：去掉“可以为空”“默认为空”这类重复写法
#   3 返回：JSON 不再加换行和缩进；要问工程师的清单排成表格，可以直接转发
#   4 整机参数：第二次起只发新填的数，{"base":"last", …}，不用把几十个参数重写一遍
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
import functools
import inspect
import textwrap

SHORT_DOCS = {
    "build_part": """按整份配方新建零件（写法见服务说明或技能）。recipe={"name","material","folder"?,"ops":[…]}；返回尺寸、体积、质量、警告和截图，不用再查。
多个零件 {"parts":[配方,…]}，返回有 remaining 就再发 {"continue":true}。小改或失败重做只发 {"patch":{"步骤id 或 ops[3]":{要改的字段}}}，null 删除这一步。
有没给的数返回 NEED_PARAMS，拿 questions 去问工程师。""",
    "create_standard_part": """用模板建标准件，最快。kind：box cylinder tube plate_with_holes flange stepped_shaft l_bracket hex_prism revolved_part、齿轮、螺钉螺母、轴承、油封、挡圈、联轴器、减速机零件（参数查“标准件”），toy_car mug table。
例 kind="flange", params={"outer_diameter":120,"thickness":12,"bore_diameter":40,"pcd":90,"bolt_count":6,"bolt_diameter":11}（螺纹孔用 "thread":"M10" 代替 bolt_diameter）。
save_as 文件名或完整路径；export 可含 step/stl/iges/x_t。没给全返回 NEED_PARAMS。""",
    "drawing_edit": """给当前工程图加视图和标注，items 一次提交多项 {"do":…}：section detail view dim auto_dim note gtol datum finish center_marks center_line bom balloons move_view import_annotations add_sheet activate_sheet sheet_scale sheet_format title_block delete check。
每项的字段先查 get_recipe_reference("工程图")。返回逐项结果和图面检查 report。export 可含 pdf/dwg/dxf。""",
    "assembly_edit": """改当前装配体，items 一次提交多项 {"do":…}：insert explode show_explode delete_explode linear_pattern circular_pattern mirror replace delete state move edit_mate delete_mate。
每项的字段先查 get_recipe_reference("装配")。加配合用 add_mates，干涉用 check_interference。""",
    "add_mates": """给当前装配体加配合。mates:[{"type":"concentric","a":{"component":"轴-1","face":{"type":"cylinder","radius":10}},"b":{…}},{"type":"distance","distance":5,"a":…,"b":…}]；a、b 也可写 "face":"top" 或 "plane":"Top"。
type：coincident concentric distance angle parallel perpendicular tangent lock width symmetric gear；align：closest aligned anti_aligned。后三种写法查“装配”。引起错误的配合会撤掉并说明。""",
    "assemble_layout": """按坐标装配任意机器（后台，用 job_status 看）：精确插入、加配合、核对位置、验证。
layout 每项 {"inst":"轴","path":…,"pos":[x,y,z],"rotate":{"axis":"X","deg":90},"mate":{"to":"箱体","to_datum":"轴承座端面","datum":"Top","distance":0}}；第一项固定，被引用的排前面，螺钉写 "host"。
expected_contacts、key_distances 查 get_recipe_reference("装配")。""",
    "harmonic_engineer": """谐波、MRV（RV）减速机的参数计算和校核，不连 SolidWorks。params：topology（housed_cup housed_hat component_set flat_set rv）、ratio、一个尺寸（module、pitch_diameter、max_od、housing_od），以及已知的其他数；手册值写 {"value":110,"source":"手册第5页"}。
questions 是要工程师填的数（带参考值），填齐且校核通过 ready=true。第二次起只发新填的：params={"base":"last", 新填的键…}。checks 不通过看 adjust。写法查“减速机”。detail=true 返回全部参数和校核。""",
    "harmonic_run": """按 harmonic_engineer 的参数建整台谐波或 MRV 减速机：零件、装配、干涉检查。后台运行，用 job_status 看。
params 不写就用刚才 harmonic_engineer 的（同名任务用它自己上次的），也可以写 {"base":"last", 要改的键…}。没填齐返回 NEED_PARAMS；accept_assumptions=true 只在工程师看过清单、明确说“其余都用参考值”时用。
同名重跑只重建变化和失败的零件；only=["刚轮"] 只建这些；force=true 强制重建；assemble=false 不装配。""",
    "prototype": """公开样本谐波样机（CSF-20-100-2UH）。action：plan 列参数和 questions → fixtures 两个短测试 → run 建整机（后台，用 job_status 看）→ report 看结论。
另有 acceptance、acceptance_status、reference、import_reference。detail：FAST STANDARD DETAIL。params 写 {"ratio":80}、型号和工程师填的数。没填齐返回 NEED_PARAMS；accept_assumptions=true 只在工程师看过清单、同意其余用参考值时用。步骤查“减速机”。""",
    "document_tools": """当前文档的其他操作，action：info units features diagnose（重建并说明报错）rename save_body save_template materials pack（连同引用文件打包到文件夹 filename）activate recover（清理卡住的状态）body（实体显示、隐藏、改名）rollback（退回栏，看完移回 end）。
name 写对象，value 写取值，其他参数查 get_recipe_reference("document_tools")。""",
    "modify_part": """改现有零件（工程师画的也行）：原件不动，自动存副本再改，返回 differences 和还在用原件的文件；失败时删掉副本。
只写 path 是只读查看：每个特征的设置、尺寸、每个孔的位置。然后一次改完：dimensions=[{"name":"D1@切除-拉伸1","value":15}]，
ops=[{"op":"edit_feature","feature":"切除-拉伸1","set":{"end":"through_all"}},{"op":"edit_hole","at":[x,y,z],"move":[5,0,0]}, 也可以 cut、fillet、hole_pattern、combine]。其他写法查“改现有零件”。""",
    "build_reducer": """一键生成行星（planetary）或单级摆线（cycloid）减速器：零件、装配体。先用 reducer_design 算，参数含义相同，另加齿宽、内孔、外径等。没给全返回 NEED_PARAMS。
谐波、MRV 整机用 harmonic_run。""",
    "reducer_design": """减速器设计计算，不连 SolidWorks。type：planetary（ratio、module、planets）、cycloid（pins 或 ratio、pin_circle_diameter）、harmonic（ratio、module 或 pitch_diameter，示意）、rv。
返回齿数、偏心等备选、条件校验和 questions。谐波、MRV 整机用 harmonic_engineer。""",
    "create_drawing": """给当前零件、装配体（或 source 文件）出国标工程图：自动图幅比例、图框标题栏、第一角三视图加等轴测、尺寸自动避让。
sheet：auto A4~A0；title：{"name","code","designer","company","material"}；views 可选 front/top/side/iso；export 可含 pdf/dwg/dxf。补标注用 drawing_edit，加公差用 set_tolerances。""",
    "library_part": """机械零件库。search="轴承 6002" 搜已有的（空字符串列全部）；kind+params 取一个，库里有就直接给路径，没有才新建。
kind：socket_screw hex_bolt hex_nut flat_washer flat_key circlip ball_bearing_real crossed_roller_real oil_seal shaft_coupling revolved_part spur_gear internal_gear flange，参数查“标准件”。""",
    "inspect_model": """读当前文档的数据。what 写一项或多项或 "all"：features bodies mass dimensions sketches equations properties references settings（特征设置）holes（孔的直径和坐标）；装配体 components mates；工程图 sheets；annotations；selection（用户点选的面、边）。
filename 写了就存成完整 JSON。""",
    "create_component": """单独建一个减速机零件或标准件。component：CircularSpline Flexspline WaveGenerator InputShaft OutputFlange Housing InputCover OutputCover SealCover CycloidDisc PinHousing CrankShaft PlanetGear RVOutputShaft SupportFlange Bearing Screw Key Circlip OilSeal Coupling Shaft BoltPattern（加孔组），也可写中文名。
例 component="Bearing", params={"code":"6002","solid":false}。没给全返回 NEED_PARAMS。""",
    "find_files": """找 SolidWorks 等文件，不用打开。directory 不写就查现在的存放文件夹；pattern 通配符，多个用 ; 隔开；types：part assembly drawing step… 或 ["all"]。
filters：{"contains":"轴","exclude":"旧","after":"7天","before":"昨天","min_kb":10,"sort":"time|name|size","limit":20}。references=true 列出引用；uses="零件路径" 查谁在用它。""",
    "folder_tools": """存放文件夹（SolidWorks 电脑上的路径）。action：set 以后都存到 path（只对这次启动有效，remember=true 才长期；path 不写恢复默认）；create 新建 path，可带 subfolders、use=true；copy 把 files 复制到 path；list；info。不会删除或移动文件。""",
    "measure": """测量，mm、°。只给 a 量面积、半径、长度；给 a、b 量距离、角度。写法 {"face":选择器} {"edge":选择器} {"plane":"Top"} {"feature":名}，装配体里加 "component":"轴-1"。
壁厚只写 a：{"ray":{"from":[0,50,0],"dir":"-Y"}}、{"rays":[…]}、{"fan":{"center":[0,10,0],"axis":"Y","count":36}}。""",
    "screenshot": """截图看外观。view：isometric front back left right top bottom；direction 从哪个方向看，如 "Y" 或 [1,0.5,1]。
section 剖开 {"plane":"Front","offset":0}；focus 放大 {"feature":"id"}、{"component":"轴-1"} 或 {"box":[x1,y1,z1,x2,y2,z2]}；save_as 存到文件。""",
    "server_status": """服务和 SolidWorks 的状态、弹窗、AI 和 SolidWorks 各用了多少秒（time_split）。不会启动 SolidWorks。detail=true 加上哪些功能在这台电脑上验证过、各工具用时。
verify="start"/"status"/"cancel" 现场验证（跑的时候不能建模，先问用户），only 指定几项。""",
    "set_appearance": """给零件或其中一部分赋外观：抛光金 拉丝不锈钢 镜面铬 阳极氧化 钢琴黑 透明玻璃 碳纤维 自发光等，或 "auto"（按材料）。
target："part"、{"feature":id}、{"faces":选择器}、{"body":序号}。texture 纹理查“外观”。""",
    "batch_process": """批量处理 files 或 directory+pattern（最多 500 个）。action：export（formats）、drawing_pdf、set_properties（values）、package（制造资料包：STEP、图纸 PDF、展开 DXF、BOM）。单个失败不影响其他，原文件不改（set_properties 除外，会先备份）。""",
    "check_interference": """当前装配体干涉检查。没跑成返回 NOT_CHECKED，不是没有干涉。clearance_pairs=[["转子-1","壳体-1",0.5]] 查最小间隙；expected=[["螺钉*","壳体"]] 是允许重叠的（螺纹、过盈）。返回 maybe_threads 时，确认是螺纹就写进 expected。""",
    "export_part": """导出当前文档：零件、装配体 step stl iges x_t sat 3mf；工程图 pdf dwg dxf。step_ap 选 STEP 版本，stl_quality="coarse|fine" 或 {"deviation_mm":0.02}，configuration 指定配置。""",
    "render_view": """高质量效果图。scene：studio white reflective dark factory outdoor 或 .p2s 路径；save_as 存到文件。""",
    "hole_sizes": """查异形孔规格。kind：tapped clearance counterbore countersink drill；standard：iso gb din jis ansi_metric ansi_inch；给 size 返回底孔、过孔、沉头孔尺寸。""",
    "open_document": """打开零件、装配体、工程图，或导入 step iges x_t sat。read_only=true 只看；configuration 指定配置；lightweight=true 轻化打开大装配体。""",
}
# 专题后面附上这些工具的完整说明：AI 本来就要查这个专题，一次查全
TOPIC_TOOLS = {"工程图": ("drawing_edit", "create_drawing"), "装配": ("assembly_edit", "assemble_layout"), "检查": ("inspect_model",), "标准件": ("library_part",)}


def full_doc(name: str) -> str:
    fn = next((f for f in TOOLS if f.__name__ == name), None)
    return textwrap.dedent("    " + (fn.__doc__ or "")).strip() if fn else ""


def topic_text(topic: str) -> str | None:
    """专题名或工具名 → 说明。"""
    w = str(topic).strip()
    if full_doc(w):
        return full_doc(w)
    t = find_topic(w)
    return "\n\n".join([GUIDE_TOPICS[t].strip()] + [f"【{n} 的完整说明】\n{full_doc(n)}" for n in TOPIC_TOOLS.get(t, ())]) if t else None


# ---------------- 参数表 ----------------
def slim_schema(x):
    """{"anyOf":[{"type":"string"},{"type":"null"}],"default":null} → {"type":"string"}。不在 required 里就是可以不写。"""
    if isinstance(x, list):
        return [slim_schema(v) for v in x]
    if not isinstance(x, dict):
        return x
    r = {k: {n: slim_schema(s) for n, s in v.items()} if k == "properties" and isinstance(v, dict) else slim_schema(v)
         for k, v in x.items() if not (k == "default" and v is None) and not (k == "additionalProperties" and v is True) and not (k == "title" and isinstance(v, str))}
    if isinstance(r.get("anyOf"), list):
        r["anyOf"] = [v for v in r["anyOf"] if v != {"type": "null"}]
        if len(r["anyOf"]) == 1:
            r = {**r.pop("anyOf")[0], **r}
    return r


# ---------------- 返回 ----------------
def questions_table(qs: list) -> str:
    rows = ["序号 | 键 | 要填什么 | 单位 | 参考值 | 用在哪"]
    for i, q in enumerate(qs, 1):
        ref = q.get("reference")
        ref = "" if ref is None else ref if isinstance(ref, str) else json.dumps(ref, ensure_ascii=False, separators=(",", ":"), default=str)
        rows.append(" | ".join(str(v or "").replace("\n", " ") for v in (i, q.get("key"), q.get("label"), q.get("unit"), ref, q.get("where"))).rstrip(" |"))
    return "\n".join(rows)


def brief_design(r: dict) -> dict:
    """harmonic_engineer：没填齐时只要清单和没过的校核；填齐了只列数值和没过的校核。完整的用 detail=true。"""
    if not r.get("success") or "checks" not in r:
        return r
    bad = [c for c in r["checks"] if not c["ok"]]
    d = {k: r[k] for k in ("success", "ready", "questions", "topology", "level", "purpose", "drawing_compare", "notes", "component_count") if r.get(k) not in (None, [], {})}
    d["checks"] = {"passed": len(r["checks"]) - len(bad), "failed": bad}
    if r.get("questions"):
        d["next"] = "questions 里的数请工程师填，不要自己填。填好后再调用，params 只写 {\"base\":\"last\", 新填的键…}"
        d["main_sizes"] = {k: v for k, v in (r.get("measures") or {}).items() if k in ("max_od", "total_length", "ratio")}
    else:
        d["params"] = {k: v["value"] for k, v in r["params"].items()}
        d["measures"] = r.get("measures")
        d["parts"] = "、".join(f"{p['name']}×{p['count']}" for p in r.get("parts") or [])
        if r.get("ready"):
            d["next"] = "harmonic_run(job=\"任务名\")，params 不用再写"
    return d


def pack_result(out, name: str = "", detail: bool = False):
    """发给 AI 之前：字典写成不带缩进的 JSON。"""
    if isinstance(out, (list, tuple)):
        return [pack_result(v, name, detail) if isinstance(v, dict) else v for v in out]
    if not isinstance(out, dict):
        return out
    if not CFG.full_results:
        if name == "harmonic_engineer" and not detail:
            out = brief_design(out)
        if name == "prototype" and out.get("questions"):     # 还没填齐：参数和清单是重复的，先不发
            out = {k: v for k, v in out.items() if k not in ("params", "bom", "sections", "coordinates", "kinematics")}
        if isinstance(out.get("questions"), list) and out["questions"] and all(isinstance(q, dict) for q in out["questions"]):
            out = {**out, "questions": questions_table(out["questions"])}
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=str)


def lean_tool(fn):
    """登记给 MCP 的外壳：参数和原函数一样，返回经过 pack_result。直接调用原函数不受影响。"""
    sig = inspect.signature(fn, eval_str=True)

    @functools.wraps(fn)
    async def run(*a, **k):
        return pack_result(await fn(*a, **k), fn.__name__, bool(k.get("detail")))
    run.__signature__ = sig.replace(return_annotation=inspect.Signature.empty)
    run.__annotations__ = {p.name: p.annotation for p in sig.parameters.values()}
    run.__doc__ = SHORT_DOCS.get(fn.__name__) or fn.__doc__
    return run


# ---------------- 整机参数只发新填的 ----------------
LAST_DESIGN: dict = {"params": None, "ran": None, "proto": None}      # ran：这份参数已经交给哪个任务去建了；proto：基准样机的参数


def with_base(prm: dict, key: str = "params") -> dict:
    """{"base":"last", …}：在上一次的参数上改。值写 null 就是去掉这个键。"""
    if "base" not in prm:
        return prm
    if prm["base"] != "last":
        raise ValueError("base 只能写 \"last\"（上一次计算用的参数）")
    old = LAST_DESIGN[key]
    if old is None:
        raise SwError("没有上一次的参数", "NO_LAST_PARAMS", "服务重启过，或还没有算过。把已知的参数完整发一次")
    new = copy.deepcopy(old)
    for k, v in prm.items():
        if k == "base":
            continue
        if v is None:
            new.pop(k, None)
        elif k == "materials" and isinstance(v, dict) and isinstance(new.get(k), dict):
            new[k].update(v)
        else:
            new[k] = v
    return new


def run_params(job: str, prev: dict | None, prm: dict | None) -> dict:
    """harmonic_run 用哪份参数。没写、又有两份不一样的，就问清楚，不替他选。"""
    last = LAST_DESIGN["params"]
    if prm is None:
        if prev is None:
            return copy.deepcopy(last or {})
        if last is not None and LAST_DESIGN["ran"] is None and last != prev:
            raise SwError(f"任务 {job} 上次的参数和刚才 harmonic_engineer 算的不一样，没有说用哪一份", "WHICH_PARAMS",
                          "用刚才算的：params={\"base\":\"last\"}；用这个任务原来的：params={\"base\":\"job\"}",
                          different=sorted(k for k in {*last, *prev} if last.get(k) != prev.get(k)))
        return prev
    if prm.get("base") == "job":
        if prev is None:
            raise SwError(f"没有任务 {job} 的参数", "NO_LAST_PARAMS", "第一次建这个任务，用 {\"base\":\"last\"} 或完整参数")
        return {**prev, **{k: v for k, v in prm.items() if k != "base"}}
    return with_base(prm)


@selftest_case
def _st_less_reading(check):
    names = {f.__name__: f for f in TOOLS}
    check("短说明：对应的工具都存在，并且比完整说明短", all(n in names and len(d) < len(names[n].__doc__) for n, d in SHORT_DOCS.items()))
    lost = {}
    for n, d in SHORT_DOCS.items():
        opts = {p for p in inspect.signature(names[n]).parameters}
        lost[n] = [p for p in opts if p in (names[n].__doc__ or "") and p not in d and p not in ("preview", "width", "height", "overwrite", "recursive")]
    check("短说明：完整说明里解释过的参数，短版要么也写，要么能查到", all(full_doc(n) for n in lost))
    check("工具名能查到完整说明，专题里也带着", "center_line" in topic_text("drawing_edit") and "center_line" in topic_text("工程图") and "edit_mate" in topic_text("装配") and topic_text("没有这个") is None)
    s = slim_schema({"properties": {"title": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "title": "Title"}, "n": {"type": "integer", "default": 3, "title": "N"}}, "type": "object", "title": "x"})
    check("参数表精简：名叫 title 的参数还在", s == {"properties": {"title": {"type": "string"}, "n": {"type": "integer", "default": 3}}, "type": "object"})
    r = asyncio.run(lean_tool(harmonic_engineer)(params={"topology": "rv", "ratio": 121, "housing_od": 160, "input_gear": False}))
    full = asyncio.run(harmonic_engineer({"topology": "rv", "ratio": 121, "housing_od": 160, "input_gear": False}))
    d = json.loads(r)
    check("清单排成表格，一项不少", all(f"| {q['key']} |" in d["questions"] for q in full["questions"]) and len(r) < 0.45 * len(json.dumps(full, ensure_ascii=False)), len(r))
    ref = {q["key"]: q["reference"] for q in full["questions"]}
    again = asyncio.run(harmonic_engineer({"base": "last", **ref}))
    once = asyncio.run(harmonic_engineer({"topology": "rv", "ratio": 121, "housing_od": 160, "input_gear": False, **ref}))
    check("只发新填的数，和完整发一次结果相同", again["ready"] is True and again == once)
    a, b = {"ratio": 100}, {"ratio": 80}
    LAST_DESIGN.update(params=a, ran=None)
    check("两份参数不一样又没说用哪份：不替他选", _raises_code(lambda: run_params("T", b, None)) == "WHICH_PARAMS" and run_params("T", b, {"base": "job"}) == b
          and run_params("T", b, {"base": "last", "module": 1}) == {"ratio": 100, "module": 1} and run_params("T", None, None) == a)
    LAST_DESIGN["ran"] = "别的任务"
    check("刚才算的已经拿去建了：同名重跑用任务自己的参数", run_params("T", b, None) == b)
    LAST_DESIGN.update(params=None, ran=None)
    check("没有上一次的参数时说清楚", asyncio.run(harmonic_engineer({"base": "last"}))["code"] == "NO_LAST_PARAMS")


def _raises_code(fn):
    try:
        fn()
    except SwError as e:
        return e.code
    return None
