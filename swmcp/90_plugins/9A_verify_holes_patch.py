# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.10 现场验证项与说明】孔位检查、孔壁实测、只发改动；补充给 AI 的说明书和配方参考；离线自测
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----


@verify_case("hole_guard", "孔位：重叠、出边、重复都会拦下，好孔照常", ("check_hole_positions", "check_hole_walls", "sketch.origin", "build_part.hole_pattern.on"))
def _vc_hole_guard(v):
    top = {"face": "top"}

    def plate(name, *ops, d2=False):                         # d2：两边不同深度，配方检查算不出外形，只剩打完之后的实测
        return v.raw("build_part", recipe={"name": name, "ops": [_vsk("s", "Top", _vrect(0, 0, 60, 40)),
                     {"op": "extrude", "id": "b", "sketch": "s", "depth": 15, **({"depth2": 5} if d2 else {})}, *ops]}, preview=False)

    def cut(s):
        return {"op": "cut", "id": "孔" + s, "sketch": s, "end": "through_all", "thread": "none"}
    r = plate("V_出边1", _vsk("h", top, _vcir(29, 10, 6)), cut("h"))
    v.true("画之前拦下：超出边缘", r.get("code") == "INVALID_RECIPE", r.get("error"))
    r = plate("V_好孔", _vsk("h", top, _vcir(20, 10, 6), _vcir(-20, 10, 6)), cut("h"), d2=True)
    v.true("实测：好孔不误报", r.get("success") is True, r.get("error"))
    v.near("两个孔的体积", r["model"]["volume_mm3"], 48000 - 2 * 9 * PI * 20)
    v.shut()
    for name, c, what in (("V_出边2", [_vcir(20, 10, 6), _vcir(29, 10, 6)], "超出边缘"), ("V_孔外", [_vcir(20, 10, 6), _vcir(60, 10, 6)], "孔在零件外")):
        r = plate(name, _vsk("h", top, *c), cut("h"), d2=True)
        v.true(f"实测拦下：{what}", r.get("code") == "HOLE_POSITION", r.get("error") or "没有拦下")
        v.shut()
    r = plate("V_重叠", _vsk("h", top, _vcir(20, 10, 6)), cut("h"), _vsk("g", top, _vcir(16, 10, 6)), cut("g"), d2=True)
    v.true("实测拦下：两孔重叠", r.get("code") == "HOLE_POSITION", r.get("error") or "没有拦下")
    v.shut()
    r = plate("V_沉头", {"op": "template", "name": "hole_pattern", "id": "P", "type": "counterbore", "size": "M4", "on": "right", "origin": "center", "points": [[0, 12], [0, -12]], "depth": 10})
    v.true("侧面从面中心打沉头孔", r.get("success") is True, r.get("error"))
    v.near("沉头孔的体积", r["model"]["volume_mm3"], 60 * 40 * 15 - 2 * PI * (2.25 ** 2 * 10 + (4 ** 2 - 2.25 ** 2) * cbore_depth(4)))
    v.shut()


@verify_case("patch", "只发改动：改一个孔位重建，没建成的零件自动关掉", ("build_part.patch",))
def _vc_patch(v):
    r = v.raw("build_part", recipe={"name": "V_改动", "ops": [_vsk("s", "Top", _vrect(0, 0, 60, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 15, "depth2": 5},
              _vsk("h", {"face": "top"}, _vcir(29, 10, 6)), {"op": "cut", "id": "孔", "sketch": "h", "end": "through_all", "thread": "none"}]}, preview=False)
    v.true("先失败", r.get("success") is False, r.get("code"))
    r = v.do("build_part", recipe={"patch": {"h": {"entities": [_vcir(20, 10, 6)]}}}, preview=False)
    v.near("改好后的体积", r["model"]["volume_mm3"], 48000 - 9 * PI * 20)
    v.shut()


INSTRUCTIONS += """

【孔位和提速（V3.10，优先于上面的旧说法）】
- 打孔坐标：默认是零件坐标，不是面中心坐标。零件从 Y=0 往上长，侧面（front/back/left/right）的 Y 从 0 到高度，不是正负对称。
  在面上打孔最稳的写法是草图加 "origin":"center"，(0,0) 就是这个面的中心；按“离边 10”给尺寸时用 "origin":"corner"，(0,0) 是两个坐标都最小的角。
- 一组孔一步写完：{"op":"template","name":"hole_pattern","id":"孔","type":"clearance|tapped|counterbore|plain","size":"M6","on":"top","origin":"center","points":[[a,b],…]}，
  一圈孔用 "pcd":60,"count":6 代替 points；深度写 depth 或 "through":true。不用再分开写草图和切除。
- 孔重叠、超出边缘、打在零件外面，服务会在画之前或打完后马上拦下，报 INVALID_RECIPE 或 HOLE_POSITION，写明哪个孔、零件范围、怎么改。
  真要切到边上加 "allow_edge":true，真要让孔连通加 "allow_overlap":true。不要为了躲报错随手加这两个。
- 失败或小改动：只发改的那一步，build_part(recipe={"patch":{"ops[3]":{"depth":8}}})，键是第几步（从 0 数）或步骤 id。不要重发整份配方。
- 写配方前不用先查模型、不用先 dry_run；装饰步骤（圆角、倒角、外观）放最后并加 "optional":true。中间过程的调用加 preview=false，最后一次再看图。
- 返回里 timing_ms.modeling 是 SolidWorks 用时，ai_before_this_call 是你上一步思考和写内容的用时。用户问为什么慢，用 server_status(detail=true) 的 time_split 回答。"""

RECIPE_REFERENCE += r"""

## V3.10 新增
- 草图坐标从面上算：{"op":"sketch","id":"h","on":{"face":"right"},"origin":"center","entities":[…]}   center 面中心；corner 两个坐标都最小的角；不写是零件坐标。hole_wizard 也可以写 origin
- 孔组打在任意平面：{"op":"template","name":"hole_pattern","id":"P","type":"tapped","size":"M5","on":"front","origin":"center","points":[[-15,0],[15,0]],"depth":12}   原来的 "y":高度 写法照旧，两种选一种；一圈孔可加 "center":[a,b]
- 孔位检查：cut、hole_wizard、hole_pattern、阵列和镜像都查。放行写 "allow_edge":true（切到边上）、"allow_overlap":true（孔连通），写在切除、草图或阵列那一步
- 只发改动：build_part(recipe={"patch":{"ops[3]":{"depth":8},"孔草图":{"origin":"center"},"ops[6]":null,"ops[4]":[步骤,步骤]}})   不带 op 只改写到的字段，带 op 整步替换，null 删除，数组换成多步；同层可写 name、material
"""


# ---------------- 自测 ----------------
@selftest_case
def _st_v310(check):
    top = {"face": "top"}
    base = [_vsk("s", "Top", _vrect(0, 0, 60, 40)), {"op": "extrude", "id": "b", "sketch": "s", "depth": 20}]

    def bad(*ops):
        try:
            normalize_ops(base + list(ops))
            return ""
        except RecipeError as e:
            return " ".join(e.extra["problems"])

    def cut(s, **k):
        return {"op": "cut", "id": "c" + s, "sketch": s, "end": "through_all", **k}
    check("V3.10 孔位：好孔通过", bad(_vsk("h", top, _vcir(20, 10, 6)), cut("h")) == "")
    check("V3.10 孔位：超出边缘", "超出零件边缘" in bad(_vsk("h", top, _vcir(29, 10, 6)), cut("h")))
    check("V3.10 孔位：两步打的孔重叠", "重叠" in bad(_vsk("h", top, _vcir(20, 10, 6)), cut("h"), _vsk("g", top, _vcir(23, 10, 6)), cut("g")))
    check("V3.10 孔位：沉头孔不算重叠", bad(_vsk("h", top, _vcir(20, 10, 6)), cut("h"), _vsk("g", top, _vcir(20, 10, 11)), {"op": "cut", "sketch": "g", "depth": 6}) == "")
    check("V3.10 孔位：坐标写反给出改法", "[25, 15]" in bad(_vsk("h", top, _vcir(15, 25, 6)), cut("h")))
    check("V3.10 孔位：按面中心写的坐标给出改法", '"origin": "center"' in bad(_vsk("h", {"face": "right"}, _vcir(-5, 15, 6)), cut("h")))
    check("V3.10 孔位：阵列后重叠", "重叠" in bad(_vsk("h", top, _vcir(-20, 0, 6)), cut("h"), {"op": "linear_pattern", "features": ["ch"], "direction": "X", "count": 3, "spacing": 5}))
    check("V3.10 孔位：可以放行", bad(_vsk("h", top, _vcir(29, 10, 6)), cut("h", allow_edge=True)) == "")
    check("V3.10 孔位：外形算不出来时不乱拦", bad({"op": "dome", "face": "right", "height": 5}, _vsk("h", {"face": "right"}, _vcir(10, 25, 6)), cut("h")) == "")
    n = normalize_ops(base + [_vsk("h", top, _vcir(20, 10, 6), _vcir(20, 10, 6)), cut("h")])
    check("V3.10 重合的圆只留一个", len(n[2]["entities"]) == 1 and n.notes)
    keep = dict(LAST_BUILD)
    try:
        LAST_BUILD["recipe"] = {"name": "x", "ops": base}
        p = patch_recipe({"patch": {"b": {"depth": 8}}, "material": "黄铜"})
        check("V3.10 只发改动", p["ops"][1]["depth"] == 8 and p["ops"][1]["sketch"] == "s" and p["material"] == "黄铜" and base[1]["depth"] == 20)
        check("V3.10 改动写错键要报错", _raises(lambda: patch_recipe({"patch": {"ops[7]": {}}})))
    finally:
        LAST_BUILD.update(keep)
    r = slim_result({"success": True, "steps": ["a"], "logs": ["x"], "warnings": [], "model": {"features": [{"name": "孔_牙1", "type": "RevCut"}, {"name": "b", "type": "Extrusion"}]},
                     "timing_ms": {"modeling": 5, "steps": [{"op": "cut", "ms": 3}]}})
    check("V3.10 返回精简", r.get("logs") is None and r["model"]["features"] == ["b"] and r["timing_ms"]["slowest"] == ["cut 3"])
    arc = sketch_loops([("line", (0, 0), (10, 0)), ("arc3", (10, 0), (0, 0), (5, 5))])
    check("V3.10 直线和圆弧连成轮廓", len(arc[1]) == 1 and not arc[2] and _in_poly((5, 2), arc[1][0]) and not _in_poly((5, 6), arc[1][0]))
