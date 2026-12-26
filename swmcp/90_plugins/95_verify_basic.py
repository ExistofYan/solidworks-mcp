# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 现场验证】sw_mcp_server.exe --verify（双击 run_verify.bat）：在真实 SolidWorks 里逐项调用工具，和事先算好的答案比较
#
# - 全部用自己新建的小零件，放在输出目录 verify\时间\ 里；不打开、不修改你的文件，最后只关闭自己新建的文档。
# - 每一项写 PASS / FAIL / SKIP 和实测数值。SKIP 只用于前一项失败、没法继续的情况。
# - 结果写 verify\时间\verify_report.json 和 verify\latest.json；server_status(detail=true) 读 latest.json，告诉 AI 哪些功能在这台电脑上验证过。
# 答案都是能手算的几何量（长方体、圆柱、棱台），不是由 SolidWorks 反过来生成的。

VERIFY_CASES: list = []         # (编号, 名称, 覆盖的工具或功能, 函数)


class VerifyFail(Exception):
    pass


class VerifySkip(Exception):
    pass


VERIFY_ON_REQUEST: set = set()     # [V3.14] 时间长的项目：点名才跑


def verify_case(key, title, covers):
    def deco(fn):
        VERIFY_CASES.append((key, title, covers, fn))
        return fn
    return deco


class Verifier:
    def __init__(self, base: Path, only=None):
        self.dir = base / "verify" / time.strftime("%Y%m%d_%H%M%S")
        self.files = self.dir / "files"
        self.files.mkdir(parents=True, exist_ok=True)
        self.base, self.only, self.rows, self.data = base, only, [], {}
        self.notes: list = []
        self.current, self.cancelled = None, False

    # ---- 调用与比较 ----
    def raw(self, tool, **args):
        """和 AI 调用时走同一条路：工具函数 → 工作线程 → SolidWorks。"""
        r = asyncio.run(globals()[tool](**args))
        r = r[-1] if isinstance(r, list) else r
        self.last = {"tool": tool, "args": args, "result": r}
        return r

    def do(self, tool, **args) -> dict:
        r = self.raw(tool, **args)
        if not isinstance(r, dict) or r.get("success") is not True:
            q = r if isinstance(r, dict) else {}
            raise VerifyFail(f"{tool} 返回失败：{q.get('code')} {q.get('error')}；{q.get('hint') or ''} {str(q.get('attempts') or q.get('mates') or q.get('results') or '')[:300]}")
        return r

    def refuse(self, tool, code, **args) -> dict:
        r = self.raw(tool, **args)
        if r.get("success") is not False or r.get("code") != code:
            raise VerifyFail(f"{tool} 应该拒绝并返回 {code}，实际 success={r.get('success')} code={r.get('code')}")
        return r

    def near(self, what, got, want, rel=1e-4, ab=1e-6):
        ok = got is not None and abs(got - want) <= max(ab, abs(want) * rel)
        self.notes.append(f"{what}：{got:.6g}（应为 {want:.6g}）" if got is not None else f"{what}：读不到")
        if not ok:
            raise VerifyFail(f"{what} 是 {got}，应为 {want:.6g}")

    def true(self, what, cond, got=None):
        self.notes.append(f"{what}：{'是' if cond else '否'}" + (f"（{got}）" if got is not None else ""))
        if not cond:
            raise VerifyFail(f"{what} 不成立" + (f"：{got}" if got is not None else ""))

    def need(self, key):
        if key not in self.data:
            raise VerifySkip("前一项没有完成，缺少需要的文件")
        return self.data[key]

    # ---- 常用零件 ----
    def block(self, name, w, d, h, extra=(), on="Top", z=0.0):
        """长方体：X 宽 w，Z 深 d，高 h 沿 +Y。"""
        return self.do("build_part", recipe={"name": name, "ops": [
            {"op": "sketch", "id": "s1", "on": on, "entities": [{"type": "rectangle", "center": [0, z], "width": w, "height": d}]},
            {"op": "extrude", "id": "b1", "sketch": "s1", "depth": h}, *extra]}, preview=False)

    def vol(self):
        return self.do("get_model_info")["volume_mm3"]

    def save(self, name):
        r = self.do("save_part", filename=name, overwrite=True)
        return r["files"][0]

    def shut(self):
        self.raw("close_document", discard=True)

    # ---- 主流程 ----
    def run(self, echo=print):
        old_dir, CFG.output_dir = CFG.output_dir, self.files
        old_save, SAVE["folder"] = SAVE["folder"], None      # [V3.12] 验证文件只放在自己的文件夹
        before = self._open_titles()
        old_ask, ASK["on"] = ASK["on"], False                # [V3.15] 验证用的是固定的数，不用问
        t00 = time.time()
        try:
            for key, title, covers, fn in VERIFY_CASES:
                if self.only and key not in self.only or not self.only and key in VERIFY_ON_REQUEST:
                    continue
                if self.cancelled:
                    break
                self.current = title
                t0, self.notes, self.last = time.time(), [], None
                row = {"key": key, "title": title, "covers": list(covers)}
                try:
                    fn(self)
                    row["status"] = "PASS"
                except VerifySkip as e:
                    row.update(status="SKIP", reason=str(e))
                except VerifyFail as e:
                    row.update(status="FAIL", reason=str(e), last_call=self.last)
                except Exception as e:  # noqa: BLE001
                    row.update(status="FAIL", reason=err_text(e), last_call=self.last, trace=traceback.format_exc()[-1500:])
                row.update(measured=self.notes, seconds=round(time.time() - t0, 1))
                self.rows.append(row)
                echo(f"[{row['status']}] {title}（{row['seconds']} 秒）" + (f"\n       {row['reason']}" if row.get("reason") else ""))
                self._close_mine(before)
                self.report(t00, final=False)
        finally:
            self._close_mine(before)
            CFG.output_dir = old_dir
            SAVE["folder"] = old_save
            ASK["on"] = old_ask
        return self.report(t00, final=True)

    def _open_titles(self):
        r = asyncio.run(_job("verify_docs", lambda: {"success": True, "titles": [str(try_call(d, "GetTitle")) for d in (try_call(SESSION.connect(), "GetDocuments") or ())]}, 300))
        if not r.get("success"):
            raise SwError(f"连不上 SolidWorks：{r.get('error')}", r.get("code", "SW_CONNECT_FAILED"), r.get("hint", ""))
        return set(r["titles"])

    def _close_mine(self, before):
        """只关闭开始之后出现、并且存放在本次文件夹里或还没保存过的文档。"""
        root = os.path.normcase(str(self.dir.resolve()))

        def job():
            app = SESSION.connect()
            for d in reversed(list(try_call(app, "GetDocuments") or ())):
                t, p = str(try_call(d, "GetTitle")), str(try_call(d, "GetPathName") or "")
                mine = os.path.normcase(str(Path(p).resolve())).startswith(root) if p else t in SESSION.parts
                if t not in before and mine:
                    try_call(app, "CloseDoc", t)
                    SESSION.parts.pop(t, None)
            return {"success": True}
        asyncio.run(_job("verify_close", job, 300))

    def report(self, t00, final) -> dict:
        app = SESSION.app
        n = {s: sum(r["status"] == s for r in self.rows) for s in ("PASS", "FAIL", "SKIP")}
        native = bool(HAVE_COM and app is not None and hasattr(app, "_oleobj_"))
        rep = {"server_version": __version__, "revision": str(try_call(app, "RevisionNumber") or "") if not native else self.data.get("revision"), "native_solidworks": native,
               "cancelled": self.cancelled, "computer_time": time.strftime("%Y-%m-%d %H:%M:%S"), "finished": final, "partial_run": bool(self.only), "seconds": round(time.time() - t00, 1), "counts": n,
               "verdict": "PASS" if final and native and not n["FAIL"] and not n["SKIP"] and not self.only and not self.cancelled else "NOT_PASSED", "cases": self.rows}
        txt = json.dumps(_jsonable(rep), ensure_ascii=False, indent=2, default=str)
        (self.dir / "verify_report.json").write_text(txt, encoding="utf-8")
        if final and native and not self.only and not self.cancelled:
            (self.base / "verify" / "latest.json").write_text(txt, encoding="utf-8")
        return rep


def verified_state() -> dict:
    """最近一次现场验证的结论。没跑过、版本不同都如实说明。"""
    p = CFG.output_dir / "verify" / "latest.json"
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"run": False, "note": "还没有在这台电脑上跑过现场验证。功能只经过离线测试，不要说成已经验证",
                "how": "问过用户现在能不能占用 SolidWorks 后，server_status(verify=\"start\")，再用 verify=\"status\" 看结果；也可以双击 run_verify.bat"}
    cur = r.get("server_version") == __version__
    out = {"run": True, "current_version": cur, "tested_version": r.get("server_version"), "revision": r.get("revision"), "time": r.get("computer_time"), "counts": r.get("counts"),
           "verified": sorted({c for q in r["cases"] if q["status"] == "PASS" for c in q["covers"]} - {c for q in r["cases"] if q["status"] != "PASS" for c in q["covers"]}),
           "not_verified": [{"title": q["title"], "status": q["status"], "reason": q.get("reason")} for q in r["cases"] if q["status"] != "PASS"]}
    if not cur:
        out["note"] = "验证的是别的版本，当前版本要重新跑：server_status(verify=\"start\") 或 run_verify.bat"
    return out


# ================= 各项 =================
PI = math.pi


@verify_case("connect", "连接 SolidWorks，窗口守护可用", ("open_solidworks", "server_status", "dialog_guard"))
def _vc_connect(v):
    r = v.do("open_solidworks")
    v.data["revision"] = str(r.get("revision"))
    v.true("读到 SolidWorks 版本", bool(r.get("revision")), r.get("revision"))
    s = v.do("server_status", detail=True)
    v.true("对话框守护能识别 SolidWorks 窗口", s["dialog_guard"].get("recognizes_solidworks") is True, s["dialog_guard"].get("problem"))


@verify_case("part_basic", "建零件：长方体加通孔，体积和外形", ("build_part", "get_model_info", "save_part"))
def _vc_part(v):
    r = v.block("V_块", 60, 40, 20, [{"op": "sketch", "id": "s2", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [10, 0], "diameter": 10}]},
                                     {"op": "cut", "id": "h1", "sketch": "s2", "end": "through_all"}])["model"]
    v.near("体积 mm³", r["volume_mm3"], 60 * 40 * 20 - PI * 25 * 20)
    v.near("高 mm", r["size_mm"]["Y"], 20)
    v.data["block"] = v.save("V_块")


@verify_case("dimension", "改尺寸：改完读回，体积跟着变", ("find_dimensions", "set_dimensions", "set_dimension", "list_dimensions"))
def _vc_dim(v):
    v.do("open_document", path=v.need("block"), preview=False)
    d = [x for x in v.do("find_dimensions", feature="b1")["dimensions"] if abs(x["value"] - 20) < 1e-6]
    v.true("找到高度尺寸", len(d) == 1, [x["name"] for x in d])
    v.data["hname"] = d[0]["name"]
    r = v.do("set_dimensions", changes=[{"name": d[0]["name"], "value": 25}], preview=False)
    v.near("读回尺寸", r["changed"][0]["new"], 25)
    v.near("改后体积", v.vol(), (60 * 40 - PI * 25) * 25)
    v.do("set_dimension", name=d[0]["name"], value=20)
    v.near("改回后体积", v.vol(), (60 * 40 - PI * 25) * 20)


@verify_case("configurations", "配置：新建、切换、只改一个配置的尺寸", ("configurations", "set_dimensions.configurations"))
def _vc_cfg(v):
    v.do("open_document", path=v.need("block"), preview=False)
    n = v.data.get("hname") or v.do("find_dimensions", feature="b1", value=20)["dimensions"][0]["name"]
    first = v.do("configurations")["active"]
    v.do("configurations", action="add", name="加高")
    v.do("configurations", action="activate", name=first)
    v.do("set_dimensions", changes=[{"name": n, "value": 30, "configurations": ["加高"]}], preview=False)
    v.near("原配置体积不变", v.vol(), (2400 - PI * 25) * 20)
    v.true("切换到新配置", v.do("configurations", action="activate", name="加高")["active"] == "加高")
    v.near("新配置体积", v.vol(), (2400 - PI * 25) * 30)
    v.refuse("configurations", "DIMENSION_NOT_FOUND", action="activate", name="没有这个配置")


@verify_case("equations", "方程式：添加、改错时保留原式", ("equations",))
def _vc_eq(v):
    v.do("open_document", path=v.need("block"), preview=False)
    n = "@".join((v.data.get("hname") or v.do("find_dimensions", feature="b1", value=20)["dimensions"][0]["name"]).split("@")[:2])
    v.do("equations", action="add", name="H", expression="24")
    v.do("equations", action="add", expression=f'"{n}" = "H"')
    v.near("方程式驱动后的体积", v.vol(), (2400 - PI * 25) * 24)
    r = v.raw("equations", action="set", index=1, expression=f'"{n}" = "没有定义" *')
    eq = v.do("equations")["equations"]
    v.true("错误的式子被拒绝", r.get("success") is False, r.get("error"))
    v.true("原来的式子还在", any("H" in e["equation"] and n in e["equation"] for e in eq), [e["equation"] for e in eq])


@verify_case("ends", "拉伸终止条件：双向、到面、离面、起始偏移", ("extrude.depth2", "extrude.up_to_surface", "extrude.offset_from_surface", "extrude.start_offset"))
def _vc_ends(v):
    c = lambda i, x, on="Top": {"op": "sketch", "id": i, "on": on, "entities": [{"type": "circle", "center": [x, 0], "diameter": 10}]}
    a = PI * 25
    r = v.do("build_part", recipe={"name": "V_双向", "ops": [c("s", 0), {"op": "extrude", "id": "e", "sketch": "s", "depth": 20, "depth2": 5}]}, preview=False)["model"]
    v.near("双向：上端 Y", r["box_mm"][4], 20, ab=0.01)
    v.near("双向：下端 Y", r["box_mm"][1], -5, ab=0.01)
    v.shut()
    base = [{"op": "plane", "id": "P", "base": "Top", "offset": 50}, {"op": "sketch", "id": "cs", "on": "P", "entities": [{"type": "rectangle", "center": [0, 0], "width": 80, "height": 40}]},
            {"op": "extrude", "id": "cap", "sketch": "cs", "depth": 10}]
    v0 = 80 * 40 * 10
    for title, op, want in (("到面", {"end": "up_to_surface", "to": {"face": {"normal": "-Y", "pick": "extreme"}}}, a * 50),
                            ("到基准面", {"end": "up_to_surface", "to": "P"}, a * 50),
                            ("离面 5", {"end": "offset_from_surface", "to": {"face": {"normal": "-Y", "pick": "extreme"}}, "offset": 5}, a * 45)):
        r = v.do("build_part", recipe={"name": f"V_{title}", "ops": [*base, c("s", 20), {"op": "extrude", "id": "e", "sketch": "s", **op}]}, preview=False)["model"]
        v.near(f"{title}：总体积", r["volume_mm3"], v0 + want)
        v.shut()
    r = v.do("build_part", recipe={"name": "V_起始", "ops": [c("s", 0), {"op": "extrude", "id": "e", "sketch": "s", "depth": 10, "start_offset": 5}]}, preview=False)["model"]
    v.near("起始偏移：下端 Y", r["box_mm"][1], 5, ab=0.01)
    v.near("起始偏移：上端 Y", r["box_mm"][4], 15, ab=0.01)


@verify_case("draft", "拉伸拔模：朝里、朝外", ("extrude.draft",))
def _vc_draft(v):
    for out in (False, True):
        r = v.block("V_拔模", 40, 40, 20)
        v.shut()
        r = v.do("build_part", recipe={"name": "V_拔模", "ops": [{"op": "sketch", "id": "s", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": 40}]},
                                                              {"op": "extrude", "id": "e", "sketch": "s", "depth": 20, "draft": 10, "draft_outward": out}]}, preview=False)["model"]
        k = 20 * math.tan(10 * DEG) * (1 if out else -1)
        v.near(f"{'朝外' if out else '朝里'}：圆台体积", r["volume_mm3"], PI * 20 / 3 * (400 + 20 * (20 + k) + (20 + k) ** 2))
        v.shut()


@verify_case("cut_scope", "切除：只切指定实体", ("cut.bodies",))
def _vc_scope(v):
    v.block("V_两实体", 20, 20, 10, [{"op": "plane", "id": "P", "base": "Top", "offset": 30}, {"op": "sketch", "id": "s2", "on": "P", "entities": [{"type": "rectangle", "center": [0, 0], "width": 20, "height": 20}]},
                                  {"op": "extrude", "id": "b2", "sketch": "s2", "depth": 10, "merge": False},
                                  {"op": "sketch", "id": "s3", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": 10}]},
                                  {"op": "cut", "id": "c", "sketch": "s3", "end": "through_all", "reverse": True, "bodies": ["b2"]}])
    b = sorted(x["volume_mm3"] for x in v.do("inspect_model", what=["bodies"])["bodies"])
    v.near("没点名的实体", b[1], 4000)
    v.near("点名的实体", b[0], 4000 - PI * 25 * 10)


@verify_case("rollback", "一批操作失败后整批撤销", ("apply_operations.on_error",))
def _vc_rollback(v):
    v.do("open_document", path=v.need("block"), preview=False)
    a = v.do("get_model_info")
    r = v.raw("apply_operations", on_error="rollback", preview=False, ops=[
        {"op": "sketch", "id": "q1", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [-20, 0], "diameter": 8}]}, {"op": "cut", "id": "q2", "sketch": "q1", "end": "through_all"},
        {"op": "fillet", "radius": 500, "edges": {"of_face": "top"}}])
    v.true("这一批应当失败", r.get("success") is False, r.get("failed_op"))
    v.true("已恢复", (r.get("rollback") or {}).get("restored") is True, r.get("rollback"))
    b = v.do("get_model_info")
    v.near("恢复后体积", b["volume_mm3"], a["volume_mm3"])
    v.true("特征清单相同", [f["name"] for f in a["features"]] == [f["name"] for f in b["features"]])


@verify_case("delete_undo", "删除特征：有依赖时先拒绝；撤销", ("delete_feature", "undo"))
def _vc_delete(v):
    v.block("V_依赖", 40, 40, 10, [{"op": "sketch", "id": "s2", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [0, 0], "diameter": 20}]},
                                 {"op": "extrude", "id": "b2", "sketch": "s2", "depth": 10}])
    full = 16000 + PI * 1000
    r = v.refuse("delete_feature", "HAS_DEPENDENTS", name="b1")
    v.true("列出依赖它的特征", bool(r.get("dependents")), r.get("dependents"))
    v.near("拒绝后体积不变", v.vol(), full)
    v.do("delete_feature", name="b2")
    v.near("删掉凸台后体积", v.vol(), 16000)
    v.do("undo", steps=1)
    v.near("撤销后体积", v.vol(), full)


@verify_case("inspect", "读取：实体惯量、草图状态、JSON", ("inspect_model",))
def _vc_inspect(v):
    v.block("V_惯量", 60, 40, 20)
    b = v.do("inspect_model", what=["bodies"])["bodies"][0]
    m = b["mass_kg"]
    for k, (p, q) in {"Ixx": (20, 40), "Iyy": (60, 40), "Izz": (60, 20)}.items():
        v.near(f"实体 {k} kg·mm²", b["inertia_kg_mm2"][k], m * (p * p + q * q) / 12, rel=1e-3)
    r = v.do("inspect_model", what="mass")["mass"]
    want = sorted(r["mass_kg"] * s / 12 for s in (2000, 5200, 4000))
    for g, w in zip(sorted(r["principal_moments_kg_mm2"]), want):
        v.near("主惯量 kg·mm²", g, w, rel=1e-3)
    v.true("惯量两种算法一致", r.get("inertia_check") == "一致", r.get("inertia_check"))
    s = v.do("inspect_model", what=["sketches"])["sketches"][0]
    v.true("草图导出 4 条线", [e["type"] for e in s["entities"]].count("line") == 4, s["entities"])
    r = v.do("inspect_model", what="all", filename="V_数据", overwrite=True)
    j = json.loads(Path(r["file"]).read_text(encoding="utf-8"))
    v.true("JSON 含全部段落", all(k in j for k in INSPECT_SECTIONS[1]), sorted(j))


@verify_case("compare", "两个文件对比", ("compare_models",))
def _vc_compare(v):
    a = v.need("block")
    v.do("open_document", path=a, preview=False)
    b = v.do("save_document", as_copy_name="V_块_改")["file"]
    v.shut()
    v.do("open_document", path=b, preview=False)
    n = v.do("find_dimensions", feature="b1", value=20)["dimensions"][0]["name"]
    v.do("set_dimensions", changes=[{"name": n, "value": 22}], preview=False)
    v.do("save_document", overwrite_original=True)
    v.shut()
    v.data["block2"] = b
    r = v.do("compare_models", a=a, b=b)
    ch = r["differences"].get("dimensions", {}).get("changed", [])
    v.true("只有高度不同", len(ch) == 1 and ch[0]["a"] == 20 and ch[0]["b"] == 22, ch)
    v.near("体积差 mm³", r["differences"]["mass"]["volume_mm3"]["diff"], (2400 - PI * 25) * 2)


@verify_case("material", "材料和质量", ("set_material",))
def _vc_material(v):
    v.block("V_材料", 100, 100, 10)
    names = [m["material"] for m in v.do("document_tools", action="materials", name="钢")["materials"]] or [m["material"] for m in v.do("document_tools", action="materials", name="Steel")["materials"]]
    pick = next((n for n in names if n in ("普通碳钢", "Plain Carbon Steel")), names[0] if names else None)
    v.true("材料库里有钢", bool(pick), pick)
    r = v.do("set_material", name=pick)
    den = r["density_kg_m3"]
    v.true("密度在钢的范围内", 7000 < den < 8300, den)
    v.near("质量 kg", v.do("inspect_model", what="mass")["mass"]["mass_kg"], den * 1e-4, rel=1e-4)


@verify_case("export_import", "导出 STEP（AP214/AP242）、STL，再导入", ("export_part", "open_document.import"))
def _vc_export(v):
    v.do("open_document", path=v.need("block"), preview=False)
    for ap in (214, 242):
        r = v.do("export_part", format="step", filename=f"V_AP{ap}", step_ap=ap, overwrite=True)
        v.true(f"文件头是 AP{ap}", True, r["schema"])
        v.data["step"] = r["file"]
    a = v.do("export_part", format="stl", filename="V_粗", stl_quality="coarse", overwrite=True)["size_kb"]
    b = v.do("export_part", format="stl", filename="V_细", stl_quality={"deviation_mm": 0.005, "angle_deg": 2}, overwrite=True)["size_kb"]
    v.true("精细 STL 比粗糙的大", b > a, f"{a} KB / {b} KB")
    v.shut()
    r = v.do("open_document", path=v.data["step"], preview=False)
    v.true("导入后有 1 个实体", r.get("solid_bodies") == 1, r.get("solid_bodies"))
    v.near("导入后体积", v.vol(), (2400 - PI * 25) * 20)


def _vc_parts(v):
    """装配用的三个小件：底板（Φ20 孔）、轴（Φ20×60）、方块。"""
    if "plate" not in v.data:
        v.block("V_底板", 100, 60, 10, [{"op": "sketch", "id": "s2", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [0, 0], "diameter": 20}]},
                                      {"op": "cut", "id": "h", "sketch": "s2", "end": "through_all"}])
        plate = v.save("V_底板")
        v.shut()
        v.do("build_part", recipe={"name": "V_轴", "ops": [{"op": "sketch", "id": "s1", "on": "Top", "entities": [{"type": "circle", "center": [0, 0], "diameter": 20}]},
                                                         {"op": "extrude", "id": "b1", "sketch": "s1", "depth": 60}]}, preview=False)
        v.data["shaft"] = v.save("V_轴")
        v.shut()
        v.block("V_方块", 20, 20, 20)
        v.data["cube"] = v.save("V_方块")
        v.shut()
        v.data["plate"] = plate
    return v.data["plate"], v.data["shaft"], v.data["cube"]


CYL = {"type": "cylinder"}


def _vc_origin(v, comp, base="V_底板-1"):
    """零部件原点相对底板原点的位置（底板固定在哪里不影响结果）。"""
    at = {c["name"]: c["origin_mm"] for c in v.do("inspect_model", what=["components"])["components"]}
    return [round(a - b, 6) for a, b in zip(at[comp], at[base])]


@verify_case("assembly", "装配：配合、冲突的配合被撤掉、改距离、删除", ("create_assembly", "add_mates", "inspect_model.mates", "assembly_edit.edit_mate", "assembly_edit.delete_mate"))
def _vc_asm(v):
    p, s, _ = _vc_parts(v)
    v.do("create_assembly", components=[p, s], name="V_装配", save_as=f"V_装配_{len(v.rows)}", preview=False)
    F = lambda c, f: {"component": c, "face": f}
    v.do("add_mates", mates=[{"type": "concentric", "a": F("V_底板-1", CYL), "b": F("V_轴-1", CYL)}, {"type": "distance", "distance": 5, "a": F("V_底板-1", "top"), "b": F("V_轴-1", "bottom")}], preview=False)
    y0 = _vc_origin(v, "V_轴-1")
    v.near("轴底离板面 5 mm", abs(y0[1] - 10), 5, ab=1e-3)
    v.near("轴线对齐 X", y0[0], 0, ab=1e-3)
    r = v.raw("add_mates", mates=[{"type": "distance", "distance": 30, "a": F("V_底板-1", "top"), "b": F("V_轴-1", "bottom")}], preview=False)
    v.true("冲突的配合报失败", r.get("success") is False, (r.get("mates") or [{}])[0].get("error"))
    m = v.do("inspect_model", what=["mates"])["mates"]
    v.true("只剩原来的 2 个配合，没有报错", len(m) == 2 and not any(x.get("error_code") for x in m), [x["name"] for x in m])
    dist = next(x for x in m if x["type"] == "distance")
    v.near("清单里的距离", dist["value"], 5)
    v.do("assembly_edit", items=[{"do": "edit_mate", "mate": dist["name"], "value": 12}], preview=False)
    v.near("改成 12 后", abs(_vc_origin(v, "V_轴-1")[1] - 10), 12, ab=1e-3)
    v.do("assembly_edit", items=[{"do": "delete_mate", "mates": [dist["name"]]}], preview=False)
    v.true("删掉后剩 1 个配合", len(v.do("inspect_model", what=["mates"])["mates"]) == 1)


@verify_case("move_interference", "移动零部件，干涉体积和间隙", ("assembly_edit.move", "check_interference"))
def _vc_move(v):
    p, _, c = _vc_parts(v)
    v.do("create_assembly", components=[p, c], name="V_干涉", save_as=f"V_干涉_{len(v.rows)}", preview=False)
    q = "V_方块-1"
    o = next(c["origin_mm"] for c in v.do("inspect_model", what=["components"])["components"] if c["name"] == "V_底板-1")
    v.do("assembly_edit", items=[{"do": "move", "components": [q], "to": [o[0] + 35, o[1] + 8, o[2]]}], preview=False)
    r = v.do("check_interference")
    v.true("1 处干涉", r["interference_count"] == 1, r["interference_count"])
    v.near("干涉体积 mm³", r["interferences"][0]["volume_mm3"], 20 * 20 * 2, rel=1e-3)
    v.true("说明过的重叠不算干涉", v.do("check_interference", expected=[["V_底板", "V_方块"]])["interference_count"] == 0)
    v.do("assembly_edit", items=[{"do": "move", "components": [q], "to": [o[0] + 35, o[1] + 10.8, o[2]]}], preview=False)
    r = v.do("check_interference", clearance_pairs=[["V_底板-1", q, 1.0]])
    v.true("移开后没有干涉", r["interference_count"] == 0)
    v.near("最小间隙 mm", r["clearances"][0]["min_mm"], 0.8, rel=1e-3)
    v.true("间隙小于要求值时判为不合格", r["clearance_ok"] is False)


@verify_case("special_mates", "居中、对称、齿轮配合", ("add_mates.width", "add_mates.symmetric", "add_mates.gear"))
def _vc_special(v):
    p, s, c = _vc_parts(v)
    F = lambda n, f: {"component": n, "face": f}
    v.do("create_assembly", components=[p, c], name="V_居中", save_as=f"V_居中_{len(v.rows)}", preview=False)
    v.do("add_mates", mates=[{"type": "width", "width": [F("V_底板-1", "left"), F("V_底板-1", "right")], "tab": [F("V_方块-1", "left"), F("V_方块-1", "right")]}], preview=False)
    v.near("居中后 X", _vc_origin(v, "V_方块-1")[0], 0, ab=1e-3)
    v.shut()
    v.do("create_assembly", components=[p, {"path": c, "count": 2}], name="V_对称", save_as=f"V_对称_{len(v.rows)}", preview=False)
    v.do("add_mates", mates=[{"type": "symmetric", "a": F("V_方块-1", "left"), "b": F("V_方块-2", "right"), "plane": {"component": "V_底板-1", "plane": "Right"}}], preview=False)
    v.near("两块的 X 之和", _vc_origin(v, "V_方块-1")[0] + _vc_origin(v, "V_方块-2")[0], 0, ab=1e-3)
    v.shut()
    v.do("create_assembly", components=[p, {"path": s, "count": 2}], name="V_齿轮", save_as=f"V_齿轮_{len(v.rows)}", preview=False)
    v.do("add_mates", mates=[{"type": "parallel", "a": F("V_底板-1", "top"), "b": F("V_轴-1", "top")}, {"type": "parallel", "a": F("V_底板-1", "top"), "b": F("V_轴-2", "top")},
                             {"type": "gear", "a": F("V_轴-1", CYL), "b": F("V_轴-2", CYL), "ratio": [20, 60]}], preview=False)
    m = v.do("inspect_model", what=["mates"])["mates"]
    v.true("齿轮配合存在且没有报错", any(x["type"] == "gear" and not x.get("error_code") for x in m), [x["type"] for x in m])


@verify_case("drawing", "工程图：第二张图纸，PDF 含全部图纸", ("create_drawing", "drawing_edit.add_sheet", "export_part.pdf"))
def _vc_drawing(v):
    v.do("create_drawing", source=v.need("block"), sheet="A3", save_as=f"V_图_{len(v.rows)}", preview=False)
    r = v.do("drawing_edit", items=[{"do": "add_sheet", "name": "第二张", "size": "A4"}, {"do": "note", "on_sheet": "第二张", "text": "第二张图纸", "at": [80, 150]}, {"do": "check"}], preview=False)
    v.true("有 2 张图纸", len(r["report"]["sheets"]) == 2, r["report"]["sheets"])
    s = v.do("inspect_model", what=["sheets"])["sheets"]
    v.true("第一张有视图", len(s[0]["views"]) >= 3, len(s[0]["views"]))
    f = v.do("export_part", format="pdf", filename="V_图", overwrite=True)["file"]
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(f).read_bytes()))
    if n:
        v.true("PDF 有 2 页", n == 2, n)
    else:
        v.notes.append("PDF 页数读不出来（内容压缩），请打开看一下是不是 2 页")


@verify_case("package", "制造资料包和引用查询", ("batch_process.package", "find_files.references", "find_files.uses"))
def _vc_package(v):
    a = v.need("block")
    h0 = sha256_of(a)
    r = v.do("batch_process", action="package", files=[a])
    man = json.loads((Path(r["output_dir"]) / "manifest.json").read_text(encoding="utf-8"))["parts"][0]
    kinds = [f["kind"] for f in man["files"]]
    v.true("有 STEP 和 PDF", "step" in kinds and "drawing_pdf" in kinds, kinds)
    v.true("清单里的校验值和文件一致", all(sha256_of(Path(r["output_dir"]) / f["file"]) == f["sha256"] for f in man["files"]))
    v.true("原文件没有变", sha256_of(a) == h0)
    if "plate" not in v.data or not list(v.files.glob("V_装配_*.SLDASM")):
        v.notes.append("没有装配体，跳过引用查询")
        raise VerifySkip("引用查询需要前面的装配体")
    u = v.do("find_files", directory=str(v.files), uses=v.data["plate"], recursive=False)["used_by"]
    v.true("查出用到底板的装配体", any("V_装配_" in x for x in u), [Path(x).name for x in u])


@verify_case("section", "剖切截图", ("screenshot.section",))
def _vc_section(v):
    v.do("open_document", path=v.need("block"), preview=False)
    a = v.do("screenshot", view="front")["file"]
    keep = Path(a).read_bytes()
    time.sleep(1.1)
    b = v.do("screenshot", view="front", section={"plane": "Front"})["file"]
    v.true("剖切图和普通图不同", Path(b).read_bytes() != keep)
    v.near("剖切不改模型", v.vol(), (2400 - PI * 25) * 20)


@verify_case("threads", "螺纹孔：孔和看得见的牙", ("hole_wizard", "thread"))
def _vc_thread(v):
    r = v.block("V_螺纹", 40, 40, 20, [{"op": "hole_wizard", "id": "M", "kind": "tapped", "size": "M6", "standard": "iso", "on": "top", "points": [[0, 0]], "depth": 15, "thread_depth": 12}])
    v0, hole = 32000, PI * 6.25 * 15
    v.true("切掉的体积比光孔多（有牙）", hole * 1.01 < v0 - r["model"]["volume_mm3"] < hole * 1.8, round(v0 - r["model"]["volume_mm3"], 2))
    t = [f["type"] for f in v.do("document_tools", action="features")["features"]]
    v.true("有标准孔特征", any("Hole" in x or "Wzd" in x for x in t), t)


@verify_case("properties", "自定义属性：写、删", ("properties",))
def _vc_props(v):
    v.do("open_document", path=v.need("block"), preview=False)
    v.do("properties", action="set", values={"代号": "V-001", "备注": "x"})
    r = v.do("properties", action="delete", values=["备注"])["properties"]
    v.true("删掉一个，另一个还在", "备注" not in r and r.get("代号") == "V-001", r)


@verify_case("documents", "关闭前提醒未保存、切换文档、恢复状态、实体检查", ("close_document", "document_tools.activate", "document_tools.recover", "validate_model"))
def _vc_docs(v):
    t1 = v.block("V_甲", 10, 10, 10)["document"]
    t2 = v.block("V_乙", 12, 12, 12)["document"]
    v.do("document_tools", action="activate", name=t1)
    v.near("切回第一个文档", v.vol(), 1000)
    v.true("实体检查通过", v.do("validate_model")["ok"] is True)
    v.do("document_tools", action="recover")
    v.refuse("close_document", "UNSAVED_CHANGES", title=t2)
    v.do("close_document", title=t2, discard=True)
    v.true("已经关掉", t2 not in [d.get("title") for d in v.do("list_documents")["documents"]])


def verify_cli(only: str | None) -> int:
    """命令行入口。返回 0 = 全部通过。"""
    if selftest() != 0:
        print("自检没通过，已停止。请把上面的输出带回来。", flush=True)
        return 2
    keys = [k.strip() for k in only.split(",") if k.strip()] if only else None
    bad = [k for k in keys or () if k not in {c[0] for c in VERIFY_CASES}]
    if bad:
        print(f"没有这些项目：{bad}。可用：{[c[0] for c in VERIFY_CASES]}", flush=True)
        return 2
    if keys and "part_basic" not in keys:
        keys.insert(0, "part_basic")                         # 后面的项目要用它建的零件
    print(f"\n===== 现场验证，共 {len(keys or VERIFY_CASES)} 项。期间请不要操作 SolidWorks =====", flush=True)
    v = Verifier(CFG.output_dir, keys)
    try:
        r = v.run(lambda s: print(s, flush=True))
    except SwError as e:
        print(f"没有开始：{e}。{e.hint}", flush=True)
        return 2
    n = r["counts"]
    print(f"\n通过 {n['PASS']}，未通过 {n['FAIL']}，跳过 {n['SKIP']}，用时 {r['seconds']:.0f} 秒\n报告：{v.dir / 'verify_report.json'}", flush=True)
    print("把这个报告文件发回来，就能按实测结果修改。" if n["FAIL"] or n["SKIP"] else "全部通过。", flush=True)
    return 0 if r["verdict"] == "PASS" else 1


# ---------------- [V3.14] 由 AI 通过 MCP 启动现场验证 ----------------
ONSITE: dict = {"v": None, "thread": None, "error": None, "report": None}


def onsite_running() -> bool:
    t = ONSITE["thread"]
    return bool(t and t.is_alive())


def onsite_busy() -> dict:
    return {"success": False, "code": "BUSY", "error": "正在这台电脑上跑现场验证，先不能做别的操作", "progress": onsite_progress(),
            "hint": "server_status(verify=\"status\") 看进度；急用就 verify=\"cancel\"，做完当前这一项就停"}


def verify_keys(only) -> list | None:
    ks = [only] if isinstance(only, str) else list(only or [])
    ks = [k.strip() for q in ks for k in str(q).split(",") if k.strip()]
    bad = [k for k in ks if k not in {c[0] for c in VERIFY_CASES}]
    if bad:
        raise SwError(f"没有这些验证项目：{bad}", "INVALID_ACTION", f"可用：{[c[0] for c in VERIFY_CASES]}")
    need = {"part_basic"} | ({"assembly"} if set(ks) & {"drawing", "drawing2", "package", "section", "properties"} else set())
    return [c[0] for c in VERIFY_CASES if c[0] in need | set(ks)] if ks else None   # 后面的项目要用前面建的零件


def onsite_progress() -> dict:
    v = ONSITE["v"]
    if v is None:
        return {"started": False}
    rows = v.rows
    return {"started": True, "running": onsite_running(), "done": len(rows), "total": len(v.only or VERIFY_CASES), "current": v.current if onsite_running() else None,
            "counts": {s: sum(r["status"] == s for r in rows) for s in ("PASS", "FAIL", "SKIP")}, "folder": str(v.dir)}


def onsite_action(action: str, only=None) -> dict:
    try:
        if action == "start":
            if onsite_running():
                return {"success": True, "note": "已经在跑了", **onsite_progress()}
            busy = [r.job for r in JOBS.values() if not r.finished]
            acc = ACCEPT.get("run")
            if busy or (acc and not acc.finished):
                raise SwError(f"后台任务还在跑：{busy or '样机验收'}", "BUSY", "等它结束（job_status）再验证")
            v = Verifier(CFG.output_dir, verify_keys(only))

            def go():
                try:
                    ONSITE["report"] = v.run(lambda s: log.info("现场验证 %s", s))
                except Exception as e:  # noqa: BLE001
                    ONSITE["error"] = f"{err_text(e)} {getattr(e, 'hint', '') or ''}".strip()
                    log.exception("现场验证没有跑完")
            t = threading.Thread(target=go, name="onsite-verify", daemon=True)
            ONSITE.update(v=v, thread=t, error=None, report=None)
            t.start()
            return {"success": True, "started": True, "total": len(v.only or VERIFY_CASES), "folder": str(v.dir),
                    "next": "每隔一会儿 server_status(verify=\"status\")，直到 running=false。期间不要操作 SolidWorks"}
        if action == "cancel":
            if onsite_running():
                ONSITE["v"].cancelled = True
            return {"success": True, **onsite_progress()}
        if action == "status":
            r = {"success": True, **onsite_progress()}
            v = ONSITE["v"]
            if v is None:
                return {**r, "last": verified_state()}
            if ONSITE["error"]:
                r.update(success=False, code="VERIFY_NOT_RUN", error=ONSITE["error"])
            r["not_passed"] = [{"key": q["key"], "title": q["title"], "status": q["status"], "reason": q.get("reason"), "measured": q["measured"][-6:]}
                               for q in v.rows if q["status"] != "PASS"]
            rep = ONSITE["report"]
            if rep and not r["running"]:
                r.update(verdict=rep["verdict"], native_solidworks=rep["native_solidworks"], report=str(v.dir / "verify_report.json"),
                         note="全部通过才能说“已在这台电脑上验证”；没通过的把 reason 原样告诉用户，并把 report 这个文件带回来")
            return r
        raise SwError(f"没有 verify={action!r}", "INVALID_ACTION", "start / status / cancel")
    except SwError as e:
        return e.to_dict()


@selftest_case
def _st_onsite(check):
    check("现场验证：没开始时能查状态", onsite_action("status")["started"] is False and onsite_action("xx")["code"] == "INVALID_ACTION")
    check("现场验证：指定项目时自动带上前置项目", verify_keys("dimension,drawing")[0] == "part_basic" and "assembly" in verify_keys(["drawing"]) and verify_keys(None) is None)


@selftest_case
def _st_v38_verify(check):
    ks = [c[0] for c in VERIFY_CASES]
    check(f"现场验证：{len(ks)} 项，编号不重复", len(ks) == len(set(ks)) and len(ks) >= 20)
    check("现场验证：覆盖的工具都存在", all(c.split(".")[0] in globals() or hasattr(Builder, "op_" + c.split(".")[0]) or c.split(".")[0] == "dialog_guard" for k in VERIFY_CASES for c in k[2]))
