# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.14] 新功能的现场验证和自测：删爆炸图、图片存到指定位置、复制文件、帽形谐波、MRV 减速机
# ---- 以上为模块说明 ----

VERIFY_ON_REQUEST.update({"reducer_hat", "reducer_rv"})     # 整机要几分钟，默认不跑；点名才跑：server_status(verify="start", only=["reducer_rv"])


@verify_case("explode_edit", "爆炸图：加两步、删一步、重做、全部删掉，零部件回到原位", ("assembly_edit.explode", "assembly_edit.delete_explode"))
def _vc_explode_edit(v):
    p, _s, c = _vc_parts(v)
    v.do("create_assembly", components=[p, c], name="V_爆炸", save_as=f"V_爆炸_{len(v.rows)}", preview=False)
    q = "V_方块-1"
    at = _vc_origin(v, q)

    def one(**it):
        r = v.do("assembly_edit", items=[it], preview=False)
        return r["results"][0]
    r = one(do="explode", steps=[{"components": [q], "direction": "Y", "distance": 60}, {"components": [q], "direction": "X", "distance": 40}])
    v.true("两步", len(r["all_steps"]) == 2, r["all_steps"])
    r = one(do="delete_explode", steps=[r["all_steps"][1]])
    v.true("删一步后剩一步", r["deleted_steps"] == 1 and len(r["left_steps"]) == 1, r)
    r = one(do="explode", replace=True, steps=[{"components": [q], "direction": "Z", "distance": 50}])
    v.true("重做以后只有新的一步", len(r["all_steps"]) == 1, r["all_steps"])
    r = one(do="delete_explode")
    v.true("全部删掉", r["left_steps"] == [], r)
    v.true("方块回到原位", all(abs(a - b) < 1e-3 for a, b in zip(_vc_origin(v, q), at)))


@verify_case("picture_files", "截图存到指定文件夹、复制文件、同名不覆盖", ("screenshot.save_as", "folder_tools.copy"))
def _vc_picture_files(v):
    v.block("V_图", 40, 30, 10)
    d = Path(tempfile.mkdtemp(prefix="交付_", dir=str(CFG.output_dir)))
    r = v.do("screenshot", save_as=str(d / "图" / "正面"))
    f = Path(r["file"])
    v.true("图片在指定的文件夹里", f.parent == d / "图" and f.stem == "正面" and f.stat().st_size > 0, r["file"])
    v.refuse("screenshot", "FILE_EXISTS", save_as=str(d / "图" / "正面"))
    r = v.do("folder_tools", action="copy", files=[str(f)], path=str(d / "汇总"))
    v.true("复制过去，原件还在", (d / "汇总" / f.name).is_file() and f.is_file(), r)
    v.shut()


@verify_case("part_mass", "质量是体积乘密度，不是体积", ("get_model_info.mass", "build_part.material"))
def _vc_part_mass(v):
    v.do("build_part", recipe={"name": "V_重量", "material": "普通碳钢", "ops": [{"op": "extrude", "id": "块", "entities": [_vrect(0, 0, 100, 50)], "depth": 20}]}, preview=False)
    m = v.do("get_model_info").get("mass_kg")
    v.true("100×50×20 的钢块约 0.78 kg", m is not None and 0.74 < m < 0.82, m)
    v.shut()


@verify_case("reducer_parts", "减速机里最难的几个零件：帽形柔轮、摆线轮、曲柄轴、带键槽孔的波发生器", ("create_component", "harmonic_engineer.topology"))
def _vc_reducer_parts(v):
    hat, rv = {"topology": "housed_hat", "ratio": 80, "module": 0.4, "input_bore": "14H7"}, {"ratio": 121, "pin_circle_diameter": 128}
    n = len(v.rows)
    for comp, prm in (("Flexspline", hat), ("WaveGenerator", hat), ("CycloidDisc", rv), ("CrankShaft", rv)):
        r = v.do("create_component", component=comp, params=prm, save_as=f"V_{comp}_{n}", preview=False)
        for name, rep in r["validation"].items():
            v.true(f"{name}：实体、特征、外形都对", rep["ok"], [c for c in rep["checks"] if not c["ok"]] or rep.get("size_mm"))


def _vreducer(v, job, prm, parts, limit=1500):
    """整机跑完，看任务自己的六项检查。"""
    v.do("harmonic_run", job=job, params=prm)
    t0 = time.time()
    while time.time() - t0 < limit:
        r = v.raw("job_status", job=job, wait_s=20, detail=True)
        if not r.get("running") or v.cancelled:
            break
    v.true("零件都建好", not r.get("failed"), r.get("failed"))
    a = r.get("assembly") or {}
    v.true(f"{parts} 个零部件", a.get("components") == parts, a.get("components"))
    for c in a.get("checks") or []:
        v.true(c["name"], c["ok"], None if c["ok"] else {k: q for k, q in c.items() if k not in ("name", "ok") and q})
    v.true("任务结论", r.get("ok") is True, r.get("errors"))
    v.shut()


@verify_case("reducer_hat", "帽形谐波整机：16 个零部件，位置、配合、干涉", ("harmonic_run.housed_hat",))
def _vc_reducer_hat(v):
    _vreducer(v, "V_帽形", {"topology": "housed_hat", "ratio": 100, "module": 0.32, "unit_od": 110, "mount_hole_pcd": 102, "bearing_pitch": 85, "input_bore": "14H7"}, 16)


@verify_case("reducer_rv", "MRV 整机：77 个零部件，位置、配合、干涉", ("harmonic_run.rv",))
def _vc_reducer_rv(v):
    _vreducer(v, "V_MRV", {"topology": "rv", "ratio": 121, "pin_circle_diameter": 128}, 77)


# ---------------- 自测（不连 SolidWorks） ----------------
@selftest_case
def _st_topologies(check):
    for prm, od in (({"topology": "housed_hat", "ratio": 100, "module": 0.32, "unit_od": 110, "mount_hole_pcd": 102, "bearing_pitch": 85, "input_bore": "14H7"}, 110),
                    ({"topology": "帽形", "ratio": 50, "max_od": 100}, None), ({"topology": "component_set", "ratio": 100, "pitch_diameter": 60}, None),
                    ({"topology": "component_set", "flexspline_type": "hat", "ratio": 100, "pitch_diameter": 60}, None), ({"topology": "flat_set", "ratio": 100, "pitch_diameter": 60}, None),
                    ({"ratio": 100, "module": 0.32, "max_od": 110}, 110), ({"ratio": 100, "pitch_diameter": 60, "input_bore": 14}, None)):
        r = harmonic_engineer_py(prm)
        bad = [c["name"] for c in r["checks"] if not c["ok"]]
        check(f"减速机类型 {prm.get('topology', 'housed_cup')} 校核通过", r["ok"] and not bad and (od is None or r["measures"]["max_od"] <= od + 1e-6), str(bad))
        ids = {p["id"] for p in harmonic_parts(r)}
        lay = harmonic_layout(r)
        normalize_layout([dict(q, path=q["part"]) for q in lay])
        check("布局引用的零件都存在", {q["part"] for q in lay} <= ids, str({q["part"] for q in lay} - ids))
    r = harmonic_engineer_py({"topology": "housed_hat", "ratio": 100, "module": 0.32, "unit_od": {"value": 110, "source": "手册第5页"}, "targets": {"max_od": 110, "total_length": 52}})
    check("图纸值记下出处", r["params"]["unit_od"]["source"] == "drawing" and r["params"]["unit_od"]["from"] == "手册第5页")
    check("图纸对照：一项一致、一项不一致", [q["ok"] for q in r["drawing_compare"]] == [True, False])
    r = harmonic_engineer_py({"ratio": 100, "module": 0.4, "housing_od": 125})
    check("壳体外径太小：建模前就拦下，并说改哪个参数", not r["ok"] and all(c.get("adjust") for c in r["checks"] if not c["ok"]), str([c for c in r["checks"] if not c["ok"]])[:300])
    try:
        harmonic_engineer_py({"topology": "housed_hat", "ratio": 100, "module": 0.32, "max_od": 90})
        check("最大外径放不下应报错", False)
    except ValueError as e:
        check("最大外径放不下，说出最小要多少", "最小要" in str(e), str(e))


@selftest_case
def _st_rv(check):
    for prm in ({"ratio": 121, "pin_circle_diameter": 128}, {"ratio": 57, "max_od": 150}, {"ratio": 171, "housing_od": 222}, {"ratio": 81, "pin_circle_diameter": 80, "level": "L1"},
                {"ratio": 121, "pin_circle_diameter": 128, "input_gear": True, "mount_hole_count": 16}):
        r = harmonic_engineer_py({"topology": "rv", **prm})
        bad = [c["name"] for c in r["checks"] if not c["ok"]]
        check(f"MRV {prm} 校核通过", r["ok"], str(bad))
        D, lay = r["dims"], harmonic_layout(r)
        cnt = {}
        for q in lay:
            cnt[q["part"]] = cnt.get(q["part"], 0) + 1
        check("MRV 零部件数量", cnt["PN"] == D["N"] and cnt["CD"] == 2 and cnt["CK"] == cnt["PG"] == 3 and cnt["SB"] == 6 and ("IG" in cnt) == bool(prm.get("input_gear")), str(cnt))
        check("MRV 速比", abs(D["ratio"] - (1 + D["z2"] / D["z1"] * D["N"])) < 1e-9 and abs(D["ratio"] / prm["ratio"] - 1) <= 0.01, D["ratio"])
        normalize_layout([dict(q, path=q["part"]) for q in lay])
        # 第二片摆线轮翻面以后，齿形和孔都要和针齿、曲柄轴对上
        q = next(x for x in lay if x["inst"] == "CD#2")
        pts = [(q["pos"][0] - x, y) for x, y in cycloid_points(D["N"], D["R"], D["dp"] / 2 + RV_RELIEF, D["e"], 30)]
        gap = min(math.dist(p, _polar(D["R"], 360 * k / D["N"])) for p in pts for k in range(0, D["N"], 3)) - D["dp"] / 2
        check("第二片摆线轮不碰针齿销", 0 < gap < 3 * RV_RELIEF, gap)
        holes = sorted((round(q["pos"][0] - x, 3), round(z, 3)) for x, z in (_polar(D["a"], a) for a in RV_CRANKS))
        want = sorted((round(x - D["e"], 3), round(z, 3)) for x, z in (_polar(D["a"], a) for a in RV_CRANKS))
        check("第二片摆线轮的孔对上曲柄轴偏心段", all(math.dist(a, b) < 2e-3 for a, b in zip(holes, want)), str((holes, want)))
    r = harmonic_engineer_py({"topology": "rv", "ratio": 121, "pin_circle_diameter": 128, "center_bore": 60})
    check("MRV 尺寸冲突：说改哪个参数", not r["ok"] and all(c.get("adjust") for c in r["checks"] if not c["ok"]))
    for bad in ({"pins": 39}, {"max_od": 72}, {"purpose": "motion"}, {"foo": 1}):
        try:
            harmonic_engineer_py({"topology": "rv", "ratio": 121, **bad})
            check(f"MRV 应拒绝 {bad}", False)
        except ValueError as e:
            check(f"MRV 拒绝 {bad} 并说明原因", len(str(e)) > 10)
    check("MRV 缺尺寸时先问", len(harmonic_missing({"topology": "rv"})) == 2 and not harmonic_missing({"topology": "rv", "ratio": 121, "housing_od": 190}))
