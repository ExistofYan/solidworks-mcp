# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】圆角、倒角、抽壳、基准面、材料等（多签名回退）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderGeneric:  # [模块化]
    """圆角、倒角、抽壳、基准面、材料等"""  # [模块化]

    # ---- generic: try several API signatures ----
    def _try_feature(self, label, select_fn, calls, marks=(1, 0)):
        m = self.model
        before = feature_count(m)
        errors = []
        for mark in marks:
            for desc, fn in calls:
                try:
                    select_fn(mark)
                    fn()
                except Exception as e:
                    errors.append(f"{desc}/mark{mark}: {err_text(e)[:120]}")
                    continue
                if feature_count(m) > before:
                    m.ClearSelection2(True)
                    return last_feature(m), f"{desc}/mark{mark}"
                errors.append(f"{desc}/mark{mark}: 未生成特征")
        m.ClearSelection2(True)
        raise SwError(f"{label}失败", "FEATURE_FAILED", "尝试减小半径/距离，或确认所选边/面正确", attempts=errors[:8])

    def op_fillet(self, op):
        m, fm = self.model, self.model.FeatureManager
        r = float(op["radius"]) * MM
        edges = resolve_edges(m, op["edges"])
        E = empty()
        calls = [
            ("FeatureFillet3", lambda: call(fm, "FeatureFillet3", 195, r, 0.0, 0.0, 0, 0, 0, E, E, E, E, E, E, E)),
            ("FeatureFillet3b", lambda: call(fm, "FeatureFillet3", 195, r, 0.0, 0.0, 0, 0, 0, 0, E, E, E, E, E, E, E)),
            ("ModelDoc.FeatureFillet", lambda: call(m, "FeatureFillet", 195, r, 0, 0, E, E, E)),
            ("FeatureManager.FeatureFillet", lambda: call(fm, "FeatureFillet", 195, r, 0, 0, E, E, E)),
        ]
        f, how = self._try_feature("圆角", lambda mark: select_records(m, edges, "EDGE", mark, "mid"), calls)
        self.log(f"圆角 {self._name(f, op)}：R{op['radius']} × {len(edges)} 条边 ({how})")

    def op_chamfer(self, op):
        m, fm = self.model, self.model.FeatureManager
        d = float(op["distance"]) * MM
        a = float(op.get("angle", 45)) * DEG
        edges = resolve_edges(m, op["edges"])
        calls = [(f"InsertFeatureChamfer/opt{o}",
                  (lambda o=o: call(fm, "InsertFeatureChamfer", o, 1, d, a, 0.0, 0.0, 0.0, 0.0)))
                 for o in (4, 0)]
        f, how = self._try_feature("倒角", lambda mark: select_records(m, edges, "EDGE", mark, "mid"),
                                   calls, marks=(0, 1))
        self.log(f"倒角 {self._name(f, op)}：{op['distance']}×{op.get('angle', 45)}° "
                 f"× {len(edges)} 条边 ({how})")

    def op_shell(self, op):
        m, fm = self.model, self.model.FeatureManager
        t = float(op["thickness"]) * MM
        out = bool(op.get("outward", False))
        faces = resolve_faces(m, op["remove_faces"])
        calls = [("FeatureManager.InsertFeatureShell", lambda: call(fm, "InsertFeatureShell", t, out)),
                 ("ModelDoc.InsertFeatureShell", lambda: call(m, "InsertFeatureShell", t, out))]
        f, how = self._try_feature("抽壳", lambda mark: select_records(m, faces, "FACE", mark), calls)
        self.log(f"抽壳 {self._name(f, op)}：壁厚 {op['thickness']}，移除 {len(faces)} 个面 ({how})")

    def op_plane(self, op):
        if plane_is_ext(op):                    # [V3.6] 角度基准面、实体面上的基准面
            return self._plane_ext(op)
        m, fm = self.model, self.model.FeatureManager
        base = self.sess.resolve_plane(m, self.ctx, op.get("base", "Top"))
        m.ClearSelection2(True)
        call(base, "Select2", False, 0)
        off = float(op["offset"])
        opts = SW_REFPLANE_DISTANCE | (SW_REFPLANE_FLIP if off < 0 else 0)
        f = call(fm, "InsertRefPlane", opts, abs(off) * MM, 0, 0.0, 0, 0.0)
        m.ClearSelection2(True)
        if f is None:
            raise SwError("创建基准面失败", "FEATURE_FAILED")
        self.ctx.planes[op["id"]] = self._name(f, op)
        self.log(f"基准面 {self.ctx.planes[op['id']]}：基于 {op.get('base', 'Top')} 偏移 {off}mm")
