# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】装配、配合、干涉
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Assembly:  # [模块化]
    """装配、配合、干涉"""  # [模块化]

    # ---- C: assemblies ----
    def _components(self, asm, top: bool) -> list[dict]:
        out = []
        for c in (try_call(asm, "GetComponents", bool(top)) or ()):
            fixed = try_call(c, "IsFixed")
            sup = try_call(c, "GetSuppression2")
            if sup is None:
                sup = try_call(c, "GetSuppression")
            out.append({"name": str(getattr(c, "Name2", "?")), "path": try_call(c, "GetPathName"),
                        "configuration": str(getattr(c, "ReferencedConfiguration", "") or ""),
                        "fixed": bool(fixed) if fixed is not None else None,
                        "suppressed": sup == 0 if isinstance(sup, int) else None})
        return out

    def _component(self, asm, name: str):
        c = try_call(asm, "GetComponentByName", name)
        if c is not None:
            return c
        comps = list(try_call(asm, "GetComponents", False) or ())
        for c in comps:
            n = str(getattr(c, "Name2", ""))
            if n == name or n.split("/")[-1] == name:
                return c
        for c in comps:
            n = str(getattr(c, "Name2", ""))
            if n.split("/")[-1].rsplit("-", 1)[0] == name:
                return c
        raise SwError(f"装配体中没有零部件 {name}", "COMPONENT_NOT_FOUND", "用 list_components 查看名称（如 底座-1）",
                      candidates=[str(getattr(c, "Name2", "?")) for c in comps[:60]])

    def create_assembly(self, comps, directory, pattern, recursive, name, mates, save_as, preview):
        t0 = time.time()
        files: list[tuple[str, int]] = []
        for c in comps or []:
            if isinstance(c, str):
                files.append((c, 1))
            elif isinstance(c, dict) and c.get("path"):
                files.append((str(c["path"]), max(1, int(c.get("count", 1)))))
            else:
                raise SwError(f"components 项格式错误：{c}", "INVALID_RECIPE", "应为路径字符串或 {path, count}")
        if directory:
            for f in find_files_py(directory, pattern or "*", ["part", "assembly"], recursive):
                files.append((f["path"], 1))
        if not files:
            raise SwError("没有要装配的零件", "FILE_NOT_FOUND", "给 components 或 directory")
        if sum(n for _, n in files) > 300:
            raise SwError("一次最多插入 300 个零部件", "INVALID_RECIPE", "分批创建或用子装配体")
        app = self.connect()
        tpl = self.find_template_kind(app, SW_DOC_ASM)
        asm = call(app, "NewDocument", tpl, 0, 0.0, 0.0)
        if asm is None:
            raise SwError("新建装配体失败", "COM_ERROR", f"检查模板 {tpl}")
        atitle = call(asm, "GetTitle")
        actx = PartCtx(atitle)
        actx.name = safe_name(name or "装配体")
        self.parts[atitle] = actx
        placed, cursor, logs = [], 0.0, []
        for path, count in files:
            p = Path(path)
            was_open = try_call(app, "GetOpenDocumentByName", str(p)) is not None
            doc, _, _ = self.open_doc(str(p))
            box = part_box(doc) or floats(try_call(doc, "GetBox", 0)) or [0, 0, 0, 0.05, 0.05, 0.05]
            sx = max(box[3] - box[0], 0.005)
            self.activate(asm)
            for _ in range(count):
                x = cursor - box[0]
                comp = try_call(asm, "AddComponent5", str(p), 0, "", False, "", x, 0.0, 0.0)
                if comp is None:
                    comp = try_call(asm, "AddComponent4", str(p), "", x, 0.0, 0.0)
                if comp is None:
                    raise SwError(f"插入 {p.name} 失败", "FEATURE_FAILED", "检查文件是否能单独打开")
                placed.append(str(getattr(comp, "Name2", p.stem)))
                cursor += sx + max(0.2 * sx, 0.01)
            if not was_open and try_call(doc, "GetType") != SW_DOC_ASM:
                try_call(app, "CloseDoc", call(doc, "GetTitle"))
            self.activate(asm)
        first = self._component(asm, placed[0])
        if not try_call(first, "IsFixed"):
            asm.ClearSelection2(True)
            if try_call(first, "Select4", False, nothing(), False) is not None:
                try_call(asm, "FixComponent")
            asm.ClearSelection2(True)
        logs.append(f"插入 {len(placed)} 个零部件，第一个 {placed[0]} 已固定")
        mate_res = self.add_mates_to(asm, mates) if mates else []
        saved = None
        if save_as:
            target = self.out_path(save_as, ".SLDASM")
            if target.exists():
                raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名")
            self._save_as(asm, target, as_copy=False)
            self.rekey(asm, actx)
            saved = str(target)
        return self.doc_result(asm, actx, {"components": placed, "mates": mate_res, "saved": saved, "logs": logs},
                               preview, t0)

    def _mate_entity(self, asm, spec: dict):
        if not isinstance(spec, dict) or "component" not in spec:
            raise SwError(f"配合对象格式错误：{spec}", "INVALID_RECIPE", "应为 {component, face 或 plane}")
        comp = self._component(asm, str(spec["component"]))
        if "plane" in spec:
            idx = _plane_index(str(spec["plane"]))
            if idx is None:
                raise SwError(f"未知基准面 {spec['plane']}", "INVALID_RECIPE", "Front/Top/Right")
            planes = []
            f = try_call(comp, "FirstFeature")
            guard = 0
            while f is not None and guard < 5000 and len(planes) < 3:
                guard += 1
                if call(f, "GetTypeName2") == "RefPlane":
                    planes.append(f)
                f = try_call(f, "GetNextFeature")
            if len(planes) < 3:
                raise SwError(f"{spec['component']} 中找不到默认基准面", "SELECTOR_EMPTY", "")
            return ("feature", planes[idx])
        bodies = try_call(comp, "GetBodies2", 0)
        if not bodies:
            bodies = try_call(comp, "GetBodies3", 0, byref_int())
        recs = []
        for b in (bodies or ()):
            for fc in (try_call(b, "GetFaces") or ()):
                recs.append(FaceRec(fc, len(recs)))
        if not recs:
            raise SwError(f"{spec['component']} 没有实体面", "SELECTOR_EMPTY", "")
        faces = resolve_faces(asm, spec.get("face", "top"), recs)
        return ("face", max(faces, key=lambda r: r["area"]))

    def _select_entity(self, asm, ent, mark: int, append: bool):
        kind, obj = ent
        if kind == "feature":
            if not call(obj, "Select2", append, mark):
                raise SwError("无法选中基准面", "COM_ERROR", "")
        else:
            select_records(asm, [obj], "FACE", mark, append=append)

    def add_mates_to(self, asm, mates: list) -> list[dict]:
        out, made = [], {}
        bad0 = set(mate_error_map(asm))                      # 加之前就有错的配合，不算在这次头上
        for i, mt in enumerate(mates or []):
            try:
                if not isinstance(mt, dict):
                    raise SwError("配合项必须是对象", "INVALID_RECIPE", "")
                tname = str(mt.get("type", "coincident")).lower()
                if tname in MATE_BUILDERS:                   # [V3.8] 宽度、对称、齿轮
                    f = MATE_BUILDERS[tname](self, asm, mt)
                    made[fname(f)] = (i, f)
                    out.append({"index": i, "success": True, "type": tname, "mate": fname(f)})
                    continue
                if tname not in MATE_TYPES:
                    raise SwError(f"未知配合类型 {tname}", "INVALID_RECIPE", f"可用 {sorted(set(MATE_TYPES) | set(MATE_BUILDERS))}")
                mtype = MATE_TYPES[tname]
                align = MATE_ALIGN.get(str(mt.get("align", "closest")).lower(), 2)
                ea, eb = self._mate_entity(asm, mt.get("a")), self._mate_entity(asm, mt.get("b"))
                dist = float(mt.get("distance", 0)) * MM
                ang = float(mt.get("angle", 0)) * DEG
                flip = bool(mt.get("flip", False))
                lock = bool(mt.get("lock_rotation", False))  # [V3.8] 同心时锁定旋转
                if lock and mtype != 1:
                    raise SwError("lock_rotation 只用于同心配合", "INVALID_RECIPE", "")
                if mtype == 5 and dist <= 0:
                    raise SwError("距离配合需要 distance > 0", "INVALID_RECIPE", "")
                mate, code = None, None
                for mark in (1, 0):
                    asm.ClearSelection2(True)
                    self._select_entity(asm, ea, mark, False)
                    self._select_entity(asm, eb, mark, True)
                    err = byref_int()
                    mate = try_call(asm, "AddMate5", mtype, align, flip, dist, dist, dist, 1.0, 1.0, ang, ang, ang,
                                    False, lock, 0, err)
                    if mate is None and not lock:
                        mate = try_call(asm, "AddMate3", mtype, align, flip, dist, dist, dist, 1.0, 1.0, ang, ang,
                                        ang, False, err)
                    code = getattr(err, "value", None) if err is not None else None
                    if mate is not None:
                        break
                asm.ClearSelection2(True)
                if mate is None:
                    out.append({"index": i, "success": False, "type": tname, "error_code": code,
                                "hint": "可能过定义或方向冲突；试试换 align（aligned/anti_aligned）或换一个面"})
                else:
                    f = last_mate(asm) or mate
                    made[fname(f)] = (i, f)
                    out.append({"index": i, "success": True, "type": tname, "mate": fname(f)})
            except SwError as e:
                out.append({"index": i, "success": False, "error": str(e), "code": e.code, "hint": e.hint})
        self.rebuild(asm)
        self._drop_bad_mates(asm, made, bad0, out)
        return out

    def _drop_bad_mates(self, asm, made: dict, bad0: set, out: list):
        """[V3.8 修正] 以前只要 SolidWorks 返回了配合对象就算成功，配合过定义也不报。
        现在重建后逐条读错误码；这次新加的配合引起的错误，从最后一条往前撤，直到错误消失。"""
        by_index = {r["index"]: r for r in out}
        for name in reversed(list(made)):
            new = {k: v for k, v in mate_error_map(asm).items() if k not in bad0}
            if not new:
                return
            if name not in new and any(k in made for k in new):
                continue                                     # 先撤本身报错的
            self._remove_made(asm, made, name, new, by_index)
        left = {k: v for k, v in mate_error_map(asm).items() if k not in bad0}
        if left:
            for name in reversed([n for n in made if by_index[made[n][0]]["success"]]):
                self._remove_made(asm, made, name, left, by_index)
                left = {k: v for k, v in mate_error_map(asm).items() if k not in bad0}
                if not left:
                    return

    def _remove_made(self, asm, made, name, errs, by_index):
        i, f = made[name]
        code = errs.get(name) or next(iter(errs.values()))
        delete_feature_obj(asm, f, absorbed=False)
        self.rebuild(asm)
        gone = name not in {fname(x) for x in mate_features(asm)}
        by_index[i].update(success=False, error_code=code, code="MATE_ERROR", removed=gone, conflicts_with=[k for k in errs if k != name][:10],
                           error=f"配合加上后报错：{FEATURE_ERRORS.get(code, '错误码 ' + str(code))}" + ("，已撤掉这一条" if gone else "，而且没能撤掉"),
                           hint="检查它是否和已有配合重复或方向相反；换 align，或去掉多余的一条")

    def add_mates(self, mates, preview):
        t0 = time.time()
        asm, ctx, t = self.active_doc((SW_DOC_ASM,))
        self.backup(asm)
        res = self.add_mates_to(asm, mates)
        out, img = self.doc_result(asm, ctx, {"mates": res, "all_ok": all(r["success"] for r in res)}, preview, t0)
        if not out["all_ok"]:                                # [V3.8 修正] 有一条没加上就不能报成功
            out.update(success=False, code="PARTIAL_FAILED", hint="成功的配合已经加上，只改失败的那几条重发",
                       error="；".join(f"第 {r['index']} 条 {r.get('type', '')}：{r.get('error') or r.get('hint')}" for r in res if not r["success"])[:600])
        return out, img

    def list_components(self, top: bool):
        asm, ctx, t = self.active_doc((SW_DOC_ASM,))
        comps = self._components(asm, top)
        return {"success": True, "document": ctx.title, "count": len(comps), "components": comps[:500]}

    def check_interference(self, clearance_pairs=(), expected=()):
        asm, ctx, t = self.active_doc((SW_DOC_ASM,))
        mgr = None
        try:
            mgr = asm.InterferenceDetectionManager
        except Exception:
            pass
        if mgr is None:
            raise SwError("此版本不支持干涉检查接口", "COM_ERROR", "")
        try:
            mgr.TreatCoincidenceAsInterference = False
        except Exception:
            pass
        items = []
        keys = self.component_keys(asm)
        allow = ExpectedPairs(expected, keys)
        try:
            found = call(mgr, "GetInterferences") or ()      # [V3.8 修正] 检查失败要说“没检查成”，不能当成 0 处干涉
        except Exception as e:  # noqa: BLE001
            try_call(mgr, "Done")
            raise SwError(f"干涉检查没有完成：{err_text(e)[:200]}", "NOT_CHECKED", "不能当作没有干涉。先 document_tools(action='diagnose') 处理报错，再重试")
        for it in found:
            names = []
            for c in (getattr(it, "Components", None) or ()):
                names.append(str(getattr(c, "Name2", "?")))
            vol = None
            try:
                vol = round(float(it.Volume) / MM ** 3, 3)
            except Exception:
                pass
            row = {"components": names, "volume_mm3": vol}
            pair = allow.match(names)
            if pair:
                row["expected"], row["matched"] = True, pair # 用户说过允许重叠的一对（过盈、螺纹连接）
            items.append(row)
        try_call(mgr, "Done")
        bad = [r for r in items if not r.get("expected")]
        res = {"success": True, "checked": True, "interference_count": len(bad), "interferences": bad[:200]}
        if allow.pairs:
            hits = [r for r in items if r.get("expected")]
            res.update(expected_overlaps=hits[:100], expected_count=len(hits))
            idle = allow.problems()
            if idle:
                res["expected_not_used"] = idle
        maybe = sorted({(f"{keys[b][0]}", f"{keys[h][0]}") for r in bad for b, h in [_screw_and_host(r["components"], keys)] if b})
        if maybe:
            res["maybe_threads"] = {"pairs": [list(p) for p in maybe[:30]], "note": "这些是螺钉和零件重叠，多半是螺纹旋合。确认后把 pairs 原样写进 expected 再查一次"}
        skipped = [str(getattr(c, "Name2", "?")) for c in (try_call(asm, "GetComponents", False) or ())
                   if try_call(c, "GetSuppression2") in (0, 1, 4)]
        if skipped:
            res["warnings"] = [f"{len(skipped)} 个零部件被压缩或轻化，没有完全参加检查：{skipped[:20]}"]
        if clearance_pairs:
            res["clearances"] = [self.pair_clearance(asm, *p) for p in clearance_pairs]
            res["clearance_ok"] = None if any(r["ok"] is None for r in res["clearances"]) else all(r["ok"] for r in res["clearances"])
        return res

    def component_keys(self, asm) -> dict:
        """[V3.14] {Name2: [零部件名称(不带 -序号), 其他叫法…]}：文件名、整机任务里的编号和中文名都算，写哪个都认。"""
        out = {}
        for c in (try_call(asm, "GetComponents", False) or ()):
            n = str(getattr(c, "Name2", "?"))
            leaf = n.split("/")[-1]
            ks = [leaf.rsplit("-", 1)[0], leaf, n]
            p = str(try_call(c, "GetPathName") or "")
            if p:
                ks.append(re.split(r"[\\/]", p)[-1].rsplit(".", 1)[0])
            out[n] = ks
        path = str(try_call(asm, "GetPathName") or "")
        job = job_of_assembly(path) if path else None
        for inst, n in ((job or {}).get("names") or {}).items():
            if n in out:
                pid = inst.split("#")[0]
                out[n] += [inst, pid] + ([job["part_names"][pid]] if pid in job["part_names"] else [])
        return out


_SCREW_WORDS = re.compile(r"螺钉|螺栓|螺柱|螺丝|screw|bolt|stud", re.I)


def _screw_and_host(names, keys) -> tuple:
    """两个零部件里正好一个是螺钉螺栓：(螺钉, 另一个)，否则 (None, None)。"""
    if len(names) != 2 or any(n not in keys for n in names):
        return None, None
    s = [n for n in names if any(_SCREW_WORDS.search(k) for k in keys[n])]
    return (s[0], next(n for n in names if n != s[0])) if len(s) == 1 else (None, None)


class ExpectedPairs:
    """[V3.14] 允许重叠的零件对。每一头可以写：零部件名（带不带 -1 都行）、文件名、任务里的编号（S1、OF）或中文名、
    通配符（螺钉*），都对不上时按“名称里含有”找。同一头写同一个词（["螺钉","螺钉"]）时要求是两个不同的零件。"""

    def __init__(self, pairs, keys: dict):
        self.pairs, self.used = [], set()
        low = {n: [k.lower() for k in ks] for n, ks in keys.items()}

        def find(word) -> set:
            w = str(word).strip().lower()
            hit = {n for n, ks in low.items() if any(k == w or fnmatch.fnmatchcase(k, w) for k in ks)}
            return hit or {n for n, ks in low.items() if w and any(w in k for k in ks)}
        for p in pairs or ():
            self.pairs.append((tuple(str(x) for x in p), find(p[0]), find(p[1])))

    def match(self, names) -> list | None:
        for i, (words, a, b) in enumerate(self.pairs):
            if any(x in a and y in b for x in names for y in names if x is not y):
                self.used.add(i)
                return list(words)
        return None

    def problems(self) -> list:
        out = []
        for i, (words, a, b) in enumerate(self.pairs):
            if i not in self.used:
                lost = [w for w, s in zip(words, (a, b)) if not s]
                out.append({"pair": list(words), "why": f"装配体里没有叫 {'、'.join(lost)} 的零部件，用 list_components 查名称" if lost else "这一对没有重叠"})
        return out
