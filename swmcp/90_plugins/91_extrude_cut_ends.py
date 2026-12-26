# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 建模补充】拉伸/切除：到面、离面一定距离、两个方向不同深度、拔模、起始偏移、只切指定实体；失败后整批撤销
#
#   {"op":"extrude","sketch":"s2","end":"up_to_surface","to":{"face":选择器}}      到某个面（to 也可写基准面名或自建面 id）
#   {"op":"extrude","sketch":"s2","end":"offset_from_surface","to":…,"offset":2}   离该面 2 mm 停（offset 为负则越过该面）
#   {"op":"extrude","sketch":"s2","depth":20,"depth2":5}                           两个方向不同深度
#   {"op":"extrude","sketch":"s2","depth":20,"draft":3,"draft_outward":true}       带拔模
#   {"op":"extrude","sketch":"s2","depth":20,"start_offset":5}                     从离草图面 5 mm 处开始
#   {"op":"cut","sketch":"s3","end":"through_all","bodies":["b1"]}                 只切指定实体（特征 id、实体名或序号）
# 不写这些键时走原来的路径，行为和速度不变。每次生成后按新特征各面的位置核对方向和起止位置，不对就撤掉换下一种。

SURFACE_ENDS = {"up_to_surface": 4, "offset_from_surface": 5}
END_COND.update(SURFACE_ENDS)
EXTRUDE_ENDS |= set(SURFACE_ENDS)
CUT_ENDS |= set(SURFACE_ENDS)
EXTRUDE_EXT_KEYS = ("to", "offset", "depth2", "draft", "draft_outward", "start_offset", "bodies")


def extrude_is_ext(op: dict) -> bool:
    return any(op.get(k) is not None for k in EXTRUDE_EXT_KEYS) or op.get("end") in SURFACE_ENDS


def _check_extrude_ext(op, sketches, planes, ids):
    if not extrude_is_ext(op):
        return
    cut, end = op["op"] == "cut", op.get("end", "blind")
    if end in SURFACE_ENDS:
        to = op.get("to")
        if isinstance(to, dict):
            if set(to) != {"face"}:
                raise ValueError('to 应为 {"face":选择器} 或基准面名')
            validate_face_spec(to["face"], "to.face")
        elif not isinstance(to, str) or not _plane_known(to, planes):
            raise ValueError(f"end={end} 需要 to：{{\"face\":选择器}}、Front/Top/Right 或自建基准面 id")
        if op.get("depth2") is not None:
            raise ValueError("到面时不能再写 depth2")
    elif op.get("to") is not None:
        raise ValueError("to 只用于 end=up_to_surface / offset_from_surface")
    if end == "offset_from_surface":
        if not _num(op.get("offset")) or op["offset"] == 0:
            raise ValueError("offset 必须是非零数字（正数在到达该面之前停，负数越过该面）")
    elif op.get("offset") is not None:
        raise ValueError("offset 只用于 end=offset_from_surface；要从离草图面一段距离处开始，用 start_offset")
    if op.get("depth2") is not None:
        _posnum(op, "depth2")
        if end != "blind":
            raise ValueError("depth2 只能和 depth 一起用（end=blind）")
    if op.get("draft") is not None and (not _num(op["draft"]) or not 0 < op["draft"] < 90):
        raise ValueError("draft 必须在 (0, 90) 度")
    if op.get("draft_outward") is not None and (not isinstance(op["draft_outward"], bool) or op.get("draft") is None):
        raise ValueError("draft_outward 应为 true/false，并且要同时写 draft")
    if op.get("start_offset") is not None:
        if not _num(op["start_offset"]) or op["start_offset"] <= 0:
            raise ValueError("start_offset 必须大于 0（沿拉伸/切除方向）")
        if end not in ("blind",) or op.get("depth2") is not None:
            raise ValueError("start_offset 只能和 depth 一起用（end=blind，且不写 depth2）")
    if op.get("bodies") is not None:
        b = op["bodies"]
        if not cut:
            raise ValueError("bodies 只用于 cut")
        if not isinstance(b, list) or not b or not all(isinstance(x, (str, int)) and not isinstance(x, bool) for x in b):
            raise ValueError("bodies 应为数组：特征 id、实体名或序号")


for _k in ("extrude", "cut"):
    if _k in OP_CHECKS:
        raise RuntimeError(f"{_k} 已经有检查函数")
    OP_CHECKS[_k] = _check_extrude_ext
del _k


# ---------------- 核对 ----------------
def feature_span(f, meta):
    """特征各面沿草图法向的范围（m，相对草图面）。只在法向平行于坐标轴时给出，否则 None。"""
    if not meta:
        return None
    n, o = meta["normal"], meta["origin"]
    k = dominant_axis(n)
    if abs(n[k]) < 0.999999:
        return None
    v = []
    for fc in (try_call(f, "GetFaces") or ()):
        b = floats(try_call(fc, "GetBox"))
        if b and len(b) >= 6:
            v += [(b[k] - o[k]) * (1 if n[k] > 0 else -1), (b[3 + k] - o[k]) * (1 if n[k] > 0 else -1)]
    return (min(v), max(v)) if v else None


def body_volume(b) -> float:
    mp = floats(try_call(b, "GetMassProperties", 1.0)) or []
    return float(mp[3]) if len(mp) > 3 else -1.0


def _scope_bodies(self, refs) -> list:
    """把 bodies 里的特征 id / 实体名 / 序号换成实体对象。"""
    allb, out = _bodies(self.model), []
    names = [str(getattr(b, "Name", "") or "") for b in allb]
    for r in refs:
        hit = None
        if isinstance(r, int):
            hit = allb[r] if 0 <= r < len(allb) else None
        elif r in self.ctx.features:
            got = _feature_bodies(self._feature_by_id(r))
            hit = got[0] if got else None
        elif r in names:
            hit = allb[names.index(r)]
        if hit is None:
            raise SwError(f"找不到要切的实体 {r!r}", "SELECTOR_EMPTY", "写生成实体的特征 id，或 inspect_model(what=\"bodies\") 里的名称、序号",
                          candidates=[{"index": i, "name": n} for i, n in enumerate(names)][:60])
        out.append(hit)
    return out


def _surface_target(self, op, meta):
    """终止面：返回 (选择函数, 沿草图法向的位置或 None)。只有和草图平行的平面才能算出位置。"""
    to, m = op["to"], self.model
    n, o = (meta["normal"], meta["origin"]) if meta else (None, None)
    if isinstance(to, dict):
        recs = resolve_faces(m, to["face"])
        if len(recs) > 1:
            self.log(f"终止面选择器匹配 {len(recs)} 个面，取面积最大的")
        r = max(recs, key=lambda x: x["area"])
        at = None
        if n and r["type"] == "plane" and r["normal"] and abs(abs(v_dot(r["normal"], n)) - 1) < 1e-6:
            at = v_dot(v_sub(r["point"], o), n)
        return (lambda: select_records(m, [r], "FACE", 1, append=True)), at
    pl, at = self.sess.resolve_plane(m, self.ctx, to), None
    try:
        a = floats(call(pl, "GetSpecificFeature2").Transform.ArrayData)
        if n and abs(abs(v_dot(a[6:9], n)) - 1) < 1e-6:
            at = v_dot(v_sub(a[9:12], o), n)
    except Exception:
        pass

    def sel():
        if not call(pl, "Select2", True, 1):
            raise SwError(f"无法选中终止基准面 {to}", "FEATURE_FAILED")
    return sel, at


def _extrude_ext(self, op, cut):
    m, fm, label = self.model, self.model.FeatureManager, "切除" if cut else "拉伸"
    sid, sname = self._sketch_ref(op)
    meta = self.ctx.sketch_meta.get(sid)
    end, rev = op.get("end", "blind"), bool(op.get("reverse", False))
    depth, depth2 = float(op.get("depth", 10)) * MM, float(op.get("depth2") or 0) * MM
    so, merge = float(op.get("start_offset") or 0) * MM, bool(op.get("merge", True))
    if cut and not _bodies(m):
        raise SwError("切除前没有实体", "FEATURE_FAILED", "先拉伸或旋转出实体")
    both = end == "through_all_both"
    t1 = END_COND["through_all"] if both else END_COND[end]
    single, t2 = not (both or depth2), (t1 if both else 0)
    pick_to, at = _surface_target(self, op, meta) if end in SURFACE_ENDS else (None, None)
    scope = _scope_bodies(self, op["bodies"]) if op.get("bodies") else []
    picked = {str(getattr(b, "Name", "") or "") for b in scope}
    others = [body_volume(b) for b in _bodies(m) if str(getattr(b, "Name", "") or "") not in picked] if scope else []
    d1, ang = depth, float(op.get("draft") or 0) * DEG
    if end == "offset_from_surface":
        d1 = abs(op["offset"]) * MM
    # 各种参数组合：方向、偏移的反向。每种都按结果核对，先对的留下。
    dirs = [rev, not rev] if single and end != "midplane" else [rev, not rev] if depth2 else [False]
    offs = [op["offset"] < 0, op["offset"] > 0] if end == "offset_from_surface" else [False]
    starts = [False, True] if so else [False]
    # 期望范围（沿草图法向，m）。切除默认朝法向的反方向（往实体里切）。
    fwd = -1.0 if cut else 1.0
    fwd = -fwd if rev else fwd
    want = None
    if at is not None:
        want = tuple(sorted((0.0, at - math.copysign(op["offset"] * MM, at) if end == "offset_from_surface" and op["offset"] > 0 else
                             at + math.copysign(abs(op["offset"]) * MM, at) if end == "offset_from_surface" else at)))
    elif depth2:
        want = tuple(sorted((fwd * depth, -fwd * depth2)))
    elif end == "blind":
        want = tuple(sorted((fwd * so, fwd * (so + depth))))
    elif end == "midplane":
        want = (-depth / 2, depth / 2)
    alts = [want] if want else []
    if want and cut and single and end == "blind":           # 单向切除允许自动反向（和以前一样），但起始偏移要跟着反
        alts.append((-want[1], -want[0]))
    tol, errors, unsure = max(2e-5, depth * 1e-3), [], False

    def make(dirr, offrev, flips, ddir):
        select_feature(m, sname)
        if pick_to:
            pick_to()
        if scope:
            data = call(m.SelectionManager, "CreateSelectData")
            data.Mark = 8
            for b in scope:
                if not call(b, "Select2", True, data):
                    raise SwError("无法选中要切的实体", "FEATURE_FAILED")
        a = (single, False, dirr, t1, t2, d1, depth2 or d1, bool(ang), bool(ang and not single), ddir, ddir, ang, ang if not single else 0.0,
             offrev, False, False, False)
        t0 = 3 if so else 0
        if cut:
            return call(fm, "FeatureCut4", *a, False, bool(scope), not scope, True, True, False, t0, so, flips, False)
        return call(fm, "FeatureExtrusion3", *a, merge, True, True, t0, so, flips)

    def judge(f):
        """True 位置对；False 不对；None 看不出来。"""
        sp = feature_span(f, meta)
        if not want or not sp:
            return None
        if cut:                                              # 切除只在有材料的地方留下面，所以只要求落在范围内
            return any(sp[0] >= w[0] - tol and sp[1] <= w[1] + tol for w in alts)
        return abs(sp[0] - want[0]) <= tol and abs(sp[1] - want[1]) <= tol or \
            (None if sp[0] >= want[0] - tol and sp[1] <= want[1] + tol else False)   # 端面和已有实体合并时，新特征的面会短一截

    def attempt(ddir):
        best = None
        for dirr in dirs:
            for offrev in offs:
                for flips in starts:
                    v0, n0 = volume(m), feature_count(m)
                    tag = f"dir={dirr}" + (f" 偏移反向={offrev}" if len(offs) > 1 else "") + (f" 起始反向={flips}" if so else "")
                    try:
                        f = make(dirr, offrev, flips, ddir)
                    except SwError:
                        raise
                    except Exception as e:  # noqa: BLE001
                        errors.append(f"{tag}: {err_text(e)[:120]}")
                        f = None
                    m.ClearSelection2(True)
                    if f is None:
                        if feature_count(m) > n0:
                            delete_feature_obj(m, last_feature(m), absorbed=False)
                        errors.append(f"{tag}: 未生成特征")
                        continue
                    dv = volume(m) - v0
                    ok = judge(f) if dv * (-1 if cut else 1) > 1e-13 else False
                    if ok is False:
                        sp = feature_span(f, meta)
                        errors.append(f"{tag}: " + ("没有改变实体" if abs(dv) <= 1e-13 else f"范围 {[round(x / MM, 3) for x in sp] if sp else '?'} mm 不符合要求") + "，已撤销")
                        delete_feature_obj(m, f, absorbed=False)
                        continue
                    if ok is None and best is None and (len(dirs) * len(offs) * len(starts)) > 1 and want:
                        best = (dirr, offrev, flips)         # 看不出来的先记下，继续找能确认的
                        delete_feature_obj(m, f, absorbed=False)
                        continue
                    if ok is None and want is not None and best is not None:
                        delete_feature_obj(m, f, absorbed=False)
                        continue
                    return f, abs(dv), ok
        if best:
            v0 = volume(m)
            f = make(*best, ddir)
            m.ClearSelection2(True)
            if f is not None:
                return f, abs(volume(m) - v0), None
        return None, 0.0, None

    if ang:                                                  # “向外”对应接口的哪个值：第一次用时做两次、比体积，之后记住
        out, known = bool(op.get("draft_outward", False)), getattr(self.sess, "draft_flag_outward", None)
        if known is None:
            f, va, ok = attempt(True)
            if f is not None:
                delete_feature_obj(m, f, absorbed=False)
            f, vb, ok = attempt(False)
            if f is not None and va and abs(va - vb) > 1e-13:
                known = self.sess.draft_flag_outward = va > vb
                if (out == known) is not False:
                    delete_feature_obj(m, f, absorbed=False)
                    f, _, ok = attempt(out == known)
            elif f is not None:
                self.warnings.append(f"{label}的拔模朝里还是朝外没能确认，请看截图")
        else:
            f, _, ok = attempt(out == known)
    else:
        f, _, ok = attempt(False)
    if f is None:
        raise SwError(f"{label}失败", "FEATURE_FAILED",
                      "检查轮廓是否闭合、终止面是否完全盖住轮廓、这个方向上有没有材料、偏移是否过大", attempts=errors[:8])
    if ok is None:
        unsure = True
    if scope:
        now = [body_volume(b) for b in _bodies(m)]
        hurt = [v for v in others if not any(abs(v - w) <= max(1e-13, v * 1e-9) for w in now)]
        if hurt:                                             # 没点名的实体也被切了，说明作用范围没生效
            delete_feature_obj(m, f, absorbed=False)
            raise SwError(f"有 {len(hurt)} 个没有指定的实体也被切到，已撤销", "FEATURE_FAILED", "检查 bodies 写的实体是否正确")
    if cut:
        check_cut_walls(self, op, f)                         # [V3.10]
    name = self._name(f, op)
    if unsure:
        self.warnings.append(f"{label} {name} 的起止位置无法自动核对（面不平行或与已有实体合并），请看截图或用 measure 确认")
    self.log(f"{label} {name}：end={end}" + (f" depth={depth / MM:g}" if end in ("blind", "midplane") else "") + (f"/{depth2 / MM:g}" if depth2 else "")
             + (f" 拔模 {op['draft']:g}°{'外' if op.get('draft_outward') else '内'}" if ang else "") + (f" 起始偏移 {so / MM:g}" if so else ""))


# ---------------- 失败后整批撤销 ----------------
def _material_id(model) -> str:
    try:
        return str(model.MaterialIdName or "")
    except Exception:
        return ""


def _part_state(self, model) -> dict:
    return {"features": [fname(f) for f in user_features(model)], "bodies": len(_bodies(model)), "volume": volume(model), "box": part_box(model) or [],
            "material": _material_id(model)}


def _same_state(a: dict, b: dict) -> bool:
    return (a["features"] == b["features"] and a["bodies"] == b["bodies"] and a.get("material") == b.get("material") and abs(a["volume"] - b["volume"]) <= max(1e-13, a["volume"] * 1e-9)
            and len(a["box"]) == len(b["box"]) and all(abs(x - y) < 1e-7 for x, y in zip(a["box"], b["box"])))


CTX_FIELDS = ("ops", "sketches", "sketch_meta", "planes", "ids", "last_sketch", "features", "material", "in_sync")


@session_method
def rollback_checkpoint(self, model, ctx) -> dict:
    """执行前记住状态，并存一份不影响当前文档的副本（撤不干净时用）。"""
    ck = {"state": _part_state(self, model), "ctx": {k: copy.copy(getattr(ctx, k)) for k in CTX_FIELDS}, "file": None}
    d = CFG.output_dir / "backups"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{safe_name(ctx.name)}_执行前_{time.strftime('%Y%m%d_%H%M%S')}.SLDPRT"
    try:
        self._save_as(model, p, as_copy=True)
        ck["file"] = str(p)
    except SwError as e:
        ck["file_error"] = str(e)
    return ck


@session_method
def rollback_to(self, model, ctx, ck: dict) -> dict:
    """从最后一个特征开始，删掉这一批新加的特征，再逐项核对是否回到执行前。"""
    old = set(ck["state"]["features"])
    for _ in range(3):
        new = [f for f in user_features(model) if fname(f) not in old]
        if not new:
            break
        for f in reversed(new):
            try:
                delete_feature_obj(model, f, absorbed=True)
            except Exception:  # noqa: BLE001
                pass
    self.rebuild(model)
    mat = ck["state"]["material"]
    if mat != _material_id(model) and mat.count("|") >= 1:
        db, name = mat.split("|")[:2]
        try_call(model, "SetMaterialPropertyName2", self.active_configuration(model), db, name)
    painted = [o["op"] for o in ctx.ops[len(ck["ctx"]["ops"]):] if o.get("op") in ("color", "appearance", "render")]
    for k, v in ck["ctx"].items():
        setattr(ctx, k, v)
    ctx.__dict__.pop("threaded", None)
    now = _part_state(self, model)
    ok = _same_state(ck["state"], now)
    if ok and ck["file"]:
        try:
            Path(ck["file"]).unlink()
        except OSError:
            pass
    res = {"restored": ok, "features_now": len(now["features"])}
    if painted:
        res["appearance_note"] = "这批操作里改过颜色或外观，外观没有自动恢复"
    if not ok:
        res["checkpoint_file"] = ck["file"]
        res["note"] = "没有完全恢复：这批操作可能改过已有特征的尺寸或草图。执行前的零件在 checkpoint_file，用 open_document 打开它继续"
        res["differences"] = {k: [ck["state"][k], now[k]] for k in ("features", "bodies", "volume", "material") if ck["state"][k] != now[k]}
    return res


@selftest_case
def _st_v38_model(check):
    ok = lambda **k: _ok_ops(_BASE + [{"op": "sketch", "id": "t", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [0, 0], "diameter": 5}]}, k])
    check("拉伸：到面、离面、双向、拔模、起始偏移能通过校验",
          ok(op="extrude", sketch="t", end="up_to_surface", to={"face": "bottom"}) and ok(op="extrude", sketch="t", end="offset_from_surface", to="Top", offset=2)
          and ok(op="extrude", sketch="t", depth=5, depth2=2) and ok(op="extrude", sketch="t", depth=5, draft=3, draft_outward=True) and ok(op="extrude", sketch="t", depth=5, start_offset=2))
    check("拉伸：到面不写 to 被拒绝", not ok(op="extrude", sketch="t", end="up_to_surface"))
    check("拉伸：depth2 不能和贯穿一起写", not ok(op="cut", sketch="t", end="through_all", depth2=3))
    check("切除：只切指定实体", ok(op="cut", sketch="t", end="through_all", bodies=["p"]) and not ok(op="extrude", sketch="t", depth=5, bodies=["p"]))
    check("状态比较：体积不同判为没恢复", not _same_state({"features": ["a"], "bodies": 1, "volume": 1e-6, "box": []}, {"features": ["a"], "bodies": 1, "volume": 1.1e-6, "box": []}))
