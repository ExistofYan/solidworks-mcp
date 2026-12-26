# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.5 验收引擎】存盘 → 关闭 → 从磁盘重开 → 从真实模型回读 → 逐项比对。不拿设计参数和自己比。
#
# 每条检查：{"id","name","status","rows"/"detail"}。status：
#   PASS 实测符合   FAIL 实测不符   UNVERIFIED 接口没返回有效数据（绝不当成通过）   INFO 只记录，不判定
# 环境写在 environment：native_sw=true 才是真实 SolidWorks 结果；离线几何内核跑出来的只能当预检。
SEAL_PAIR_NOTE = "密封唇贴合"


def acceptance_env() -> dict:
    app = SESSION.app
    rev = try_call(app, "RevisionNumber") if app is not None else None
    native = bool(HAVE_COM and app is not None and hasattr(app, "_oleobj_"))
    return {"native_sw": native, "solidworks": rev if native else None, "kernel": "SolidWorks" if native else "离线几何内核（另建几何，不能证明 SolidWorks 行为）",
            "server": __version__, "time": time.strftime("%Y-%m-%d %H:%M:%S")}


# ================= 读真实模型 =================
@timed("回读几何")
def read_part_geometry(model) -> dict:
    """零件坐标（mm）：圆柱面、轴向端面、平行于轴的平面、包围盒、实体、体积、装饰螺纹、特征错误、基准名称。"""
    g: dict = {"cyl": [], "flat": [], "side": [], "bodies": 0, "threads": [], "names": [], "errors": []}
    for body in _bodies(model):
        g["bodies"] += 1
        for f in (try_call(body, "GetFaces") or ()):
            s = try_call(f, "GetSurface")
            if s is None:
                continue
            if try_call(s, "IsCylinder", default=False):
                c = cylinder_info(f)
                if c and abs(abs(c["d"][1]) - 1) < 1e-6:
                    b = floats(try_call(f, "GetBox"))
                    c.update(y0=b[1] / MM, y1=b[4] / MM)
                    g["cyl"].append(c)
            elif try_call(s, "IsPlane", default=False):
                try:
                    n = v_norm(floats(f.Normal)[:3])
                except Exception:
                    continue
                b = [v / MM for v in floats(try_call(f, "GetBox"))]
                if abs(n[1]) > 0.9999:
                    g["flat"].append({"y": (b[1] + b[4]) / 2, "n": round(n[1])})
                elif abs(n[1]) < 1e-3:
                    g["side"].append({"n": n, "box": b})
    b = part_box(model)
    g["box"] = [v / MM for v in b] if b else None
    mp = mass_props(model)
    g["volume_mm3"], g["mass_kg"] = (mp["volume"] / MM ** 3, mp["mass"]) if mp else (None, None)
    for f in iter_all_features(model):
        t = str(try_call(f, "GetTypeName2"))
        g["names"].append(fname(f))
        if t == "CosmeticThread":
            d = try_call(f, "GetDefinition")
            try:
                g["threads"].append({"d": round(float(d.Diameter) / MM, 4), "depth": round(float(d.BlindDepth) / MM, 4)})
            except Exception:
                g["threads"].append({"d": None, "depth": None})
        elif "Helix" in t or t in ("SweepCut", "CutSweep", "Sweep-Cut"):
            g.setdefault("helical", []).append(fname(f))
        try:
            e = int(try_call(f, "GetErrorCode") or 0)
        except (TypeError, ValueError):
            e = 0
        if e > 0:
            g["errors"].append({"feature": fname(f), "code": e})
    return g


def _to_asm(m, p):
    """零件坐标点（mm）→ 总装坐标（mm）。m 是 16 位变换矩阵（行向量约定）。"""
    return [sum(p[i] * m[3 * i + j] for i in range(3)) + m[9 + j] / MM for j in range(3)]


@session_method
@timed("回读几何")
def proto_snapshot(self, asm, names: dict) -> dict:
    """整机快照：实例表 + 每个零件文件的真实几何。names：实例名 → SolidWorks 零部件名。"""
    inst_of = {n: i for i, n in names.items()}
    snap: dict = {"inst": {}, "extra": [], "geom": {}, "mates": []}
    for c in (try_call(asm, "GetComponents", True) or ()):
        n = str(getattr(c, "Name2", ""))
        sup = try_call(c, "GetSuppression2")
        if sup is None:
            sup = try_call(c, "GetSuppression")
        path = str(try_call(c, "GetPathName") or "")
        rec = {"name": n, "path": path, "suppressed": sup == 0, "lightweight": sup in (1, 4), "fixed": try_call(c, "IsFixed"),
               "config": str(getattr(c, "ReferencedConfiguration", "") or ""), "matrix": self.component_matrix(c),
               "status": None if sup == 0 else try_call(c, "GetConstrainedStatus")}
        inst = inst_of.get(n)
        if inst is None:
            snap["extra"].append(rec)
            continue
        snap["inst"][inst] = rec
        if path not in snap["geom"] and sup != 0:
            doc = try_call(c, "GetModelDoc2")
            snap["geom"][path] = read_part_geometry(doc) if doc is not None else None
    for f in mate_features(asm):
        code, warn = None, byref_bool() if HAVE_COM else None
        code = try_call(f, "GetErrorCode2", warn) if HAVE_COM else try_call(f, "GetErrorCode")
        if isinstance(code, (tuple, list)):
            code = code[0]
        snap["mates"].append({"name": fname(f), "error": code})
    return snap


# ================= 量具：从快照里取数 =================
class Gauge:
    """在总装坐标里量真实模型。参考表的 method 只告诉它去哪里量。"""

    def __init__(self, snap: dict, res: dict):
        self.s, self.res, self.itf = snap, res, {q["id"]: q for q in proto_interfaces(res["dims"])} if res.get("design") == "prototype" else {}
        self.fast = res["dims"].get("detail") == "FAST"

    def geom(self, inst):
        r = self.s["inst"].get(inst)
        return self.s["geom"].get(r["path"]) if r and not r["suppressed"] else None

    def zrange(self, inst):
        """零件包围盒在总装 Z 向的范围（零件轴线与 Z 平行）。"""
        g, r = self.geom(inst), self.s["inst"].get(inst)
        if not g or not g["box"] or not r["matrix"]:
            return None
        a = [_to_asm(r["matrix"], [0, g["box"][k], 0])[2] for k in (1, 4)]
        return min(a), max(a)

    def axis_cyl(self, inst):
        g = self.geom(inst)
        return [c for c in (g["cyl"] if g else []) if math.hypot(c["o"][0], c["o"][2]) < 1e-3]

    def ring(self, inst, dia, pcd, tol_pcd=1.5):
        """离轴圆孔：直径 dia、分布圆在 pcd 附近的全部孔，返回总装坐标的圆心、角度、Z 范围。"""
        g, r = self.geom(inst), self.s["inst"].get(inst)
        if not g or not r["matrix"]:
            return None
        out = []
        for c in g["cyl"]:
            rho = math.hypot(c["o"][0], c["o"][2])
            if abs(2 * c["r"] - dia) > 0.02 or abs(2 * rho - pcd) > 2 * tol_pcd:
                continue
            p0, p1 = _to_asm(r["matrix"], [c["o"][0], c["y0"], c["o"][2]]), _to_asm(r["matrix"], [c["o"][0], c["y1"], c["o"][2]])
            z = sorted((p0[2], p1[2]))
            hit = next((h for h in out if math.hypot(h["x"] - p0[0], h["y"] - p0[1]) < 1e-3), None)
            if hit:
                hit["z"] = [min(hit["z"][0], z[0]), max(hit["z"][1], z[1])]
            else:
                out.append({"x": p0[0], "y": p0[1], "z": z, "rho": math.hypot(p0[0], p0[1]), "ang": math.degrees(math.atan2(p0[1], p0[0])) % 360, "tilt": abs(p1[0] - p0[0]) + abs(p1[1] - p0[1])})
        return sorted(out, key=lambda h: h["ang"])

    def threads(self, inst, d):
        g = self.geom(inst)
        return [t for t in (g["threads"] if g else []) if t["d"] is not None and abs(t["d"] - d) < 0.02]

    def measure(self, m: dict):
        """按参考表的 method 量一个值；量不到返回 None。"""
        k = m["kind"]
        if k == "dia":
            v = [2 * c["r"] for c in self.axis_cyl(m["part"])]
            if not v:
                return None
            return max(v) if m["pick"] == "max" else min(v) if m["pick"] == "min" else min(v, key=lambda x: abs(x - m["target"]))
        if k == "span":
            z = [q for q in (self.zrange(i) for i in self.s["inst"]) if q]
            return max(q[1] for q in z) - min(q[0] for q in z) if z else None
        if k == "faces":
            a, b = self.zrange(m["hi"][0]), self.zrange(m["lo"][0])
            pick = lambda q, e: q[0] if e == "min" else q[1]  # noqa: E731
            return pick(a, m["hi"][1]) - pick(b, m["lo"][1]) if a and b else None
        if k == "face_z":
            a = self.zrange(m["part"])
            return None if a is None else a[1] if m["end"] == "max" else a[0]
        if k in ("key_width", "key_height"):
            g = self.geom(m["part"])
            bore = [c["r"] for c in self.axis_cyl(m["part"])]
            if not g or not bore:
                return None
            r = min(bore)
            sides = [q for q in g["side"] if abs(abs(q["n"][0]) - 1) < 1e-6 and max(abs(v) for v in (q["box"][2], q["box"][5])) > r - 0.5
                     and min(abs(q["box"][2]), abs(q["box"][5])) < r + 0.5 and abs(q["box"][0]) < r and q["box"][4] - q["box"][1] > 5]
            top = [q for q in g["side"] if abs(abs(q["n"][2]) - 1) < 1e-6 and r < abs(q["box"][2]) < 1.6 * r and q["box"][4] - q["box"][1] > 5]
            if k == "key_width":
                xs = [q["box"][0] for q in sides]
                return max(xs) - min(xs) if len(xs) >= 2 else None
            return r + max(abs(q["box"][2]) for q in top) if top else None
        if k == "holes":
            q = self.itf[m["group"]]
            t, c = q["tap"], q["clear"]
            src = (c["part"], c["dia"]) if c else (t["part"], t["drill"])
            ring = self.ring(src[0], src[1], q["pcd"])
            if not ring:
                return None
            get = m["get"]
            if get == "count":
                return len(ring)
            if get == "pcd":
                return 2 * sum(h["rho"] for h in ring) / len(ring)
            if get == "dia":
                return src[1]
            th = self.threads(t["part"], q["size"]) if t else []
            if get in ("label", "label_host"):
                holes = self.ring(t["part"], t["drill"], q["pcd"]) or []
                return f"{len(holes)}×M{q['size']:g}" if len(th) >= len(holes) else f"{len(holes)}×光孔Φ{t['drill']:g}"
            if get == "thread":
                return f"M{q['size']:g}" if len(th) >= len(ring) else f"光孔Φ{t['drill']:g}"
            if get == "thread_depth":
                return th[0]["depth"] if th else None
        if k == "mass":
            v = [self.geom(i)["mass_kg"] for i in self.s["inst"] if self.geom(i)]
            return sum(v) if v and all(x is not None for x in v) else None
        if k in ("roller_z", "roller_pcd"):
            g, z = self.geom(m["part"]), self.zrange(m["part"])
            if not z:
                return None
            if k == "roller_z":
                a = self.zrange(m["from"][0])
                return a[1] - (z[0] + z[1]) / 2 if a else None
            b = g["box"]                                     # 滚子组最外缘减去滚子自身的径向尺寸 = 节圆
            return max(b[3] - b[0], b[5] - b[2]) - (b[4] - b[1]) if g["bodies"] > 1 else None
        return None


def compare_reference(gauge: Gauge, ref: dict) -> list[dict]:
    rows = []
    for r in ref["rows"]:
        row = {k: r[k] for k in ("id", "interface", "target", "unit", "source", "where", "basis", "drawing_tol", "note")}
        row["check_tol"], row["measured"], row["deviation"] = r["check_tol"], None, None
        k = r.get("method") or {}
        row["feature"] = "、".join(str(v) for v in (k.get("part"), k.get("group"), *(q[0] for q in (k.get("hi"), k.get("lo")) if q)) if v) or "整机"
        if r["target"] is None or r["basis"] == "unknown":
            row["status"] = "待确认"
        elif not r.get("method"):
            row["status"] = "不适用实测"
        else:
            if gauge.fast and (r["method"].get("get") in ("label", "label_host", "thread", "thread_depth") or r["method"]["kind"] == "roller_pcd"):
                row.update(status="FAST 不建该细节", note="在 STANDARD 或 DETAIL 里核对")
                rows.append(row)
                continue
            v = gauge.measure(dict(r["method"], target=r["target"]))
            row["measured"] = round(v, 4) if isinstance(v, float) else v
            if v is None:
                row["status"] = "UNVERIFIED"
            elif isinstance(r["target"], str):
                row["status"] = "PASS" if v == r["target"] else "FAIL"
            else:
                row["deviation"] = round(v - r["target"], 4)
                row["status"] = "PASS" if abs(v - r["target"]) <= r["check_tol"] + 1e-9 else "FAIL"
            if r["basis"] == "catalog_leader":               # 引线没核对的只对照，不算独立验收
                row["status"] = {"PASS": "一致（引线待核对）", "FAIL": "不一致（引线待核对）"}.get(row["status"], row["status"])
        rows.append(row)
    return rows


# ================= 判定 =================
def _chk(cid, name, bad, **kw):
    """bad：None = 没数据（未验证）；空 = 通过；非空 = 失败。"""
    return {"id": cid, "name": name, "status": "UNVERIFIED" if bad is None else "FAIL" if bad else "PASS", "problems": bad or [], **kw}


def _match_rings(a, b):
    """两圈孔一一对应（最近邻且不重复），返回最大偏差、平均相位差。规则阵列转一个节距的等价位置自然会配上。"""
    left, rows = list(b), []
    for h in a:
        if not left:
            break
        n = min(left, key=lambda q: math.hypot(q["x"] - h["x"], q["y"] - h["y"]))
        left.remove(n)
        rows.append((math.hypot(n["x"] - h["x"], n["y"] - h["y"]), (n["ang"] - h["ang"] + 180) % 360 - 180))
    return max((r[0] for r in rows), default=None), sum(r[1] for r in rows) / len(rows) if rows else None


def proto_judge(res: dict, layout: list[dict], snap: dict, inter: dict | None, dof: dict | None, ref: dict | None, parts: list[dict]) -> dict:
    D, by = res["dims"], {q["inst"]: q for q in layout}
    G, out = Gauge(snap, res), []
    pinfo = {p["id"]: p for p in parts}
    fast = D.get("detail") == "FAST"
    # 1 BOM 对账：以实际装配树为准
    bad = [f"漏件 {i}" for i in by if i not in snap["inst"]] + [f"多余件 {e['name']}" for e in snap["extra"]]
    bad += [f"{i} 被压缩" for i, r in snap["inst"].items() if r["suppressed"]]
    want: dict = {}
    for q in layout:
        want[q["part"]] = want.get(q["part"], 0) + 1
    rows = []
    for pid, n in want.items():
        got = [i for i, r in snap["inst"].items() if by[i]["part"] == pid and not r["suppressed"]]
        files = {snap["inst"][i]["path"] for i in got}
        rows.append({"part_id": pid, "expect": n, "got": len(got), "files": len(files)})
        if len(files) > 1:
            bad.append(f"{pid} 的实例引用了 {len(files)} 个不同文件")
    unused = [p["id"] for p in parts if p["id"] not in want]
    out.append(_chk("BOM", "装配树与 BOM 对账", bad, rows=rows, unused_parts=unused, instances=len(snap["inst"])))
    # 2 零件实体
    bad = []
    for i, r in snap["inst"].items():
        g = None if r["suppressed"] else snap["geom"].get(r["path"])
        if g is None:
            if not r["suppressed"]:
                bad.append(f"{i} 没有解析，读不到几何")
            continue
        exp = (pinfo.get(by[i]["part"]) or {}).get("expect") or {}
        if not g["bodies"] or not g["volume_mm3"] or g["volume_mm3"] <= 0:
            bad.append(f"{i} 没有有效实体")
        elif exp.get("bodies") and g["bodies"] != exp["bodies"]:
            bad.append(f"{i} 实体数 {g['bodies']}，应为 {exp['bodies']}")
        bad += [f"{i} 特征错误 {e['feature']}({e['code']})" for e in g["errors"]]
    out.append(_chk("SOLID", "零件实体与特征", sorted(set(bad))))
    # 3 位姿与朝向
    bad, worst = [], 0.0
    for i, r in snap["inst"].items():
        if not r["matrix"]:
            bad.append(f"{i} 读不到位姿")
            continue
        w = layout_matrix(by[i])
        dp, dr = matrix_deviation(r["matrix"], w)
        worst = max(worst, dp)
        if sum(r["matrix"][3 + k] * w[3 + k] for k in range(3)) < 0:
            bad.append(f"{i} 装反了（零件轴向与设计相反）")
        elif dp > FEATURE_TOL or dr > 1e-3:
            z = r["matrix"][11] / MM - w[11] / MM
            bad.append(f"{i} 位置偏 {dp:.3f} mm（轴向 {z:+.3f}），姿态偏 {math.degrees(min(dr, 1)):.2f}°")
    out.append(_chk("POSE", "位置和朝向", bad, max_error_mm=round(worst, 5), tolerance_mm=FEATURE_TOL))
    # 4 配合
    have = {m["name"] for m in snap["mates"]}
    need = [mate_name(q["inst"], t["label"]) for q in layout for t in q["mates"]]
    fixed = [i for i, r in snap["inst"].items() if r["fixed"]]
    unread = [m["name"] for m in snap["mates"] if m["error"] is None]
    bad = [f"缺配合 {n}" for n in need if n not in have] + [f"配合 {m['name']} 报错 {m['error']}" for m in snap["mates"] if m["error"]]
    bad += [f"{i} 被固定了（应由配合定位）" for i in fixed if not by[i]["fixed"]] + [f"{i} 应固定却是浮动" for i, q in by.items() if q["fixed"] and i in snap["inst"] and i not in fixed]
    out.append(_chk("MATE", "配合：全部存在、无错误、只固定基准件", bad if bad or not unread else None, mates=len(snap["mates"]), expected=len(need), fixed=fixed,
                    unread=unread[:10]))
    # 5 自由度
    out.append(dof if dof else {"id": "DOF", "name": "自由度（扰动测试）", "status": "UNVERIFIED", "problems": [], "note": "这次没有做扰动测试"})
    # 6/7 孔组与螺钉
    hrows, srows, hbad, sbad = [], [], [], []
    for q in (G.itf.values() if G.itf else res.get("interfaces", [])):
        c, t, s = q["clear"], q["tap"], q["screw"]
        present = [x["part"] for x in (c, t) if x and x["part"] in snap["inst"]]
        if len(present) < sum(1 for x in (c, t) if x):
            if any(p in by for p in ((c or {}).get("part"), (t or {}).get("part"))) and s and all(x["part"] in by for x in (c, t) if x):
                hbad.append(f"{q['id']}：相关零件不在装配里")
            continue
        A = G.ring(c["part"], c["dia"], q["pcd"]) if c else None
        B = G.ring(t["part"], t["drill"], q["pcd"]) if t else None
        for ring, x, kind in ((A, c, "通孔"), (B, t, "底孔")):
            if x is None:
                continue
            row = {"group": q["id"], "part": x["part"], "kind": kind, "count": len(ring or []), "expect_count": q["count"], "size": q["size"] and f"M{q['size']:g}"}
            if ring:
                row.update(pcd=round(2 * sum(h["rho"] for h in ring) / len(ring), 4), expect_pcd=q["pcd"], tilt=round(max(h["tilt"] for h in ring), 5),
                           first_angle=round(min(h["ang"] for h in ring), 3), z=[round(v, 3) for v in ring[0]["z"]])
            hrows.append(row)
            if len(ring or []) != q["count"]:
                hbad.append(f"{q['id']}：{x['part']} 上找到 {len(ring or [])} 个{kind}，应为 {q['count']}")
            elif abs(row["pcd"] - q["pcd"]) > FEATURE_TOL:
                hbad.append(f"{q['id']}：{x['part']} 分布圆 {row['pcd']}，应为 {q['pcd']}")
        if t and not fast:
            th = G.threads(t["part"], q["size"])
            hrows[-1].update(threads=len(th), thread_depth=th[0]["depth"] if th else None, pitch=q["pitch"], hand=q["hand"])
            if len(th) < q["count"]:
                sbad.append(f"{q['id']}：{t['part']} 只有 {len(th)} 处 M{q['size']:g} 螺纹定义，应为 {q['count']}（光孔）")
            elif not t.get("through") and abs(th[0]["depth"] - t["thread_depth"]) > 0.05:
                sbad.append(f"{q['id']}：有效牙深 {th[0]['depth']}，应为 {t['thread_depth']}")
        if A and B:
            dev, ph = _match_rings(A, B)
            hrows.append({"group": q["id"], "kind": "配对", "max_offset": round(dev, 4), "phase_deg": round(ph, 4), "tolerance": FEATURE_TOL})
            if dev > FEATURE_TOL:
                hbad.append(f"{q['id']}：{c['part']} 与 {t['part']} 的孔错位 {dev:.3f} mm，相位差约 {ph:+.2f}°")
        if not (s and B):
            continue
        S = _scr(q["size"])
        for i in [i for i in by if by[i]["part"] == s["part"]]:
            r, g = snap["inst"].get(i), G.geom(i)
            if not r or not g or not r["matrix"]:
                sbad.append(f"{i} 缺失或被压缩")
                continue
            seat, tip = _to_asm(r["matrix"], [0, 0, 0]), _to_asm(r["matrix"], [0, g["box"][1], 0])
            h = min(B, key=lambda b_: math.hypot(b_["x"] - seat[0], b_["y"] - seat[1]))
            off = math.hypot(h["x"] - seat[0], h["y"] - seat[1])
            face, end = (h["z"][0], h["z"][1]) if t["dir"] > 0 else (h["z"][1], h["z"][0])
            depth_in, bottom = (tip[2] - face) * t["dir"], (end - tip[2]) * t["dir"]
            td = t["thread_depth"]
            th = G.threads(t["part"], q["size"])
            td = th[0]["depth"] if th and not t.get("through") else td
            row = {"screw": i, "offset": round(off, 4), "engagement": round(min(depth_in, td), 3), "bottom_margin": round(bottom, 3), "length": round(-g["box"][1], 3)}
            srows.append(row)
            if off > FEATURE_TOL:
                sbad.append(f"{i} 与螺纹孔不同轴，偏 {off:.3f} mm")
            if depth_in < 1.0 * S["d"]:
                sbad.append(f"{i} 旋入长度只有 {depth_in:.2f} mm（应 ≥ {S['d']:g}）")
            if bottom < S["P"] - 1e-6:
                sbad.append(f"{i} 顶到孔底：余量 {bottom:.2f} mm（应 ≥ 1 个螺距 {S['P']:g}）")
            elif depth_in > td + 1e-6:
                sbad.append(f"{i} 超出有效牙深 {depth_in - td:.2f} mm")
        if c and c["dia"] - S["d"] < 0.1:
            sbad.append(f"{q['id']}：通孔 {c['dia']} 过不了 M{S['d']:g} 光杆")
        if c and c["cbore"] and c["cbore"][0] - S["dk"] < 0.1:
            sbad.append(f"{q['id']}：沉孔 {c['cbore'][0]} 放不下螺钉头 {S['dk']}")
    out.append(_chk("HOLES", "孔组：数量、分布圆、配对相位", hbad, rows=hrows))
    out.append(_chk("SCREWS", "螺纹与螺钉：螺纹定义、旋入长度、孔底余量", sbad, rows=srows,
                    note="FAST 不画螺纹，只核对底孔" if fast else "整机螺纹是可查询的装饰定义；实体牙见 DETAIL 和夹具 1"))
    # 8 轴向链：从真实端面量
    if res.get("design") == "prototype":
        out += _axial_checks(G, res, by, fast)
        k = harmonic_kinematics(D["zf"], D["zc"])
        out.append({"id": "RATIO", "name": "理想传动公式", "status": "INFO", "problems": [], **k})
    # 9 干涉
    if inter is None or not inter.get("checked"):
        out.append({"id": "INTERFERENCE", "name": "干涉检测", "status": "UNVERIFIED", "problems": [], "note": (inter or {}).get("reason", "没有执行")})
    else:
        bad = [f"{' × '.join(p['pair'])}：{p['volume_mm3']} mm³，{p['why']}" for p in inter["pairs"] if p["class"] in ("意外", "未判定")]
        out.append(_chk("INTERFERENCE", "干涉检测（逐实例对归因）", bad, pairs=inter["pairs"], options=inter["options"], scope=inter["scope"]))
    refrows = compare_reference(G, ref) if ref else []
    if refrows:
        fail = [f"{r['id']} {r['interface']}：实测 {r['measured']}，目标 {r['target']}" for r in refrows if r["status"] == "FAIL"]
        unv = [r["id"] for r in refrows if r["status"] == "UNVERIFIED"]
        out.append(_chk("REFERENCE", "公开样本尺寸对照", fail if fail or not unv else None, unverified=unv,
                        passed=sum(r["status"] == "PASS" for r in refrows), total=len(refrows)))
    bad = [c["id"] for c in out if c["status"] == "FAIL"]
    unv = [c["id"] for c in out if c["status"] == "UNVERIFIED"]
    return {"verdict": "FAIL" if bad else "PARTIAL" if unv else "PASS", "failed": bad, "unverified": unv, "checks": out, "reference": refrows}


def _tooth_zone(G: Gauge, inst):
    """齿带的真实轴向范围：由齿侧平面的边界得到。"""
    g, r = G.geom(inst), G.s["inst"].get(inst)
    if not g or not r["matrix"]:
        return None
    ys = [(q["box"][1], q["box"][4]) for q in g["side"]]
    if len(ys) < 40:                                         # FAST 没有齿
        return None
    z = [_to_asm(r["matrix"], [0, y, 0])[2] for y in (min(a for a, _ in ys), max(b for _, b in ys))]
    return min(z), max(z)


def _axial_checks(G: Gauge, res: dict, by: dict, fast: bool) -> list[dict]:
    D, Z = res["dims"], res["dims"]["Z"]
    want = {"HS": (Z["cs_mate"], Z["case_top"]), "CS": (Z["in"], Z["cs_top"]), "OF": (Z["fs"] - D["boss_h"], Z["out"]), "FS": (Z["fs_end"], Z["fs"]),
            "FB": (Z["fb0"], Z["fb1"]), "CAM": (Z["cam_in"], Z["cam_out"]), "OLD": (Z["old_in"], Z["old_out"]), "HUB": (Z["wg_end"], Z["wg_top"]),
            "SL": (Z["seal"], Z["seal"] + D["seal_width"]), "CIR": (Z["clip"], Z["clip"] + D["clip"]["t"])}
    rows, bad = [], []
    for i, w in want.items():
        if i not in by:
            continue
        m = G.zrange(i)
        rows.append({"part": i, "z_min": None if m is None else round(m[0], 3), "z_max": None if m is None else round(m[1], 3), "expect": [round(v, 3) for v in w]})
        if m is None:
            bad.append(f"{i} 量不到轴向范围")
        elif max(abs(m[0] - w[0]), abs(m[1] - w[1])) > FEATURE_TOL:
            bad.append(f"{i} 轴向范围 {m[0]:.2f}~{m[1]:.2f}，应为 {w[0]:.2f}~{w[1]:.2f}")
    out = [_chk("AXIAL", "轴向尺寸链（真实端面）", bad, rows=rows)]
    if not {"FS", "CS", "FB"} <= set(by):
        return out
    f, c, b = _tooth_zone(G, "FS"), _tooth_zone(G, "CS"), G.zrange("FB")
    src = "齿侧面实测"
    if fast and (f is None or c is None) and G.zrange("FS") and G.zrange("CS"):
        z0 = G.zrange("FS")[0]
        f, c, src = (z0, z0 + D["b"]), (G.zrange("CS")[0] + 2.0, G.zrange("CS")[1] - D["cs_spigot"]), "FAST 没有齿面，由端面位置推算"
    if not f or not c or not b:
        out.append(_chk("MESH", "齿带与柔性轴承的轴向对应", None))
        return out
    over = min(f[1], c[1]) - max(f[0], c[0])
    bad = []
    if over < 0.9 * (f[1] - f[0]):
        bad.append(f"柔轮与刚轮齿带只重叠 {over:.2f} mm，不到齿宽的 90%")
    mid = (b[0] + b[1]) / 2 - (f[0] + f[1]) / 2
    if b[0] < f[0] - 0.01 or b[1] > f[1] + 0.01 or abs(mid) > 0.1:
        bad.append(f"柔性轴承中面偏离齿带中面 {mid:+.2f} mm，轴承 {b[0]:.2f}~{b[1]:.2f}，齿带 {f[0]:.2f}~{f[1]:.2f}")
    out.append(_chk("MESH", "齿带与柔性轴承的轴向对应", bad, flexspline=[round(v, 3) for v in f], circular_spline=[round(v, 3) for v in c],
                    flex_bearing=[round(v, 3) for v in b], overlap=round(over, 3), source=src))
    return out


# ================= 干涉：逐实例对 =================
@session_method
@timed("干涉检测")
def proto_interference(self, asm, names: dict, allowed: list[dict], config: str = "STATIC", simulate_error: bool = False) -> dict:
    """原生干涉检测。每一对都写明体积、位置、分类和原因；只放行 allowed 里登记的“实例对 + 区域 + 体积”。检测出错返回 checked=False。"""
    inst_of = {n: i for i, n in names.items()}
    try:
        mgr = asm.InterferenceDetectionManager
    except Exception as e:  # noqa: BLE001
        return {"checked": False, "reason": f"没有干涉检测接口：{err_text(e)[:120]}"}
    if mgr is None:
        return {"checked": False, "reason": "没有干涉检测接口"}
    opts = {"TreatCoincidenceAsInterference": False, "TreatSubAssembliesAsComponents": False, "IncludeMultibodyPartInterferences": False,
            "IgnoreHiddenBodies": False, "ShowIgnoredInterferences": True}
    old, real = {}, {}
    for k, v in opts.items():
        try:
            old[k] = getattr(mgr, k)
        except Exception:
            pass
        try:
            setattr(mgr, k, v)
            real[k] = v
        except Exception:
            real[k] = "设置失败"
    unresolved = [str(getattr(c, "Name2", "?")) for c in (try_call(asm, "GetComponents", False) or ()) if try_call(c, "GetSuppression2") in (0, 1, 4)]
    rules = {frozenset(a["pair"]): a for a in allowed if config in a["configs"]}
    try:
        if simulate_error:
            raise RuntimeError("模拟：检测接口异常")
        found = call(mgr, "GetInterferences")
        count = try_call(mgr, "GetInterferenceCount")
        if found is None and count not in (0, None):
            raise RuntimeError(f"计数为 {count}，但没有返回干涉列表")
        pairs = []
        for it in found or ():
            comps = [str(getattr(c, "Name2", "?")) for c in (getattr(it, "Components", None) or ())]
            insts = [inst_of.get(n, n) for n in comps]
            try:
                vol = float(it.Volume) / MM ** 3
            except Exception:
                vol = None
            box = None
            body = try_call(it, "GetInterferenceBody")
            if body is not None:
                bb = floats(try_call(body, "GetBodyBox"))
                box = [round(v / MM, 3) for v in bb] if bb else None
            row = {"pair": insts, "volume_mm3": None if vol is None else round(vol, 4), "box": box}
            r = rules.get(frozenset(insts))
            if vol is None:
                row.update({"class": "未判定", "why": "读不到体积"})
            elif r:
                hi, x, y, rr = r["volume_mm3"] * (1 + r["tol"]), *r["center"], r["radius"] + 0.05
                zone = None if box is None else (abs(box[0] - x) <= rr and abs(box[3] - x) <= rr and abs(box[1] - y) <= rr and abs(box[4] - y) <= rr
                                                 and box[2] >= r["z"][0] - 0.05 and box[5] <= r["z"][1] + 0.05)
                if vol > hi:
                    row.update({"class": "意外", "why": f"超过螺纹简化画法的理论重叠 {r['volume_mm3']} mm³"})
                elif zone is False:
                    row.update({"class": "意外", "why": "重叠位置不在登记的螺纹区域"})
                else:
                    row.update({"class": "预期", "why": r["reason"], "region": "已核对" if zone else "接口没给位置，只核对了实例对和体积"})
            elif vol < 0.01:
                row.update({"class": "数值接触", "why": "小于 0.01 mm³，按贴合面的数值误差记录"})
            else:
                row.update({"class": "意外", "why": "没有登记的刚性重叠"})
            pairs.append(row)
        return {"checked": True, "pairs": pairs, "options": real, "scope": {"config": config, "unresolved": unresolved, "static_only": True}} if not unresolved or \
            config == "FAULT" else {"checked": False, "reason": f"有未解析或被压缩的零部件：{unresolved[:5]}", "pairs": pairs}
    except Exception as e:  # noqa: BLE001
        return {"checked": False, "reason": f"干涉检测失败：{err_text(e)[:200]}"}
    finally:
        try_call(mgr, "Done")
        for k, v in old.items():
            try:
                setattr(mgr, k, v)
            except Exception:
                pass


CLEAR_PAIRS = (("FS", "HS", 0.10, "柔轮长轴处与壳体内腔"), ("S1#1", "HUB", 0.50, "杯底螺钉头与波发生器端面"), ("FS", "HUB", 0.30, "柔轮内壁与输入轮毂"), ("FS", "CIR", 0.30, "柔轮内壁与挡圈"))


@session_method
@timed("最小间隙")
def proto_clearance(self, asm, names: dict, probe: float = 3.0) -> dict:
    """原生间隙检查，与干涉分开。逐对测；这一对没有出现在结果里 = 间隙大于 probe。接口不可用时返回未验证。"""
    rows, bad = [], []
    try:
        if asm.ClearanceVerificationManager is None:
            raise RuntimeError("没有间隙检查接口")
        for a, b, lim, why in CLEAR_PAIRS:
            if a not in names or b not in names:
                continue
            got = self.clearance_values(asm, names[a], names[b], probe)
            v = round(min(got), 4) if got else None
            rows.append({"pair": [a, b], "where": why, "min_mm": v, "limit_mm": lim, "note": "" if got else f"大于 {probe} mm"})
            if v is not None and v < lim:
                bad.append(f"{a} × {b}（{why}）最小间隙 {v} mm，应不小于 {lim} mm")
    except Exception as e:  # noqa: BLE001
        return _chk("CLEARANCE", "关键最小间隙", None, rows=rows, note=f"间隙检查没跑成：{err_text(e)[:160]}")
    return _chk("CLEARANCE", "关键最小间隙", bad, rows=rows, note="和设计校核里的计算值互相独立")


# ================= 自由度：扰动、重新求解、读回 =================
TWIST = ("X 移动", "Y 移动", "Z 移动", "绕 X 转", "绕 Y 转", "绕 Z 转")


def nudged(m: list, k: int, mm: float = 0.5, deg: float = 1.0) -> list:
    """位姿沿总装坐标轴平移，或绕过零件原点的坐标轴转一点。"""
    m = list(m[:12]) + [1.0, 0.0, 0.0, 0.0]
    if k < 3:
        m[9 + k] += mm * MM
        return m
    R = rotation_rows({"axis": "XYZ"[k - 3], "deg": deg})
    rot = [sum(m[3 * i + q] * R[3 * q + j] for q in range(3)) for i in range(3) for j in range(3)]
    return rot + m[9:]


def relative_pose(m: list, ref: list) -> list:
    """m 相对 ref 的位姿（行向量约定，p总 = p件·R + t）。"""
    R, T = m[:9], [m[9 + k] - ref[9 + k] for k in range(3)]
    rot = [sum(R[3 * i + k] * ref[3 * j + k] for k in range(3)) for i in range(3) for j in range(3)]
    return rot + [sum(T[k] * ref[3 * j + k] for k in range(3)) for j in range(3)] + [1.0, 0.0, 0.0, 0.0]


@session_method
@timed("自由度扰动")
def proto_dof(self, asm, names: dict, layout: list[dict], expected: list[dict], motion: bool = False, only=None) -> dict:
    """每种零件取一个实例，六个方向各推一下，重新求解后读回：回到原位 = 被约束，留在新位置 = 自由。
    运动配置里，同组零件按“相对组内主件”判断有没有松动，再把整组一起绕主轴转一点，转得动且不散开才算有一个转动自由度。
    只在测试副本上调用（调用方负责不保存）。"""
    by = {q["inst"]: q for q in layout}
    exp = {p: (g["motion" if motion else "static"], g["group"]) for g in expected for p in g["parts"]}
    rows, bad, seen, unknown, conflict, spun = [], [], set(), [], [], {}
    for q in layout:
        if q["part"] in seen or (only and q["inst"] not in only):
            continue
        seen.add(q["part"])
        try:
            c = self._component(asm, names[q["inst"]])
        except (SwError, KeyError):
            continue
        n, group = exp.get(q["part"], (0, "?"))
        fixed = try_call(c, "IsFixed")
        if fixed:
            rows.append({"inst": q["inst"], "group": group, "fixed": True, "free": []})
            continue
        members = [o["inst"] for o in layout if exp.get(o["part"], (0, ""))[1] == group and o["inst"] in names] if n else [q["inst"]]
        base = {i: self.component_matrix(self._component(asm, names[i])) for i in dict.fromkeys([q["inst"], *members, *(o["inst"] for o in layout if o["part"] in ("OF", "HUB"))])
                if i in names}
        lead = members[0] if n and members[0] != q["inst"] else None
        free, moved_ok = [], False

        def restore():
            for i, m in base.items():
                self.set_component_matrix(self._component(asm, names[i]), m)
            self.rebuild(asm)
        for k in range(6):
            if n and k == 5:
                continue                                     # 绕主轴的转动按整组测
            self.set_component_matrix(c, nudged(base[q["inst"]], k))
            self.rebuild(asm)
            now, was = self.component_matrix(c), base[q["inst"]]
            if now and lead:
                now, was = relative_pose(now, self.component_matrix(self._component(asm, names[lead]))), relative_pose(was, base[lead])
            dp, dr = matrix_deviation(now, was) if now else (None, None)
            if dp is None:
                unknown.append(q["inst"])
                break
            if dp > 0.1 or dr > 2e-3:
                free.append(TWIST[k])
            restore()
        if n:
            if group not in spun:
                goal = {i: nudged(base[i], 5) for i in members}   # 组内零件原点都在主轴上或随组一起转
                for i in members:
                    m = goal[i]
                    x, y = base[i][9], base[i][10]
                    ca, sa = math.cos(math.radians(1.0)), math.sin(math.radians(1.0))
                    m[9], m[10] = x * ca - y * sa, x * sa + y * ca
                    self.set_component_matrix(self._component(asm, names[i]), m)
                self.rebuild(asm)
                spun[group] = [i for i in members if matrix_deviation(self.component_matrix(self._component(asm, names[i])), goal[i])[1] > 2e-3]
                restore()
            if q["inst"] not in spun[group]:
                free.append("绕 Z 转")
        back = self.component_matrix(c)
        moved_ok = back is not None and matrix_deviation(back, base[q["inst"]])[0] < FEATURE_TOL
        want = ["绕 Z 转"] if n else []
        rows.append({"inst": q["inst"], "group": group, "free": free, "expect": want, "status_api": try_call(c, "GetConstrainedStatus"), "restored": moved_ok})
        if free != want:
            extra, lost = [f for f in free if f not in want], [f for f in want if f not in free]
            if extra and not motion and rows[-1]["status_api"] == 3:   # 接口说完全定义，扰动却没弹回：可能只是没触发重新求解
                conflict.append(q["inst"])
                continue
            bad.append(f"{q['inst']}（{group}组）" + (f"多出自由度：{'、'.join(extra)}" if extra else "") + (f"应能{'、'.join(lost)}却被锁住" if lost else ""))
    covered = sorted(seen)
    return _chk("DOF", "自由度（扰动测试）", bad if bad else None if unknown or conflict or not rows else [], rows=rows, conflict=conflict, config="MOTION" if motion else "STATIC",
                coverage=f"每种零件测 1 个实例、6 个方向：{'、'.join(covered)}；同种螺钉的其余实例没有逐个测", unreadable=unknown)


@session_method
def proto_set_motion(self, asm, layout: list[dict], on: bool) -> list:
    """on=True：压缩“锁_”配合，输入组和输出组可以转；False：恢复静态锁定。返回没找到的配合。"""
    miss, have = [], {fname(f): f for f in mate_features(asm)}
    for q in layout:
        for t in q["mates"]:
            if t.get("lockable"):
                f = have.get(mate_name(q["inst"], t["label"]))
                if f is None or not try_call(f, "SetSuppression2", 0 if on else 1, 1, empty()):
                    miss.append(mate_name(q["inst"], t["label"]))
    self.rebuild(asm)
    return miss


MOTION_CONFIG = "MOTION"


def _active_config(asm) -> str:
    return str(asm.ConfigurationManager.ActiveConfiguration.Name)


def _config_locks(asm, layout) -> dict:
    """当前配置里每个可锁定配合是不是被压缩：{配合名: True/False/None}。"""
    have, out = {fname(f): f for f in mate_features(asm)}, {}
    for q in layout:
        for t in q["mates"]:
            if t.get("lockable"):
                n = mate_name(q["inst"], t["label"])
                v = try_call(have.get(n), "IsSuppressed2", 1, empty()) if n in have else None
                out[n] = bool(v[0]) if isinstance(v, (list, tuple)) and v else v if isinstance(v, bool) else None
    return out


@session_method
def proto_motion_config(self, asm, layout: list[dict]) -> dict:
    """默认配置 = 静态锁定；另加一个 MOTION 配置，只压缩两个“锁_”配合。随装配体一起存盘。"""
    cur = _active_config(asm)
    names = [str(n) for n in (try_call(asm, "GetConfigurationNames") or ())]
    if MOTION_CONFIG not in names:
        if try_call(asm, "AddConfiguration3", MOTION_CONFIG, "输入组、输出组可绕主轴转", "", 0) is None:
            return {"ok": False, "why": "MOTION 配置没建成"}
    try:
        if not try_call(asm, "ShowConfiguration2", MOTION_CONFIG):
            return {"ok": False, "why": "切不到 MOTION 配置"}
        miss = self.proto_set_motion(asm, layout, True)
    finally:
        try_call(asm, "ShowConfiguration2", cur)
    locks = _config_locks(asm, layout)
    bad = [n for n, v in locks.items() if v is not False]
    return {"ok": not miss and not bad, "static_config": cur, "motion_config": MOTION_CONFIG, "missing": miss, "leaked_to_static": bad}


# ================= 存盘、关闭、重开 =================
@session_method
def close_job_docs(self, paths) -> list:
    """只关闭本任务生成的文件（按路径找），不动用户自己打开的文档。先关装配体再关零件。"""
    closed = []
    for p in sorted(paths, key=lambda x: 0 if str(x).upper().endswith("SLDASM") else 1):
        d = try_call(self.app, "GetOpenDocumentByName", str(p))
        if d is not None:
            t = call(d, "GetTitle")
            try_call(self.app, "CloseDoc", t)
            self.parts.pop(t, None)
            closed.append(str(p))
    return closed


@session_method
def reopen_assembly(self, path: Path, part_paths) -> tuple:
    """关闭后从磁盘重新打开并解析全部零部件。返回 (装配体, 信息)。"""
    info: dict = {"closed": len(self.close_job_docs([path, *part_paths]))}
    if try_call(self.app, "GetOpenDocumentByName", str(path)) is not None:
        raise SwError("装配体没能关闭，不能算重开验证", "VALIDATION_FAILED", "关闭 SolidWorks 里的对话框后重试")
    err, warn = byref_int(), byref_int()
    asm = try_call(self.app, "OpenDoc6", str(path), SW_DOC_ASM, SW_SAVE_SILENT, "", err, warn)
    if asm is None:
        raise SwError(f"重新打开失败：错误码 {getattr(err, 'value', None)}", "OPEN_FAILED", "检查零件文件是否还在原位置")
    info.update(open_error=getattr(err, "value", None), open_warning=getattr(warn, "value", None))
    self.activate(asm)
    try_call(asm, "ResolveAllLightWeightComponents", False)
    info["force_rebuild"] = bool(try_call(asm, "ForceRebuild3", False))
    info["whats_wrong"] = try_call(asm.Extension, "GetWhatsWrongCount")
    return asm, info


# ================= 出图 =================
@session_method
@timed("出图")
def proto_views(self, asm, folder: Path, res: dict | None) -> list[dict]:
    """端视、等轴测、长短轴剖面、齿带横截面、爆炸图。做不出来的写明原因，不会放占位图。"""
    out, ctx = [], self.ctx_for(asm)
    folder.mkdir(parents=True, exist_ok=True)

    def shot(name, view, note=""):
        try:
            data, fmt, _p = self._snap(asm, ctx, view, 1600, 1200)
            f = folder / f"{name}.{'jpg' if fmt == 'jpeg' else fmt}"
            f.write_bytes(data)
            out.append({"view": name, "file": str(f), "note": note})
        except Exception as e:  # noqa: BLE001
            out.append({"view": name, "error": err_text(e)[:200]})
    shot("输出端视图", "front", "从 +Z 朝 −Z 看，输出侧")
    shot("输入端视图", "back", "从 −Z 朝 +Z 看，输入侧")
    shot("等轴测", "isometric")
    planes = _component_planes(asm)
    mesh = res["dims"]["Z"]["mesh"] if res and res.get("design") == "prototype" else None
    for name, idx, off, view, note in (("长轴剖面", 1, 0.0, "top", "过 X 轴（波发生器长轴），看啮合区"), ("短轴剖面", 2, 0.0, "right", "过 Y 轴，看脱开区"),
                                       ("齿带横截面", 0, mesh, "front", "过齿带中面")):
        if off is None:
            continue
        try:
            with section_view(asm, planes[idx], off):
                shot(name, view, note)
        except Exception as e:  # noqa: BLE001
            out.append({"view": name, "error": err_text(e)[:200]})
    try:
        if not call(asm, "AutoExplode"):
            raise RuntimeError("自动爆炸没有生成")
        shot("爆炸图", "isometric")
        try_call(asm, "ShowExploded2", False, "")
    except Exception as e:  # noqa: BLE001
        out.append({"view": "爆炸图", "error": err_text(e)[:200]})
    return out
