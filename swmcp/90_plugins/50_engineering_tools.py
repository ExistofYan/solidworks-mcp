# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.4 任务流水线与工具】每个零件单独建模、单独记录、单独重试；装配、配合、验证也各是一步
#
# 任务文件夹：输出目录/jobs/<任务名>/
#   design.json      设计参数（带来源）、校核结果       manifest.json  每个零件的状态、配方指纹、错误信息
#   recipes/*.json   每个零件自己的配方（可独立重建）   recipes/<id>.override.json  存在时优先使用（手工改配方用）
#   parts/*.SLDPRT   自制零件                           <任务名>.SLDASM  装配体
#   logs/*.log       每个零件的过程与错误日志           report.md / bom.csv  报告与明细表
# 重跑同一个任务名：配方没变且文件还在的零件直接跳过，只重建变化的和失败的。
# 用户手工改过的零件文件不会被覆盖，除非 force=true（旧文件先移到 _backup）。

JOBS: dict = {}          # 任务名 → 运行状态（只在内存里；持久状态在 manifest.json）


def job_dir(job: str) -> Path:
    return CFG.output_dir / "jobs" / safe_name(job)


def _jread(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _jwrite(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)                                      # 写一半断电也不会留下坏文件


def file_sha(p) -> str | None:
    import hashlib
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]
    except OSError:
        return None


def _err_dict(e: BaseException) -> dict:
    if isinstance(e, SwError):
        d = e.to_dict()
        return {k: d[k] for k in ("code", "error", "hint", "failed_step", "failed_op", "attempts") if d.get(k) is not None}
    return {"code": "COM_ERROR", "error": err_text(e), "trace": traceback.format_exc()[-1200:]}


# ---------------- 会话方法：建一个零件文件、验证零件 ----------------
@session_method
def release_file(self, path: Path) -> None:
    """要写的文件如果正开着：没有未保存修改就关掉；有就停下，不丢用户的工作。"""
    d = try_call(self.app, "GetOpenDocumentByName", str(path))
    if d is None:
        return
    if try_call(d, "GetSaveFlag"):
        raise SwError(f"{Path(path).name} 正开着并且有未保存的修改", "FILE_BUSY", "先在 SolidWorks 里保存或关闭它，再重新运行任务")
    try_call(self.app, "CloseDoc", call(d, "GetTitle"))


@session_method
def check_part_model(self, model, ctx, expect: dict | None = None, warnings=()) -> dict:
    """零件验证：有实体、实体数量、外形尺寸、特征无错误。尺寸小偏差只提醒，偏差大才算失败。"""
    expect = expect or {}
    sm = self.summary(model, ctx)
    bodies = len(_bodies(model))
    checks = [{"name": "有实体", "ok": bodies > 0 and (sm.get("volume_mm3") or 0) > 0, "volume_mm3": sm.get("volume_mm3")},
              {"name": "特征没有错误", "ok": not sm.get("feature_errors"), "errors": sm.get("feature_errors") or []}]
    if expect.get("bodies"):
        checks.append({"name": "实体数量", "ok": bodies == expect["bodies"], "expect": expect["bodies"], "got": bodies})
    notes = [str(w) for w in warnings]
    if expect.get("size_mm") and sm.get("size_mm"):
        got = [sm["size_mm"][k] for k in "XYZ"]
        want = expect["size_mm"]
        dev = [abs(a - b) for a, b in zip(got, want)]
        ok = all(q <= max(1.0, 0.03 * w) for q, w in zip(dev, want))
        checks.append({"name": "外形尺寸 X/Y/Z", "ok": ok, "expect": want, "got": got})
        if ok and max(dev) > 0.05:
            notes.append(f"外形尺寸与设计差 {max(dev):.3f} mm（椭圆/齿形的包围盒是近似值时会这样）")
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "warnings": notes, "features": sm.get("feature_count"),
            "mass_kg": sm.get("mass_kg"), "size_mm": sm.get("size_mm")}


@session_method
def build_part_to(self, target: Path, name: str, ops: list[dict], expect=None, step: bool = False, logs=None, view: bool = False):
    """新建零件 → 执行配方 → 验证 → 保存（可附带 STEP）→ 关闭。失败时关闭残件并抛出错误。"""
    logs = logs if logs is not None else []
    self.connect()
    nops = normalize_ops(ops)
    self.release_file(target)
    model, ctx = self.new_part(name)
    img = None
    try:
        b = Builder(self, model, ctx, logs)
        with self.fast_mode(model):
            b.run(nops)
        self.rebuild(model)
        report = self.check_part_model(model, ctx, expect, b.warnings)
        if not report["ok"]:
            bad = [c for c in report["checks"] if not c["ok"]]
            raise SwError(f"零件验证没通过：{json.dumps(bad, ensure_ascii=False)[:500]}", "VALIDATION_FAILED", "检查对应尺寸或特征")
        target.parent.mkdir(parents=True, exist_ok=True)
        if view:
            try:
                data, fmt, _ = self._snap(model, ctx, "isometric", *CFG.preview_size)
                img = (data, fmt)
            except Exception:  # noqa: BLE001
                pass
        else:
            try_call(model, "ShowNamedView2", "", VIEWS["isometric"])
            try_call(model, "ViewZoomtofit2")
        self._save_as(model, target, as_copy=False)
        self.rekey(model, ctx)
        ctx.saved_path = str(target)
        if step:
            try:
                self._save_as(model, target.with_suffix(".STEP"), as_copy=True)
            except SwError as e:
                report["warnings"].append(f"STEP 导出失败：{e}")
    finally:
        try_call(self.app, "CloseDoc", call(model, "GetTitle"))
        self.parts.pop(ctx.title, None)
    return report, img


@session_method
def ensure_library_part(self, kind: str, params: dict, logs=None, view: bool = False):
    """标准件：同参数、同引擎版本、验证有效的文件直接用；文件在但没有有效记录时先打开检查一遍；都不行才新建（同时存 STEP）。"""
    target, ops, _mat = library_target(kind, params)
    return self.ensure_cached_part(target, target.stem, ops, None, logs, view, step=True, meta={"kind": kind, "params": params})


@session_method
def ensure_cached_part(self, target: Path, name: str, ops, expect=None, logs=None, view: bool = False, step: bool = False, meta=None):
    """[V3.5] 按内容命名的零件文件：返回 (路径, 是否复用, 验证结果, 截图)。旧文件只移到 _backup，不直接覆盖。"""
    h = ops_hash(ops)
    ok, why = part_cache_state(target, h)
    if ok:
        return str(target), True, (_jread(sidecar(target)) or {}).get("validation"), None
    if target.is_file():
        if why == "没有验证记录":                            # 旧版本建的库文件：打开检查，合格就补记录继续用
            was_open = try_call(self.app, "GetOpenDocumentByName", str(target)) is not None
            model, ctx, _t = self.open_doc(str(target))
            rep = self.check_part_model(model, ctx, expect)
            if not was_open:
                try_call(self.app, "CloseDoc", call(model, "GetTitle"))
            if rep["ok"]:
                write_sidecar(target, h, rep, ops=ops, **(meta or {}))
                return str(target), True, rep, None
        self.release_file(target)
        dst = target.parent / "_backup" / f"{target.stem}_{time.strftime('%Y%m%d_%H%M%S')}{target.suffix}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(target, dst)
        if logs is not None:
            logs.append(f"缓存失效（{why}），旧文件移到 {dst}")
    rep, img = self.build_part_to(target, name, ops, expect, step=step, logs=logs, view=view)
    write_sidecar(target, h, rep, ops=ops, **(meta or {}))
    return str(target), False, rep, img


def shared_target(p: dict) -> Path:
    """基准样机零件：文件名带配方指纹，换参数或换细节级别会生成新文件，旧的已验证文件保留。"""
    return CFG.output_dir / "Prototype_Parts" / safe_name(p.get("folder") or "公用") / f"{safe_name(p['name'])}_{ops_hash(p['ops'])[:8]}.SLDPRT"


# ---------------- 任务流水线 ----------------
class JobRunner:
    """把一个任务拆成很多小步，逐个放进 SolidWorks 工作线程；每步之间其他工具可以插队，单步失败不影响其余零件。"""

    def __init__(self, job: str, man: dict, parts: list[dict], layout, opts: dict):
        self.job, self.man, self.parts, self.layout, self.opts = job, man, parts, layout, opts
        self.dir = job_dir(job)
        self.t0, self.current, self.cur_t0 = time.time(), None, None
        self.cancelled, self.finished = False, False
        self.steps: list = []
        self.done_steps, self.img = 0, None

    def save(self):
        self.man["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _jwrite(self.dir / "manifest.json", self.man)

    def start(self):
        self.steps = [(f"零件：{p['name']}", lambda p=p: self.step_part(p)) for p in self.parts if p.get("run")]
        if self.layout:
            self.steps.append(("装配：插入并核对位置", self.step_insert))
        if self.steps:
            self.steps.insert(0, ("准备：关闭旧装配体", self.step_close_old))
        self.total = len(self.steps)
        self.save()
        self._next()

    def step_close_old(self):
        """旧装配体开着会锁住零件文件，先关掉；有未保存修改就整体停下，不丢用户的工作。"""
        try:
            SESSION.release_file(self.dir / f"{safe_name(self.job)}.SLDASM")
        except SwError:
            self.steps.clear()
            raise

    def _next(self):
        if self.cancelled or JOBS.get(self.job) is not self:
            self.finished = True
            return
        if not self.steps:
            self.finish()
            return
        name, fn = self.steps.pop(0)
        queued = time.time()

        def run():
            if self.cancelled or JOBS.get(self.job) is not self:
                self.finished = True
                return
            self.current, self.cur_t0 = name, time.time()
            mark = perf_mark()
            try:
                SESSION.connect()
                fn()
            except Exception as e:  # noqa: BLE001
                self.man.setdefault("errors", []).append({"step": name, **_err_dict(e)})
                log.exception("任务 %s 的步骤 %s 失败", self.job, name)
                if isinstance(e, SwError) and e.code == "SW_CONNECT_FAILED":
                    self.steps.clear()
            finally:
                self.current = None
                self.done_steps += 1
                self.man.setdefault("perf", []).append({"step": name, "queue_s": round(self.cur_t0 - queued, 3), **perf_since(mark)})
                if self.opts.get("stop_after") and name.startswith(self.opts["stop_after"]):
                    self.cancelled = True                   # 只给断点恢复测试用
                self.save()
                self._next()
        WORKER.submit_bg(run, f"{self.job}/{name}")

    # ---- 零件 ----
    def step_part(self, p: dict):
        rec, t0, logs = self.man["parts"][p["id"]], time.time(), []
        rec["ran"] = True
        rec.update(status="building", error=None)
        self.save()
        try:
            if p["kind"] in ("library", "shared"):
                if p["kind"] == "library":
                    path, reused, rep, _ = SESSION.ensure_library_part(p["library_kind"], p["params"], logs)
                else:
                    path, reused, rep, _ = SESSION.ensure_cached_part(shared_target(p), shared_target(p).stem, p["ops"], p.get("expect"), logs)
                rec.update(path=path, status="reused" if reused else "done", validation=rep)
            else:
                target = Path(rec["path"])
                self._protect(target, rec)
                rep, _ = SESSION.build_part_to(target, target.stem, p["ops"], p.get("expect"), step=self.opts.get("step", False), logs=logs)
                rec.update(status="done", validation=rep)
            rec.update(hash=p["hash"], sha=file_sha(rec["path"]), stale=False)
        except Exception as e:  # noqa: BLE001
            rec.update(status="failed", error=_err_dict(e))
            logs.append(f"失败：{rec['error'].get('error')}")
        rec["elapsed_s"] = round(time.time() - t0, 1)
        lp = self.dir / "logs" / f"{p['id']}_{safe_name(p['name'])}.log"
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text("\n".join([time.strftime("%Y-%m-%d %H:%M:%S"), *logs,
                                 json.dumps(rec.get("error") or rec.get("validation"), ensure_ascii=False, indent=2)]), encoding="utf-8")

    def _protect(self, target: Path, rec: dict):
        """旧文件先进 _backup，任何情况下都不直接覆盖。"""
        if target.is_file():
            SESSION.release_file(target)
            dst = self.dir / "_backup" / f"{target.stem}_{time.strftime('%Y%m%d_%H%M%S')}{target.suffix}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, dst)
            rec["backup"] = str(dst)

    # ---- 装配 ----
    def _asm(self):
        asm, _ctx, _t = SESSION.open_doc(self.man["assembly"]["path"])
        return asm

    def _resumable(self, am) -> bool:
        """断点续做：看装配体文件的实际状态，零部件一个不多一个不少、位置都对才接着做，否则重新装。"""
        if not am.pop("resume", False) or not am.get("names") or not Path(am["path"]).is_file():
            return False
        asm = self._asm()
        have = {str(getattr(c, "Name2", "")): c for c in (try_call(asm, "GetComponents", True) or ())}
        if set(have) != set(am["names"].values()):
            return False
        for inst, n in am["names"].items():
            m = SESSION.component_matrix(have[n])
            if inst not in self.items or not m or matrix_deviation(m, layout_matrix(self.items[inst]))[0] > POS_TOL:
                return False
        return True

    def step_insert(self):
        am = self.man["assembly"]
        failed = [r["name"] for r in self.man["parts"].values() if r["status"] not in ("done", "reused", "kept")]
        if failed:
            am.update(status="skipped", reason=f"这些零件还没建好：{'、'.join(failed)}")
            return
        target = Path(am["path"])
        items = [dict(q, path=self.man["parts"][q["part"]]["path"] if q["part"] in self.man["parts"] else q["path"]) for q in self.layout]
        self.items = {q["inst"]: q for q in items}
        self.explicit = any(q.get("mates") for q in items)
        if self._resumable(am):
            am["resumed"] = am.get("resumed", 0) + 1
        else:
            SESSION.release_file(target)
            self._protect(target, am)
            asm, ctx = SESSION.asm_new(target.stem)
            with SESSION.fast_mode(asm):
                ins = SESSION.asm_insert(asm, items)
            SESSION._save_as(asm, target, as_copy=False)
            SESSION.rekey(asm, ctx)
            am.update(status="inserted", names={i: r["name"] for i, r in ins.items()}, mates=[],
                      bad_positions=[{"inst": i, **r} for i, r in ins.items() if not r["ok"]])
        todo = [q["inst"] for q in items if not q["fixed"]]
        main = [i for i in todo if self.items[i].get("mate") or self.explicit]
        rest = [i for i in todo if i not in main]
        more = [(f"配合：{'、'.join(main[k:k + 3])}", lambda g=main[k:k + 3]: self.step_mate(g)) for k in range(0, len(main), 3)]
        if self.explicit:
            more = [(f"配合：{'、'.join(main[k:k + 5])}", lambda g=main[k:k + 5]: self.step_mate(g)) for k in range(0, len(main), 5)]
        if rest:
            more += [(f"固定紧固件 {k + 1}~{min(k + 25, len(rest))}", lambda g=rest[k:k + 25]: self.step_mate(g)) for k in range(0, len(rest), 25)]
        if self.opts.get("gear"):
            more.append(("输入/输出转速比配合", self.step_gear))
        more.append(("装配验证", self.step_validate))
        self.total += len(more)
        self.steps = more + self.steps

    def step_mate(self, group):
        asm = self._asm()
        am = self.man["assembly"]
        with SESSION.fast_mode(asm):
            loose = [i for i in group if not (self.items[i].get("mate") or self.items[i].get("mates") or self.explicit)
                     and not self.items[i].get("lock_to_host")]
            if loose:
                SESSION.asm_fix_many(asm, [SESSION._component(asm, am["names"][i]) for i in loose])
            for inst in group:
                r = SESSION.asm_mate_instance(asm, self.items, am["names"], inst)
                if r["mates"] or r["failed"]:
                    am["mates"] = [q for q in am["mates"] if q["inst"] != inst] + [r]
        am["status"] = "mating"
        SESSION.rebuild(asm)
        try_call(asm, "Save3", SW_SAVE_SILENT, byref_int(), byref_int())

    def step_gear(self):
        """运动用途：输入轴和输出法兰之间加齿轮配合（转速比 = 速比，方向相反）。"""
        asm, g, am = self._asm(), self.opts["gear"], self.man["assembly"]
        a, b = (SESSION.asm_datum(SESSION._component(asm, am["names"][k]), "主轴线") for k in (g["a"], g["b"]))
        ok, code = (False, "找不到主轴线") if a is None or b is None else SESSION.asm_mate(asm, a, b, "gear", gear=(1.0, float(g["ratio"])))
        am["gear_mate"] = {"ok": ok, "error": None if ok else code, "ratio": g["ratio"]}

    def step_validate(self):
        if self.opts.get("acceptance"):                     # [V3.5] 基准样机和夹具：存盘 → 关闭 → 重开 → 从真实模型回读
            self.opts["acceptance"](self)
            return
        asm, am = self._asm(), self.man["assembly"]
        am["validation"] = SESSION.asm_validate(asm, self.items, am["names"], self.opts.get("expected") or (),
                                                self.opts.get("distances") or (), bool(self.opts.get("motion")))
        ctx = SESSION.ctx_for(asm)
        ctx.name = self.job
        try:
            data, fmt, path = SESSION._snap(asm, ctx, "isometric", *CFG.preview_size)
            self.img, am["preview"] = (data, fmt), path
        except Exception as e:  # noqa: BLE001
            am["preview_error"] = err_text(e)
        # 保存装配体时 SolidWorks 可能顺带更新零件文件，保存后刷新指纹，避免误判成“用户改过”
        before = {k: file_sha(r["path"]) == r.get("sha") for k, r in self.man["parts"].items()}
        SESSION._save_as(asm, Path(am["path"]), as_copy=False)
        for k, same in before.items():
            if same:
                self.man["parts"][k]["sha"] = file_sha(self.man["parts"][k]["path"])
        am.update(status="done" if am["validation"]["ok"] else "done_with_issues", sha=file_sha(am["path"]))

    def finish(self):
        self.man["elapsed_s"] = round(time.time() - self.t0, 1)
        self.man["cache"] = {"hit": sum(r["status"] in ("reused", "kept") or not r.get("ran") for r in self.man["parts"].values()),
                             "built": sum(bool(r.get("ran")) and r["status"] == "done" for r in self.man["parts"].values())}
        try:
            write_job_report(self.dir, self.man, self.layout)
        except Exception:  # noqa: BLE001
            log.exception("写报告失败")
        self.save()
        self.finished = True


def write_job_report(folder: Path, man: dict, layout) -> None:
    des = _jread(folder / "design.json", {}) or {}
    src = {"user": "用户给定", "drawing": "图纸/手册", "standard": "标准/公开样本", "calc": "计算", "assumed": "假设，待确认", "accepted": "参考值，工程师已同意"}
    L = [f"# {man['job']} 建模报告", "", f"更新时间：{time.strftime('%Y-%m-%d %H:%M:%S')}，用时 {man.get('elapsed_s', 0)} 秒", ""]
    if des:
        L += ["## 说明", "", *[f"- {n}" for n in des.get("notes", [])], "", "## 参数", "", "| 参数 | 数值 | 单位 | 来源 |", "|---|---|---|---|"]
        L += [f"| {v['label']}（{k}） | {v['value']} | {v['unit']} | {src.get(v['source'], v['source'])}{'：' + v['from'] if v.get('from') else ''} |" for k, v in des.get("params", {}).items()]
        L += ["", "## 设计校核", "", "| 项目 | 数值 | 下限 | 结果 |", "|---|---|---|---|"]
        L += [f"| {c['name']} | {c['value']} | {c['min']} | {'通过' if c['ok'] else '不通过'} |" for c in des.get("checks", [])]
    if des.get("drawing_compare"):
        L += ["", "## 和图纸对照", "", "| 尺寸 | 图纸 | 模型设计值 | 差 | 结果 |", "|---|---|---|---|---|"]
        L += [f"| {r['name']} | {r['drawing']:g} | {'没有这个尺寸' if r['model'] is None else format(r['model'], 'g')} | {'' if r['diff'] is None else format(r['diff'], 'g')} | {'一致' if r['ok'] else '**不一致**'} |" for r in des["drawing_compare"]]
    stat = {"done": "新建", "reused": "复用", "kept": "保留（用户改过）", "failed": "失败", "pending": "未建", "building": "中断"}
    L += ["", "## 零件", "", "| 零件 | 状态 | 用时(s) | 文件或错误 |", "|---|---|---|---|"]
    for r in man["parts"].values():
        L.append(f"| {r['name']} | {stat.get(r['status'], r['status'])} | {r.get('elapsed_s', '')} | "
                 f"{Path(r['path']).name if r['status'] != 'failed' else (r.get('error') or {}).get('error', '')} |")
    am = man.get("assembly") or {}
    if am:
        L += ["", "## 装配", "", f"状态：{am.get('status')} {am.get('reason', '')}", ""]
        for c in (am.get("validation") or {}).get("checks", []):
            rest = {k: v for k, v in c.items() if k not in ("name", "ok") and v not in ([], None)}
            L.append(f"- {'通过' if c['ok'] else '**未通过**'}：{c['name']} {json.dumps(rest, ensure_ascii=False)[:600] if rest else ''}")
        for m in am.get("mates", []):
            if m["failed"]:
                L.append(f"- 配合退回固定：{m['inst']}，{'；'.join(m['failed'])}")
    (folder / "report.md").write_text("\n".join(L), encoding="utf-8")
    cnt: dict = {}
    for q in layout or []:
        cnt[q["part"]] = cnt.get(q["part"], 0) + 1
    with open(folder / "bom.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["序号", "名称", "数量", "材料", "类别", "文件", "单重_kg", "总重_kg"])
        for i, (k, r) in enumerate(man["parts"].items(), 1):
            m = (r.get("validation") or {}).get("mass_kg")   # [V3.14] 建零件时从 SolidWorks 读回的质量
            w.writerow([i, r["name"], cnt.get(k, 0), r.get("material", ""), "标准件" if r["kind"] == "library" else "自制件", Path(r["path"]).name,
                        "" if m is None else m, "" if m is None else round(m * cnt.get(k, 0), 6)])


def prepare_job(job: str, parts: list[dict], layout, opts: dict, only=None, force: bool = False, assemble: bool = True) -> JobRunner:
    """对照 manifest 决定每个零件：跳过 / 重建 / 保留用户修改。"""
    if onsite_running() and threading.current_thread() is not ONSITE["thread"]:
        raise SwError("现场验证正在跑，先不能建模", "BUSY", "server_status(verify=\"status\") 看进度")
    run = JOBS.get(job)
    if run and not run.finished:
        raise SwError(f"任务 {job} 正在运行", "JOB_RUNNING", "用 job_status 查看；要停就 job_status(job, cancel=true)")
    folder = job_dir(job)
    folder.mkdir(parents=True, exist_ok=True)
    old = _jread(folder / "manifest.json", {}) or {}
    man = {"job": job, "parts": {}, "assembly": old.get("assembly") or {}, "errors": []}
    names = {p["name"]: p["id"] for p in parts}
    want = {names.get(str(o), str(o)) for o in (only or [])}
    unknown = want - {p["id"] for p in parts}
    if unknown:
        raise SwError(f"没有这些零件：{sorted(unknown)}", "INVALID_RECIPE", f"可选：{'、'.join(names)}")
    changed = False
    for p in parts:
        prev = (old.get("parts") or {}).get(p["id"], {})
        if p["kind"] == "library":
            path, ops, mat = library_target(p["library_kind"], p["params"])
        elif p["kind"] == "shared":
            override = _jread(folder / "recipes" / f"{p['id']}.override.json")
            if override:
                p["ops"], p["expect"] = (override["ops"] if isinstance(override, dict) else override), {}
            path, ops, mat = shared_target(p), p["ops"], p.get("material", "")
            _jwrite(folder / "recipes" / f"{p['id']}.json", {"id": p["id"], "name": p["name"], "ops": ops, "expect": p.get("expect"),
                                                             "datums": p.get("datums"), "structure": p.get("structure")})
        else:
            path = folder / "parts" / f"{safe_name(job)}_{safe_name(p['name'])}.SLDPRT"
            override = _jread(folder / "recipes" / f"{p['id']}.override.json")
            if override:
                p["ops"], p["expect"] = (override["ops"] if isinstance(override, dict) else override), {}
            ops, mat = p["ops"], p.get("material", "")
            _jwrite(folder / "recipes" / f"{p['id']}.json", {"id": p["id"], "name": p["name"], "ops": ops, "expect": p.get("expect"),
                                                             "datums": p.get("datums"), "structure": p.get("structure")})
        p["hash"] = ops_hash(ops)
        rec = dict(prev, name=p["name"], kind=p["kind"], path=str(path), material=mat, ran=False)
        exists, forced = path.is_file(), force and (not want or p["id"] in want)
        edited = exists and p["kind"] == "custom" and prev.get("sha") and file_sha(path) != prev["sha"]
        fresh = exists and prev.get("hash") == p["hash"] and prev.get("status") in ("done", "reused", "kept")
        if p["kind"] in ("library", "shared"):
            hit, why = part_cache_state(path, p["hash"])
            rec["cache"] = why
            if hit and not (forced and p["kind"] == "shared"):
                rec.update(status="reused", hash=p["hash"], error=None)
            else:
                if hit:                                     # force：让伴随记录失效，旧文件会移到 _backup
                    _jwrite(sidecar(path), dict(_jread(sidecar(path)) or {}, engine="force"))
                p["run"], changed = True, True
                rec["status"] = "pending"
        elif edited and not forced:
            rec.update(status="kept", stale=prev.get("hash") != p["hash"], note="文件被手工改过，保留不覆盖；要重建请 force=true")
        elif fresh and not forced:
            pass
        elif want and p["id"] not in want:
            if not exists:
                rec["status"] = "pending"
            else:
                rec["status"] = "done" if prev.get("status") == "done" else "pending"
                rec["stale"] = prev.get("hash") != p["hash"]
        else:
            p["run"] = True
            rec["status"] = "pending"
            changed = True
        man["parts"][p["id"]] = rec
    asm_path = folder / f"{safe_name(job)}.SLDASM"
    lay_hash = ops_hash([[q["inst"], q["part"], q["pos"], q["rot"], q.get("mate"), q.get("mates"), str(q.get("path") or "")] for q in layout or []]
                        + [p["hash"] for p in parts] + [engine_tag(), opts.get("tag")])
    am = man["assembly"]
    if not layout or not assemble:
        layout = None
    elif am.get("layout_hash") == lay_hash and am.get("status") == "done" and asm_path.is_file() and not changed and not force:
        layout = None
    elif am.get("layout_hash") == lay_hash and am.get("status") in ("inserted", "mating") and asm_path.is_file() and not changed and not force:
        man["assembly"] = dict(am, resume=True)
    else:
        man["assembly"] = {"path": str(asm_path), "layout_hash": lay_hash, "status": "pending"}
    r = JobRunner(job, man, parts, layout, opts)
    r.full_layout = layout
    return r


def job_summary(job: str, detail: bool = False) -> dict:
    run = JOBS.get(job)
    man = run.man if run else _jread(job_dir(job) / "manifest.json")
    if not man:
        have = sorted(p.name for p in (CFG.output_dir / "jobs").glob("*") if (p / "manifest.json").is_file()) if (CFG.output_dir / "jobs").is_dir() else []
        raise SwError(f"没有任务 {job}", "JOB_NOT_FOUND", f"已有任务：{have}")
    count: dict = {}
    for r in man["parts"].values():
        count[r["status"]] = count.get(r["status"], 0) + 1
    running = bool(run and not run.finished)
    am = man.get("assembly") or {}
    d = {"success": True, "job": job, "running": running, "folder": str(job_dir(job)), "parts": count,
         "failed": [{"part": r["name"], **{k: v for k, v in (r.get("error") or {}).items() if k in ("code", "error", "hint", "failed_step", "failed_op")}}
                    for r in man["parts"].values() if r["status"] == "failed"],
         "kept_user_edits": [r["name"] + ("（设计参数已变，这个文件还是旧尺寸）" if r.get("stale") else "") for r in man["parts"].values() if r["status"] == "kept"]}
    if running:
        d.update(step=run.current, step_elapsed_s=round(time.time() - run.cur_t0, 1) if run.cur_t0 and run.current else None,
                 progress=f"{run.done_steps}/{run.total}", elapsed_s=round(time.time() - run.t0, 1))
        if run.current and time.time() - run.cur_t0 > 600:
            d["hint"] = "这一步超过 10 分钟：请看 SolidWorks 是否有弹窗。重启后用同一任务名再运行，会从没完成的零件继续"
    else:
        d.update(elapsed_s=man.get("elapsed_s"), report=str(job_dir(job) / "report.md"), bom=str(job_dir(job) / "bom.csv"))
    if am:
        v = am.get("validation") or {}
        d["assembly"] = {"path": am.get("path"), "status": am.get("status"), "reason": am.get("reason"),
                         "components": len(am.get("names") or {}), "mated": sum(1 for m in am.get("mates", []) if not m["fallback_fixed"]),
                         "mate_fallback": [{"inst": m["inst"], "why": m["failed"]} for m in am.get("mates", []) if m["fallback_fixed"]],
                         "gear_mate": am.get("gear_mate"),
                         "checks": [c if not c["ok"] or detail else {"name": c["name"], "ok": True} for c in v.get("checks", [])]}
    if man.get("errors"):
        d["errors"] = man["errors"][-5:]
    if not running:
        d["ok"] = not d["failed"] and not man.get("errors") and am.get("status") in (None, "done")
    return d


# ---------------- 单个零件入口 ----------------
def _z2ratio(offset):
    return lambda v: (float(v) - offset) / 2


# 组件名 → 实现方式。aliases：常见参数名 → 引擎参数名（可带换算）；need：缺了就不建，列为“待确定”
COMPONENTS = {
    "CircularSpline": {"cn": "刚轮", "part": "CS", "aliases": {"teeth": ("ratio", _z2ratio(2)), "outer_diameter": "circular_spline_od", "face_width": "tooth_width"}},
    "Flexspline": {"cn": "柔轮", "part": "FS", "aliases": {"teeth": ("ratio", _z2ratio(0)), "wall": "flexspline_wall", "face_width": "tooth_width", "length": "cup_length"}},
    "WaveGenerator": {"cn": "波发生器", "part": "CAM", "also": ["FB"], "aliases": {"bore": "input_shaft_diameter"}},
    "InputShaft": {"cn": "输入轴", "part": "SH", "aliases": {"diameter": "input_shaft_diameter", "extension": "input_extension"}},
    "OutputFlange": {"cn": "输出法兰", "part": "OF", "aliases": {"screw": "output_screw"}},
    "Housing": {"cn": "壳体", "part": "HS", "aliases": {"outer_diameter": "housing_od", "flange_diameter": "mount_flange_od", "flange_thickness": "mount_flange_thickness"}},
    "CycloidDisc": {"cn": "摆线轮", "part": "CD", "topology": "rv", "aliases": {}},
    "PinHousing": {"cn": "针齿壳", "part": "PH", "topology": "rv", "aliases": {"outer_diameter": "housing_od"}},
    "CrankShaft": {"cn": "曲柄轴", "part": "CK", "topology": "rv", "aliases": {}},
    "PlanetGear": {"cn": "MRV 行星齿轮", "part": "PG", "topology": "rv", "aliases": {}},
    "RVOutputShaft": {"cn": "MRV 输出轴", "part": "OF", "topology": "rv", "aliases": {}},
    "SupportFlange": {"cn": "支撑法兰", "part": "SF", "topology": "rv", "aliases": {}},
    "InputCover": {"cn": "输入端盖", "part": "IC", "aliases": {}},
    "OutputCover": {"cn": "输出端盖", "part": "EC", "aliases": {}},
    "SealCover": {"cn": "透盖", "part": "SC", "aliases": {}},
    "Bearing": {"cn": "轴承", "library": "bearing", "need": ["code"]},
    "Screw": {"cn": "内六角螺钉", "library": "socket_screw", "need": ["size", "length"]},
    "Key": {"cn": "平键", "library": "flat_key", "need": ["shaft_diameter", "length"]},
    "Circlip": {"cn": "轴用挡圈", "library": "circlip", "need": ["shaft_diameter"]},
    "OilSeal": {"cn": "油封", "library": "oil_seal", "need": ["shaft_diameter"]},
    "Coupling": {"cn": "套筒联轴器", "library": "shaft_coupling", "need": ["shaft_diameter"]},
    "Shaft": {"cn": "阶梯轴/回转件", "library": "revolved_part", "need": ["profile"]},
    "BoltPattern": {"cn": "孔组（加在当前零件上）", "template": "hole_pattern", "need": ["y"]}}


def resolve_component(component: str, params: dict) -> dict:
    """返回 {"mode","ops"/"kind"…} 或 {"missing": […]}。"""
    key = re.sub(r"^create_|[\s_\-]", "", str(component)).lower()
    name = next((k for k, v in COMPONENTS.items() if key in (k.lower(), v["cn"])), None)
    if name is None:
        raise SwError(f"未知组件 {component}", "INVALID_RECIPE", "可用：" + "、".join(f"{k}（{v['cn']}）" for k, v in COMPONENTS.items()))
    c, params = COMPONENTS[name], dict(params or {})
    if "part" not in c:
        miss = [k for k in c["need"] if params.get(k) is None]
        if miss:
            return {"component": name, "missing": miss}
        if "template" in c:
            return {"component": name, "mode": "apply", "ops": [dict({"op": "template", "name": c["template"]}, **params)]}
        kind = c["library"]
        if kind == "bearing":
            kind = "crossed_roller_real" if str(params["code"]).upper().startswith("RB") else "ball_bearing_real"
        return {"component": name, "mode": "library", "kind": kind, "params": params}
    prm = {"topology": c["topology"]} if c.get("topology") else {}
    if params.get("topology") and prm and topology_of(params) != "rv":
        raise ValueError(f"{c['cn']} 是 MRV 减速机的零件，topology 不用写")
    topo = topology_of({**params, **prm})
    hub = name == "WaveGenerator" and (topo != "housed_cup" or params.get("input_bore") is not None or params.get("input_type") in ("bore", "孔"))
    for k, v in params.items():
        a = c["aliases"].get(k, k)
        if hub and k == "bore":                              # 这几种的波发生器中间是带键槽的孔
            a = "input_bore"
        if isinstance(a, tuple):
            prm[a[0]] = a[1](v)
        else:
            prm[a] = v
    miss = harmonic_missing(prm)
    if miss:
        return {"component": name, "missing": miss}
    res = harmonic_engineer_py(engine_params(prm))
    parts = {p["id"]: p for p in finish_parts(res, harmonic_parts(res), prm)}
    if c["part"] not in parts:
        raise ValueError(f"{TOPOLOGIES[topo]} 没有{c['cn']}；有：{'、'.join(p['name'] for p in parts.values())}")
    rel = set(k for z in REDUCER_KNOWLEDGE["rv" if topo == "rv" else "harmonic"]["零件"].values() if c["part"] in z["id"] for k in z["参数"])
    return {"component": name, "mode": "custom", "parts": [parts[i] for i in [c["part"], *c.get("also", [])]], "design": res, "params": prm,
            "related": rel, "pending": [q for q in res["pending"] if q["key"] in rel]}


def public_design(res: dict) -> dict:
    return {k: v for k, v in res.items() if k not in ("dims", "pending")}


def harmonic_missing(prm: dict) -> list[str]:
    out = []
    if "ratio" not in prm:
        out.append("ratio 速比")
    if str(prm.get("topology") or "") and topology_of(prm) == "rv":
        if not {"pin_circle_diameter", "max_od", "housing_od"} & set(prm):
            out.append("housing_od 针齿壳外径（或 max_od 最大外径，或 pin_circle_diameter 针齿中心圆直径）")
        return out
    if not {"pitch_diameter", "module", "max_od", "unit_od"} & set(prm):
        out.append("pitch_diameter 柔轮分度圆直径（或 module 模数，或 max_od 最大外径）")
    return out


# ---------------- MCP 工具 ----------------
@mcp_tool
async def design_knowledge(topic: str = "harmonic") -> dict:
    """查机械设计知识库：谐波减速机有哪些零件、每个零件必备的结构、定位基准、可调参数、数据来源；模型等级、螺纹画法；
    以及可用的标准件表。topic：harmonic | rv（MRV 减速机）| topologies（结构类型）| levels | threads | standards | components。不连接 SolidWorks。"""
    t = {"谐波": "harmonic", "mrv": "rv", "MRV": "rv", "RV": "rv", "类型": "topologies", "等级": "levels", "螺纹": "threads", "标准件": "standards", "组件": "components"}.get(topic, topic)
    if t == "harmonic":
        d = REDUCER_KNOWLEDGE["harmonic"]
    elif t in ("rv", "topologies"):
        d = REDUCER_KNOWLEDGE[t]
    elif t == "levels":
        d = {k: REDUCER_KNOWLEDGE[k] for k in ("模型等级", "模型用途")}
    elif t == "threads":
        d = REDUCER_KNOWLEDGE["螺纹画法"]
    elif t == "standards":
        d = {"深沟球轴承 [d,D,B]": BEARINGS, "交叉滚子轴承 [d,D,滚子节圆,B]": CROSSED_ROLLER, "柔性轴承 [D,d,B,球径,球数]": FLEX_BEARINGS,
             "内六角螺钉规格": [f"M{d:g}" for d in SOCKET_SCREWS], "螺钉长度系列": SCREW_LENGTHS,
             "轴用挡圈轴径": sorted(CIRCLIPS), "油封 轴径:[外径,宽]": OIL_SEALS, "库零件类型": list(LIB_KINDS)}
    elif t == "components":
        d = {k: {"名称": v["cn"], "必填": v.get("need") or ["ratio 或 teeth", "pitch_diameter 或 module"], "参数别名": list(v.get("aliases", {}))}
             for k, v in COMPONENTS.items()}
    else:
        return {"success": False, "code": "INVALID_RECIPE", "error": f"未知主题 {topic}", "hint": "harmonic | rv | topologies | levels | threads | standards | components"}
    return {"success": True, "topic": t, "data": d}


@mcp_tool
async def harmonic_engineer(params: dict | str | None = None, detail: bool = False) -> dict:
    """谐波减速机和 MRV（RV）减速机的设计计算（不连接 SolidWorks，几秒内返回）：由速比和尺寸推出全部零件参数，标明每个数的来源，并做齿形、壁厚、间隙、零件能否建成的校核。
    params：topology 结构类型 = housed_cup 带壳体杯形 | housed_hat 帽形整机（刚轮外露、柔轮带法兰、输入是孔）| component_set 三件组件 | flat_set 扁平形 | rv MRV 减速机；
    ratio 速比；尺寸给一个：pitch_diameter 柔轮分度圆 / module / max_od 最大外径（自动反算）；MRV 用 housing_od / max_od / pin_circle_diameter；
    input_bore "14H7"（输入做成孔）；level L1|L2；purpose static|assembly|motion；thread。每组孔可给 <名称>_count、_pcd、_size。
    图纸值写 {"value":110,"source":"手册第5页"}；targets={"max_od":110,…} 只对照不改设计，结果在 drawing_compare。
    返回的 params、more_params 里每个键都能再传进来覆盖。checks 不通过时看 adjust（该改哪个参数）；全部通过再 harmonic_run。
    第二次起不用重发全部参数：params={"base":"last", 新填或要改的键…}，写 null 去掉一个键。
    questions 是还没定的数（带参考值）：整理成一张表给工程师填，不要自己填；全部填好 ready=true 才能建。材料写 materials={"零件名":"材料"}；轴承、滚针组件要做成一整块实体写 solid_parts=["零件名"] 或 "all"。"""
    try:
        prm = with_base(parse_json_arg(params, "params") or {})
        LAST_DESIGN.update(params=copy.deepcopy(prm), ran=None)          # [V3.16] 下次只发新填的；算不通过也记住，填过的数不会丢
        res = harmonic_engineer_py(engine_params(prm))
        todo = reducer_questions(prm, res) if ASK["on"] else []
        if ASK["on"] and structure_questions(prm):           # [V3.15] 结构、速比、尺寸没给：不拿默认值去算
            raise need_answers(todo, ASK_HINT + ASK_NEXT)
        if todo:
            ASKED.append({q["key"] for q in todo})
        parts = finish_parts(res, harmonic_parts(res), prm)
        cnt: dict = {}
        for q in harmonic_layout(res):
            cnt[q["part"]] = cnt.get(q["part"], 0) + 1
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "把冲突的数告诉工程师，由他改。参数已记住，只发改动：params={\"base\":\"last\", 要改的键}；写 null 去掉一个键"}
    return {"success": True, "missing": harmonic_missing(prm), "ready": res["ok"] and not todo, "questions": todo,
            **({"next": f"questions 里有 {len(todo)} 项没有定，不能直接建。" + ASK_HINT} if todo else {}), **public_design(res),
            "parts": [{"id": p["id"], "name": p["name"], "count": cnt.get(p["id"], 0), "kind": p["kind"], "structure": p["structure"]} for p in parts],
            "component_count": sum(cnt.values())}


@mcp_tool
async def harmonic_run(job: str, params: dict | str | None = None, only: list[str] | None = None, force: bool = False,
                       assemble: bool = True, accept_assumptions: bool = False, export_step: bool = False) -> dict:
    """建一台完整的谐波或 MRV（RV）减速机：全部零件（带壳体杯形约 60 个零部件，帽形 16 个，MRV 约 77 个）+ 精确装配 + 配合 + 干涉等验证。
    结构类型用 params.topology 选（housed_cup | housed_hat | component_set | flat_set | rv）。后台逐个零件运行，立即返回；用 job_status 看进度。
    job 任务名；params 同 harmonic_engineer：不写就用刚才算好的，同名任务用它自己上次的；{"base":"last"} 指明用刚才算的，{"base":"job"} 用任务自己的，后面可接要改的键。同名重跑只重建变化的和失败的零件。
    only=["刚轮","FS"] 只建指定零件；force=true 强制重建（旧文件移到 _backup）；assemble=false 只建零件不装配。
    有没给的数就不建，返回 NEED_PARAMS 和 questions（带参考值）：一次发给工程师逐项填，填好写进 params。
    accept_assumptions=true 只在工程师看过清单、明确说“其余都用参考值”时用。"""
    try:
        if not str(job or "").strip():
            raise SwError("job 任务名不能为空", "INVALID_RECIPE", "例如 谐波_i100")
        job = safe_name(str(job).strip())
        prev = _jread(job_dir(job) / "design.json", {}) or {}
        prm = run_params(job, prev.get("input"), parse_json_arg(params, "params"))
        LAST_DESIGN.update(params=copy.deepcopy(prm), ran=None)
        res = harmonic_engineer_py(engine_params(prm))
        seen = bool(prev.get("accepted")) and {k: v for k, v in prm.items()} == prev.get("input")
        ask_reducer(prm, res, accept_assumptions or seen, seen)          # [V3.15] 没给的数先问工程师
        if not res["ok"]:
            return {"success": False, "code": "DESIGN_CHECK_FAILED", "error": "设计校核没通过，未开始建模",
                    "failed_checks": [c for c in res["checks"] if not c["ok"]], "hint": "调整对应参数，用 harmonic_engineer 复核"}
        parts, layout = finish_parts(res, harmonic_parts(res), prm), harmonic_layout(res)
        motion = res["purpose"] == "motion"
        groups = {q["inst"]: q["group"] for q in layout}
        for k, q in enumerate(layout):
            q.update(fixed=k == 0, path="")
            if motion:
                q["lock_to_host"] = bool(q.get("host"))
                if q["mate"] and groups[q["mate"]["to"]] != q["group"]:
                    q["mate"]["lock_rotation"] = False
        opts = {"expected": harmonic_expected_contacts(res), "distances": harmonic_key_distances(res), "motion": motion, "step": export_step,
                "gear": {**harmonic_gear_pair(res), "ratio": res["params"]["ratio"]["value"]} if motion else None}
        run = prepare_job(job, parts, layout, opts, only, force, assemble)
        _jwrite(run.dir / "design.json", {**public_design(res), "input": prm, "accepted": any(v["source"] == "accepted" for v in res["params"].values()) or accept_assumptions or seen})
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "按提示修改参数"}
    JOBS[job] = run
    LAST_DESIGN.update(params=copy.deepcopy(prm), ran=job)
    todo = [p["name"] for p in parts if p.get("run")]
    run.start()
    return {"success": True, "job": job, "started": True, "folder": str(run.dir), "to_build": todo,
            "skipped": len(parts) - len(todo), "will_assemble": bool(run.layout), "notes": res["notes"],
            "next": f"调用 job_status(job=\"{job}\", wait_s=45) 查看进度，直到 running=false"}


@mcp_tool
async def job_status(job: str = "", wait_s: float = 0, cancel: bool = False, detail: bool = False):
    """查看后台任务进度、失败原因和装配验证结果；完成时附装配体截图。wait_s>0 时最多等这么久（≤50 秒）再返回，避免频繁查询。
    cancel=true 在当前这一步结束后停止。失败的零件看 failed 里的 error，改参数后用同一任务名再 harmonic_run，只重建失败的。
    job 不写：列出全部任务（含以前的），以及各自的进度和失败的零件。"""
    if not str(job or "").strip():
        return list_jobs()
    job = safe_name(str(job))
    run = JOBS.get(job)
    if cancel and run and not run.finished:
        run.cancelled = True
    end = time.time() + max(0.0, min(float(wait_s or 0), 50.0))
    while run and not run.finished and time.time() < end:
        await asyncio.sleep(0.2)
    try:
        d = job_summary(job, detail)
    except SwError as e:
        return e.to_dict()
    if cancel:
        d["cancelled"] = True
    return _with_preview((d, run.img if run and run.finished else None))


@mcp_tool
async def create_component(component: str, params: dict | str | None = None, save_as: str | None = None, preview: bool = True):
    """单独建一个零件（不用建整机）。component：CircularSpline 刚轮 / Flexspline 柔轮 / WaveGenerator 波发生器 / InputShaft 输入轴 /
    OutputFlange 输出法兰 / Housing 壳体 / InputCover / OutputCover / SealCover / Bearing / Screw / Key / Circlip / OilSeal / Coupling / Shaft / BoltPattern。
    例：component="CircularSpline", params={"teeth":202,"module":0.3,"outer_diameter":84}；component="Bearing", params={"code":"6002"}。
    BoltPattern 是在当前打开的零件上加孔组。有没给的尺寸就不建，返回 NEED_PARAMS 和 questions，拿去问工程师。"""
    try:
        prm = parse_json_arg(params, "params") or {}
        r = resolve_component(component, prm)
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "按提示修改参数"}
    if r.get("missing"):
        return {"success": False, "code": "NEED_PARAMS", "component": r["component"], "pending": r["missing"],
                "error": f"待确定：{'、'.join(r['missing'])}", "hint": ASK_HINT}
    if ASK["on"]:                                            # [V3.15] 没给的尺寸先问
        qs = ops_questions(r["ops"]) if r["mode"] == "apply" else template_questions(r["kind"], r["params"]) if r["mode"] == "library" else component_questions(r)
        if qs:
            return {**need_answers(qs).to_dict(), "component": r["component"]}

    def job():
        if r["mode"] == "apply":
            return SESSION.apply(r["ops"], False, preview)
        SESSION.connect()
        if r["mode"] == "library":
            path, reused, rep, img = SESSION.ensure_library_part(r["kind"], r["params"], view=preview)
            return {"success": True, "component": r["component"], "files": [path], "reused": reused, "validation": rep}, img
        files, reps, img = [], {}, None
        for p in r["parts"]:
            stem = safe_name(save_as) + ("" if p is r["parts"][0] else f"_{p['name']}") if save_as else f"{p['name']}_{ops_hash(p['ops'])[:6]}"
            target = CFG.output_dir / "Components" / f"{stem}.SLDPRT"
            if target.exists():
                raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "同参数的零件已经建过，可直接使用；或换 save_as")
            reps[p["name"]], im = SESSION.build_part_to(target, target.stem, p["ops"], p["expect"], view=preview)
            _jwrite(target.with_suffix(".recipe.json"), {"name": p["name"], "ops": p["ops"], "expect": p["expect"], "datums": p["datums"]})
            img = img or im
            files.append(str(target))
        return {"success": True, "component": r["component"], "files": files, "validation": reps,
                "assumed": [f"{q['label']} = {q['value']} {q['unit']}" for q in r["pending"]]}, img
    return _with_preview(await _job("create_component", job, 900))


@mcp_tool
async def library_part(kind: str | None = None, params: dict | str | None = None, search: str | None = None):
    """机械零件库（输出目录/Mechanical_Library，按 Bearings/Fasteners/Seals/Shafts/Gears/Couplings 分类，每件存 .SLDPRT 和 .STEP）。
    search="轴承 6002" 搜索库里已有的文件（空字符串列出全部，自己放进去的样本 STEP 也能搜到）；
    kind+params 取一个标准件，库里有就直接返回路径，没有才新建。kind：socket_screw{size,length,thread} ball_bearing_real{code}
    crossed_roller_real{code} oil_seal{shaft_diameter} circlip{shaft_diameter} flat_key{shaft_diameter,length} shaft_coupling{shaft_diameter} hex_bolt hex_nut flat_washer
    revolved_part{name,profile,holes?} spur_gear internal_gear flange。"""
    if search is not None or not kind:
        hits = library_search_py(search or "")
        return {"success": True, "library": str(library_dir()), "count": len(hits), "items": hits}
    try:
        prm = parse_json_arg(params, "params") or {}
        ask_template(kind, prm)
        target, _ops, _m = library_target(kind, prm)
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "按提示修改参数"}
    if part_cache_state(target, ops_hash(_ops))[0]:
        return {"success": True, "path": str(target), "reused": True}

    def job():
        SESSION.connect()
        path, reused, rep, img = SESSION.ensure_library_part(kind, prm, view=True)
        return {"success": True, "path": path, "reused": reused, "validation": rep}, img
    return _with_preview(await _job("library_part", job, 600))


@mcp_tool
async def assemble_layout(job: str, layout: list | str, expected_contacts: list | None = None, key_distances: list | None = None) -> dict:
    """按给定坐标装配任意机器（后台运行，用 job_status 查看）：精确插入 → 核对位置 → 加配合 → 验证，配合不会把零件带跑。
    layout 每项：{"inst":"轴","path":"D:\\\\..\\\\轴.SLDPRT","pos":[x,y,z],"rotate":{"axis":"X","deg":90},"fixed":false,"host":"箱体",
    "mate":{"to":"箱体","to_datum":"轴承座端面","datum":"Top","distance":0,"axis":true,"lock_rotation":true}}。
    坐标是零件原点的位置（mm）；第一项默认固定；to/host 引用的项要排在前面；datum 写 Front/Top/Right 或零件里命名的基准面。
    expected_contacts：允许重叠的零件对，如 [["螺钉","箱体"]]；key_distances：[{"name","a":[inst,局部Y],"b":[inst,局部Y],"expect"}]。"""
    try:
        job = safe_name(str(job or "").strip())
        if not job:
            raise SwError("job 任务名不能为空", "INVALID_RECIPE", "")
        items = normalize_layout(parse_json_arg(layout, "layout"))
        run = prepare_job(job, [], items, {"expected": expected_contacts or [], "distances": key_distances or []}, force=True)
    except SwError as e:
        return e.to_dict()
    except (ValueError, TypeError, KeyError) as e:
        return {"success": False, "code": "INVALID_RECIPE", "error": str(e), "hint": "按提示修改布局"}
    JOBS[job] = run
    run.start()
    return {"success": True, "job": job, "started": True, "components": len(items), "next": f"调用 job_status(job=\"{job}\", wait_s=45)"}


def job_of_assembly(path: str) -> dict | None:
    """装配体文件是某个后台任务建的：返回实例名对照、零件中文名、允许的重叠、关键距离。"""
    key = os.path.normcase(str(path))
    for r in JOBS.values():
        am = r.man.get("assembly") or {}
        if os.path.normcase(str(am.get("path") or "")) == key:
            return {"names": am.get("names") or {}, "part_names": {k: p["name"] for k, p in r.man["parts"].items()}}
    man = _jread(Path(path).parent / "manifest.json") or {}
    am = man.get("assembly") or {}
    if am and Path(str(am.get("path") or "")).name.lower() == Path(path).name.lower():
        return {"names": am.get("names") or {}, "part_names": {k: p["name"] for k, p in (man.get("parts") or {}).items()}}
    return None


@mcp_tool
async def validate_model(expect: dict | str | None = None) -> dict:
    """验证当前打开的零件或装配体。零件：实体、特征错误、实体几何检查（自相交等）、外形尺寸（expect={"size_mm":[X,Y,Z],"bodies":1} 可选）。
    铸件、注塑件的拔模检查：expect={"draft":{"pull":"Y","min_deg":1}}，列出拔模不够的面（不检查倒扣）。
    装配体：零部件数、实体、配合错误、自由度、干涉；由 harmonic_run / assemble_layout 生成的装配体还会核对设计位置和关键距离。"""
    try:
        exp = parse_json_arg(expect, "expect") or {}
        if exp.get("draft") is not None:
            check_draft_spec(exp["draft"])
    except SwError as e:
        return e.to_dict()

    def job():
        model, ctx, t = SESSION.active_doc((SW_DOC_PART, SW_DOC_ASM))
        if exp.get("draft") and t != SW_DOC_PART:
            raise SwError("拔模检查只用于零件", "WRONG_DOC_TYPE", "打开零件再查")
        if t == SW_DOC_PART:
            r = SESSION.check_part_model(model, ctx, exp)
            g = check_bodies(model)                          # [V3.8] 自带的实体检查
            r["checks"].append(g)
            r["ok"] = r["ok"] and g["ok"] is True
            if exp.get("draft"):                            # [V3.9]
                dc = draft_check(model, exp["draft"])
                r["checks"].append(dc)
                r["ok"] = r["ok"] and dc["ok"]
            if g["ok"] is None:
                r["warnings"].append(g["note"])
            return {"success": True, "document": ctx.title, "type": "零件", **r}
        path = str(try_call(model, "GetPathName") or "")
        run = next((r for r in JOBS.values() if getattr(r, "items", None) and str(r.man["assembly"].get("path")) == path), None)
        if run:
            v = SESSION.asm_validate(model, run.items, run.man["assembly"]["names"], run.opts.get("expected") or (),
                                     run.opts.get("distances") or (), bool(run.opts.get("motion")))
        else:
            names, items = {}, {}
            for c in (try_call(model, "GetComponents", True) or ()):
                n, m = str(getattr(c, "Name2", "")), SESSION.component_matrix(c)
                names[n] = n
                items[n] = {"rot": m[:9], "pos": [v / MM for v in m[9:12]]} if m else {"rot": IDENT, "pos": [0, 0, 0]}
            v = SESSION.asm_validate(model, items, names)
        return {"success": True, "document": ctx.title, "type": "装配体", **v}
    return await _job("validate_model", job, 600)


INSTRUCTIONS += """

【谐波减速机与多零件装配（V3.4，优先于上面 V3.1 的 build_reducer）】
- 整台谐波减速机：harmonic_engineer(params) 看校核和要问的 questions，填齐 → harmonic_run(job, params) 后台建模 → 反复 job_status(job, wait_s=45) 直到 running=false。
  不要自己逐个画谐波零件，也不要用 build_reducer(type="harmonic")（那是三件套简化版，只适合快速示意）。
- 任务失败不要从头来：看 job_status 的 failed，只改对应参数，用同一 job 名再 harmonic_run，已完成的零件会跳过。
- 单个零件用 create_component；标准件用 library_part（先搜库，再新建）；任意机器的装配用 assemble_layout；检查用 validate_model。
- 关键数据缺失时工具返回 NEED_PARAMS：把 questions 一次性问工程师，不要自己填。
- 新配方操作：axis{id,planes} coordsys{id} circular_pattern{features|bodies,count,angle} balls{y,diameter,pcd,count} helix{id,diameter,pitch,height,y0}
  thread_helix{diameter,pitch,y0,length} thread_cosmetic{edge_radius,y,diameter,depth} crossed_rollers{y,pcd,count,diameter,length}；
  新模板：hole_pattern{type:clearance|counterbore|tapped（带牙）|plain,size,pcd,count,y,depth} socket_screw ball_bearing_real crossed_roller_real oil_seal circlip
  revolved_part{profile:[[r,y,倒角?]…],holes,datums}。知识库：design_knowledge(topic)。"""


@selftest_case
def _st_engineering(check):
    r = resolve_component("CircularSpline", {"teeth": 202, "module": 0.3})
    check("单个组件：刚轮按齿数反推速比 100", r["design"]["params"]["ratio"]["value"] == 100 and r["parts"][0]["id"] == "CS")
    check("单个组件：缺关键数据列为待确定", bool(resolve_component("create_flexspline", {}).get("missing")))
    lay = normalize_layout([{"inst": "a", "path": "a.SLDPRT"}, {"inst": "b", "path": "b.SLDPRT", "pos": [1, 2, 3],
                                                                "rotate": {"axis": "Y", "deg": 90}, "mate": {"to": "a"}}])
    m = layout_matrix(lay[1])
    check("布局矩阵：绕 Y 转 90° 后零件 X 轴指向 −Z", abs(m[2] + 1) < 1e-9 and abs(m[9] - 0.001) < 1e-12)
    try:
        normalize_layout([{"path": "b", "mate": {"to": "x"}}])
        check("应拒绝引用不存在的零件", False)
    except SwError:
        check("布局引用检查", True)
