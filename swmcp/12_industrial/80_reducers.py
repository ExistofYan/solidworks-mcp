# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】零部件定位与一键减速机
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def matrix_deviation(a, b) -> tuple[float, float]:
    """两个 SolidWorks 变换矩阵的差：(原点距离 mm, 旋转矩阵元素最大差)。"""
    return (v_len(v_sub(a[9:12], b[9:12])) / MM, max(abs(x - y) for x, y in zip(a[:9], b[:9])))


class _V3Reducers:  # [模块化]
    """一键减速机"""  # [模块化]

    # ---- V3.1: component placement with rotation + one-click reducers ----
    def place_component(self, asm, path: str, pos_mm, rot_deg: float = 0.0):
        x, y, z = [float(v) * MM for v in pos_mm]
        comp = try_call(asm, "AddComponent5", str(path), 0, "", False, "", x, y, z)
        if comp is None:
            comp = try_call(asm, "AddComponent4", str(path), "", x, y, z)
        if comp is None:
            raise SwError(f"插入 {Path(path).name} 失败", "FEATURE_FAILED", "")
        # [V3.4 修正] AddComponent4/5 的 X/Y/Z 是零件“包围盒中心”的位置，不是零件原点，
        # 所以不旋转时也必须再写一次变换矩阵，否则刚轮、行星架等会沿轴向错位。
        # rotation in the sketch 2D (X,Z) frame: X' = cX - sZ, Z' = sX + cZ (rotation about the Y axis)
        c, s_ = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
        data = [c, 0.0, s_, 0.0, 1.0, 0.0, -s_, 0.0, c, x, y, z, 1.0, 0.0, 0.0, 0.0]
        ok = self.set_component_matrix(comp, data)
        return comp, ok

    def set_component_matrix(self, comp, data: list) -> bool:
        """[V3.4] 写入零部件的 16 位变换矩阵并读回核对（原点误差 ≤ 0.001 mm 且姿态一致才算成功）。"""
        mu = try_call(self.app, "GetMathUtility")
        xf = try_call(mu, "CreateTransform", arr_r8(data)) if mu is not None else None
        if xf is None:
            return False

        def reached():
            got = self.component_matrix(comp)
            return got is not None and matrix_deviation(got, data)[0] <= 1e-3 and matrix_deviation(got, data)[1] <= 1e-4
        try:
            comp.Transform2 = xf
        except Exception:
            pass
        if not reached():
            try_call(comp, "SetTransformAndSolve2", xf)
        return reached()

    @staticmethod
    def component_matrix(comp):
        try:
            m = floats(comp.Transform2.ArrayData)
            return m if m and len(m) >= 12 else None
        except Exception:
            return None

    def _build_part_file(self, folder: Path, filename: str, ops: list[dict], logs: list[str]) -> str:
        rec, nops = normalize_recipe({"name": filename, "ops": ops})
        model, ctx = self.new_part(filename)
        b = Builder(self, model, ctx, logs)
        with self.fast_mode(model):
            b.run(nops)
        self.rebuild(model)
        target = folder / (safe_name(filename) + ".SLDPRT")
        self._save_as(model, target, as_copy=False)
        self.rekey(model, ctx)
        ctx.saved_path = str(target)
        (folder / (safe_name(filename) + ".recipe.json")).write_text(
            json.dumps(self.recipe_of(ctx), ensure_ascii=False, indent=2), encoding="utf-8")
        try_call(self.app, "CloseDoc", call(model, "GetTitle"))
        self.parts.pop(ctx.title, None)
        logs.append(f"零件 {target.name} 完成（{len(nops)} 步）")
        return str(target)

    def build_reducer(self, rtype: str, prm: dict, name: str | None, preview: bool):
        t0 = time.time()
        self.connect()
        rtype = {"谐波": "harmonic", "行星": "planetary", "摆线": "cycloid"}.get(rtype, rtype)
        folder = save_folder() / f"{safe_name(name or rtype)}_{time.strftime('%Y%m%d_%H%M%S')}"
        ensure_folder(folder)
        logs: list[str] = []
        placements: list[tuple[str, list, float]] = []
        design: dict = {}
        if rtype == "planetary":
            m = float(prm.get("module", 1))
            n = int(prm.get("planets", 3))
            design = planetary_design(prm.get("ratio"), m, n, prm.get("sun_teeth"), prm.get("planet_teeth"),
                                      float(prm.get("max_error", 0.03)))
            bst, ph = design["best"], design["phases"]
            zs, zp, zr = bst["sun_teeth"], bst["planet_teeth"], bst["ring_teeth"]
            b = float(prm.get("face_width", max(8 * m, 6)))
            a = design["geometry"]["center_distance"]
            pin_d = float(prm.get("planet_bore", round(max(0.35 * m * zp, 3), 1)))
            sun_bore = prm.get("sun_bore", round(max(0.4 * m * zs - 2 * m, 3), 1) if zs * m > 12 else None)
            ring_od = float(prm.get("ring_outer_diameter", design["geometry"]["ring_suggested_outer_diameter"]))
            ct = float(prm.get("carrier_thickness", max(0.6 * b, 4)))
            sun = self._build_part_file(folder, "太阳轮", expand_template("spur_gear", {
                "module": m, "teeth": zs, "face_width": b, "bore": sun_bore}, "s_"), logs)
            planet = self._build_part_file(folder, "行星轮", expand_template("spur_gear", {
                "module": m, "teeth": zp, "face_width": b, "bore": pin_d, "keyway": False}, "p_"), logs)
            ring = self._build_part_file(folder, "内齿圈", expand_template("internal_gear", {
                "module": m, "teeth": zr, "face_width": b, "outer_diameter": ring_od,
                "rotation": ph["ring_rotation_deg"]}, "r_"), logs)
            carrier = self._build_part_file(folder, "行星架", _reducer_template("planet_carrier", {
                "center_distance": a, "planets": n, "pin_hole_diameter": pin_d, "thickness": ct}, lambda x: "c_" + x),
                logs)
            placements = [(sun, [0, 0, 0], 0.0), (ring, [0, 0, 0], 0.0), (carrier, [0, -ct - 1.0, 0], 0.0)]
            for pl in ph["planets"]:
                th = math.radians(pl["position_deg"])
                placements.append((planet, [a * math.cos(th), 0, a * math.sin(th)], pl["spin_deg"]))
        elif rtype == "harmonic":
            design = harmonic_design(float(prm.get("ratio", 100)), prm.get("pitch_diameter"), prm.get("module"),
                                     float(prm.get("pressure_angle", 20)))
            m, zf, zc = design["module"], design["flexspline_teeth"], design["circular_spline_teeth"]
            fx = design["flexspline"]
            L, bw = float(prm.get("cup_length", fx["cup_length"])), float(prm.get("tooth_width", fx["tooth_width"]))
            fs = self._build_part_file(folder, "柔轮", _reducer_template("flexspline", {
                "module": m, "teeth": zf, "cup_length": L, "tooth_width": bw, "wall": float(prm.get("wall") or fx["wall"]),
                "bottom_thickness": float(prm.get("bottom_thickness") or fx["bottom_thickness"])}, lambda x: "f_" + x), logs)
            cs = self._build_part_file(folder, "刚轮", _reducer_template("circular_spline", {
                "module": m, "teeth": zc, "face_width": bw,
                "outer_diameter": float(prm.get("outer_diameter", design["circular_spline"]["suggested_outer_diameter"]))},
                lambda x: "c_" + x), logs)
            wg = design["wave_generator"]
            cam_bore = prm.get("input_bore", round(0.25 * design["pitch_diameter"], 1))
            cam = self._build_part_file(folder, "波发生器凸轮", _reducer_template("wave_generator", {
                "major_axis": wg["major_axis"] - 2 * float(prm.get("bearing_thickness", 0)),
                "minor_axis": wg["minor_axis"] - 2 * float(prm.get("bearing_thickness", 0)),
                "thickness": bw, "bore": cam_bore}, lambda x: "w_" + x), logs)
            placements = [(fs, [0, 0, 0], 0.0), (cs, [0, L - bw, 0], 0.0), (cam, [0, L - bw, 0], 0.0)]
        elif rtype == "cycloid":
            design = cycloid_design(prm.get("pins"), prm.get("ratio"), prm.get("pin_circle_diameter"),
                                    prm.get("pin_diameter"), prm.get("eccentricity"))
            N, e = design["pins"], design["eccentricity"]
            pcd, pin_d = design["pin_circle_diameter"], design["pin_diameter"]
            sg = design["suggested"]
            t = float(prm.get("disc_thickness", sg["disc_thickness"]))
            gap = 0.5
            H = 2 * t + gap
            disc = self._build_part_file(folder, "摆线轮", _reducer_template("cycloid_disc", {
                "pins": N, "pin_circle_diameter": pcd, "pin_diameter": pin_d, "eccentricity": e, "thickness": t,
                "center_bore": float(prm.get("center_bore", sg["center_bore"])),
                "output_holes": int(prm.get("output_holes", sg["output_holes"])),
                "output_pcd": float(prm.get("output_pcd", sg["output_pcd"])),
                "output_pin_diameter": float(prm.get("output_pin_diameter", sg["output_pin_diameter"]))},
                lambda x: "d_" + x), logs)
            housing = self._build_part_file(folder, "针齿壳", _reducer_template("pin_housing", {
                "pins": N, "pin_circle_diameter": pcd, "pin_diameter": pin_d, "thickness": H,
                "outer_diameter": float(prm.get("housing_outer_diameter", sg["housing_outer_diameter"]))},
                lambda x: "h_" + x), logs)
            pin = self._build_part_file(folder, "针齿销", expand_template("cylinder", {
                "diameter": pin_d, "height": H}, "n_"), logs)
            pose2 = design["second_disc"]
            placements = [(housing, [0, 0, 0], 0.0), (disc, [e, 0, 0], 0.0),
                          (disc, [pose2["center"][0], t + gap, pose2["center"][1]], pose2["spin_deg"])]
            for k in range(N):
                ang = 2 * math.pi * k / N
                placements.append((pin, [pcd / 2 * math.cos(ang), 0, pcd / 2 * math.sin(ang)], 0.0))
        else:
            raise SwError(f"未知减速器类型 {rtype}", "INVALID_RECIPE", "harmonic（谐波）/ planetary（行星）/ cycloid（单级摆线）；MRV 整机用 harmonic_run，topology=rv")
        # assembly
        tpl = self.find_template_kind(self.app, SW_DOC_ASM)
        asm = call(self.app, "NewDocument", tpl, 0, 0.0, 0.0)
        if asm is None:
            raise SwError("新建装配体失败", "COM_ERROR", "")
        actx = self.ctx_for(asm)
        actx.name = safe_name(name or rtype)
        opened = set()
        names, rot_fail = [], 0
        for path, pos, rot in placements:
            if path not in opened:
                doc, _, _ = self.open_doc(path)
                opened.add(path)
                self.activate(asm)
            comp, ok = self.place_component(asm, path, pos, rot)
            names.append(str(getattr(comp, "Name2", Path(path).stem)))
            rot_fail += 0 if ok else 1
        for path in opened:
            d = try_call(self.app, "GetOpenDocumentByName", path)
            if d is not None and d is not asm:
                try_call(self.app, "CloseDoc", call(d, "GetTitle"))
        self.activate(asm)
        for c in (try_call(asm, "GetComponents", True) or ()):
            asm.ClearSelection2(True)
            if try_call(c, "Select4", False, nothing(), False) is not None:
                try_call(asm, "FixComponent")
        asm.ClearSelection2(True)
        target = folder / (safe_name(name or rtype) + ".SLDASM")
        self._save_as(asm, target, as_copy=False)
        self.rekey(asm, actx)
        if rot_fail:
            logs.append(f"有 {rot_fail} 个零部件的旋转相位未能设置（可能需要手动转动对齐齿）")
        files = sorted(str(p) for p in folder.iterdir())
        return self.doc_result(asm, actx, {"reducer": rtype, "design": design, "folder": str(folder),
                                           "assembly": str(target), "components": names, "files": files,
                                           "logs": logs}, preview, t0)
