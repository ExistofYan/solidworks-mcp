# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.13] 改现有零件的现场验证和自测：先建一个小零件存盘关闭，当作“别人画的零件”再打开修改，答案都能手算
# ---- 以上为模块说明 ----

_X_PLATE = [_vsk("板草图", "Top", _vrect(0, 0, 100, 60)), {"op": "extrude", "id": "板", "sketch": "板草图", "depth": 20}]
_X_HOLES = [_vsk("孔草图", "Top", _vcir(20, 10, 8), _vcir(-20, 10, 8)), {"op": "cut", "id": "盲孔", "sketch": "孔草图", "depth": 10, "thread": "none"}]
_X_VOL = 100 * 60 * 20


def _vexisting(v, name, ops) -> str:
    """建好、存盘、关闭：之后再打开时服务不认识它，和工程师自己画的零件一样。"""
    v.do("build_part", recipe={"name": name, "ops": ops}, preview=False)
    p = v.save(name)
    v.shut()
    return p


def _vmodify(v, path, ops=None, dimensions=None, **k) -> dict:
    h = sha256_of(path)
    r = v.do("modify_part", path=path, ops=ops, dimensions=dimensions, preview=False, **k)
    v.true("原件没有变", sha256_of(path) == h and r["file"] != path)
    return r


def _vset(feature, **s):
    return {"op": "edit_feature", "feature": feature, "set": s}


@verify_case("read_existing", "看懂现有零件：拉到哪、多深、每个孔的位置，不把轴当成孔", ("modify_part", "inspect_model.settings", "inspect_model.holes"))
def _vc_read_existing(v):
    p = _vexisting(v, "V_现有件_读", [*_X_PLATE, *_X_HOLES, _vsk("柱草图", {"face": "top"}, _vcir(0, -15, 12)), {"op": "extrude", "id": "圆柱", "sketch": "柱草图", "depth": 5}])
    r = v.do("modify_part", path=p, preview=False)
    f = {x["name"]: x for x in r["features"]}
    v.true("板厚 20", f["板"].get("settings", {}).get("end") == "blind", f["板"])
    v.near("板的深度", f["板"]["settings"].get("depth"), 20)
    v.near("盲孔的深度", f["盲孔"]["settings"].get("depth"), 10)
    v.true("只列出两个 Φ8 孔，圆柱凸台不算孔", len(r["holes"]) == 1 and r["holes"][0]["count"] == 2 and abs(r["holes"][0]["diameter"] - 8) < 1e-6, r["holes"])
    v.true("孔的位置", sorted((round(a[0], 3), round(a[2], 3)) for a in r["holes"][0]["at"]) == [(-20, 10), (20, 10)], r["holes"][0]["at"])
    v.near("孔长", r["holes"][0].get("length"), 10)
    v.true("孔归属的特征", r["holes"][0]["feature"] == "盲孔", r["holes"][0]["feature"])
    v.shut()


@verify_case("modify_feature", "改现有特征：盲孔改贯穿、改深度、圆角改半径和加边、阵列改数量；原件不变", ("modify_part", "edit_feature"))
def _vc_modify_feature(v):
    p = _vexisting(v, "V_现有件_特征", [*_X_PLATE, *_X_HOLES, {"op": "fillet", "id": "圆角", "radius": 2, "edges": {"near": [50, 10, 30]}},
                                    _vsk("小孔草图", "Top", _vcir(-30, -15, 4)), {"op": "cut", "id": "小孔", "sketch": "小孔草图", "end": "through_all", "thread": "none"},
                                    {"op": "linear_pattern", "id": "小孔阵列", "features": ["小孔"], "direction": "X", "count": 3, "spacing": 12}])
    c, a = 1 - PI / 4, 16 * PI

    def vol(depth=10.0, fillet=4 * c * 20, n=3):
        return _X_VOL - 2 * a * depth - fillet - n * 4 * PI * 20
    r = _vmodify(v, p, [_vset("盲孔", end="through_all")])
    v.near("盲孔改贯穿后的体积", r["model"]["volume_mm3"], vol(20))
    v.true("返回里写明改了什么", any(x["feature"] == "盲孔" and x["changed"].get("end") == ["blind", "through_all"] for x in r["differences"].get("settings", [])), r["differences"].get("settings"))
    v.shut()
    r = _vmodify(v, p, [_vset("盲孔", depth=6), _vset("圆角", radius=3)])
    v.near("改深度和圆角半径后的体积", r["model"]["volume_mm3"], vol(6, 9 * c * 20))
    v.shut()
    r = _vmodify(v, p, [_vset("圆角", add_edges={"near": [-50, 10, 30]})])
    v.near("圆角多加一条边后的体积", r["model"]["volume_mm3"], vol(fillet=8 * c * 20))
    v.shut()
    r = _vmodify(v, p, [_vset("小孔阵列", count=5, spacing=10)])
    v.near("阵列 3 个改成 5 个后的体积", r["model"]["volume_mm3"], vol(n=5))
    v.shut()


@verify_case("modify_wizard_hole", "改现有标准孔：M6 改 M8，深度不变", ("modify_part", "edit_feature.size"))
def _vc_modify_wizard(v):
    p = _vexisting(v, "V_现有件_标准孔", [*_X_PLATE, {"op": "hole_wizard", "id": "螺纹孔", "kind": "tapped", "size": "M6", "on": "top", "points": [[40, 20], [-40, 20]], "depth": 15}])
    d = {round(h["diameter"], 2) for h in v.do("modify_part", path=p, preview=False)["holes"]}
    v.true("原来是 Φ5 底孔", d == {5.0}, d)
    v.shut()
    r = _vmodify(v, p, [_vset("螺纹孔", size="M8")])
    s = next(x for x in v.do("inspect_model", what=["settings"])["settings"] if x["name"] == "螺纹孔")["settings"]
    v.true("规格读回是 M8", s.get("size") == "M8", s)
    v.near("深度没有跟着变", s.get("depth"), 15)
    v.true("底孔变成 Φ6.8", {round(h["diameter"], 1) for h in v.do("inspect_model", what=["holes"])["holes"]} == {6.8}, r["differences"].get("holes"))
    v.shut()


@verify_case("modify_hole", "挪现有的孔、改孔径：没标尺寸的和标了尺寸的都能挪", ("modify_part", "edit_hole"))
def _vc_modify_hole(v):
    def at(r):
        return sorted((round(a[0], 3), round(a[2], 3), round(h["diameter"], 3)) for h in v.do("inspect_model", what=["holes"])["holes"] for a in h["at"])
    p = _vexisting(v, "V_现有件_孔", [*_X_PLATE, *_X_HOLES])
    r = _vmodify(v, p, [{"op": "edit_hole", "at": [20, 0, 10], "move": [5, 0, -12]}])
    v.true("没标尺寸：只有一个孔动了", at(r) == [(-20, 10, 8), (25, -2, 8)], at(r))
    v.shut()
    r = _vmodify(v, p, [{"op": "edit_hole", "at": [-20, 0, 10], "diameter": 10}])
    v.true("只改一个孔的直径", at(r) == [(-20, 10, 10), (20, 10, 8)], at(r))
    v.shut()
    sk = {**_X_HOLES[0], "entities": [{**_vcir(20, 10, 8), "id": "A"}, {**_vcir(-20, 10, 8), "id": "B"}],
          "dims": [{"of": ["A.center", "origin"], "type": "horizontal", "value": 20, "name": "甲X"}, {"of": ["A.center", "origin"], "type": "vertical", "value": 10, "name": "甲Z"},
                   {"of": ["B.center", "origin"], "type": "horizontal", "value": 20, "name": "乙X"}, {"of": ["B.center", "origin"], "type": "vertical", "value": 10, "name": "乙Z"},
                   {"of": ["A"], "type": "diameter", "value": 8, "name": "甲径"}, {"of": ["B"], "type": "diameter", "value": 8, "name": "乙径"}]}
    p = _vexisting(v, "V_现有件_标尺寸", [*_X_PLATE, sk, _X_HOLES[1]])
    r = _vmodify(v, p, [{"op": "edit_hole", "at": [20, 0, 10], "move": [5, 0, 4], "diameter": 9}])
    v.true("标了尺寸：改对应的尺寸，另一个孔不动", at(r) == [(-20, 10, 8), (25, 14, 9)], at(r))
    v.shut()


@verify_case("modify_safe", "改不成时不留半成品：副本删除、原件不变；查出还在用原件的装配体", ("modify_part", "modify_part.used_by"))
def _vc_modify_safe(v):
    p = _vexisting(v, "V_现有件_安全", [*_X_PLATE, *_X_HOLES, {"op": "fillet", "id": "圆角", "radius": 2, "edges": {"near": [50, 10, 30]}}])
    h, before = sha256_of(p), set(Path(p).parent.iterdir())
    r = v.raw("modify_part", path=p, ops=[_vset("盲孔", end="through_all"), _vset("圆角", radius=200)], preview=False)
    v.true("第二步做不出来，整个退回", r.get("success") is False and r.get("copy_deleted") is True, r.get("error"))
    v.refuse("modify_part", "HOLE_POSITION", path=p, ops=[{"op": "edit_hole", "at": [20, 0, 10], "move": [28, 0, 0]}], preview=False)
    v.refuse("modify_part", "HOLE_NOT_FOUND", path=p, ops=[{"op": "edit_hole", "at": [0, 0, 0], "move": [5, 0, 0]}], preview=False)
    v.true("没有留下多余的文件，原件没有变", sha256_of(p) == h and {x for x in Path(p).parent.iterdir() if not x.name.startswith("~$")} == {x for x in before if not x.name.startswith("~$")})
    a = f"V_现有件_装配_{int(time.time())}"
    v.do("create_assembly", components=[p], name=a, save_as=a, preview=False)
    v.shut()
    r = _vmodify(v, p, [_vset("盲孔", depth=5)])
    v.true("查出装配体还在用原件", [Path(x).stem for x in r["used_by"]["still_use_original"]] == [a], r["used_by"])
    v.shut()


# ---------------- 自测 ----------------
@selftest_case
def _st_existing(check):
    def why(op):
        try:
            normalize_ops([op], known=False)
            return ""
        except RecipeError as e:
            return " ".join(e.extra["problems"])
    ok = [_vset("切除-拉伸1", end="through_all"), _vset("圆角1", radius=3, add_edges={"near": [1, 2, 3]}, remove_edges=[[0, 0, 0]]), _vset("孔1", size="M8", through_all=True), _vset("阵列1", count=4, equal=True),
          {"op": "edit_hole", "at": [1, 2, 3], "move": [5, 0, 0]}, {"op": "edit_hole", "at": [[1, 2, 3], [4, 5, 6]], "diameter": 8}, {"op": "edit_hole", "at": [1, 2, 3], "to": [4, 5, 6]},
          {"op": "sketch_edit", "sketch": "草图1", "draw": [_vcir(0, 0, 5)]}, {"op": "sketch_edit", "sketch": "草图1", "edits": [{"do": "move", "of": ["直线1"], "by": [1, 2]}, {"do": "resize", "of": ["圆弧1"], "diameter": 5}]}]
    check("改现有零件：正确写法都通过", not [w for o in ok if (w := why(o))])
    bad = [_vset("a"), _vset("a", color=1), _vset("a", end="up_to_surface"), _vset("a", depth=-1), _vset("a", count=1), _vset("a", add_edges={"index": 3}), _vset("a", through_all=True, depth=5), _vset("a", standard="abc"),
           {"op": "edit_hole", "at": [1, 2], "move": [1, 0, 0]}, {"op": "edit_hole", "at": [1, 2, 3]}, {"op": "edit_hole", "at": [1, 2, 3], "move": [1, 0, 0], "to": [1, 2, 3]}, {"op": "edit_hole", "at": [[1, 2, 3], [4, 5, 6]], "to": [1, 2, 3]},
           {"op": "sketch_edit", "sketch": "草图1", "edits": [{"do": "move", "of": []}]}, {"op": "sketch", "id": "s", "on": "Top", "entities": [_vcir(0, 0, 5)], "draw": [_vcir(0, 0, 5)]}]
    check("改现有零件：错误写法都说明原因", not [o for o in bad if not why(o)])
    f = {"feature": "孔", "length": 10, "diameter": 8, "axis": "Y"}
    g = group_holes([{**f, "at": [1, 2, 3]}, {**f, "at": [4, 2, 3]}, {**f, "diameter": 6, "at": [0, 0, 0]}])
    check("改现有零件：一样的孔合成一行", [x["count"] for x in g] == [2, 1] and g[0]["at"] == [[1, 2, 3], [4, 2, 3]])
    d = diff_holes(g, group_holes([{**f, "at": [1, 2, 3]}, {**f, "at": [5, 2, 3]}, {**f, "diameter": 6, "at": [0, 0, 0]}]))
    check("改现有零件：只列出变了的孔", d == {"before": [{"at": [4, 2, 3], "diameter": 8}], "after": [{"at": [5, 2, 3], "diameter": 8}]})
    s = diff_settings([{"name": "切", "settings": {"end": "blind", "depth": 5}}, {"name": "圆角"}], [{"name": "切", "settings": {"end": "through_all"}}, {"name": "圆角"}])
    check("改现有零件：设置前后对比", s == [{"feature": "切", "changed": {"end": ["blind", "through_all"], "depth": [5, None]}}])
    tmp = Path(tempfile.mkdtemp())
    try:
        names = []
        for n in ("支架.SLDPRT", "支架.SLDPRT", "支架_改2.SLDPRT"):
            k = copy_name(Path(n), tmp)
            (tmp / f"{k}.SLDPRT").touch()
            names.append(k)
        check("改现有零件：副本自动取名不重复", names == ["支架_改", "支架_改2", "支架_改3"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("改现有零件：每类特征都有读和写", all(k in _SETTING_READERS and k in _SETTING_WRITERS for k in EDIT_KEYS))
