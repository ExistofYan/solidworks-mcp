# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.9 现场验证项与说明】run_verify.bat 里新增的检查；补充给 AI 的说明书和配方参考
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
# 答案都能手算。每一项先建一个小零件，再和答案比。


def _vsk(i, on, *ents):
    return {"op": "sketch", "id": i, "on": on, "entities": list(ents)}


def _vcir(x, y, d):
    return {"type": "circle", "center": [x, y], "diameter": d}


def _vrect(x, y, w, h):
    return {"type": "rectangle", "center": [x, y], "width": w, "height": h}


def _vbuild(v, name, ops):
    r = v.do("build_part", recipe={"name": name, "ops": ops}, preview=False)
    return r["model"]


@verify_case("sweep3d", "三维草图加圆截面扫描（弯管），扫描切除", ("sketch3d", "sweep.diameter", "sweep.cut"))
def _vc_sweep3d(v):
    p = {"op": "sketch3d", "id": "p", "points": [[0, 0, 0], [0, 60, 0], [50, 60, 0], [50, 60, 40]], "radius": 10}
    r = _vbuild(v, "V_弯管", [p, {"op": "sweep", "id": "w", "path": "p", "diameter": 6}])
    v.near("弯管体积＝截面×路径长", r["volume_mm3"], 9 * PI * (50 + 30 + 30 + 10 * PI), rel=1e-3)
    v.shut()
    r = v.raw("build_part", recipe={"name": "V_弯太急", "ops": [{**p, "radius": 2}, {"op": "sweep", "path": "p", "diameter": 6}]}, preview=False)
    v.true("弯太急会被拒绝", r.get("success") is False, r.get("error"))
    v.shut()
    r = v.block("V_扫描切除", 60, 40, 20, [{"op": "sketch3d", "id": "q", "points": [[-40, 10, 0], [40, 10, 0]]}, {"op": "sweep", "path": "q", "diameter": 8, "cut": True}])["model"]
    v.near("切掉一条圆孔", r["volume_mm3"], 48000 - 16 * PI * 60, rel=1e-3)


@verify_case("revolve2", "旋转：双向、对称、薄壁内外、指定轴", ("revolve.angle2", "revolve.midplane", "revolve.thin", "revolve.axis", "axis.points"))
def _vc_revolve2(v):
    ring = {"type": "polyline", "closed": True, "points": [[10, 0], [10, 20], [15, 20], [15, 0]]}
    cl = {"type": "centerline", "from": [0, 0], "to": [0, 50]}
    full = PI * 125 * 20
    for title, op, ents, extra, want in (
            ("双向 90+30", {"angle": 90, "angle2": 30}, [ring, cl], [], full / 3), ("对称 120", {"angle": 120, "midplane": True}, [ring, cl], [], full / 3),
            ("用两点轴转 180", {"angle": 180, "axis": "a"}, [ring], [{"op": "axis", "id": "a", "points": [[0, 0, 0], [0, 9, 0]]}], full / 2)):
        r = _vbuild(v, "V_旋转", [_vsk("r", "Front", *ents), *extra, {"op": "revolve", "id": "R", "sketch": "r", **op}])
        v.near(f"{title}：体积", r["volume_mm3"], want)
        v.shut()
    line = {"type": "polyline", "closed": False, "points": [[20, 0], [20, 30]]}
    for side, (a, b) in {"outer": (22, 20), "inner": (20, 18), "both": (21, 19)}.items():
        r = _vbuild(v, "V_薄壁", [_vsk("r", "Front", line, cl), {"op": "revolve", "id": "R", "sketch": "r", "thin": {"thickness": 2, "side": side}}])
        v.near(f"薄壁 {side}：体积", r["volume_mm3"], PI * (a * a - b * b) * 30)
        v.shut()


@verify_case("chamfer2", "不对称倒角：指定哪一边是哪个尺寸", ("chamfer.distance2",))
def _vc_chamfer2(v):
    r = _vbuild(v, "V_倒角", [_vsk("s", "Top", _vcir(0, 0, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 30},
                            {"op": "chamfer", "id": "c", "distance": 3, "distance2": 1, "along": "Y", "edges": {"of_face": "top"}}])
    v.near("沿轴向 3、径向 1", r["volume_mm3"], PI * 400 * 30 - PI * 3 * (20 - 1 / 3))


@verify_case("datum2", "中间面；按圆柱面和直边建轴", ("plane.mid", "axis.face", "axis.edge"))
def _vc_datum2(v):
    r = v.block("V_基准", 60, 40, 20, [{"op": "plane", "id": "m", "mid": ["Top", {"face": "top"}]}, _vsk("k", "m", _vcir(100, 0, 10)), {"op": "extrude", "id": "e", "sketch": "k", "depth": 40, "merge": False},
                                     {"op": "axis", "id": "a1", "face": {"type": "cylinder", "radius": 5}}, {"op": "axis", "id": "a2", "edge": {"type": "line", "parallel": "X", "near": [0, 20, 20]}}])["model"]
    v.near("中间面高 10，圆柱从 10 到 50", r["box_mm"][4], 50, ab=0.01)
    v.true("两根轴都在", {"a1", "a2"} <= {f["name"] for f in v.do("document_tools", action="features")["features"]})


@verify_case("pattern2", "阵列：跳过指定位置、绕任意孔、几何阵列", ("circular_pattern.skip", "linear_pattern.skip", "circular_pattern.axis", "circular_pattern.geometry"))
def _vc_pattern2(v):
    hole = [_vsk("h", "Top", _vcir(12, 0, 4)), {"op": "cut", "id": "孔", "sketch": "h", "end": "through_all_both", "thread": "none"}]
    cyl = [_vsk("s", "Top", _vcir(0, 0, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 30}]
    r = _vbuild(v, "V_圆周", [*cyl, *hole, {"op": "circular_pattern", "id": "P", "features": ["孔"], "count": 6, "skip": [3, 5]}])
    v.near("6 个跳过 2 个", r["volume_mm3"], PI * 400 * 30 - 4 * PI * 4 * 30)
    v.shut()
    r = _vbuild(v, "V_圆周", [*cyl, *hole, {"op": "circular_pattern", "id": "P", "features": ["孔"], "count": 6, "geometry": True}])
    v.near("几何阵列 6 个", r["volume_mm3"], PI * 400 * 30 - 6 * PI * 4 * 30)
    v.shut()
    g = {"op": "linear_pattern", "id": "L", "features": ["孔"], "direction": "X", "count": 4, "spacing": 12, "direction2": "Z", "count2": 3, "spacing2": 10}
    r = v.block("V_线性", 60, 40, 20, [_vsk("h", "Top", _vcir(-24, -12, 4)), {"op": "cut", "id": "孔", "sketch": "h", "end": "through_all_both", "thread": "none"}, {**g, "skip": [[2, 1]]}])["model"]
    v.near("4×3 跳过 1 个", r["volume_mm3"], 48000 - 11 * PI * 4 * 20)
    q = v.do("measure", a={"rays": [{"from": [x, 30, z], "dir": "-Y"} for x, z in ((-12, -12), (-24, -2), (0, -12))]})["results"]
    v.true("跳过的正是 X 方向第 2 个", [bool(x["walls_mm"]) for x in q] == [True, False, False], q)
    v.shut()
    r = v.block("V_偏心", 100, 100, 10, [_vsk("h", "Top", _vcir(20, 10, 10)), {"op": "cut", "id": "大孔", "sketch": "h", "end": "through_all_both", "thread": "none"}, _vsk("h2", "Top", _vcir(35, 10, 4)),
                                       {"op": "cut", "id": "小孔", "sketch": "h2", "end": "through_all_both", "thread": "none"},
                                       {"op": "circular_pattern", "id": "P", "features": ["小孔"], "count": 4, "axis": {"face": {"type": "cylinder", "radius": 5}}}])["model"]
    v.near("绕偏心孔 4 个", r["volume_mm3"], 100000 - PI * 250 - 4 * PI * 40)


@verify_case("loft2", "放样：带引导线、带中心线、放样切除", ("loft.guides", "loft.centerline", "loft.cut"))
def _vc_loft2(v):
    base = [_vsk("a", "Top", _vrect(0, 0, 40, 40)), {"op": "plane", "id": "P", "base": "Top", "offset": 30}, _vsk("b", "P", _vrect(0, 0, 20, 20))]
    for title, extra, op in (("引导线", [{"op": "sketch3d", "id": "g", "points": [[20, 0, 20], [10, 30, 10]]}], {"guides": ["g"]}), ("中心线", [{"op": "sketch3d", "id": "c", "points": [[0, 0, 0], [0, 30, 0]]}], {"centerline": "c"})):
        r = _vbuild(v, "V_放样", [*base, *extra, {"op": "loft", "id": "L", "profiles": ["a", "b"], **op}])
        v.near(f"{title}：棱台体积", r["volume_mm3"], 28000, rel=1e-3)
        v.shut()
    r = v.block("V_放样切除", 60, 60, 30, [*base, {"op": "loft", "id": "L", "profiles": ["a", "b"], "cut": True}])["model"]
    v.near("切掉棱台", r["volume_mm3"], 3600 * 30 - 28000, rel=1e-3)


@verify_case("helix2", "螺旋线：左旋和右旋方向、锥形、平面螺旋", ("helix.left", "helix.taper", "helix.spiral", "helix"))
def _vc_helix2(v):
    turn = {}
    for left in (False, True):
        r = _vbuild(v, "V_弹簧", [{"op": "helix", "id": "h", "diameter": 20, "pitch": 12, "height": 24, "left": left}, {"op": "sweep", "id": "w", "path": "h", "diameter": 3}])
        v.near("弹簧体积", r["volume_mm3"], 2.25 * PI * 2 * math.hypot(20 * PI, 12), rel=0.01)
        at = []
        for y in (4.5, 6.0):                                # 差 1/8 圈，比较钢丝所在的方位
            q = v.do("measure", a={"fan": {"center": [0, y, 0], "axis": "Y", "count": 360}})
            hit = [x["ray"] for x in q["results"] if x["walls_mm"]]
            v.true(f"Y={y} 处量到钢丝", bool(hit), q.get("note"))
            z = sum(complex(math.cos(k * DEG), math.sin(k * DEG)) for k in hit)
            at.append(math.degrees(math.atan2(z.imag, z.real)))
        turn[left] = (at[1] - at[0] + 180) % 360 - 180
        v.shut()
    v.near("右旋：升高 1/8 螺距转的角度（X→Z 为正）", turn[False], -45, ab=2)
    v.near("左旋", turn[True], 45, ab=2)
    _vbuild(v, "V_锥螺旋", [{"op": "helix", "id": "h", "diameter": 20, "pitch": 5, "height": 20, "taper": -5}, {"op": "helix", "id": "k", "diameter": 10, "pitch": 4, "turns": 3, "spiral": True}])
    v.true("锥形和平面螺旋都已建成", {"h", "k"} <= {f["name"] for f in v.do("document_tools", action="features")["features"]})


@verify_case("native_thread", "试用 SolidWorks 自带螺纹特征，和环槽牙比用时", ("thread.native",))
def _vc_native(v):
    ms = {}
    for mode in ("ring", "native"):
        r = v.do("build_part", recipe={"name": f"V_螺纹_{mode}", "ops": [_vsk("s", "Top", _vrect(0, 0, 40, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 12}, _vsk("h", "Top", _vcir(0, 0, 5)),
                                                                  {"op": "cut", "id": "底孔", "sketch": "h", "end": "through_all_both", "thread": "none"}, {"op": "thread", "id": "T", "size": "M6", "of": "底孔", "mode": mode}]}, preview=False)
        ms[mode] = next((t["ms"] for t in r.get("timing") or [] if t.get("op") == "thread"), None)
        cut = 40 * 40 * 12 - PI * 6.25 * 12 - r["model"]["volume_mm3"]
        v.notes.append(f"{mode}：切除 {cut:.2f} mm³，用时 {ms[mode]} ms")
        v.true(f"{mode} 切出了牙", cut > 5, cut)
        if mode == "native":
            v.true("没有退回环槽牙", not any("改用环槽牙" in str(w) for w in r.get("warnings") or []), r.get("warnings"))
        v.shut()


@verify_case("rays", "射线量壁厚，拔模检查", ("measure.ray", "measure.fan", "validate_model.draft"))
def _vc_rays(v):
    _vbuild(v, "V_杯", [_vsk("s", "Top", _vcir(0, 0, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 30}, _vsk("h", {"face": "top"}, _vcir(0, 0, 30)), {"op": "cut", "id": "c", "sketch": "h", "depth": 25}])
    r = v.do("measure", a={"fan": {"center": [0, 15, 0], "axis": "Y", "count": 24}})
    v.near("侧壁最薄", r["thickness_mm"]["min"], 5, ab=1e-3)
    v.near("侧壁最厚", r["thickness_mm"]["max"], 5, ab=1e-3)
    r = v.do("measure", a={"rays": [{"from": [0, 50, 0], "dir": "-Y"}, {"from": [-50, 15, 0], "dir": "X"}]})["results"]
    v.near("底厚", (r[0]["walls_mm"] or [None])[0], 5, ab=1e-3)
    v.true("横穿：壁 5、空 30、壁 5", [round(x, 3) for x in r[1]["walls_mm"] + r[1]["gaps_mm"]] == [5, 5, 30], r[1])
    d = {"draft": {"pull": "Y", "min_deg": 1}}
    pick = lambda q: next(c for c in q["checks"] if c["name"].startswith("拔模"))           # noqa: E731
    v.true("直壁杯子：外圆和内孔拔模不够", pick(v.do("validate_model", expect=d))["no_draft_count"] == 2)
    v.shut()
    _vbuild(v, "V_拔模台", [_vsk("s", "Top", _vrect(0, 0, 40, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 20, "draft": 3}])
    v.true("3° 台子通过 1° 检查", pick(v.do("validate_model", expect=d))["ok"])
    v.true("通不过 5° 检查", pick(v.do("validate_model", expect={"draft": {"pull": "Y", "min_deg": 5}}))["no_draft_count"] == 4)


@verify_case("body_roll", "实体显隐改名；退回栏；没有面的特征", ("document_tools.body", "document_tools.rollback", "document_tools.features"))
def _vc_body_roll(v):
    v.block("V_实体", 20, 20, 10, [_vsk("s2", "Top", _vrect(60, 0, 10, 10)), {"op": "extrude", "id": "b2", "sketch": "s2", "depth": 10, "merge": False}])
    small = min(v.do("inspect_model", what=["bodies"])["bodies"], key=lambda b: b["volume_mm3"])["name"]
    r = v.do("document_tools", action="body", name=small, new_name="小块", value="hide")
    v.true("只隐藏了小块", r["hidden_bodies"] == ["小块"], r["hidden_bodies"])
    r = v.do("document_tools", action="body", name="小块", value="show")
    v.true("又显示了", r["hidden_bodies"] == [])
    r = v.do("document_tools", action="rollback", name="b2", value="before")
    v.near("退回到小块之前", r["volume_mm3"], 4000)
    r = v.do("document_tools", action="rollback", value="end")
    v.near("移回最后", r["volume_mm3"], 5000)
    f = v.do("document_tools", action="features")["features"]
    v.true("两个拉伸都有面，没有误报", all(x.get("faces", 0) > 0 and not x.get("no_geometry") for x in f if x["name"] in ("b1", "b2")), f)


@verify_case("aim", "截图：对准某个特征、从指定方向看", ("screenshot.focus", "screenshot.direction"))
def _vc_aim(v):
    v.block("V_视角", 60, 40, 20, [_vsk("s2", {"face": "top"}, _vcir(20, 0, 8)), {"op": "extrude", "id": "小台", "sketch": "s2", "depth": 5}])
    a = v.do("screenshot", direction=[1, 1, 1])
    b = v.do("screenshot", direction=[1, 1, 1], focus={"feature": "小台"})
    v.true("两张图都在，内容不同", Path(a["file"]).is_file() and Path(b["file"]).is_file() and (a["file"] == b["file"] or Path(a["file"]).read_bytes() != Path(b["file"]).read_bytes()), [a["file"], b["file"]])


@verify_case("drawing2", "工程图：单个视图比例、带进模型尺寸、标注清单", ("drawing_edit.move_view.scale", "drawing_edit.import_annotations", "inspect_model.annotations"))
def _vc_drawing2(v):
    v.do("create_drawing", source=v.need("block"), sheet="A3", views=["front", "top"], import_dimensions=False, preview=False)
    r = v.do("drawing_edit", items=[{"do": "move_view", "view": "front", "scale": "1:2"}], preview=False)["results"][0]
    v.true("主视图比例 1:2", r.get("scale") == "1:2", r)
    r = v.do("drawing_edit", items=[{"do": "import_annotations", "types": ["dims"]}], preview=False)["results"][0]
    v.true("带进了尺寸", r.get("added", 0) >= 3, r)
    a = v.do("inspect_model", what=["annotations"])["annotations"]
    vals = {round(x["value"], 3) for x in a if x["type"] == "dimension" and "value" in x}
    v.true("清单里有 60 和 40", {60.0, 40.0} <= vals, sorted(vals))


INSTRUCTIONS += """

【补充能力（V3.9）】工具没有增加，都是原有工具的新写法：
- 弯管、线缆、把手：配方里先写 sketch3d（三维折线或样条，折线用 radius 倒圆角），再写 sweep 加 diameter（圆截面，不用画截面草图）。挖油道、线槽加 "cut":true。
- 弹簧：helix（left 左旋、taper 锥形）加 sweep 的 diameter。
- 放样带引导线 guides、中心线 centerline；放样切除加 "cut":true。
- 量壁厚：measure({"fan":{"center":[0,10,0],"axis":"Y","count":36}}) 或 {"rays":[…]}。结果只代表射线经过的位置，不要说成“整件最小壁厚”。
- 铸件、注塑件：validate_model(expect={"draft":{"pull":"Y","min_deg":1}}) 找拔模不够的面。不检查倒扣，要如实告诉用户。
- 看清局部：screenshot(focus={"feature":"id"})，换角度用 direction=[1,0.5,1]。
- 实体显隐、改名：document_tools(action="body")；看某一步之前的样子：document_tools(action="rollback", value="before", name=特征)，看完必须移回 value="end" 再保存。
- 特征清单里 no_geometry=true 表示这个特征没有留下任何面，多半没起作用，要查原因。
- 工程图：move_view 可写 scale；import_annotations 把零件里的尺寸和标注带到图上；inspect_model(what=["annotations"]) 列出图上全部标注。
- job_status() 不写任务名，列出全部任务。"""

RECIPE_REFERENCE += r"""

## V3.9 新增
- 三维路径：{"op":"sketch3d","id":"p","points":[[0,0,0],[0,60,0],[50,60,0],[50,60,40]],"radius":10}   过点样条写 "curve":"spline"（不写 radius）
- 圆截面扫描：{"op":"sweep","id":"管","path":"p","diameter":6}   path 可用草图、sketch3d、helix 的 id；"cut":true 为扫描切除；路径圆角必须不小于截面半径
- 螺旋线：{"op":"helix","id":"h","diameter":20,"pitch":5,"height":30,"left":true,"taper":-5}   taper 正数越往上越大；画在别的面上写 "plane":"Front"
- 平面螺旋：{"op":"helix","id":"h","diameter":10,"pitch":4,"turns":3,"spiral":true}
- 基准轴：{"op":"axis","id":"a","face":{"type":"cylinder","radius":5}} / "edge":直边选择器 / "points":[[0,0,0],[0,9,0]]
- 中间面：{"op":"plane","id":"m","mid":["Top",{"face":"top"}]}
- 旋转：加 "angle2":30（反方向）、"midplane":true（两侧对称）、"axis":"a"（用基准轴，草图里就不用画 centerline）、"thin":{"thickness":2,"side":"outer|inner|both"}（轮廓可以不封闭）
- 不对称倒角：{"op":"chamfer","distance":3,"distance2":1,"along":"Y","edges":…}   along 说明 distance 沿哪个方向量
- 放样：加 "guides":["g1"]、"centerline":"c"、"closed":true、"cut":true
- 阵列：加 "skip":[3,5]（从 1 数，1 是原来的），双向线性阵列写 "skip":[[2,1]]；"geometry":true 为几何阵列（重建快，不重新计算终止条件）；圆周阵列的 "axis" 可写 {"face":圆柱面选择器}
- 试用 SolidWorks 自带螺纹：{"op":"thread","size":"M6","of":"底孔","mode":"native"}   真实螺旋牙，比默认做法慢，做不成会自动退回环槽牙；只在用户要求时用
"""
