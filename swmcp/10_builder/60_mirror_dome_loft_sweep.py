# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】镜像、圆顶、放样、扫描
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderAdvanced:  # [模块化]
    """镜像、圆顶、放样、扫描"""  # [模块化]

    # ---- V2: mirror ----
    def op_mirror(self, op):
        m, fm = self.model, self.model.FeatureManager
        body_mode = bool(op.get("body", False))
        plane = op.get("plane", "Right")

        def select(_mark):
            m.ClearSelection2(True)
            if isinstance(plane, dict):
                faces = resolve_faces(m, plane["face"])
                select_records(m, faces[:1], "FACE", 2, append=True)
            else:
                call(self.sess.resolve_plane(m, self.ctx, plane), "Select2", True, 2)
            if body_mode:
                bodies = _bodies(m)
                data = try_call(m.SelectionManager, "CreateSelectData")
                if data is not None:
                    data.Mark = 256
                call(m.Extension, "MultiSelect2", arr_disp(bodies), True, data if data is not None else nothing())
            else:
                for ref in op["features"]:
                    call(self._feature_by_id(ref), "Select2", True, 1)
        calls = [("InsertMirrorFeature2", lambda: call(fm, "InsertMirrorFeature2", body_mode, False, True, False, 0)),
                 ("InsertMirrorFeature", lambda: call(fm, "InsertMirrorFeature", body_mode, False, True, False))]
        f, how = self._try_feature("镜像", select, calls, marks=(0,))
        check_copy_walls(self, op, f)
        self.log(f"镜像 {self._name(f, op)}：{'实体' if body_mode else op['features']} 关于 {plane} ({how})")

    # ---- V2: dome ----
    def op_dome(self, op):
        m, fm = self.model, self.model.FeatureManager
        h = float(op["height"]) * MM
        rev = bool(op.get("reverse", False))
        faces = resolve_faces(m, op["face"])
        face = max(faces, key=lambda r: r["area"])
        calls = [("FeatureManager.InsertDome", lambda: call(fm, "InsertDome", h, rev, False)),
                 ("ModelDoc.InsertDome", lambda: call(m, "InsertDome", h, rev, False))]
        f, how = self._try_feature("圆顶", lambda mark: select_records(m, [face], "FACE", mark), calls, marks=(0, 1))
        self.log(f"圆顶 {self._name(f, op)}：高 {op['height']} ({how})")

    # ---- V2: loft ----
    def op_loft(self, op):
        m, fm = self.model, self.model.FeatureManager
        merge = bool(op.get("merge", True))
        names = [self.ctx.sketches[s] for s in op["profiles"]]

        def select(mark):
            m.ClearSelection2(True)
            for k, n in enumerate(names):
                if not call(find_feature(m, n), "Select2", k > 0, mark):
                    raise SwError(f"无法选中轮廓 {n}", "FEATURE_FAILED")
        calls = [("InsertProtrusionBlend2", lambda: call(fm, "InsertProtrusionBlend2", False, True, False, 1.0, 0, 0,
                                                         1.0, 1.0, False, False, False, 0.0, 0.0, 0, merge, True, True, 0)),
                 ("InsertProtrusionBlend", lambda: call(fm, "InsertProtrusionBlend", False, True, False, 1.0, 0, 0,
                                                        1.0, 1.0, False, False, False, 0.0, 0.0, 0, merge, True, True))]
        f, how = self._try_feature("放样", select, calls, marks=(1, 0))
        self.log(f"放样 {self._name(f, op)}：{len(names)} 个轮廓 ({how})")

    # ---- V2: sweep (experimental) ----
    def op_sweep(self, op):
        m, fm = self.model, self.model.FeatureManager
        prof = self.ctx.sketches[op["profile"]]
        path = self.ctx.sketches[op["path"]]
        merge = bool(op.get("merge", True))

        def select(_mark):
            m.ClearSelection2(True)
            call(find_feature(m, prof), "Select2", False, 1)
            call(find_feature(m, path), "Select2", True, 4)
        calls = [("InsertProtrusionSwept4", lambda: call(fm, "InsertProtrusionSwept4", False, False, 0, False, False,
                                                         0, 0, False, 0.0, 0.0, 0, 0, merge, True, True, 0.0, True,
                                                         False, 0.0, 0)),
                 ("InsertProtrusionSwept3", lambda: call(fm, "InsertProtrusionSwept3", False, False, 0, False, False,
                                                         0, 0, False, 0.0, 0.0, 0, 0, merge, True, True, 0.0, True))]
        f, how = self._try_feature("扫描", select, calls, marks=(0,))
        self.log(f"扫描 {self._name(f, op)} ({how})")

    def op_material(self, op):
        res = self.sess.set_material(self.model, op["name"], op.get("database"))
        self.ctx.material = res["material"]
        self.log(f"材料：{res['material']}")

    def op_save(self, op):
        res = self.sess.save(self.model, self.ctx, op["filename"], op.get("export") or [],
                             bool(op.get("overwrite", False)))
        self.saved.append(res)
        self.log(f"已保存：{res['files']}")
