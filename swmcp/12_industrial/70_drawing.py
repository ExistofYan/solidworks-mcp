# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】工程图：国标图框、布局、尺寸避让、公差
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Drawing:  # [模块化]
    """工程图"""  # [模块化]

    # ---- D: drawings ----
    def _auto_scale(self, box, w, h):
        if not box:
            return (1, 1)
        dx, dy, dz = (box[3] - box[0]), (box[4] - box[1]), (box[5] - box[2])
        for num, den in STD_SCALES:
            s = num / den
            if (dx + dz) * s < 0.55 * w and (dy + dz) * s < 0.55 * h:
                return (num, den)
        return STD_SCALES[-1]

    # ---- D: drawings (V3.2: GB frame + title block / computed layout / dimension collision avoidance) ----
    def _find_sheet_format(self, sheet: str, explicit: str | None):
        if explicit:
            p = Path(str(explicit)).expanduser()
            if not p.is_file():
                raise SwError(f"图纸格式文件不存在：{explicit}", "FILE_NOT_FOUND", "给出 .slddrt 文件的完整路径")
            return str(p)
        roots = []
        if CFG.sheet_format_dir:
            roots.append((0, Path(CFG.sheet_format_dir)))
        pd = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "SOLIDWORKS"
        pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "SOLIDWORKS Corp" / "SOLIDWORKS"
        for r in sorted(pd.glob("SOLIDWORKS*/lang/*/sheetformat"), reverse=True) + \
                sorted(pd.glob("SOLIDWORKS*/sheetformat"), reverse=True) + sorted(pf.glob("lang/*/sheetformat")):
            roots.append((1, r))
        key = sheet.lower()
        best = None
        for pri, r in roots:
            try:
                files = list(r.glob("*.slddrt"))
            except Exception:
                continue
            for f in files:
                n = f.stem.lower().replace(" ", "")
                if not re.search(rf"(^|[^a-z0-9]){key}([^0-9]|$)", n):
                    continue
                score = (pri, 0 if "gb" in n else (1 if "iso" in n else 2), 0 if "chinese" in str(r).lower() else 1)
                if best is None or score < best[0]:
                    best = (score, str(f))
        return best[1] if best else None

    def _draw_gb_frame(self, drw, fr: dict, values: dict) -> int:
        """Draw the GB/T 14689 frame and GB/T 10609.1 title block in the sheet format (so they aren't selected by mistake). Returns the element count."""
        try_call(drw, "EditTemplate")
        sm = drw.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        W, H = fr["width"], fr["height"]
        x0, y0, x1, y1 = fr["frame"]
        thick, thin, texts = gb_title_block(fr["title"], values)
        thin = [(0, 0, W, 0), (W, 0, W, H), (W, H, 0, H), (0, H, 0, 0)] + thin
        thick = [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)] + thick
        n = 0
        for lines, wt in ((thin, None), (thick, 2)):
            for xa, ya, xb, yb in lines:
                seg = try_call(sm, "CreateLine", xa * MM, ya * MM, 0.0, xb * MM, yb * MM, 0.0)
                if seg is not None:
                    n += 1
                    if wt is not None:
                        try:
                            seg.Width = wt
                        except Exception:
                            pass
        try:
            sm.AddToDB = False
        except Exception:
            pass
        for x, y, h, s in texts:
            note = try_call(drw, "CreateText2", s, x * MM, y * MM, 0.0, h * MM, 0.0)
            if note is None:
                note = try_call(drw, "InsertNote", s)
                ann = try_call(note, "GetAnnotation") if note is not None else None
                if ann is not None:
                    try_call(ann, "SetPosition2", x * MM, (y + h) * MM, 0.0)
            n += 1 if note is not None else 0
        try_call(drw, "EditSheet")
        return n

    @staticmethod
    def _outline_mm(view):
        o = floats(try_call(view, "GetOutline"))
        return [v / MM for v in o[:4]] if o and len(o) >= 4 else None

    def _move_view(self, view, target_mm):
        for _ in range(3):
            o = self._outline_mm(view)
            if not o:
                return False
            cx, cy = (o[0] + o[2]) / 2, (o[1] + o[3]) / 2
            dx, dy = target_mm[0] - cx, target_mm[1] - cy
            if abs(dx) < 0.2 and abs(dy) < 0.2:
                return True
            try:
                pos = floats(view.Position)
                view.Position = arr_r8([pos[0] + dx * MM, pos[1] + dy * MM])
            except Exception:
                return False
        return True

    def _create_view(self, drw, path, key, first, x_mm, y_mm, parent=None):
        """key: front/top/side/iso. Projected views use CreateUnfoldedViewAt3 to keep the projection alignment with the front view."""
        if parent is not None and key in ("top", "side"):
            drw.ClearSelection2(True)
            sel = try_call(drw.Extension, "SelectByID2", fname(parent), "DRAWINGVIEW", 0.0, 0.0, 0.0, False, 0,
                           nothing(), 0)
            if sel:
                v = try_call(drw, "CreateUnfoldedViewAt3", x_mm * MM, y_mm * MM, 0.0, False)
                if v is not None:
                    return v
        names = {"front": VIEW_NAMES["front"], "iso": VIEW_NAMES["iso"],
                 "top": VIEW_NAMES["top"] if first else VIEW_NAMES["top"],
                 "side": VIEW_NAMES["left"] if first else VIEW_NAMES["right"]}[key]
        for nm in names:
            v = try_call(drw, "CreateDrawViewFromModelView3", path, nm, x_mm * MM, y_mm * MM, 0.0)
            if v is not None:
                return v
        return None

    def _arrange_dimensions(self, drw, views: dict, frame_rect, title_rect) -> dict:
        """Dimension cleanup: dimensions on the isometric view are hidden (GB practice); in the main views SolidWorks
        auto-arranges first, then every dimension text is collision-checked and pushed outside the view outline."""
        dims = drawing_dims(drw)
        name_to_key = {fname(v): k for k, v in views.items()}
        outlines = {k: self._outline_mm(v) for k, v in views.items()}
        hidden, moved = 0, 0
        per_view: dict[str, list] = {}
        for d in dims:
            key = name_to_key.get(d["owner"])
            if key is None:
                continue
            if key == "iso":
                ann = try_call(d["_dd"], "GetAnnotation")
                try:
                    ann.Visible = False
                    hidden += 1
                except Exception:
                    pass
                continue
            per_view.setdefault(key, []).append(d)
        for key, ds in per_view.items():
            drw.ClearSelection2(True)
            for d in ds:
                ann = try_call(d["_dd"], "GetAnnotation")
                if ann is not None:
                    try_call(ann, "Select3", True, nothing())
            if try_call(drw.Extension, "AlignDimensions", 0, 0.0) is None:
                try_call(drw.Extension, "AlignDimensions", 0)
            drw.ClearSelection2(True)
        placed_boxes = []
        for key in ("front", "top", "side"):
            ds = per_view.get(key) or []
            vr = outlines.get(key)
            if not ds or not vr:
                continue
            labels = []
            for i, d in enumerate(ds):
                ann = try_call(d["_dd"], "GetAnnotation")
                pos = floats(try_call(ann, "GetPosition")) if ann is not None else None
                if not pos:
                    continue
                w, h = label_size(d["value"], d["kind"])
                labels.append({"id": i, "x": pos[0] / MM, "y": pos[1] / MM, "w": w, "h": h,
                               "radial": d["kind"] in ("diameter", "radius"), "_ann": ann})
            blockers = [r for k, r in outlines.items() if k != key and r] + [title_rect] + placed_boxes
            res = place_labels([{k: v for k, v in L.items() if k != "_ann"} for L in labels], vr, blockers, frame_rect)
            for L in labels:
                x, y = res[L["id"]]
                ok = try_call(L["_ann"], "SetPosition2", x * MM, y * MM, 0.0)
                if ok is None:
                    ok = try_call(L["_ann"], "SetPosition", x * MM, y * MM, 0.0)
                moved += 1 if ok is not None else 0
                placed_boxes.append((x - L["w"] / 2, y - L["h"] / 2, x + L["w"] / 2, y + L["h"] / 2))
        return {"imported": len(dims), "arranged": moved, "hidden_on_iso": hidden}

    def make_drawing(self, model, ctx, t, sheet, projection, views, scale, import_dims, frame="auto",
                     sheet_format=None, title=None):
        app = self.app
        path = try_call(model, "GetPathName") or ""
        notes = []
        if not path:
            target = self.out_path(ctx.name, EXT_OF[t])
            if target.exists():
                target = self.out_path(f"{ctx.name}_{time.strftime('%H%M%S')}", EXT_OF[t])
            self._save_as(model, target, as_copy=False)
            self.rekey(model, ctx)
            path = str(target)
            notes.append(f"模型未保存，已先保存到 {target}")
        first = str(projection).lower() in ("first", "第一角", "1")
        want = []
        for v in (views or ["front", "top", "side", "iso"]):
            k = {"left": "side", "right": "side", "左视": "side", "右视": "side", "主视": "front", "俯视": "top",
                 "等轴测": "iso", "isometric": "iso"}.get(str(v).lower(), str(v).lower())
            if k in ("front", "top", "side", "iso") and k not in want:
                want.append(k)
        if "front" not in want:
            want.insert(0, "front")
        box = part_box(model) or floats(try_call(model, "GetBox", 0)) or [0, 0, 0, 0.1, 0.1, 0.1]
        dx, dy, dz = [max((box[i + 3] - box[i]) / MM, 1.0) for i in range(3)]
        sizes = {"front": (dx, dy), "top": (dx, dz), "side": (dz, dy),
                 "iso": (0.71 * (dx + dz), 0.82 * dy + 0.41 * (dx + dz))}
        fixed = None
        if scale:
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:：]\s*(\d+(?:\.\d+)?)\s*", str(scale))
            if not m:
                raise SwError(f"比例格式错误 {scale}", "INVALID_RECIPE", "如 1:2、2:1")
            fixed = (float(m.group(1)), float(m.group(2)))
        sheet_key = str(sheet or "auto").upper()
        try:
            plan = choose_sheet(sizes, want, projection, fixed) if sheet_key == "AUTO" else \
                plan_layout(sheet_key, sizes, want, projection, fixed)
        except ValueError as e:
            raise SwError(str(e), "INVALID_RECIPE", "")
        if plan is None:
            raise SwError(f"{sheet_key} 图幅放不下这些视图", "INVALID_RECIPE", "换更大图幅、减小比例或用 sheet=\"auto\"")
        fr = plan["frame"]
        sheet_key = plan["sheet"]
        num, den = plan["scale"]
        penum = GB_PAPER_ENUM[sheet_key]
        w_m, h_m = fr["width"] * MM, fr["height"] * MM
        tpl = self.find_template_kind(app, SW_DOC_DRW)
        drw = None
        for args in ((tpl, penum, w_m, h_m), (tpl, 12, w_m, h_m), (tpl, 0, 0.0, 0.0)):
            drw = try_call(app, "NewDocument", *args)
            if drw is not None:
                break
        if drw is None:
            raise SwError("新建工程图失败", "COM_ERROR", f"检查工程图模板 {tpl}")
        # ---- sheet: frame / title block / scale / projection ----
        fmt = None if str(frame).lower() in ("gb", "drawn", "绘制") else self._find_sheet_format(sheet_key, sheet_format)
        sh = try_call(drw, "GetCurrentSheet")
        sh_name = (try_call(sh, "GetName") if sh is not None else None) or "图纸1"
        setup = try_call(drw, "SetupSheet5", sh_name, penum, 12 if fmt else 13, num, den, first, fmt or "",
                         w_m, h_m, "默认", True)
        if setup is None:
            setup = try_call(drw, "SetupSheet4", sh_name, penum, 12 if fmt else 13, num, den, first, fmt or "",
                             w_m, h_m, "默认")
        if sh is not None and try_call(sh, "SetScale", num, den, first, False) is None:
            try_call(sh, "SetScale", num, den, first)
        mp = mass_props(model)
        mat = ""
        try:
            mid = str(model.MaterialIdName or "")
            mat = mid.split("|")[1] if "|" in mid else mid
        except Exception:
            pass
        mprops = {}
        try:
            mprops = self.props_get(model)
        except Exception:
            pass
        tv = dict(title or {})
        values = {"name": tv.get("name") or mprops.get("名称") or ctx.name,
                  "code": tv.get("code") or mprops.get("代号") or mprops.get("图样代号") or "",
                  "material": tv.get("material") or mprops.get("材料") or mat,
                  "weight": tv.get("weight") or (f"{mp['mass']:.3g}kg" if mp and mp.get("density") and not mp.get("mass_invalid") and
                                                 abs(mp["density"] - 1000) > 1e-6 else ""),
                  "scale": f"{num:g}:{den:g}", "designer": tv.get("designer") or mprops.get("设计") or "",
                  "company": tv.get("company") or mprops.get("单位名称") or "",
                  "date": tv.get("date") or time.strftime("%Y-%m-%d")}
        if fmt and setup is not None and setup is not False:
            frame_mode = f"SolidWorks 图纸格式 {Path(fmt).name}"
            try:
                self.props_set(drw, {"名称": values["name"], "图样名称": values["name"], "代号": values["code"],
                                     "图样代号": values["code"], "材料": values["material"], "设计": values["designer"],
                                     "日期": values["date"], "单位名称": values["company"], "重量": values["weight"]})
            except Exception as e:  # noqa: BLE001
                notes.append(f"标题栏属性写入失败：{err_text(e)}")
        else:
            n = self._draw_gb_frame(drw, fr, values)
            frame_mode = f"按 GB/T 14689 / GB/T 10609.1 绘制（{n} 个元素）"
            if fmt and (setup is None or setup is False):
                notes.append(f"找到图纸格式 {fmt} 但加载失败，已改为自绘图框")
        # ---- views: create → measure actual outlines → re-plan → move into place ----
        created: dict = {}
        c = plan["centers"]
        front = self._create_view(drw, path, "front", first, *c["front"])
        if front is None:
            raise SwError("主视图创建失败", "COM_ERROR", "检查模型文件能否单独打开")
        created["front"] = front
        for key in ("top", "side"):
            if key in want and key in c:
                v = self._create_view(drw, path, key, first, *c[key], parent=front)
                if v is not None:
                    created[key] = v
                else:
                    notes.append(f"{key} 视图创建失败")
        if "iso" in want and "iso" in c:
            v = self._create_view(drw, path, "iso", first, *c["iso"])
            if v is not None:
                created["iso"] = v
        elif "iso" in want:
            notes.append("等轴测图因图幅空间不足未放置；可指定更大图幅")
        s0 = num / den
        real = dict(sizes)
        for key, v in created.items():
            o = self._outline_mm(v)
            if o and key != "iso":
                real[key] = ((o[2] - o[0]) / s0, (o[3] - o[1]) / s0)
            elif o:
                real["iso"] = ((o[2] - o[0]) / s0, (o[3] - o[1]) / s0)
        plan2 = plan_layout(sheet_key, real, [k for k in want if k in created], projection, fixed) or plan
        if plan2["scale"] != plan["scale"]:
            num, den = plan2["scale"]
            if sh is not None and try_call(sh, "SetScale", num, den, first, False) is None:
                try_call(sh, "SetScale", num, den, first)
        c2 = plan2["centers"]
        if "iso" in created and plan2.get("iso_factor") and plan2["iso_factor"] < 1:
            v = created["iso"]
            try:
                v.UseSheetScale = False
                v.ScaleDecimal = num / den * plan2["iso_factor"]
            except Exception:
                try_call(v, "SetScale2", num, den * (1 / plan2["iso_factor"]))
        for key in ("front", "top", "side", "iso"):
            if key in created and key in c2:
                self._move_view(created[key], c2[key])
        # ---- dimensions ----
        dim_info = {"imported": 0, "arranged": 0, "hidden_on_iso": 0}
        if import_dims:
            got = 0
            for types in (32768, 8, 32768 | 8):
                res = try_call(drw, "InsertModelAnnotations3", 0, types, True, False, False, True)
                if res:
                    got = len(res)
                    break
            if got:
                dim_info = self._arrange_dimensions(drw, created, fr["frame"], fr["title"])
            else:
                notes.append("模型里没有可导入的尺寸（Recipe 建的零件草图不带尺寸，只有特征尺寸）")
        self.rebuild(drw)
        try_call(drw, "ViewZoomtofit2")
        dctx = self.ctx_for(drw)
        dctx.name = f"{ctx.name}_工程图"
        dctx.view_keys = {k: fname(v) for k, v in created.items()}   # [V3.6] drawing_edit 用 front/top/side/iso 称呼视图
        layout_out = {k: [round(v[0], 1), round(v[1], 1)] for k, v in c2.items() if k in created}
        return drw, dctx, {"source": path, "sheet": sheet_key, "scale": f"{num:g}:{den:g}",
                           "projection": "第一角" if first else "第三角", "frame": frame_mode,
                           "views": list(created), "view_centers_mm": layout_out,
                           "iso_scale_factor": plan2.get("iso_factor"), "dimensions": dim_info,
                           "title_block": values, "notes": notes}

    def create_drawing(self, source, sheet, projection, views, scale, import_dims, save_as, export, preview,
                       frame="auto", sheet_format=None, title=None):
        t0 = time.time()
        if source:
            model, ctx, t = self.open_doc(source)
        else:
            model, ctx, t = self.active_doc((1, 2))
        if t == SW_DOC_DRW:
            raise SwError("当前已是工程图", "WRONG_DOC_TYPE", "切换到零件或装配体，或用 source 指定文件")
        drw, dctx, info = self.make_drawing(model, ctx, t, sheet, projection, views, scale, import_dims, frame,
                                            sheet_format, title)
        files = []
        if save_as:
            target = self.out_path(save_as, ".SLDDRW")
            if target.exists():
                raise SwError(f"文件已存在：{target}", "FILE_EXISTS", "换文件名")
            self._save_as(drw, target, as_copy=False)
            self.rekey(drw, dctx)
            files.append(str(target))
        for fmt in export or []:
            f = str(fmt).lower()
            if f not in DRAWING_FORMATS:
                raise SwError(f"工程图只能导出 {sorted(DRAWING_FORMATS)}", "INVALID_RECIPE", "")
            target = self.out_path(save_as or dctx.name, EXPORT_EXT[f])
            self._save_as(drw, target, as_copy=True)
            files.append(str(target))
        info["files"] = files
        return self.doc_result(drw, dctx, info, preview, t0)

    def set_tolerances(self, items: list):
        model, ctx, t = self.active_doc((1, 3))
        dims = self.all_dims(model, t)
        if t != SW_DOC_DRW:
            self.backup(model)
        out = []
        for it in items:
            try:
                if not isinstance(it, dict) or not _num(it.get("value")):
                    raise SwError(f"公差项需要 value：{it}", "INVALID_RECIPE", "")
                hits = filter_dims(dims, it["value"], it.get("kind"), it.get("feature"), it.get("name_contains"),
                                   float(it.get("tolerance", 0.01)))
                if not hits:
                    raise SwError(f"没有值为 {it['value']} 的尺寸", "DIMENSION_NOT_FOUND", "先 find_dimensions",
                                  candidates=sorted({d["value"] for d in dims})[:80])
                suffix = None
                if it.get("fit"):
                    z = iso286(float(it["value"]), it["fit"])
                    lo, hi, ttype, suffix = z["lower"], z["upper"], SW_TOL_BILAT, z["code"]
                elif "symmetric" in it:
                    v = abs(float(it["symmetric"]))
                    lo, hi, ttype = -v, v, SW_TOL_SYMMETRIC
                elif "upper" in it and "lower" in it:
                    lo, hi, ttype = float(it["lower"]), float(it["upper"]), SW_TOL_BILAT
                    if lo > hi:
                        raise SwError("lower 不能大于 upper", "INVALID_RECIPE", "")
                else:
                    raise SwError("需要 fit（如 H7），或 symmetric，或 upper+lower", "INVALID_RECIPE", "")
                applied = []
                for d in hits:
                    ok = self._apply_tol(d["_dim"], ttype, lo * MM, hi * MM)
                    if ok and suffix:
                        try_call(d["_dd"], "SetText", SW_DIM_TEXT_SUFFIX, f" {suffix}")
                    applied.append({"name": d["name"], "ok": ok})
                out.append({"value": it["value"], "fit": suffix, "upper": hi, "lower": lo, "applied": applied,
                            "success": all(a["ok"] for a in applied)})
            except (SwError, ValueError) as e:
                out.append({"value": it.get("value") if isinstance(it, dict) else None, "success": False,
                            "error": str(e), "code": getattr(e, "code", "INVALID_RECIPE")})
        self.rebuild(model)
        try_call(model, "GraphicsRedraw2")
        return {"success": all(o["success"] for o in out), "results": out}

    @staticmethod
    def _apply_tol(dim, ttype, lo, hi) -> bool:
        tol = None
        try:
            tol = dim.Tolerance
        except Exception:
            tol = None
        if tol is not None:
            try:
                tol.Type = ttype
            except Exception:
                try_call(tol, "SetType", ttype)
            r = try_call(tol, "SetValues2", lo, hi, 2, nothing())
            if r is None:
                r = try_call(tol, "SetValues", lo, hi)
            if r is not None and r is not False:
                return True
        if try_call(dim, "SetToleranceType", ttype) is not None:
            r = try_call(dim, "SetToleranceValues", lo, hi)
            return r is not None and r is not False
        return False
