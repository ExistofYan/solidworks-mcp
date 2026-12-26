# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】草图操作
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderSketch:  # [模块化]
    """草图操作"""  # [模块化]

    # ---- sketch ----
    def op_sketch(self, op):
        m = self.model
        m.ClearSelection2(True)
        on = op["on"]
        if isinstance(on, dict):
            faces = [r for r in resolve_faces(m, on["face"]) if r["type"] == "plane"]
            if not faces:
                raise SwError("草图只能画在平面上，所选面不是平面", "SELECTOR_EMPTY", "换一个平面选择器")
            face = max(faces, key=lambda r: r["area"])
            if len(faces) > 1:
                self.log(f"选择器匹配 {len(faces)} 个面，取面积最大的 #{face['index']}")
            select_records(m, [face], "FACE", 0)
        else:
            plane = self.sess.resolve_plane(m, self.ctx, on)
            if not call(plane, "Select2", False, 0):
                raise SwError(f"无法选中基准面 {on}", "SKETCH_FAILED")
        sm = m.SketchManager
        call(sm, "InsertSketch", True)
        sk = try_call(m, "GetActiveSketch2")
        if sk is None:
            raise SwError("进入草图失败（没有选中有效的平面）", "SKETCH_FAILED", "检查 on 参数")
        try:
            xf = Xform(self.app, sk)
            if op.get("origin") in ("center", "corner"):
                box = face["box"] if isinstance(on, dict) else part_box(m)
                if not box:
                    raise SwError("origin=center/corner 要先有实体", "INVALID_RECIPE", "第一个草图直接写零件坐标")
                xf.anchor(box, op["origin"])
                self.log(f"草图坐标从{'面中心' if op['origin'] == 'center' else '面左下角'}算：(0, 0) 对应零件坐标 {list(xf.shift)}")
            items = [(k, p) for k, e in enumerate(op.get("entities") or []) for p in expand_entity(e)]
            prims = [p for _, p in items]
            try:
                sm.AddToDB = True
            except Exception:
                pass
            try:
                drawn = [(k, p, self._draw(sm, xf, p)) for k, p in items]
            finally:
                try:
                    sm.AddToDB = False
                except Exception:
                    pass
            extra = self._sketch_tools(sk, xf, op, drawn) if sketch_needs_tools(op) else {}  # [V3.6] 约束/尺寸/偏移/剪裁
        except Exception:
            try_call(sm, "InsertSketch", True)  # leave sketch mode before re-raising
            raise
        call(sm, "InsertSketch", True)
        feat = try_call(m.Extension, "GetLastFeatureAdded")
        if feat is None or call(feat, "GetTypeName2") != "ProfileFeature":
            feat = None
            for f in iter_features(m):
                if call(f, "GetTypeName2") == "ProfileFeature":
                    feat = f
        if feat is None:
            raise SwError("草图创建后找不到草图特征", "SKETCH_FAILED")
        name = self._name(feat, op)
        self.ctx.sketches[op["id"]] = name
        self.ctx.sketch_meta[op["id"]] = {"origin": xf.origin, "normal": xf.normal, "holes": sketch_hole_circles(self, xf, op, prims), **extra}
        self.ctx.last_sketch = op["id"]
        self.log(f"草图 {name}：{len(prims)} 个实体，法向 {[round(v, 3) for v in xf.normal]}")

    def _draw(self, sm, xf, prim):
        k = prim[0]
        if k in ("line", "centerline"):
            a, b = xf.to_sketch(prim[1]), xf.to_sketch(prim[2])
            seg = call(sm, "CreateLine" if k == "line" else "CreateCenterLine", a[0], a[1], 0.0, b[0], b[1], 0.0)
        elif k == "circle":
            c = xf.to_sketch(prim[1])
            seg = call(sm, "CreateCircleByRadius", c[0], c[1], 0.0, prim[2] * MM)
        elif k == "arc3":
            s, e, mid = xf.to_sketch(prim[1]), xf.to_sketch(prim[2]), xf.to_sketch(prim[3])
            seg = call(sm, "Create3PointArc", s[0], s[1], 0.0, e[0], e[1], 0.0, mid[0], mid[1], 0.0)
        elif k == "point":
            p = xf.to_sketch(prim[1])
            seg = call(sm, "CreatePoint", p[0], p[1], 0.0)
        elif k == "spline":
            pts = [xf.to_sketch(q) for q in prim[1]]
            if prim[2]:
                pts.append(pts[0])
            flat = [v for q in pts for v in (q[0], q[1], 0.0)]
            seg = try_call(sm, "CreateSpline2", arr_r8(flat), False)
            if seg is None:
                seg = call(sm, "CreateSpline", arr_r8(flat))
        elif k == "ellipse":
            c, a, b = xf.to_sketch(prim[1]), xf.to_sketch(prim[2]), xf.to_sketch(prim[3])
            seg = call(sm, "CreateEllipse", c[0], c[1], 0.0, a[0], a[1], 0.0, b[0], b[1], 0.0)
        elif k == "text":
            seg = self._draw_text(xf, prim)   # [V3.6] 草图文字
        else:
            raise SwError(f"内部错误：未知图元 {k}", "SKETCH_FAILED")
        if seg is None:
            raise SwError(f"草图实体 {k} 创建失败：{prim[1:]}", "SKETCH_FAILED", "检查尺寸是否为 0、点是否重合")
        return seg

    def _sketch_ref(self, op):
        sid = op.get("sketch", "last")
        if sid == "last":
            sid = self.ctx.last_sketch
        if sid not in self.ctx.sketches:
            raise SwError(f"找不到草图 {sid!r}", "INVALID_RECIPE")
        return sid, self.ctx.sketches[sid]
