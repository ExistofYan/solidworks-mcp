# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 读取与对比】inspect_model：把当前文档的数据按段读出来（可存成 JSON）；compare_models：两个文件逐项对比
#
# 每一段单独读，读不到的段写明原因，不会用空列表冒充“没有”。
# 惯量、重心用 SolidWorks 自己的结果；惯量再做一次独立核对（三个主惯量之和 = 惯量张量对角线之和）。

INSPECT_SECTIONS = {1: ("features", "bodies", "mass", "dimensions", "sketches", "equations", "properties", "references", "annotations", "selection"),
                    2: ("features", "components", "mates", "mass", "dimensions", "equations", "properties", "references", "annotations", "selection"),
                    3: ("sheets", "annotations", "dimensions", "properties", "references", "selection")}
INSPECT_ALL = tuple(dict.fromkeys(s for v in INSPECT_SECTIONS.values() for s in v))
SEL_KINDS = {1: "edge", 2: "face", 3: "vertex", 4: "plane", 5: "axis", 6: "point", 9: "sketch", 10: "sketch_segment", 11: "sketch_point", 12: "drawing_view", 14: "dimension",
             20: "component", 21: "mate", 22: "feature", 76: "solid_body"}
SEG_NAMES = {0: "line", 1: "arc", 2: "ellipse", 3: "spline", 4: "text", 5: "parabola"}
REL_NAMES = {v: k for k, v in REL_TYPES.items()}
INERTIA_KEYS = ("Ixx", "Iyy", "Izz", "Ixy", "Izx", "Iyz")
KGMM2 = 1e6                      # kg·m² → kg·mm²


def _mm(v, nd=6):
    return [round(x / MM, nd) for x in v]


# ---------------- 各段 ----------------
def _in_features(self, m, ctx, t):
    rows = []
    for f in user_features(m):
        e, w = _feature_error(f)
        r = {"name": fname(f), "type": str(call(f, "GetTypeName2")), "suppressed": bool(try_call(f, "IsSuppressed", default=False)),
             "sketches": [fname(s) for s in sub_features(f) if try_call(s, "GetTypeName2") == "ProfileFeature"]}
        feature_faces(f, r["type"], r)
        kids = feature_children(f)
        if kids:
            r["used_by"] = kids[:40]
        if e:
            r.update(error_code=e, meaning=FEATURE_ERRORS.get(e), warning_only=w)
        rows.append(r)
    return rows


def _in_bodies(self, m, ctx, t):
    mp = mass_props(m)
    den = mp["density"] if mp and mp["density"] else 1000.0
    rows = []
    for i, b in enumerate(_bodies(m)):
        r = {"index": i, "name": str(getattr(b, "Name", "") or ""), "visible": bool(getattr(b, "Visible", True)), "faces": len(try_call(b, "GetFaces") or ())}
        box = floats(try_call(b, "GetBodyBox")) or None
        if box:
            r["box_mm"] = _mm(box)
        v = floats(call(b, "GetMassProperties", den))
        if v and len(v) >= 12:
            r.update(center_of_mass_mm=_mm(v[:3]), volume_mm3=round(v[3] / MM ** 3, 6), area_mm2=round(v[4] / MM ** 2, 6), mass_kg=round(v[5], 9),
                     inertia_kg_mm2={k: round(x * KGMM2, 6) for k, x in zip(INERTIA_KEYS, v[6:12])})
        rows.append(r)
    return rows


def _in_mass(self, m, ctx, t):
    ext, how = m.Extension, "CreateMassProperty2"
    mp = try_call(ext, how)
    if mp is None:
        how = "CreateMassProperty"
        mp = call(ext, how)
    try:
        mp.UseSystemUnits = True
    except Exception:
        pass
    r = {"mass_kg": round(float(prop(mp, "Mass")), 9), "volume_mm3": round(float(prop(mp, "Volume")) / MM ** 3, 6),
         "area_mm2": round(float(prop(mp, "SurfaceArea")) / MM ** 2, 6), "center_of_mass_mm": _mm(floats(prop(mp, "CenterOfMass")))}
    try:
        r["density_kg_m3"] = round(float(prop(mp, "Density")), 3)
    except Exception:
        pass
    if r["mass_kg"] < MIN_DENSITY * r["volume_mm3"] * MM ** 3:                 # [V3.14] 质量没乘密度
        q = mass_props(m) or {}
        if q.get("mass_invalid"):
            r["mass_problem"] = q["mass_invalid"]
        elif q:
            r.update(mass_kg=round(q["mass"], 9), density_kg_m3=round(q["density"], 3))
    pm = None
    for n in (("PrincipalMomentsOfInertia", "PrincipalAxesOfInertia") if how.endswith("2") else ("PrincipleMomentsOfInertia", "PrincipleAxesOfInertia")):
        try:
            if n.endswith("MomentsOfInertia"):
                pm = floats(prop(mp, n))
                r["principal_moments_kg_mm2"] = [round(x * KGMM2, 6) for x in pm]
            else:
                r["principal_axes"] = [[round(x, 8) for x in floats(prop_get(mp, n, i))] for i in range(3)]
        except Exception as e:  # noqa: BLE001
            r.setdefault("not_read", []).append(f"{n}: {err_text(e)[:80]}")
    ten = floats(try_call(mp, "GetMomentOfInertia", 0))      # 0 = 绕重心
    if ten and len(ten) >= 9:
        r["inertia_about_com_kg_mm2"] = [[round(ten[3 * i + j] * KGMM2, 6) for j in range(3)] for i in range(3)]
        if pm and len(pm) == 3:
            a, b = sum(pm), ten[0] + ten[4] + ten[8]
            r["inertia_check"] = "一致" if abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1e-18) else f"不一致：主惯量之和 {a * KGMM2:g}，张量对角线之和 {b * KGMM2:g}"
    mat = _material_id(m) if t == 1 else ""
    if t == 1 and not mat:
        r["warning"] = "没有设置材料，质量和惯量按默认密度算，不能当真实值用"
    if t == 2:
        no = []
        for c in (try_call(m, "GetComponents", False) or ()):
            d = try_call(c, "GetModelDoc2")
            if d is not None and try_call(d, "GetType") == 1 and not _material_id(d):
                no.append(str(getattr(c, "Name2", "?")))
        if no:
            r["warning"] = f"{len(no)} 个零件没有材料，按默认密度算：{no[:20]}"
    r["source"] = how
    return r


def _in_dimensions(self, m, ctx, t):
    out = []
    for d in self.all_dims(m, t):
        r = dim_public(d)
        try:
            r["driven"] = int(d["_dim"].DrivenState) == 1
        except Exception:
            pass
        out.append(r)
    return out


def sketch_reader(self, f):
    """草图几何写成配方里 sketch.entities 的格式，另给约束、尺寸和状态。"""
    sk = call(f, "GetSpecificFeature2")
    row = {"name": fname(f)}
    if try_call(sk, "Is3D"):
        row.update(is_3d=True, note="3D 草图，没有导出几何")
        return row
    xf = Xform(self.app, sk)
    inv = call(sk.ModelToSketchTransform, "Inverse")
    k = dominant_axis(xf.normal)
    flat = abs(xf.normal[k]) > 0.999999
    ax = [i for i in range(3) if i != k]

    def P(p):
        q = xf._pt([float(p.X), float(p.Y), 0.0], inv)
        return [round(q[i] / MM, 6) for i in (ax if flat else range(3))]
    st = int(try_call(sk, "GetConstrainedStatus") or 1)
    row.update(status=SK_STATUS.get(st, str(st)), fully_defined=st == 3, plane={"origin_mm": _mm(xf.origin), "normal": [round(v, 9) for v in xf.normal]},
               coordinates=["XYZ"[i] for i in ax] if flat else ["X", "Y", "Z"])
    ents, free = [], []
    for s in (try_call(sk, "GetSketchSegments") or ()):
        ty, nm = int(call(s, "GetType")), str(try_call(s, "GetName") or f"seg{len(ents)}")
        con, e = bool(getattr(s, "ConstructionGeometry", False)), {"id": nm}
        try:
            if ty == 0:
                e.update(type="line", **{"from": P(call(s, "GetStartPoint2")), "to": P(call(s, "GetEndPoint2"))})
            elif ty == 1 and try_call(s, "IsCircle"):
                e.update(type="circle", center=P(call(s, "GetCenterPoint2")), diameter=round(2 * float(call(s, "GetRadius")) / MM, 6))
            elif ty == 1:
                c, a, b, r = call(s, "GetCenterPoint2"), call(s, "GetStartPoint2"), call(s, "GetEndPoint2"), float(call(s, "GetRadius"))
                a0, a1 = math.atan2(a.Y - c.Y, a.X - c.X), math.atan2(b.Y - c.Y, b.X - c.X)
                ccw = int(try_call(s, "GetRotationDir") or 1) >= 0
                am = a0 + (((a1 - a0) % (2 * math.pi)) if ccw else -((a0 - a1) % (2 * math.pi))) / 2
                mid = type("P", (), {"X": c.X + r * math.cos(am), "Y": c.Y + r * math.sin(am)})
                e.update(type="arc", start=P(a), end=P(b), mid=P(mid), radius_mm=round(r / MM, 6))
            elif ty == 3:
                e.update(type="spline", points=[P(p) for p in (call(s, "GetPoints2") or ())])
            else:
                e.update(type=SEG_NAMES.get(ty, str(ty)), note="没有导出几何")
        except Exception as x:  # noqa: BLE001
            e.update(type=SEG_NAMES.get(ty, str(ty)), note=f"读不到：{err_text(x)[:80]}")
        if con:
            e["construction"] = True
        try:
            if int(s.Status) == 2:
                free.append(nm)
        except Exception:
            pass
        ents.append(e)
    row["entities"] = ents
    if free:
        row["under_defined"] = free
    rels = []
    try:
        for r in (call(sk.RelationManager, "GetRelations", 0) or ()):
            c = int(call(r, "GetRelationType"))
            of = [str(try_call(x, "GetName") or "点") for x in (try_call(r, "GetEntities") or ())]
            rels.append({"type": REL_NAMES.get(c, f"type_{c}"), "of": of})
    except Exception as x:  # noqa: BLE001
        row["relations_error"] = err_text(x)[:120]
    row["relations"] = rels
    row["contours"] = len(try_call(sk, "GetSketchContours") or ())
    dims, d, n = [], try_call(f, "GetFirstDisplayDimension"), 0
    while d is not None and n < 1000:
        n += 1
        r = dim_record(d, fname(f))
        if r:
            dims.append({k2: r[k2] for k2 in ("name", "kind", "value", "unit")})
        d = try_call(f, "GetNextDisplayDimension", d)
    row["dimensions"] = dims
    return row


def _in_sketches(self, m, ctx, t):
    rows = []
    for f in iter_all_features(m):
        if call(f, "GetTypeName2") != "ProfileFeature":
            continue
        try:
            rows.append(sketch_reader(self, f))
        except Exception as e:  # noqa: BLE001
            rows.append({"name": fname(f), "error": err_text(e)[:160]})
    return rows


def _in_equations(self, m, ctx, t):
    mgr = call(m, "GetEquationMgr")
    out = []
    for i in range(int(call(mgr, "GetCount") or 0)):
        r = {"index": i, "equation": str(prop_get(mgr, "Equation", i))}
        for k, n in (("value", "Value"), ("global", "GlobalVariable")):
            try:
                r[k] = prop_get(mgr, n, i)
            except Exception:
                pass
        out.append(r)
    return out


def _in_properties(self, m, ctx, t):
    r = {"file": self.props_get(m)}
    for c in (try_call(m, "GetConfigurationNames") or ()) if t != 3 else ():
        p = self.props_get(m, str(c))
        if p:
            r.setdefault("configurations", {})[str(c)] = p
    return r


def _in_references(self, m, ctx, t):
    path = str(try_call(m, "GetPathName") or "")
    if not path:
        return {"note": "文档还没有保存过，读不到引用"}
    return file_references(self.app, path)


def file_references(app, path: str) -> list:
    """文件直接和间接引用的文件（不用打开）。"""
    dep = [str(x) for x in (call(app, "GetDocumentDependencies2", str(path), True, True, False) or ())]
    seen, out = {os.path.normcase(str(path))}, []
    for p in dep[1::2]:
        if os.path.normcase(p) not in seen:
            seen.add(os.path.normcase(p))
            out.append({"path": p, "exists": Path(p).is_file()})
    return out


def _in_components(self, m, ctx, t):
    rows = self._components(m, top=False)
    by = {str(getattr(c, "Name2", "")): c for c in (try_call(m, "GetComponents", False) or ())}
    for r in rows:
        x = self.component_matrix(by[r["name"]]) if r["name"] in by else None
        bx = floats(try_call(by[r["name"]], "GetBox", False, False)) if r["name"] in by else None
        if bx and len(bx) == 6:                             # [V3.9] 装配坐标里的包围盒
            r["box_mm"] = _mm(bx, 4)
        if x:
            r["origin_mm"], r["rotation"] = _mm(x[9:12]), [round(v, 9) for v in x[:9]]
    return rows


def _in_mates(self, m, ctx, t):
    return [mate_info(f) for f in mate_features(m)]


def _in_sheets(self, m, ctx, t):
    act = try_call(try_call(m, "GetCurrentSheet"), "GetName")
    rows = []
    for n in (call(m, "GetSheetNames") or ()):
        s = prop_get(m, "Sheet", str(n))
        p = floats(try_call(s, "GetProperties2") or try_call(s, "GetProperties")) or []
        r = {"name": str(n), "active": str(n) == str(act)}
        if len(p) >= 7:
            r.update(scale=f"{p[2]:g}:{p[3]:g}", projection="第一角" if p[4] else "第三角", size_mm=[round(p[5] / MM, 2), round(p[6] / MM, 2)])
        r["views"] = [{"name": fname(v), "model": str(try_call(v, "GetReferencedModelName") or "") or None,
                       "configuration": str(getattr(v, "ReferencedConfiguration", "") or "") or None, "outline_mm": self._outline_mm(v)}
                      for v in (try_call(s, "GetViews") or ())]
        rows.append(r)
    return rows


def _in_selection(self, m, ctx, t):
    """当前选中的对象，换算成可以直接用的选择器，并用这个选择器再选一次核对是不是同一个对象。"""
    sm = m.SelectionManager
    rows = []
    for i in range(1, int(call(sm, "GetSelectedObjectCount2", -1) or 0) + 1):
        k = int(call(sm, "GetSelectedObjectType3", i, -1) or 0)
        o = try_call(sm, "GetSelectedObject6", i, -1)
        c = try_call(sm, "GetSelectedObjectsComponent4", i, -1) if t == 2 else None
        r = {"index": i, "kind": SEL_KINDS.get(k, f"type_{k}")}
        if c is not None:
            r["component"] = str(getattr(c, "Name2", ""))
        if o is not None and k in (1, 2):
            src = _CompGeometry(c) if c is not None else m
            r.update(_selection_selector(self.app, src, o, k == 2))
        elif o is not None:
            n = str(getattr(o, "Name", "") or try_call(o, "GetName") or getattr(o, "Name2", "") or "")
            if n:
                r["name"] = n
        rows.append(r)
    return rows


def _selection_selector(app, src, obj, face: bool) -> dict:
    recs = face_records(src) if face else edge_records(src)
    rec = next((x for x in recs if call(app, "IsSame", x["_obj"], obj) == 1), None)
    if rec is None:
        return {"note": "在当前实体里找不到这个对象"}
    pub = face_public(rec) if face else edge_public(rec)
    sel = {"near": pub["point_mm"] if face else [round(x / MM, 3) for x in rec["mid"]]}
    if rec["type"] in ("plane", "cylinder", "circle", "line"):
        sel["type"] = rec["type"]
    if rec.get("radius") or (rec["type"] in ("cylinder", "circle") and rec["radius"]):
        sel["radius"] = round(rec["radius"] / MM, 4)
    if face and rec["type"] == "plane" and rec["normal"] and max(abs(v) for v in rec["normal"]) > 0.999999:
        a = dominant_axis(rec["normal"])
        sel["normal"], sel["pick"] = ("+" if rec["normal"][a] > 0 else "-") + "XYZ"[a], "all"
    ok = False
    try:
        got = resolve_faces(src, sel, recs) if face else _filter_edges(src, sel, recs)
        ok = len(got) == 1 and call(app, "IsSame", got[0]["_obj"], obj) == 1
    except SwError:
        pass
    if not ok:
        sel, ok = {"index": rec["index"]}, True
    return {"selector": sel, "verified": ok, "geometry": pub}


@session_method
def read_sections(self, m, ctx, t, sections) -> dict:
    """读几段数据。返回 {段名: 数据}，读不到的放到 errors。"""
    out, errs = {}, {}
    for s in sections:
        try:
            out[s] = globals()["_in_" + s](self, m, ctx, t)
        except Exception as e:  # noqa: BLE001
            errs[s] = (str(e) if isinstance(e, SwError) else err_text(e))[:240]
    if errs:
        out["errors"] = errs
    return out


def _doc_head(m, t) -> dict:
    return {"document": str(call(m, "GetTitle")), "type": DOC_KINDS.get(t), "path": str(try_call(m, "GetPathName") or "") or None}


@session_method
def inspect_document(self, what, filename, overwrite, limit):
    m, ctx, t = self.active_doc()
    have = INSPECT_SECTIONS[t]
    want = list(have) if what == "all" else what
    bad = [s for s in want if s not in have]
    if bad:
        raise SwError(f"{DOC_KINDS[t]}没有这些内容：{bad}", "WRONG_DOC_TYPE", f"可用 {list(have)} 或 all")
    data = self.read_sections(m, ctx, t, want)
    head = {**_doc_head(m, t), "configuration": self.active_configuration(m) or None, "units": "mm、kg、°；惯量 kg·mm²"}
    res = {"success": not data.get("errors"), **head}
    if data.get("errors"):
        res.update(code="PARTIAL_FAILED", error=f"这些内容没有读到：{list(data['errors'])}", hint="其余内容有效；读不到不代表没有", errors=data["errors"])
    if filename is not None:
        target = self.out_path(filename or f"{ctx.name}_数据", ".json")
        if target.exists() and not overwrite:
            raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名，或 overwrite=true")
        full = {"generator": f"sw_mcp_server {__version__}", "exported": time.strftime("%Y-%m-%d %H:%M:%S"), **head, **data}
        target.write_text(json.dumps(_jsonable(full), ensure_ascii=False, indent=2), encoding="utf-8")
        if json.loads(target.read_text(encoding="utf-8")).get("document") != head["document"]:
            raise SwError(f"JSON 写完后读回不一致：{target}", "SAVE_FAILED", "")
        res["file"] = str(target)
    cut = {}
    for k in want:
        v = data.get(k)
        if isinstance(v, list):
            res[k + "_count"] = len(v)
            if len(v) > limit:
                cut[k], v = len(v), v[:limit]
        if v is not None:
            res[k] = v
    if cut:
        res["truncated"] = {k: f"共 {n} 条，只返回前 {limit} 条；用 filename 存成 JSON 可得到全部" for k, n in cut.items()}
    return res


@mcp_tool
async def inspect_model(what: list[str] | str = "mass", filename: str | None = None, overwrite: bool = False, limit: int = 60) -> dict:
    """读取当前文档的详细数据，可存成 JSON。what 写一项或多项（数组），或 "all"：
    零件 features 特征树和依赖、bodies 每个实体的体积/质量/惯量、mass 整件质量特性（含主惯量、惯量张量）、dimensions、sketches 草图几何/约束/是否完全定义、
      equations、properties、references、settings 每个特征的设置（拉到哪、多深、圆角半径、孔规格、阵列个数）、holes 每个孔的直径、长度和孔口坐标；装配体 components（含位置矩阵和包围盒）、mates 配合清单（类型、零部件、数值、是否报错）、mass 等；
    工程图 sheets 图纸和视图；三种都有 annotations 标注清单（尺寸、注释、形位公差、基准、粗糙度的文字和位置）、selection：用户在 SolidWorks 里点选的面/边，返回可直接使用的选择器。
    filename 写文件名就把完整数据存到输出目录的 .json（不受 limit 限制），"" 用默认名。读不到的段会列在 errors 里。"""
    try:
        w = parse_json_arg(what, "what") if isinstance(what, str) and what.strip().startswith("[") else what
        if w != "all":
            w = [x.strip() for x in w.split(",")] if isinstance(w, str) else list(w or [])
            bad = [x for x in w if x not in INSPECT_ALL]
            if not w or bad:
                raise RecipeError([f"what 不认识 {bad}，可用 {list(INSPECT_ALL)} 或 all"])
    except SwError as e:
        return e.to_dict()
    return await _job("inspect_model", lambda: SESSION.inspect_document(w, filename, overwrite, max(1, int(limit))), max(CFG.job_timeout, 600))


# ================= 两个文件对比 =================
def _num_diff(a, b, rel=1e-6, ab=1e-6):
    if a is None or b is None:
        return None if a == b else {"a": a, "b": b}
    if abs(a - b) <= max(ab, rel * max(abs(a), abs(b))):
        return None
    d = {"a": a, "b": b, "diff": round(b - a, 6)}
    if a:
        d["percent"] = round((b - a) / a * 100, 4)
    return d


def compare_data(a: dict, b: dict) -> dict:
    """两份读出来的数据逐项比较（纯计算）。返回只含不同之处的字典。"""
    d: dict = {}
    for k in ("mass_kg", "volume_mm3", "area_mm2", "density_kg_m3"):
        x = _num_diff((a.get("mass") or {}).get(k), (b.get("mass") or {}).get(k), ab=1e-9)
        if x:
            d.setdefault("mass", {})[k] = x
    ca, cb = (a.get("mass") or {}).get("center_of_mass_mm"), (b.get("mass") or {}).get("center_of_mass_mm")
    if ca and cb and any(abs(x - y) > 1e-4 for x, y in zip(ca, cb)):
        d.setdefault("mass", {})["center_of_mass_mm"] = {"a": ca, "b": cb}
    for k in ("material", "size_mm", "box_mm"):
        va, vb = a.get(k), b.get(k)
        same = va == vb if not isinstance(va, list) or not isinstance(vb, list) else len(va) == len(vb) and all(abs(x - y) <= 1e-4 for x, y in zip(va, vb))
        if not same:
            d[k] = {"a": va, "b": vb}
    if len(a.get("bodies") or []) != len(b.get("bodies") or []):
        d["body_count"] = {"a": len(a.get("bodies") or []), "b": len(b.get("bodies") or [])}
    fa, fb = [{f["name"]: f for f in (x.get("features") or [])} for x in (a, b)]
    feat = {"only_in_a": [n for n in fa if n not in fb], "only_in_b": [n for n in fb if n not in fa],
            "changed": [{"name": n, "a": [fa[n]["type"], fa[n]["suppressed"]], "b": [fb[n]["type"], fb[n]["suppressed"]]} for n in fa if n in fb
                        and (fa[n]["type"], fa[n]["suppressed"]) != (fb[n]["type"], fb[n]["suppressed"])]}
    key = lambda n: "@".join(str(n).split("@")[:2])          # D1@草图1@零件名.Part → D1@草图1
    da, db = [{key(x["name"]): x for x in (q.get("dimensions") or [])} for q in (a, b)]
    dims = {"only_in_a": [n for n in da if n not in db], "only_in_b": [n for n in db if n not in da],
            "changed": [{"name": n, "a": da[n]["value"], "b": db[n]["value"], "unit": da[n]["unit"]} for n in da if n in db and abs(da[n]["value"] - db[n]["value"]) > 1e-6]}
    pa, pb = [(x.get("properties") or {}).get("file") or {} for x in (a, b)]
    props = {n: {"a": pa.get(n), "b": pb.get(n)} for n in dict.fromkeys([*pa, *pb]) if pa.get(n) != pb.get(n)}
    na, nb = [{}, {}]
    for q, n in ((a, na), (b, nb)):
        for c in (q.get("components") or []):
            if "/" not in c["name"]:
                stem = Path(str(c["path"]).replace("\\", "/")).name.lower()
                n[stem] = n.get(stem, 0) + 1
    comps = {k: {"a": na.get(k, 0), "b": nb.get(k, 0)} for k in dict.fromkeys([*na, *nb]) if na.get(k, 0) != nb.get(k, 0)}
    for n, v in (("features", feat), ("dimensions", dims)):
        v = {k: x[:200] for k, x in v.items() if x}
        if v:
            d[n] = v
    if props:
        d["properties"] = props
    if comps:
        d["component_counts"] = comps
    return d


@session_method
def compare_files(self, paths):
    app, sides, opened = self.connect(), [], []
    back = try_call(app.ActiveDoc, "GetTitle") if app.ActiveDoc is not None else None
    kinds = [DOC_EXT.get(Path(p).suffix.lower()) if p else try_call(app.ActiveDoc, "GetType") for p in paths]
    if None in kinds or 3 in kinds or kinds[0] != kinds[1]:
        raise SwError("只能比较两个零件，或两个装配体", "WRONG_DOC_TYPE", "a、b 写同类文件的路径；省略 b 表示和当前打开的文档比")
    if all(paths) and os.path.normcase(str(Path(paths[0]).resolve())) == os.path.normcase(str(Path(paths[1]).resolve())):
        raise SwError("a 和 b 是同一个文件", "INVALID_RECIPE", "")
    active = app.ActiveDoc
    try:
        for p in paths:
            if p is None:
                m, ctx = active, self.ctx_for(active)
                self.activate(m)
            else:
                was = try_call(app, "GetOpenDocumentByName", str(p)) is not None
                m, ctx, _ = self.open_doc(p, read_only=True)
                if not was:
                    opened.append(str(call(m, "GetTitle")))
            t = int(call(m, "GetType"))
            want = ("features", "mass", "dimensions", "properties") + (("bodies",) if t == 1 else ("components",))
            d = {**_doc_head(m, t), **self.read_sections(m, ctx, t, want)}
            s = self.summary(m, ctx)
            d.update(material=s.get("material"), box_mm=s.get("box_mm"), size_mm=list(s["size_mm"].values()) if s.get("size_mm") else None)
            sides.append(d)
    finally:
        for title in opened:                                 # 只关自己打开的
            try_call(app, "CloseDoc", title)
            self.parts.pop(title, None)
        if back and any(try_call(x, "GetTitle") == back for x in (try_call(app, "GetDocuments") or ())):
            try_call(app, "ActivateDoc3", back, False, 0, byref_int())
    errs = {s["document"]: s["errors"] for s in sides if s.get("errors")}
    diff = compare_data(*sides)
    res = {"success": not errs, "a": {k: sides[0].get(k) for k in ("document", "path", "type")}, "b": {k: sides[1].get(k) for k in ("document", "path", "type")},
           "identical": not diff and not errs, "differences": diff}
    if errs:
        res.update(code="PARTIAL_FAILED", error="有内容没读到，不能判断是否完全相同", hint="已读到的差异有效", errors=errs)
    return res


@mcp_tool
async def compare_models(a: str, b: str | None = None) -> dict:
    """比较两个零件或两个装配体文件（省略 b 表示和当前打开的文档比）：质量、体积、重心、外形、实体数、材料、特征、尺寸、自定义属性、零部件数量，只列不同之处。
    只读打开，比完只关闭自己打开的文件。改尺寸前后、两版文件之间的核对用它。"""
    for p in (a, b):
        if p is not None and not Path(str(p)).expanduser().is_file():
            return SwError(f"文件不存在：{p}", "FILE_NOT_FOUND", "写装有 SolidWorks 那台电脑上的完整路径").to_dict()
    return await _job("compare_models", lambda: SESSION.compare_files([a, b]), max(CFG.job_timeout, 900))


@selftest_case
def _st_v38_inspect(check):
    a = {"mass": {"mass_kg": 1.0, "volume_mm3": 1000.0}, "features": [{"name": "拉伸1", "type": "Extrusion", "suppressed": False}], "bodies": [{}], "size_mm": [10, 10, 10],
         "dimensions": [{"name": "D1@拉伸1@a.Part", "value": 10.0, "unit": "mm"}], "properties": {"file": {"代号": "A"}}}
    b = copy.deepcopy(a)
    b["dimensions"][0]["name"] = "D1@拉伸1@b.Part"
    check("模型对比：相同的数据没有差异", compare_data(a, b) == {})
    b["dimensions"][0]["value"], b["mass"]["mass_kg"], b["properties"]["file"]["代号"] = 12.0, 1.2, "B"
    d = compare_data(a, b)
    check("模型对比：尺寸、质量、属性的差异都列出", d["dimensions"]["changed"][0]["b"] == 12.0 and d["mass"]["mass_kg"]["percent"] == 20.0 and "代号" in d["properties"])
    check("读取：每段都有对应的函数", all("_in_" + s in globals() for s in INSPECT_ALL))
