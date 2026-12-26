# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【服务：HTTP 鉴权、日志、自测、main 入口】自测
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Self-test (no SolidWorks needed)
# --------------------------------------------------------------------------
def selftest() -> int:
    fails = []

    def check(name, cond, detail=""):
        print(("  ok  " if cond else "  FAIL") + "  " + name + (f"：{detail}" if detail != "" and not cond else ""))
        if not cond:
            fails.append(name)

    def _raises(fn):
        try:
            fn()
        except Exception:
            return True
        return False

    print("自测开始")
    # coordinate mapping
    p = map_point_to_model((10, 20), [0, 0.005, 0], [0, 1, 0])
    check("上视面 [X,Z] 映射", all(abs(a - b) < 1e-12 for a, b in zip(p, [0.01, 0.005, 0.02])))
    p = map_point_to_model((3, 4), [0.05, 0, 0], [1, 0, 0])
    check("侧面 [Y,Z] 映射", all(abs(a - b) < 1e-12 for a, b in zip(p, [0.05, 0.003, 0.004])))
    p = map_point_to_model((1, 2, 9), [0, 0, 0], [0, 0, 1])
    check("三维点投影", abs(p[2]) < 1e-12 and abs(p[0] - 0.001) < 1e-12)
    # entities
    check("矩形 = 4 条线", len(expand_entity({"type": "rectangle", "center": [0, 0], "width": 10, "height": 5})) == 4)
    pg = expand_entity({"type": "polygon", "center": [0, 0], "sides": 6, "across_flats": 20})
    xs = [s[1][0] for s in pg]
    check("六边形对边距", len(pg) == 6 and abs(max(xs) - 20 / math.sqrt(3)) < 1e-9)
    sl = expand_entity({"type": "slot", "start": [-10, 0], "end": [10, 0], "width": 6})
    check("槽口 2 线 2 弧", [s[0] for s in sl] == ["line", "arc3", "line", "arc3"] and abs(sl[1][3][0] - 13) < 1e-9)
    cp = expand_entity({"type": "circle_pattern", "pcd": 90, "count": 6, "diameter": 11})
    check("圆周孔 6 个", len(cp) == 6 and abs(math.hypot(*cp[0][1]) - 45) < 1e-9)
    check("矩阵孔 3×2", len(expand_entity({"type": "circle_grid", "nx": 3, "ny": 2, "dx": 20, "dy": 15,
                                          "diameter": 5})) == 6)
    arc = expand_entity({"type": "arc", "center": [0, 0], "start": [10, 0], "end": [0, 10]})[0]
    check("圆心弧中点", abs(arc[3][0] - 10 * math.cos(math.pi / 4)) < 1e-9)
    sp = expand_entity({"type": "spline", "points": [[0, 0], [10, 5], [20, 0]], "closed": True})
    check("闭合样条", sp[0][0] == "spline" and sp[0][2] is True and len(sp[0][1]) == 3)
    el = expand_entity({"type": "ellipse", "center": [0, 0], "major": 40, "minor": 20, "rotation": 90})
    check("椭圆长轴旋转 90°", abs(el[0][2][1] - 20) < 1e-9 and abs(el[0][3][0] + 10) < 1e-9)
    rr = expand_entity({"type": "rounded_rectangle", "center": [0, 0], "width": 40, "height": 20, "radius": 5})
    check("圆角矩形 4 线 4 弧且首尾相接", len(rr) == 8 and all(rr[i][2] == rr[(i + 1) % 8][1] for i in range(8)))
    mi = expand_entity({"type": "mirror", "flip": "a", "entities": [
        {"type": "polyline", "closed": False, "points": [[0, 0], [30, 0], [30, 10], [0, 20]]},
        {"type": "circle", "center": [15, 8], "diameter": 4}]})
    check("草图镜像：半边 3 线 + 镜像 3 线 + 2 圆", len(mi) == 8 and sum(1 for p in mi if p[0] == "circle") == 2)
    mi2 = expand_entity({"type": "mirror", "flip": "b", "entities": [{"type": "line", "from": [-5, 0], "to": [5, 0]}]})
    check("轴上线段不重复", len(mi2) == 1)
    check("颜色：中文名/十六进制/玻璃透明", parse_color("天蓝色")[0] == (110, 180, 240)
          and parse_color("#FF8000")[0] == (255, 128, 0) and parse_color("玻璃")[1] > 0)
    cv = color_values([255, 0, 0])
    check("颜色值数组 9 项", len(cv) == 9 and cv[0] == 1.0)
    # V3: ISO 286 (values from the GB/T 1800.2 tables)
    for size, code, up, lo in [(50, "H7", 0.025, 0), (30, "g6", -0.007, -0.020), (40, "k6", 0.018, 0.002),
                               (25, "f7", -0.020, -0.041), (60, "s6", 0.072, 0.053), (40, "N7", -0.008, -0.033),
                               (40, "K7", 0.007, -0.018), (40, "M7", 0, -0.025), (40, "P7", -0.017, -0.042),
                               (40, "JS7", 0.012, -0.012), (100, "H8", 0.054, 0), (80, "r6", 0.062, 0.043)]:
        z = iso286(size, code)
        check(f"ISO 286 Φ{size} {code} = {z['upper']:+}/{z['lower']:+}", abs(z["upper"] - up) < 1e-9
              and abs(z["lower"] - lo) < 1e-9)
    check("配合类型 H7/g6 间隙、H7/s6 过盈、H7/k6 过渡",
          [fit_lookup(50, c)["fit_type"] for c in ("H7/g6", "H7/s6", "H7/k6")] == ["间隙配合", "过盈配合", "过渡配合"])
    # V3: involute gear outline is closed and the tip radius is correct
    for m_, z_, x_ in [(2, 30, 0.0), (1, 12, 0.3), (3, 60, 0.0)]:
        pr = gear_profile_prims(m_, z_, 20, x_)
        gap = max(max(abs(a - b) for a, b in zip(prim_ends(pr[i])[1], prim_ends(pr[(i + 1) % len(pr)])[0]))
                  for i in range(len(pr)))
        ra = gear_geometry(m_, z_, 20, x_)["ra"]
        rmax = max(math.hypot(*q) for pp in pr for q in prim_ends(pp))
        check(f"渐开线齿轮 m{m_} z{z_} 轮廓闭合（缝隙 {gap:.0e}）且齿顶圆 {2 * ra:g}", gap < 1e-9 and abs(rmax - ra) < 1e-9)
    rk = rack_profile_prims(2, 200, 20)
    check("齿条轮廓闭合", all(rk[i][2] == rk[(i + 1) % len(rk)][1] for i in range(len(rk))))
    for bad_gear in [dict(m=2, z=5), dict(m=2, z=20, x=2.0)]:
        try:
            gear_geometry(bad_gear["m"], bad_gear["z"], 20, bad_gear.get("x", 0))
            check(f"应拒绝不合理齿轮 {bad_gear}", False)
        except ValueError:
            check(f"拒绝不合理齿轮 {bad_gear}", True)
    check("螺纹规格 M12 / 键 Φ40", thread_size("M12") == 12 and key_for_shaft(40)["b"] == 12)
    # V3.1 reducers
    pd_ = planetary_design(5, 1, 3)
    b_ = pd_["best"]
    check(f"行星 i=5 m1 N3 → Zs{b_['sun_teeth']}/Zp{b_['planet_teeth']}/Zr{b_['ring_teeth']}（同心+装配+邻接）",
          b_["ring_teeth"] == b_["sun_teeth"] + 2 * b_["planet_teeth"] and (b_["sun_teeth"] + b_["ring_teeth"]) % 3 == 0
          and b_["sun_teeth"] >= 17 and abs(b_["ratio"] - 5) < 1e-9)
    check("行星相位：各行星轮对内齿圈相位一致", all(planet_phases(zs_, zp_, zs_ + 2 * zp_, n_)["ring_consistent"]
                                       for zs_, zp_, n_ in [(18, 27, 3), (20, 30, 4), (15, 30, 5), (21, 33, 3)]))
    hd_ = harmonic_design(100, 60)
    check("谐波 i=100 Φ60 → 柔轮200齿 刚轮202齿 m0.3", (hd_["flexspline_teeth"], hd_["circular_spline_teeth"],
                                                   hd_["module"]) == (200, 202, 0.3))
    pts_ = cycloid_points(30, 60, 2.5, 1.2, 60)
    rr_ = [math.hypot(*q) for q in pts_]
    lobes_ = sum(1 for i in range(len(rr_)) if rr_[i] > rr_[i - 1] and rr_[i] >= rr_[(i + 1) % len(rr_)])
    tang_ = [min(math.hypot(x + 1.2 - 60 * math.cos(2 * math.pi * k / 30), y - 60 * math.sin(2 * math.pi * k / 30))
                 for x, y in pts_) - 2.5 for k in range(30)]
    check(f"摆线轮 30 针 → {lobes_} 齿，全部针齿相切无干涉（最小间隙 {min(tang_):.4f}）",
          lobes_ == 29 and min(tang_) > -1e-3 and max(tang_) < 0.05)
    pose_ = cycloid_pose(30, 60, 2.5, 1.2, 180)
    check("第二片摆线轮（曲柄 180°）位姿无干涉", abs(pose_["clearance"]) < 1e-3)
    for bad_ in [dict(pins=30, pin_circle_diameter=120, eccentricity=5), dict(pins=10, pin_circle_diameter=40, pin_diameter=14)]:
        try:
            cycloid_design(**bad_)
            check(f"应拒绝不合理摆线参数 {bad_}", False)
        except ValueError:
            check(f"拒绝不合理摆线参数 {bad_}", True)
    fr_ = gb_frame("A3")
    check("A3 图框（装订边 25、其余 5）与 180×56 标题栏", fr_["frame"] == (25, 5, 415, 292) and fr_["title"] == (235, 5, 415, 61))
    allok_ = True
    for (dx_, dy_, dz_) in [(120, 12, 120), (200, 40, 40), (300, 200, 150), (20, 10, 5), (800, 20, 300), (64, 20, 64)]:
        sz_ = {"front": (dx_, dy_), "top": (dx_, dz_), "side": (dz_, dy_),
               "iso": (0.71 * (dx_ + dz_), 0.82 * dy_ + 0.41 * (dx_ + dz_))}
        p_ = choose_sheet(sz_, ["front", "top", "side", "iso"], "first")
        rs_ = list(p_["rects"].values())
        c_ = p_["centers"]
        allok_ &= all(not _rects_overlap(a, b) for i, a in enumerate(rs_) for b in rs_[i + 1:]) and \
            all(not _rects_overlap(r, p_["frame"]["title"]) and _inside(r, p_["frame"]["frame"]) for r in rs_) and \
            abs(c_["front"][0] - c_["top"][0]) < 1e-9 and abs(c_["front"][1] - c_["side"][1]) < 1e-9 and \
            c_["top"][1] < c_["front"][1] and len(c_) == 4
    check("6 类零件自动布图：4 视图不重叠、不压标题栏、长对正高平齐、第一角方位", allok_)
    labels_ = [{"id": i, "x": 150.0, "y": 130.0, "w": 14.0, "h": 5.6, "radial": i % 3 == 0} for i in range(10)]
    pos_ = place_labels(labels_, (100, 100, 200, 160), [(235, 5, 415, 61)], (25, 5, 415, 292))
    bx_ = [(pos_[i][0] - 7, pos_[i][1] - 2.8, pos_[i][0] + 7, pos_[i][1] + 2.8) for i in range(10)]
    check("10 个完全重叠的尺寸文字 → 两两不重叠且都在视图外",
          all(not _rects_overlap(a, b) for i, a in enumerate(bx_) for b in bx_[i + 1:]) and
          all(not _rects_overlap(b, (100, 100, 200, 160)) for b in bx_))
    check("对话框规则解析", parse_dismiss_rules("某对话框=close;另一个") == [("某对话框", "close"), ("另一个", "ok")])
    # templates
    for kind, prm in [("box", {"length": 100, "width": 60, "height": 20, "fillet": 2}),
                      ("cylinder", {"length": 50, "width": 50, "height": 80}),
                      ("tube", {"outer_diameter": 50, "inner_diameter": 40, "height": 100}),
                      ("plate_with_holes", {"length": 100, "width": 60, "thickness": 8, "hole_diameter": 6.6,
                                            "corner_radius": 5}),
                      ("flange", {"outer_diameter": 120, "thickness": 12, "bore_diameter": 40, "pcd": 90,
                                  "bolt_count": 6, "bolt_diameter": 11, "hub_diameter": 60, "hub_height": 10}),
                      ("stepped_shaft", {"segments": [{"diameter": 20, "length": 30}, {"diameter": 30, "length": 50},
                                                      {"diameter": 20, "length": 30}], "chamfer": 1}),
                      ("l_bracket", {"length": 60, "height": 40, "width": 30, "thickness": 5}),
                      ("hex_prism", {"across_flats": 24, "height": 10, "bore_diameter": 12}),
                      ("toy_car", {}), ("toy_car", {"length": 300, "body_color": "#3366CC"}),
                      ("mug", {}), ("table", {}), ("table", {"length": 800, "width": 500, "height": 450}),
                      ("spur_gear", {"module": 2, "teeth": 30, "face_width": 20, "bore": 20, "hub_diameter": 36,
                                     "hub_length": 10}),
                      ("helical_gear", {"module": 2, "teeth": 30, "face_width": 20, "helix_angle": 15, "bore": 20}),
                      ("internal_gear", {"module": 2, "teeth": 60, "face_width": 20}),
                      ("gear_rack", {"module": 2, "length": 200, "face_width": 20}),
                      ("hex_bolt", {"size": "M12", "length": 50}), ("hex_nut", {"size": "M12"}),
                      ("flat_washer", {"size": "M10"}), ("flat_key", {"shaft_diameter": 40, "length": 50}),
                      ("ball_bearing", {"code": "6205"}),
                      ("flexspline", {"module": 0.3, "teeth": 200}),
                      ("circular_spline", {"module": 0.3, "teeth": 202, "face_width": 9}),
                      ("wave_generator", {"nominal_diameter": 56, "deformation": 0.3, "thickness": 9, "bore": 14}),
                      ("planet_carrier", {"center_distance": 22.5, "planets": 3, "pin_hole_diameter": 8, "thickness": 6}),
                      ("cycloid_disc", {"pins": 30, "pin_circle_diameter": 120, "pin_diameter": 6.27, "eccentricity": 1.4}),
                      ("pin_housing", {"pins": 30, "pin_circle_diameter": 120, "pin_diameter": 6.27, "thickness": 15}),
                      ("crossed_roller_bearing", {"d": 60, "D": 90, "B": 12})]:
        try:
            ops = normalize_ops([dict({"op": "template", "name": kind}, **prm)])
            check(f"模板 {kind} 展开 {len(ops)} 步", len(ops) >= 2)
        except RecipeError as e:
            check(f"模板 {kind}: {e}", False)
    sh = expand_template("stepped_shaft", {"segments": [{"diameter": 20, "length": 30},
                                                        {"diameter": 20, "length": 10}]})
    check("阶梯轴合并共线点", sh[0]["entities"][0]["points"] == [[0, 0], [0, 10], [40, 10], [40, 0]])
    v2ops = [{"op": "plane", "id": "p1", "base": "Top", "offset": 50},
             {"op": "sketch", "id": "a", "on": "Top", "entities": [{"type": "circle", "diameter": 40}]},
             {"op": "sketch", "id": "b", "on": "p1", "entities": [{"type": "ellipse", "major": 60, "minor": 30}]},
             {"op": "loft", "id": "lf", "profiles": ["a", "b"]},
             {"op": "mirror", "plane": "Right", "features": ["lf"], "optional": True},
             {"op": "dome", "face": "top", "height": 5},
             {"op": "color", "color": "红", "target": {"feature": "lf"}}]
    try:
        check("V2 操作通过校验", len(normalize_ops(v2ops)) == 7)
    except RecipeError as e:
        check(f"V2 操作校验：{e}", False)
    # bad recipes
    for name, ops in [("未知 op", [{"op": "boom"}]),
                      ("引用不存在草图", [{"op": "extrude", "sketch": "nope", "depth": 5}]),
                      ("深度为负", [{"op": "sketch", "id": "a", "on": "Top",
                                    "entities": [{"type": "circle", "diameter": 5}]},
                                   {"op": "extrude", "sketch": "a", "depth": -1}]),
                      ("把面名当基准面", [{"op": "sketch", "id": "a", "on": "顶面",
                                         "entities": [{"type": "circle", "diameter": 5}]}]),
                      ("未知颜色", [{"op": "color", "color": "彩虹"}]),
                      ("loft 只有一个轮廓", [{"op": "sketch", "id": "a", "on": "Top",
                                            "entities": [{"type": "circle", "diameter": 5}]},
                                           {"op": "loft", "profiles": ["a"]}]),
                      ("法兰尺寸冲突", [{"op": "template", "name": "flange", "outer_diameter": 100, "thickness": 10,
                                       "bore_diameter": 60, "pcd": 70, "bolt_count": 4, "bolt_diameter": 11}])]:
        try:
            normalize_ops(ops)
            check(f"应拒绝：{name}", False)
        except RecipeError as e:
            check(f"拒绝：{name} → {e.extra['problems'][0][:50]}", True)
    try:
        normalize_recipe(json.dumps({"name": "x", "material": "普通碳钢", "ops": [
            {"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "diameter": 10}]},
            {"op": "extrude", "sketch": "last", "depth": 5}, {"op": "save", "filename": "x"}]}))
        rec, ops = normalize_recipe({"name": "x", "material": "钢", "ops": [
            {"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "diameter": 10}]},
            {"op": "extrude", "sketch": "s", "depth": 5}, {"op": "save", "filename": "x"}]})
        check("材料插在保存之前 + 自动配外观", [o["op"] for o in ops] == ["sketch", "extrude", "material", "appearance", "save"]
              and ops[3]["name"] == "auto")
        # ---- V3.3 appearance / render ----
        check("外观预设：中文名/别名/key", resolve_appearance("抛光金") == "polished_gold" and resolve_appearance("镜面") == "chrome"
              and resolve_appearance("拉丝不锈钢") == "brushed_steel" and resolve_appearance("carbon_fiber") == "carbon_fiber"
              and resolve_appearance("彩虹") is None)
        check("材料→外观：钢/铝/不锈钢/黄铜/塑料/合金钢",
              [material_appearance(m) for m in ("普通碳钢", "6061 合金", "AISI 304", "黄铜", "ABS", "合金钢", "灰铸铁")]
              == ["satin_steel", "satin_aluminum", "brushed_steel", "polished_brass", "matte_plastic", "satin_steel",
                  "cast_iron"])
        v = appearance_values("polished_gold")
        check("抛光金：高光强、光泽高、不透明", v[5] == 1.0 and v[6] >= 0.9 and v[7] == 0 and abs(v[0] - 1.0) < 1e-9)
        v = appearance_values("anodized", color="红")
        check("阳极氧化可配色", abs(v[0] - 200 / 255) < 1e-9 and v[5] == 0.6)
        check("自发光 emission>0、透明玻璃 transparency>0", appearance_values("glow")[8] > 0.5
              and appearance_values("clear_glass")[7] > 0.5)
        png = texture_png("wavy_stripes", (230, 230, 230), (40, 40, 40), size=64, period=8, amplitude=4, waves=2)
        check("波纹纹理 PNG 64×64", png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (64, 64))
        rows = texture_pixels("stripes", size=32, period=8)
        check("直条纹周期 8 像素", rows[0][0] == rows[0][8] == rows[5][16] and rows[0][0] != rows[0][4])
        check("colorref 0x00BBGGRR", colorref((1, 2, 3)) == 0x030201)
        check("外观库匹配：关键词顺序优先、完全匹配优先",
              match_library(["Gold Leaf", "polished gold", "brushed gold"], ["polished gold", "gold"]) == 1
              and match_library(["a", "b"], ["zz"]) is None)
        check("图像品质 high=80 / 数字 / 非法", render_quality_num("high") == 80 and render_quality_num(100) == 100
              and _raises(lambda: render_quality_num("max")) and _raises(lambda: render_quality_num(200)))
        rec, ops = normalize_recipe({"name": "x", "material": "6061 合金", "smooth": 1.5,
                                     "render": {"shadows": True, "scene": "studio"}, "ops": [
            {"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "diameter": 10}]},
            {"op": "extrude", "id": "b", "sketch": "s", "depth": 5},
            {"op": "appearance", "name": "抛光金", "target": {"feature": "b"}}, {"op": "save", "filename": "x"}]})
        check("顶层 smooth/render 展开 + 材料→整体外观→局部外观的顺序",
              [o["op"] for o in ops] == ["sketch", "extrude", "material", "smooth", "appearance", "appearance",
                                         "render", "save"] and ops[4]["name"] == "auto" and ops[5]["name"] == "抛光金")
        rec, ops = normalize_recipe({"name": "x", "material": "钢", "appearance": "钢琴黑", "ops": [
            {"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "diameter": 10}]},
            {"op": "extrude", "sketch": "s", "depth": 5}]})
        check("顶层 appearance 覆盖自动外观", [o.get("name") for o in ops if o["op"] == "appearance"] == ["钢琴黑"])
        for bad, why in ((({"op": "appearance", "name": ""},), "空外观名"),
                         (({"op": "appearance", "name": "抛光金", "texture": {"pattern": "zebra"}},), "未知纹理"),
                         (({"op": "appearance", "name": "抛光金", "target": {"feature": "nope"}},), "外观引用不存在特征"),
                         (({"op": "render", "quality": "max"},), "未知画质"),
                         (({"op": "smooth", "radius": -1},), "负圆角")):
            check(f"校验：{why}", _raises(lambda b=bad: normalize_ops(list(b))))
        ops = expand_template("spur_gear", {"module": 2, "teeth": 20, "face_width": 10})
        check("齿轮模板默认外观跟随材料（auto）", any(o["op"] == "appearance" and o["name"] == "auto" for o in ops))
        ops = expand_template("spur_gear", {"module": 2, "teeth": 20, "face_width": 10, "appearance": "抛光金"})
        check("模板可指定外观", any(o["op"] == "appearance" and o["name"] == "抛光金" for o in ops))
        ops = expand_template("ball_bearing", {"code": "6205"})
        check("轴承：抛光钢套圈 + 镜面铬滚珠", [o["name"] for o in ops if o["op"] == "appearance"]
              == ["polished_steel", "chrome"])
    except RecipeError as e:
        check(f"字符串 recipe: {e}", False)
    # PNG
    w, h = 3, 2
    rowsz = (w * 3 + 3) & ~3
    pix = b"".join(bytes([0, 0, 255] * w) + b"\x00" * (rowsz - w * 3) for _ in range(h))
    bmp = (b"BM" + struct.pack("<IHHI", 54 + len(pix), 0, 0, 54)
           + struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(pix), 0, 0, 0, 0) + pix)
    png = bmp_to_png(bmp)
    raw = zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
    check("BMP→PNG 红色像素", png[:8] == b"\x89PNG\r\n\x1a\n" and raw[1:4] == b"\xff\x00\x00")
    check("文件名清洗", safe_name('a/b:c*?"d') == "a_b_c___d")
    for case in SELFTEST_CASES:  # [插件钩子]
        try:
            case(check)
        except Exception as e:  # noqa: BLE001
            check(f"插件自测 {case.__name__} 出错：{e}", False)
    # MCP registration
    if MCPServerCls is not None:
        try:
            srv = make_server("127.0.0.1", 8000, None)
            register_tools(srv)
            check(f"MCP 注册 {len(TOOLS)} 个工具（SDK {SDK_FLAVOR}）", True)
        except Exception as e:
            check(f"MCP 注册失败：{e}", False)
    else:
        print("  skip  未安装 mcp，跳过工具注册测试")
    print(f"自测结束：{'全部通过' if not fails else f'{len(fails)} 项失败'}")
    return 1 if fails else 0
