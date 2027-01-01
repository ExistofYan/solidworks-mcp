# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.5 基准样机工具】夹具、整机、重开验证、反例、现场一键验收。只新增 1 个 MCP 工具 prototype，进度仍用 job_status 查。
#
# 任务文件夹 输出目录/jobs/<任务名>/ 里多出：
#   acceptance.json  机器可读的完整验收结果      验收报告.md  给人看的报告       reference_compare.csv  样本尺寸对照
#   BOM.csv  轴向剖面布局.csv  期望自由度.csv  来源与假设.csv                       views/  端视、剖面、爆炸图
#   perf.json  分阶段耗时、COM 次数、最慢五步                                    faults.json  反例结果
FIX1, FIX2 = "夹具1_螺纹连接", "夹具2_齿带截面"


# ================= 夹具 1：通孔沉孔 + 盲螺纹孔 + 螺钉 + 圆周复制 =================
def fixture1_design(detail: str = "DETAIL", screw_length: float | None = None, plain_hole: bool = False) -> dict:
    """独立小装配，不进整机 BOM。DETAIL 时第 1 个螺钉和第 1 个孔是一对实体螺旋牙，起始相位对好。"""
    S = _scr(6)
    n, pcd, t1, t2 = 6, 56.0, 12.0, 24.0
    cb = 6.6
    L = float(screw_length or 16)
    seat = t1 - cb
    td, dd = 13.0, 15.0
    deep = detail == "DETAIL"
    # 相位：螺钉的牙槽从自身 y=−L−P 起；孔的牙槽从 y0 起。两者相差半个螺距时，外牙正好落在内牙槽里。
    screw_groove = seat - L - S["P"]
    lift = round((screw_groove + S["P"] / 2 - (0.0 - td)) % S["P"], 5)
    tap = dict(size="M6", y=0, pcd=pcd, count=n, depth=dd, axes="孔轴")
    lower = rev_ops("本体", [(0, -t2), (40, -t2, 0.5), (40, 0, 0.5), (10, 0), (10, 3, 0.3), (0, 3)])
    if plain_hole:
        lower += hole_ops("螺纹孔", type="plain", diameter=S["drill"], y=0, pcd=pcd, count=n, depth=dd, axes="孔轴")
    else:
        lower += hole_ops("螺纹孔", type="tapped", thread_depth=td, require_thread=True, **tap, **({"solid_thread": {"opening": "+Y", "lift": lift}} if deep else {}))
    itf = [{"id": "夹具连接孔", "count": n, "pcd": pcd, "phase": 0.0, "size": 6, "pitch": S["P"], "hand": "右旋",
            "clear": {"part": "UP", "dia": S["dh"], "cbore": [S["dcb"], cb]},
            "tap": {"part": "LOW", "drill": S["drill"], "z": 0.0, "dir": -1, "thread_depth": td, "drill_depth": dd},
            "screw": {"part": "SC", "length": L, "seat": seat, "engage": L - seat}, "basis": "测试夹具，自定尺寸"}]

    def part(pid, name, ops, datums, size):
        return {"id": pid, "name": name, "kind": "shared", "folder": "夹具", "material": "普通碳钢", "structure": "", "datums": datums,
                "expect": {"size_mm": size, "bodies": 1}, "ops": [{"op": "material", "name": "普通碳钢", "optional": True}] + ops + datum_ops(datums)}

    def screw(pid, thread):
        return {"id": pid, "name": f"M6 螺钉_{thread}", "kind": "library", "library_kind": "socket_screw", "material": "合金钢", "expect": {},
                "params": {"size": "M6", "length": L, "thread": thread}}
    parts = [part("LOW", "夹具_螺纹板", lower, {}, [80, t2 + 3, 80]),
             part("UP", "夹具_沉孔法兰", rev_ops("本体", [(10.02, 0), (40, 0, 0.5), (40, t1, 0.5), (10.02, t1)])
                  + hole_ops("沉头孔", type="counterbore", size="M6", y=t1, pcd=pcd, count=n, through=True, cbore_depth=cb),
                  {"螺钉座面": seat}, [80, t1, 80]),
             screw("SC", "auto")]
    if deep:
        parts.append(screw("SCH", "helix"))
    lay = [{"part": "LOW", "inst": "LOW", "rot": ROT_UP, "pos": [0, 0, 0], "fixed": True, "mates": []},
           {"part": "UP", "inst": "UP", "rot": ROT_UP, "pos": [0, 0, 0], "fixed": False, "mates": [
               {"label": "同轴", "kind": "axis", "a": ["LOW", "主轴线"], "b": "主轴线"}, {"label": "端面", "kind": "plane", "a": ["LOW", "Top"], "b": "Top"},
               {"label": "防转", "kind": "lock", "a": ["LOW", "Front"], "b": "Front"}]}]
    allowed = []
    c = 0.6 * S["P"]
    ann = math.pi / 4 * (S["d"] ** 2 - S["drill"] ** 2)
    for i, (x, z) in enumerate(_ring_points(pcd, n, 0.0), 1):
        solid = deep and i == 1
        lay.append({"part": "SCH" if solid else "SC", "inst": f"SC#{i}", "rot": ROT_UP, "pos": [round(x, 6), round(-z, 6), seat], "fixed": False, "mates": [
            {"label": "孔同轴", "kind": "axis", "a": ["LOW", f"孔轴_{i}"], "b": "主轴线"}, {"label": "头下贴合", "kind": "plane", "a": ["UP", "螺钉座面"], "b": "Top"},
            {"label": "防转", "kind": "lock", "a": ["LOW", "Front"], "b": "Front"}]})
        if not solid:
            allowed.append({"pair": [f"SC#{i}", "LOW"], "volume_mm3": round((L - seat - c) * ann, 3), "center": [round(x, 4), round(-z, 4)], "radius": 3.0,
                            "z": [seat - L, 0.0], "tol": 0.2, "configs": ["STATIC"], "reason": "M6 螺纹的简化画法：螺钉按大径、孔按底孔直径"})
    for q in lay:
        q.update(group="固定", host=None, mate=None, no_fallback=True)
    return {"design": "fixture", "name": FIX1, "dims": {"detail": detail}, "interfaces": itf, "parts": parts, "layout": lay, "allowed": allowed,
            "dof": [{"group": "固定", "parts": ["LOW", "UP", "SC", "SCH"], "static": 0, "motion": 0, "why": "全部是刚性连接"}],
            "solid_pair": {"screw": "SC#1", "hole": "LOW", "size": "M6×1", "engage": L - seat, "phase_lift": lift} if deep else None}


def fixture2_design(params: dict | None = None) -> dict:
    """只有刚轮、柔轮、柔性轴承、凸轮的工作截面，零件与整机共用同一批文件。"""
    res = proto_engineer_py(params)
    keep = ("CS", "FS", "FB", "CAM")
    lay = proto_layout(res, keep)
    Z = res["dims"]["Z"]

    def std(to, face, own, dist):
        return [{"label": "同轴", "kind": "axis", "a": [to, "主轴线"], "b": "主轴线"}, {"label": "端面", "kind": "plane", "a": [to, face], "b": own, "distance": round(dist, 5)},
                {"label": "防转", "kind": "lock", "a": [to, "Front"], "b": "Front"}]
    for q in lay:
        q["fixed"] = q["part"] == "CS"
        if q["part"] == "FS":
            q["mates"] = std("CS", "输入安装端面", "杯口端面", Z["fs_end"] - Z["in"])
        if q["part"] == "CAM":
            q["mates"] = std("CS", "Top", "Top", abs(Z["cam_out"] - Z["cs_mate"]))
    return dict(res, name=FIX2, parts=[p for p in proto_parts(res) if p["id"] in keep], layout=lay, allowed=[],
                dof=[{"group": "工作截面", "parts": list(keep), "static": 0, "motion": 0, "why": "静态截面"}])


def machine_design(params: dict | None = None) -> dict:
    params = dict(params or {})
    res = proto_engineer_py(engine_params(params))
    return dict(res, name=res["model"], parts=finish_parts(res, proto_parts(res), params), layout=proto_layout(res), allowed=proto_overlaps(res), dof=proto_expected_dof(res))


# ================= 验收步骤（由任务流水线在最后一步调用）=================
def _acceptance_step(design: dict, ref: dict | None, views: bool, dof: bool):
    def run(job):
        am, items = job.man["assembly"], job.items
        path = Path(am["path"])
        parts = [r["path"] for r in job.man["parts"].values()]
        t: dict = {}

        def stage(name, fn):
            t0 = time.time()
            try:
                return fn()
            finally:
                t[name] = round(time.time() - t0, 2)
        asm = job._asm()

        lay = [items[q["inst"]] for q in design["layout"]]
        lockable = any(t_.get("lockable") for q in lay for t_ in q["mates"])
        cfg = stage("建 MOTION 配置", lambda: SESSION.proto_motion_config(asm, lay)) if lockable else None

        def save():
            SESSION.rebuild(asm)
            clean = sidecars_clean(parts)
            SESSION._save_as(asm, path, as_copy=False)
            sidecars_refresh(clean)
        stage("保存", save)
        asm2, info = stage("关闭并重开", lambda: SESSION.reopen_assembly(path, parts))
        snap = stage("回读", lambda: SESSION.proto_snapshot(asm2, am["names"]))
        inter = stage("干涉", lambda: SESSION.proto_interference(asm2, am["names"], design["allowed"]))
        clear = stage("最小间隙", lambda: SESSION.proto_clearance(asm2, am["names"])) if design["design"] == "prototype" else None
        d = m = None
        if dof:                                             # 扰动会动零件，放在最后，测完关闭不保存
            d = stage("自由度", lambda: SESSION.proto_dof(asm2, am["names"], lay, design["dof"]))
            if lockable:
                on = bool(try_call(asm2, "ShowConfiguration2", MOTION_CONFIG))     # 从磁盘重开后再切，证明配置真的存下来了
                miss = [] if on and all(v is True for v in _config_locks(asm2, lay).values()) else SESSION.proto_set_motion(asm2, lay, True)
                m = stage("自由度（运动）", lambda: SESSION.proto_dof(asm2, am["names"], lay, design["dof"], motion=True, only=("CS", "OF", "FS", "HUB", "CAM", "FB")))
                if miss:
                    m.update(status="UNVERIFIED", note=f"这些锁定配合没能压缩：{miss}")
                m["configuration"] = MOTION_CONFIG if on else "临时压缩"
                m["id"], m["name"] = "DOF_MOTION", "自由度（可运动：压缩两个锁定配合后）"
        r = proto_judge(design, lay, snap, inter, d, ref, design["parts"])
        if clear and clear["rows"] or clear and clear["status"] != "PASS":
            r["checks"].append(clear)
            if clear["status"] == "FAIL":
                r["verdict"], r["failed"] = "FAIL", r["failed"] + ["CLEARANCE"]
            elif clear["status"] == "UNVERIFIED":
                r["verdict"], r["unverified"] = ("PARTIAL" if r["verdict"] == "PASS" else r["verdict"]), r["unverified"] + ["CLEARANCE"]
        if m:
            r["checks"].insert(5, m)
            if m["status"] == "FAIL":
                r["verdict"], r["failed"] = "FAIL", r["failed"] + ["DOF_MOTION"]
            elif m["status"] == "UNVERIFIED":
                r["verdict"], r["unverified"] = ("PARTIAL" if r["verdict"] == "PASS" else r["verdict"]), r["unverified"] + ["DOF_MOTION"]
        if info.get("whats_wrong"):
            r["verdict"], r["failed"] = "FAIL", r["failed"] + ["REOPEN"]
        if cfg and not cfg["ok"]:
            r["verdict"], r["unverified"] = ("PARTIAL" if r["verdict"] == "PASS" else r["verdict"]), r["unverified"] + ["MOTION 配置"]
        r.update(environment=acceptance_env(), reopen=info, stages_s=t, motion_config=cfg, detail=design["dims"].get("detail"),
                 mate_failures=[{"inst": q["inst"], "failed": q["failed"]} for q in am.get("mates", []) if q["failed"]])
        if r["mate_failures"] and r["verdict"] != "FAIL":
            r["verdict"], r["failed"] = "FAIL", ["MATE"]
        if dof:
            SESSION.close_job_docs([path])                  # 不保存扰动后的状态
            asm2, _ctx, _t = SESSION.open_doc(str(path))
        try:
            job.img = SESSION._snap(asm2, SESSION.ctx_for(asm2), "isometric", *CFG.preview_size)[:2]
        except Exception:  # noqa: BLE001
            pass
        r["views"] = stage("出图", lambda: SESSION.proto_views(asm2, job.dir / "views", design)) if views else []
        am["validation"] = {"ok": r["verdict"] == "PASS", "checks": [{"name": c["name"], "ok": c["status"] in ("PASS", "INFO"), "status": c["status"],
                                                                     **({"problems": c["problems"][:6]} if c["problems"] else {})} for c in r["checks"]]}
        am.update(status="done" if r["verdict"] == "PASS" else "done_with_issues", sha=file_sha(path))
        _jwrite(job.dir / "acceptance.json", r)
        job.accept = r
    return run


def write_acceptance_files(folder: Path, design: dict, r: dict | None, man: dict) -> None:
    def table(name, head, rows):
        with open(folder / name, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(rows)
    steps = man.get("perf", [])
    cat: dict = {}
    for s in steps:
        for k, v in s["by_category"].items():
            c = cat.setdefault(k, {"s": 0.0, "calls": 0, "com": 0})
            for f in c:
                c[f] = round(c[f] + v[f], 2)
    perf = {"environment": acceptance_env(), "total_s": man.get("elapsed_s"), "queue_s": round(sum(s["queue_s"] for s in steps), 2), "com_calls": sum(s["com_calls"] for s in steps),
            "com_failed": sum(s["com_failed"] for s in steps), "cache": man.get("cache"), "by_category": cat,
            "slowest": [{"step": s["step"], "s": s["total_s"], "com": s["com_calls"]} for s in sorted(steps, key=lambda s: -s["total_s"])[:5]],
            "not_measured": ["AI 规划时间", "上网机到离线机的 MCP 往返"]}
    _jwrite(folder / "perf.json", perf)
    L = [f"# {man['job']} 验收报告", ""]
    if design["design"] == "prototype":
        table("BOM.csv", ["序号", "编号", "名称", "数量", "材料", "所属组", "一体/独立", "必备结构", "依据"],
              [[b["no"], b["part_id"], b["name"], b["qty"], b["material"], b["group"], b["integral"], b["structure"], b["basis"]] for b in proto_bom(design)])
        table("轴向剖面布局.csv", ["序号", "零件", "轴段", "z_min", "z_max", "内径", "外径", "定位面", "相邻件", "作用"],
              [list(q.values()) for q in proto_sections(design)])
        table("期望自由度.csv", ["组", "零件", "静态", "可运动", "理由"], [[q["group"], " ".join(q["parts"]), q["static"], q["motion"], q["why"]] for q in design["dof"]])
        src = {"user": "用户给定", "standard": "公开样本", "calc": "公式推导", "assumed": "演示假设", "accepted": "参考值，工程师已同意"}
        table("来源与假设.csv", ["参数", "说明", "数值", "单位", "来源"], [[k, v["label"], v["value"], v["unit"], src.get(v["source"], v["source"])] for k, v in design["params"].items()])
        table("孔组定义.csv", ["孔组", "数量", "分布圆", "起始角", "规格", "螺距", "旋向", "通孔件", "通孔径", "沉孔", "螺纹件", "有效牙深", "底孔深", "通/盲", "螺钉长", "旋入", "依据"],
              [[q["id"], q["count"], q["pcd"], q["phase"], q["size"] and f"M{q['size']:g}", q["pitch"], q["hand"], (q["clear"] or {}).get("part"), (q["clear"] or {}).get("dia"),
                (q["clear"] or {}).get("cbore"), (q["tap"] or {}).get("part"), (q["tap"] or {}).get("thread_depth"), (q["tap"] or {}).get("drill_depth"),
                "" if not q["tap"] else "通" if q["tap"].get("through") else "盲", (q["screw"] or {}).get("length"), (q["screw"] or {}).get("engage"), q["basis"]]
               for q in proto_interfaces(design["dims"])])
    if not r:
        L.append("没有跑到验收这一步，看 manifest.json 里的 errors。")
    else:
        e = r["environment"]
        L += [f"- 结论：**{r['verdict']}**" + (f"，未通过：{'、'.join(r['failed'])}" if r["failed"] else "") + (f"，未验证：{'、'.join(r['unverified'])}" if r["unverified"] else ""),
              f"- 环境：{e['kernel']} {e['solidworks'] or ''}，{e['time']}，服务 {e['server']}",
              f"- 细节级别：{r.get('detail')}；重开：关闭 {r['reopen'].get('closed')} 个文档后从磁盘打开", ""]
        if not e["native_sw"]:
            L += ["> 这份结果来自离线几何内核，只能当预检，不能当作 SolidWorks 验收。", ""]
        L += ["| 检查 | 结果 | 问题 |", "|---|---|---|"]
        L += [f"| {c['name']} | {c['status']} | {'；'.join(str(x) for x in c['problems'][:4]) or c.get('note', '')} |" for c in r["checks"]]
        if r["reference"]:
            head = ["参数", "接口", "对应零件/孔组", "目标", "实测", "偏差", "比对容限", "图纸公差", "单位", "结果", "依据", "来源", "位置", "说明"]
            rows = [[q["id"], q["interface"], q["feature"], q["target"], q["measured"], q["deviation"], q["check_tol"], q["drawing_tol"], q["unit"], q["status"], q["basis"], q["source"],
                     q["where"], q["note"]] for q in r["reference"]]
            table("reference_compare.csv", head, rows)
            top = sorted([q for q in r["reference"] if q["deviation"] is not None], key=lambda q: -abs(q["deviation"]))[:3]
            L += ["", "偏差最大的三项：" + "；".join(f"{q['interface']} {q['deviation']:+} {q['unit']}" for q in top), "", "| 接口 | 目标 | 实测 | 结果 | 依据位置 |", "|---|---|---|---|---|"]
            L += [f"| {q['interface']} | {q['target']} {q['unit']} | {q['measured']} | {q['status']} | {q['where']} |" for q in r["reference"]]
        inter = next((c for c in r["checks"] if c["id"] == "INTERFERENCE"), {})
        L += ["", f"干涉：共 {len(inter.get('pairs', []))} 对，其中登记过的螺纹简化重叠 {sum(p['class'] == '预期' for p in inter.get('pairs', []))} 对。明细见 acceptance.json。", ""]
        L += ["视图："] + [f"- {v['view']}：" + (Path(v["file"]).name if v.get("file") else f"没有生成（{v.get('error')}）") for v in r["views"]]
    L += ["", f"用时 {perf['total_s']} 秒，COM 调用 {perf['com_calls']} 次，零件缓存命中 {(perf['cache'] or {}).get('hit')}、新建 {(perf['cache'] or {}).get('built')}。最慢的五步："]
    L += [f"- {s['step']}：{s['s']} 秒" for s in perf["slowest"]]
    (folder / "验收报告.md").write_text("\n".join(L), encoding="utf-8")


# ================= 启动任务 =================
def start_design(design: dict, job: str, *, only=None, force=False, views=True, dof=True, ref: dict | None = None, stop_after: str | None = None) -> "JobRunner":
    job = safe_name(job)
    bad = [c["name"] for c in design.get("checks", []) if not c["ok"]]
    if bad:
        raise SwError(f"设计校核没通过：{'、'.join(bad)}", "INVALID_RECIPE", "调整参数")
    opts = {"acceptance": _acceptance_step(design, ref, views, dof), "tag": design["dims"].get("detail"), "stop_after": stop_after}
    parts = [dict(p) for p in design["parts"]]
    layout = [dict(q, path="") for q in design["layout"]]
    run = prepare_job(job, parts, layout, opts, only, force)
    _jwrite(run.dir / "design.json", {**{k: design[k] for k in ("accepted", "input") if k in design}, "design": design["name"], "params": design.get("params", {}), "checks": design.get("checks", []), "notes": design.get("notes", []),
                                      "interfaces": design.get("interfaces") or proto_interfaces(design["dims"]), "dims": design["dims"]})
    finish = run.finish

    def done():
        finish()
        try:
            r = getattr(run, "accept", None) or (_jread(run.dir / "acceptance.json") if not run.man.get("errors") else None)
            write_acceptance_files(run.dir, design, r, run.man)
        except Exception:  # noqa: BLE001
            log.exception("写验收文件失败")
    run.finish = done
    JOBS[job] = run
    run.design = design
    run.start()
    return run


def wait_job(run, timeout: float = 5400) -> None:
    end = time.time() + timeout
    while not run.finished and time.time() < end:
        time.sleep(0.2)
    if not run.finished:
        raise SwError(f"任务 {run.job} 超时", "TIMEOUT", "看 SolidWorks 是否有弹窗")


# ================= 反例 =================
def fault_cases(design: dict) -> list[dict]:
    """在已打开的副本上动手脚，只在内存里改，测完关闭不保存。expect：必须报警的检查；must：报警里必须出现的对象。"""
    D = design["dims"]
    pitch = 180.0 / D["n3"]

    def drop_mates(s, asm, inst):
        for f in [f for f in mate_features(asm) if fname(f).startswith(f"M_{inst.replace('#', '_')}_")]:
            delete_feature_obj(asm, f, absorbed=False)

    def comp(s, asm, names, inst):
        return s._component(asm, names[inst])

    def shift(s, asm, names, inst, dx=0.0, dz=0.0, flip=False, spin=0.0):
        drop_mates(s, asm, inst)
        for f in [f for f in mate_features(asm) if fname(f).startswith("M_") and inst in ("CS", "FS", "HUB") and any(
                fname(f) == mate_name(q["inst"], t["label"]) for q in design["layout"] for t in q["mates"] if t["a"][0] == inst)]:
            delete_feature_obj(asm, f, absorbed=False)      # 下游零件不跟着动，错误才会真的留在被测阶段
        c = comp(s, asm, names, inst)
        m = s.component_matrix(c)
        rot = list(m[:9])
        if flip:
            rot = [rot[0], rot[1], rot[2], *[-v for v in rot[3:9]]]
        if spin:
            R = rotation_rows({"axis": "Z", "deg": spin})
            rot = [sum(rot[3 * i + q] * R[3 * q + j] for q in range(3)) for i in range(3) for j in range(3)]
        s.set_component_matrix(c, rot + [m[9] + dx * MM, m[10], m[11] + dz * MM, 1.0, 0.0, 0.0, 0.0])

    def suppress(s, asm, names, inst):
        c = comp(s, asm, names, inst)
        try_call(c, "SetSuppression2", 0)

    def drop_lock(s, asm, names):
        n = mate_name("HUB", "锁_输入组")
        for f in [f for f in mate_features(asm) if fname(f) == n]:
            delete_feature_obj(asm, f, absorbed=False)

    def fix_input(s, asm, names):
        s.asm_fix(asm, comp(s, asm, names, "HUB"), True)
    return [
        {"id": "A", "name": "压缩一颗刚轮螺钉", "do": lambda s, a, n: suppress(s, a, n, "S3#1"), "expect": ["BOM"], "must": "S3#1"},
        {"id": "B", "name": f"刚轮整圈孔错开半个孔距（{pitch:g}°）", "do": lambda s, a, n: shift(s, a, n, "CS", spin=pitch), "expect": ["HOLES"], "must": "刚轮连接孔"},
        {"id": "C1", "name": "刚轮翻面", "do": lambda s, a, n: shift(s, a, n, "CS", flip=True), "expect": ["POSE", "AXIAL"], "must": "CS"},
        {"id": "C2", "name": "输出油封沿轴向移 1 mm", "do": lambda s, a, n: shift(s, a, n, "SL", dz=1.0), "expect": ["AXIAL"], "must": "SL"},
        {"id": "E1", "name": "输出油封径向移 2 mm，与壳体相交", "do": lambda s, a, n: shift(s, a, n, "SL", dx=2.0), "expect": ["INTERFERENCE"], "must": "HS"},
        {"id": "E2", "name": "模拟干涉检测接口异常", "do": lambda s, a, n: None, "expect_unverified": ["INTERFERENCE"], "must": "", "sim": True},
        {"id": "F1", "name": "删掉输入组的锁定配合", "do": drop_lock, "expect": ["DOF", "MATE"], "must": "HUB", "dof": ("HUB", "CAM")},
        {"id": "F2", "name": "运动配置里误把输入轮毂固定", "do": fix_input, "expect": ["MATE"], "must": "HUB"},
        {"id": "G", "name": "柔性轴承沿轴向错开 4 mm，外壳不动", "do": lambda s, a, n: shift(s, a, n, "FB", dz=4.0), "expect": ["MESH", "AXIAL"], "must": "柔性轴承"}]


def run_fault(design: dict, man: dict, case: dict) -> dict:
    """在工作线程里执行：打开 → 注入 → 重建 → 检查 → 关闭不保存。记录求解前后位姿有没有被配合纠正。"""
    am = man["assembly"]
    path, names = Path(am["path"]), am["names"]
    work = path.parent / "faults" / f"反例_{case['id']}{path.suffix}"
    work.parent.mkdir(parents=True, exist_ok=True)
    SESSION.close_job_docs([path, work])
    shutil.copy2(path, work)
    fault_disk_hook(path, work)
    rec = {"id": case["id"], "injected": case["name"], "expect": case.get("expect") or [f"{x}=未验证" for x in case["expect_unverified"]]}
    try:
        asm, _c, _t = SESSION.open_doc(str(work))
        try_call(asm, "ResolveAllLightWeightComponents", False)
        now = {str(getattr(c, "Name2", "")) for c in (try_call(asm, "GetComponents", True) or ())}
        if not set(names.values()) <= now:
            raise SwError("副本里的零部件名和原装配不一致", "VALIDATION_FAILED", "")
        case["do"](SESSION, asm, names)
        before = {i: SESSION.component_matrix(SESSION._component(asm, n)) for i, n in names.items()}
        SESSION.rebuild(asm)
        after = {i: SESSION.component_matrix(SESSION._component(asm, n)) for i, n in names.items()}
        rec["solver_moved"] = [i for i in names if before[i] and after[i] and matrix_deviation(before[i], after[i])[0] > 1e-3]
        snap = SESSION.proto_snapshot(asm, names)
        need = set(case.get("expect", [])) | set(case.get("expect_unverified", []))
        inter = SESSION.proto_interference(asm, names, design["allowed"], simulate_error=bool(case.get("sim"))) if "INTERFERENCE" in need else \
            {"checked": False, "reason": "本反例不需要"}
        dof = SESSION.proto_dof(asm, names, design["layout"], design["dof"], only=case["dof"]) if case.get("dof") else None
        r = proto_judge(design, design["layout"], snap, inter, dof, None, design["parts"])
        by = {c["id"]: c for c in r["checks"]}
        hit = [i for i in case.get("expect", []) if by.get(i, {}).get("status") == "FAIL"]
        unv = [i for i in case.get("expect_unverified", []) if by.get(i, {}).get("status") == "UNVERIFIED"]
        text = "；".join(str(p) for i in hit for p in by[i]["problems"])
        rec["alarms"] = {i: by[i]["problems"][:6] or by[i].get("note") for i in hit + unv}
        rec["detected"] = len(hit) + len(unv) == len(need) and (not case["must"] or case["must"] in text)
        rec["status"] = "PASS" if rec["detected"] else "FAIL"
    except Exception as e:  # noqa: BLE001
        rec.update(status="UNVERIFIED", detected=False, error=_err_dict(e))
    finally:
        SESSION.close_job_docs([work])
    return rec


def fault_disk_hook(src: Path, dst: Path) -> None:
    """留给离线测试替换用；真实环境里文件复制已经完成，不需要做别的。"""


def retest_baseline(design: dict, man: dict) -> dict:
    """反例全部跑完后重新打开原装配体，确认没有被污染。"""
    am = man["assembly"]
    asm, info = SESSION.reopen_assembly(Path(am["path"]), [r["path"] for r in man["parts"].values()])
    snap = SESSION.proto_snapshot(asm, am["names"])
    r = proto_judge(design, design["layout"], snap, SESSION.proto_interference(asm, am["names"], design["allowed"]), None, None, design["parts"])
    return {"failed": r["failed"], "ok": not r["failed"], "mates": len(snap["mates"]), "components": len(snap["inst"]) + len(snap["extra"]), "reopen": info}


# ================= 一键验收 =================
class Acceptance:
    """按顺序跑：夹具 → 整机 → 再次生成 → 局部修改 → 中断恢复 → DETAIL → 反例。每步独立记录，前一步失败也给出后面的 NOT_RUN 原因。"""

    def __init__(self, params: dict, repeat: int = 1, faults: bool = True, regress: bool = False, name: str = "验收"):
        self.params, self.repeat, self.faults, self.regress = dict(params), max(1, min(int(repeat), 3)), faults, regress
        self.stamp = time.strftime("%Y%m%d_%H%M%S")
        self.dir = CFG.output_dir / "acceptance" / f"{safe_name(name)}_{self.stamp}"
        self.steps: list = []
        self.current, self.finished = None, False

    def step(self, name, fn, needs=()):
        self.current = name
        bad = [n for n in needs if next((s["status"] for s in self.steps if s["step"] == n), None) not in ("PASS", "PARTIAL")]
        rec = {"step": name, "status": "NOT_RUN"}
        t0 = time.time()
        if bad:
            rec["reason"] = f"前置步骤没通过：{'、'.join(bad)}"
        else:
            try:
                rec.update(fn() or {"status": "PASS"})
            except Exception as e:  # noqa: BLE001
                rec.update(status="FAIL", error=_err_dict(e))
                log.exception("验收步骤 %s 失败", name)
        rec["elapsed_s"] = round(time.time() - t0, 1)
        self.steps.append(rec)
        self.write()
        return rec

    def build(self, design, job, **kw):
        run = start_design(design, job, **kw)
        wait_job(run)
        r = getattr(run, "accept", None)
        failed = [{"part": p["name"], "error": (p.get("error") or {}).get("error")} for p in run.man["parts"].values() if p["status"] == "failed"]
        d = {"status": r["verdict"] if r else "FAIL", "job": run.job, "folder": str(run.dir), "elapsed": run.man.get("elapsed_s"), "cache": run.man.get("cache"),
             "com_calls": sum(s["com_calls"] for s in run.man.get("perf", [])), "parts_failed": failed, "errors": run.man.get("errors", [])[-3:]}
        if r:
            d.update(failed=r["failed"], unverified=r["unverified"], components=len(run.man["assembly"].get("names") or {}),
                     mates=next((c.get("mates") for c in r["checks"] if c["id"] == "MATE"), None))
        return d

    def on_worker(self, fn, name):
        return WORKER.submit_bg(fn, name).result(timeout=3600)

    def run(self):
        try:
            self._run()
        finally:
            self.current, self.finished = None, True
            self.write()
            self.pack()

    def _run(self):
        p, tag = self.params, self.stamp[-6:]
        self.dir.mkdir(parents=True, exist_ok=True)

        def connect():
            self.on_worker(lambda: SESSION.connect(), "连接 SolidWorks")
            return {"status": "PASS", "environment": acceptance_env()}
        self.step("连接 SolidWorks", connect)
        self.step("夹具1 螺纹连接", lambda: self.build(fixture1_design("DETAIL"), f"{FIX1}_{tag}"), ["连接 SolidWorks"])
        self.step("夹具2 齿带截面", lambda: self.build(fixture2_design(p), f"{FIX2}_{tag}"), ["连接 SolidWorks"])
        ref = load_reference(str(p.get("model", "CSF-20-100-2UH")).upper())
        std = machine_design(dict(p, detail="STANDARD"))
        main = f"{std['model']}_{tag}"
        need = ["夹具1 螺纹连接", "夹具2 齿带截面"]
        first = self.step("整机 首次生成", lambda: self.build(std, main, ref=ref), need)
        self.step("整机 相同参数再次生成", lambda: self.timing(lambda i: self.build(std, f"{main}_再次{i}", ref=ref, views=False)), ["整机 首次生成"])

        def local(i):
            q = machine_design(dict(p, detail="STANDARD", out_drill_extra=round(1.2 + 0.1 * i, 2)))
            return self.build(q, f"{main}_改孔深{i}", ref=ref, views=False)
        self.step("整机 只改输出孔底孔深", lambda: self.timing(local), ["整机 首次生成"])
        self.step("整机 中断后恢复", lambda: self.interrupt(std, f"{main}_续做", ref), ["整机 首次生成"])
        free = proto_free_flexspline(std)

        def make_free():
            path, reused, rep, _i = self.on_worker(lambda: SESSION.ensure_cached_part(shared_target(free), shared_target(free).stem, free["ops"], free["expect"]), "自由态柔轮")
            return {"status": "PASS" if rep and rep["ok"] else "FAIL", "file": path, "note": "自由状态单件，不进总装"}
        self.step("柔轮自由态", make_free, ["连接 SolidWorks"])
        self.step("整机 DETAIL", lambda: self.build(machine_design(dict(p, detail="DETAIL")), f"{main}_DETAIL", ref=ref), ["整机 首次生成"])
        self.step("整机 FAST", lambda: self.build(machine_design(dict(p, detail="FAST")), f"{main}_FAST", ref=ref, views=False), ["整机 首次生成"])
        if self.faults:
            self.step("反例", lambda: self.fault_suite(std, first), ["整机 首次生成"])
        if self.regress:
            for lab, q in (("不同速比 80", dict(p, ratio=80)), ("不同尺寸 CSF-25", dict(p, model="CSF-25-100-2UH"))):
                d = machine_design(q)
                self.step(f"回归 {lab}", lambda d=d, q=q: self.build(d, f"回归_{d['model']}_{d['dims']['zf'] // 2}_{tag}", views=False,
                                                                 ref=load_reference(d["model"]) if "ratio" not in q else None), ["整机 首次生成"])

    def timing(self, fn):
        rs = [fn(i) for i in range(1, self.repeat + 1)]
        ts = sorted(r["elapsed"] for r in rs)
        worst = next((r["status"] for r in rs if r["status"] != "PASS"), "PASS")
        return {"status": worst, "runs": rs, "median_s": ts[len(ts) // 2], "raw_s": [r["elapsed"] for r in rs]}

    def interrupt(self, design, job, ref):
        run = start_design(design, job, ref=ref, views=False, stop_after="配合：")
        end = time.time() + 5400
        while not run.finished and time.time() < end:
            time.sleep(0.2)
        half = len(run.man["assembly"].get("mates") or [])
        d = self.build(design, job, ref=ref, views=False)
        man = _jread(job_dir(job) / "manifest.json") or {}
        ok_ = man.get("assembly", {}).get("resumed") == 1
        d.update(mated_before_interrupt=half, resumed=ok_, expect_components=len(design["layout"]), expect_mates=sum(len(q["mates"]) for q in design["layout"]))
        if d.get("components") != d["expect_components"] or d.get("mates") != d["expect_mates"] or not ok_:
            d["status"] = "FAIL"
        return d

    def fault_suite(self, design, first):
        man = _jread(job_dir(first["job"]) / "manifest.json")
        rows = [self.on_worker(lambda c=c: run_fault(design, man, c), f"反例 {c['id']}") for c in fault_cases(design)]
        for fid, nm, d, want, must in (("D1", "夹具1 的螺纹孔做成光孔", fixture1_design("STANDARD", plain_hole=True), "SCREWS", "光孔"),
                                       ("D2", "夹具1 换成会顶到孔底的 20 mm 螺钉", fixture1_design("STANDARD", screw_length=20), "SCREWS", "顶到孔底")):
            r = self.build(d, f"反例{fid}_{self.stamp[-6:]}", views=False, dof=False)
            acc = _jread(job_dir(r["job"]) / "acceptance.json") or {}
            probs = next((c["problems"] for c in acc.get("checks", []) if c["id"] == want), [])
            hit = any(must in str(q) for q in probs)
            rows.append({"id": fid, "injected": nm, "expect": [want], "alarms": {want: probs[:4]}, "detected": hit, "status": "PASS" if hit else "FAIL"})
        base = self.on_worker(lambda: retest_baseline(design, man), "反例后复测")
        _jwrite(self.dir / "faults.json", {"cases": rows, "baseline_retest": base, "environment": acceptance_env()})
        bad = [r["id"] for r in rows if r["status"] != "PASS"] + ([] if base["ok"] else ["复测"])
        return {"status": "FAIL" if bad else "PASS", "cases": len(rows), "not_detected": bad, "baseline_retest": base["ok"],
                "note": "H（中断恢复）见“整机 中断后恢复”"}

    def summary(self) -> dict:
        native = acceptance_env()["native_sw"]
        st = [s["status"] for s in self.steps]
        return {"running": not self.finished, "current": self.current, "folder": str(self.dir), "native_sw": native,
                "verdict": "运行中" if not self.finished else "FAIL" if "FAIL" in st else "PARTIAL" if set(st) - {"PASS"} else "PASS",
                "steps": [{k: v for k, v in s.items() if k in ("step", "status", "reason", "failed", "unverified", "elapsed_s", "not_detected", "median_s", "parts_failed")
                           or (k in ("error", "errors") and v)} for s in self.steps]}

    def write(self):
        _jwrite(self.dir / "summary.json", dict(self.summary(), detail=self.steps, environment=acceptance_env()))
        s = self.summary()
        L = ["# 基准样机现场验收", "", f"结论：**{s['verdict']}**，环境：{acceptance_env()['kernel']}", ""]
        if not s["native_sw"]:
            L += ["> 没有连接真实 SolidWorks，这些结果只是离线预检。", ""]
        L += ["| 步骤 | 结果 | 用时(s) | 说明 |", "|---|---|---|---|"]
        for q in self.steps:
            why = q.get("reason") or (q.get("error") or {}).get("error") or "；".join([*q.get("failed", []), *[f"{x} 未验证" for x in q.get("unverified", [])], *[f"{x} 没报警" for x in
                  q.get("not_detected", [])], *[f"{x['part']}：{x['error']}" for x in q.get("parts_failed", [])]])
            L.append(f"| {q['step']} | {q['status']} | {q.get('median_s') or q['elapsed_s']} | {str(why)[:300]} |")
        (self.dir / "验收汇总.md").write_text("\n".join(L), encoding="utf-8")

    def pack(self):
        """把报告、日志、截图打成一个 zip，方便带回上网机。默认不含零件和装配体，文件小，也不外传模型。"""
        import zipfile
        z = self.dir.with_suffix(".zip")
        jobs = {s.get("job") for s in self.steps if s.get("job")} | {r.get("job") for s in self.steps for r in s.get("runs", [])}
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for q in self.dir.rglob("*"):
                if q.is_file():
                    f.write(q, f"汇总/{q.relative_to(self.dir)}")
            for j in filter(None, jobs):
                for q in job_dir(j).rglob("*"):
                    if q.is_file() and q.suffix.lower() in (".json", ".md", ".csv", ".log", ".png", ".jpg") and "_backup" not in q.parts:
                        f.write(q, f"{j}/{q.relative_to(job_dir(j))}")
        self.zip = str(z)


ACCEPT: dict = {"run": None}


def start_acceptance(params: dict, repeat: int = 1, faults: bool = True, regress: bool = False) -> Acceptance:
    if ACCEPT["run"] and not ACCEPT["run"].finished:
        raise SwError("一键验收正在运行", "JOB_RUNNING", "用 prototype(action=\"acceptance_status\") 查看")
    machine_design(params)                                  # 参数有问题先报出来
    a = ACCEPT["run"] = Acceptance(params, repeat, faults, regress)
    threading.Thread(target=a.run, name="acceptance", daemon=True).start()
    return a


def acceptance_cli(argv_params: str | None, repeat: int, regress: bool) -> int:
    """命令行一键验收：sw_mcp_server.exe --acceptance。返回 0 = 全部通过。"""
    try:
        prm = json.loads(Path(argv_params).read_text(encoding="utf-8-sig")) if argv_params else {}
        prm = {k: v for k, v in prm.items() if not k.startswith("_")}
        machine_design(prm)                                 # 参数不对就先停，不去动 SolidWorks
        if selftest() != 0:
            print("自检没通过，已停止。请把上面的输出带回来。", flush=True)
            return 2
    except (SwError, ValueError, OSError) as e:
        print(f"基准参数读不了或校核没过：{e}", flush=True)
        return 2
    a = Acceptance(prm, repeat, True, regress)
    t = threading.Thread(target=a.run, daemon=True)
    t.start()
    shown = 0
    while t.is_alive() or shown < len(a.steps):
        for s in a.steps[shown:]:
            print(f"[{s['status']}] {s['step']}  {s['elapsed_s']} 秒", flush=True)
            shown += 1
        t.join(0.5)
    s = a.summary()
    print(f"\n结论：{s['verdict']}\n汇总：{a.dir / '验收汇总.md'}\n打包：{getattr(a, 'zip', '')}", flush=True)
    return 0 if s["verdict"] == "PASS" and s["native_sw"] else 1


# ================= MCP 工具 =================
@mcp_tool
async def prototype(action: str = "plan", detail: str = "STANDARD", params: dict | str | None = None, job: str | None = None, only: list | None = None,
                    force: bool = False, rows: list | str | None = None, repeat: int = 1, regress: bool = False,
                    accept_assumptions: bool = False) -> dict:
    """V3.5 谐波整机基准样机（默认 CSF-20-100-2UH，带壳体和输出支承，外部尺寸来自公开样本）。优先用它，不要自己逐个画零件。
    action：plan 看参数、来源、校核、BOM、剖面布局（不连 SolidWorks）；fixtures 跑两个短测试；run 生成整机并自动重开验证（后台，用 job_status 查）；
    acceptance 一键跑夹具、整机、再次生成、局部修改、中断恢复、DETAIL、反例并打包结果；acceptance_status 查进度；reference 看样本对照表；
    import_reference 用 rows 导入官网图纸值 [{id,target,unit,source,where,basis:"drawing"}]；report 读某个任务的验收结论。
    detail：FAST 定位用 / STANDARD 默认 / DETAIL 加实体螺旋牙和齿顶倒角。params 例：{"ratio":80} 或 {"model":"CSF-25-100-2UH"}，也可覆盖 plan 里列出的任何假设参数。
    plan 之后不用重发全部参数：params={"base":"last", 新填的键…}。
    样本里没有的内部尺寸不会自己定：run 会返回 NEED_PARAMS 和 questions（带参考值），一次发给工程师逐项填。accept_assumptions=true 只在工程师看过清单、明确说“其余都用参考值”时用。
    only 只重做指定零件（名称或编号）；同一 job 名再次 run 会跳过没变的零件，中断后从断点继续。"""
    try:
        prm = with_base(dict(parse_json_arg(params, "params") or {}), "proto")
        if params is not None:
            LAST_DESIGN["proto"] = copy.deepcopy(prm)
        model = str(prm.get("model", "CSF-20-100-2UH")).upper()
        if action == "reference":
            r = load_reference(model)
            return {"success": True, **{k: r[k] for k in ("model", "variant", "source", "missing", "leader_unknown")},
                    "rows": [{k: q[k] for k in ("id", "interface", "target", "unit", "where", "basis", "note")} for q in r["rows"]]}
        if action == "import_reference":
            return import_reference(model, parse_json_arg(rows, "rows"))
        if action == "acceptance_status":
            a = ACCEPT["run"]
            return {"success": True, **a.summary(), "zip": getattr(a, "zip", None)} if a else {"success": False, "code": "JOB_NOT_FOUND", "error": "还没有跑过一键验收"}
        if action == "report":
            r = _jread(job_dir(str(job or "")) / "acceptance.json")
            if not r:
                return {"success": False, "code": "JOB_NOT_FOUND", "error": f"任务 {job} 没有验收结果", "hint": "先 run，再用 job_status 等到结束"}
            return {"success": True, "verdict": r["verdict"], "environment": r["environment"], "failed": r["failed"], "unverified": r["unverified"], "stages_s": r["stages_s"],
                    "checks": [{"id": c["id"], "name": c["name"], "status": c["status"], "problems": c["problems"][:8]} for c in r["checks"]],
                    "reference": [{k: q[k] for k in ("id", "target", "measured", "status")} for q in r["reference"]], "folder": str(job_dir(str(job)))}
        design = machine_design(dict(prm, detail=detail))
        qs = prototype_questions(prm, design) if ASK["on"] else []
        if action == "plan":
            if qs:
                ASKED.append({q["key"] for q in qs})
            return {"success": True, "questions": qs, "model": design["model"], "detail": design["detail"], "ok": design["ok"], "notes": design["notes"],
                    "failed_checks": [c for c in design["checks"] if not c["ok"]],
                    "params": {k: [v["value"], v["unit"], v["source"], v["label"]] for k, v in design["params"].items()},
                    "bom": [{k: b[k] for k in ("part_id", "name", "qty", "group", "integral")} for b in proto_bom(design)], "sections": proto_sections(design),
                    "coordinates": "总装：主轴 Z，安装法兰面 Z=0，+Z 朝输出端，0°=+X=波发生器长轴", "kinematics": harmonic_kinematics(design["dims"]["zf"], design["dims"]["zc"])}
        if action == "acceptance":
            a = start_acceptance(prm, repeat, True, regress)
            return {"success": True, "started": True, "folder": str(a.dir), "next": "用 prototype(action=\"acceptance_status\") 查看，直到 running=false"}
        if action == "fixtures":
            a, b = start_design(fixture1_design(detail), job or FIX1, force=force), start_design(fixture2_design(dict(prm, detail=detail)), (job or FIX2) + ("_2" if job else ""), force=force)
            return {"success": True, "jobs": [a.job, b.job], "next": "分别用 job_status(job, wait_s=45) 查看，两个都通过再 run"}
        if action == "run":
            old = _jread(job_dir(job or f"{design['model']}_{design['detail']}") / "design.json", {}) or {}
            seen = bool(old.get("accepted")) and old.get("input") == {k: v for k, v in prm.items() if k != "detail"}
            if qs and not seen and not (accept_assumptions and shown_before(qs)):
                raise need_answers(qs, ASK_HINT + "accept_assumptions=true 只在工程师看过这份清单、并且明确说“其余都用参考值”时用。")
            if qs:
                accept_rows(design)
                design["accepted"], design["input"] = True, {k: v for k, v in prm.items() if k != "detail"}
            run = start_design(design, job or f"{design['model']}_{design['detail']}", only=only, force=force, ref=load_reference(model))
            todo = [p["name"] for p in run.parts if p.get("run")]
            return {"success": True, "job": run.job, "folder": str(run.dir), "to_build": todo, "reused": len(run.parts) - len(todo), "will_assemble": bool(run.layout),
                    "next": f"job_status(job=\"{run.job}\", wait_s=45)，结束后 prototype(action=\"report\", job=\"{run.job}\")"}
        return {"success": False, "code": "INVALID_RECIPE", "error": f"未知 action {action}", "hint": "plan / fixtures / run / acceptance / acceptance_status / reference / import_reference / report"}
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "先用 action=\"plan\" 看可用参数"}


INSTRUCTIONS += """

【基准样机（V3.5，做谐波整机时优先于 harmonic_run）】
- 用户要“谐波减速机整机 / CSF-2UH / 样机”：prototype(action="plan") → prototype(action="fixtures") 两个短测试通过 → prototype(action="run", detail="STANDARD")
  → job_status(job, wait_s=45) 直到 running=false → prototype(action="report", job=...)。首次在一台新电脑上用时改用 action="acceptance" 一键跑完。
- 结论只看 report 的 verdict：PASS 才能说通过；PARTIAL 要说明哪些 UNVERIFIED；FAIL 把 problems 原样告诉用户，只改对应参数，用同一 job 名再 run。
- environment.native_sw=false 的结果只是离线预检，不能说成 SolidWorks 已验证。
- 外部尺寸来自公开样本，内部尺寸由工程师填写或同意；回复里要分开说，不能说成还原了厂商或公司的产品。
- 网络超时先查 job_status，不要重复提交；换 detail 不改接口和配合。harmonic_run 仍可用于任意尺寸的通用谐波方案。"""


@selftest_case
def _st_prototype(check):
    for model, extra in (("CSF-20-100-2UH", {}), ("CSF-20-100-2UH", {"ratio": 80}), ("CSF-20-100-2UH", {"ratio": 50}), ("CSF-25-100-2UH", {})):
        for d in DETAILS:
            q = machine_design({"model": model, "detail": d, **extra})
            for p in q["parts"] + [proto_free_flexspline(q)]:
                library_target(p["library_kind"], p["params"]) if p["kind"] == "library" else normalize_ops(p["ops"])
            names = {(t["a"][0], t["a"][1]) for x in q["layout"] for t in x["mates"]}
            have = {p["id"]: {"Front", "Right", "Top", "主轴线", *(p.get("datums") or {})} for p in q["parts"]}
            lost = [n for n in names if n[1] not in have[n[0]] and not n[1].startswith("孔轴_")]
            check(f"样机 {model} {extra or ''} {d}：{len(q['parts'])} 种零件、{len(q['layout'])} 个实例，校核全过，配合基准都存在 {lost or ''}", q["ok"] and not lost)
    a, b = (machine_design({"detail": d}) for d in ("FAST", "DETAIL"))
    check("切换细节级别：布局和配合完全相同", json.dumps(a["layout"]) == json.dumps(b["layout"]) and proto_interfaces(a["dims"]) == proto_interfaces(b["dims"]))
    check("传动公式：200/202 输入一周输出 −3.6°", harmonic_kinematics(200, 202)["output_deg"] == -3.6)
    f = fixture1_design("DETAIL")
    check("夹具 1：内外牙相位差半个螺距", 0 <= f["solid_pair"]["phase_lift"] < 1.0)
    check("夹具 2：只含四种零件", {q["part"] for q in fixture2_design()["layout"]} == {"CS", "FS", "FB", "CAM"})
