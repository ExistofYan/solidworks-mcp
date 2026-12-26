# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】拉伸、切除、旋转
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderExtrude:  # [模块化]
    """拉伸、切除、旋转"""  # [模块化]

    # ---- extrude / cut ----
    def op_extrude(self, op):
        self._extrude(op, cut=False)

    def op_cut(self, op):
        self._extrude(op, cut=True)

    def _extrude(self, op, cut):
        if extrude_is_ext(op):                               # [V3.8] 到面、双向、拔模、起始偏移、只切指定实体
            return _extrude_ext(self, op, cut)
        m, fm = self.model, self.model.FeatureManager
        sid, sname = self._sketch_ref(op)
        end = op.get("end", "blind")
        depth = float(op.get("depth", 10)) * MM
        rev = bool(op.get("reverse", False))
        single = end != "through_all_both"
        t1 = END_COND["through_all"] if end.startswith("through_all") else END_COND[end]
        t2 = t1 if not single else 0
        merge = bool(op.get("merge", True))

        def make(flip, dirr):
            select_feature(m, sname)
            if cut:
                return call(fm, "FeatureCut4", single, False, dirr, t1, t2, depth, depth,
                            False, False, False, False, 0.0, 0.0, False, False, False, False,
                            False, True, True, True, True, False, 0, 0.0, False, False)
            return call(fm, "FeatureExtrusion3", single, flip, dirr, t1, t2, depth, depth,
                        False, False, False, False, 0.0, 0.0, False, False, False, False,
                        merge, True, True, 0, 0.0, False)

        feat, errors = None, []
        if cut:
            if not _bodies(m):
                raise SwError("切除前没有实体", "FEATURE_FAILED", "先拉伸或旋转出实体")
            v0 = volume(m) if self.sess.facecount_ok is not True else None
            for dirr in ([rev, not rev] if single else [False]):
                try:
                    f = make(False, dirr)
                except Exception as e:
                    errors.append(err_text(e))
                    continue
                if f is None:
                    errors.append(f"方向 dir={dirr} 未生成特征")
                    continue
                if self._cut_ok(f, v0):
                    feat = f
                    if dirr != rev:
                        self.log("切除方向已自动反向")
                    break
                delete_feature_obj(m, f, absorbed=False)
                errors.append(f"方向 dir={dirr} 没有切到材料")
        else:
            meta = self.ctx.sketch_meta.get(sid)
            tries = [(False, True), (True, False)] if rev else [(False, False), (False, True), (True, False)]
            for flip, dirr in tries:
                try:
                    f = make(flip, dirr)
                except Exception as e:
                    errors.append(err_text(e))
                    continue
                if f is None:
                    errors.append(f"flip={flip} dir={dirr} 返回空")
                    continue
                ok = True if end == "midplane" else self._direction_ok(meta, depth, rev)
                if ok is not False:
                    feat = f
                    break
                errors.append(f"flip={flip} dir={dirr} 方向与预期相反，已撤销")
                delete_feature_obj(m, f, absorbed=False)
        if feat is None:
            raise SwError(f"{'切除' if cut else '拉伸'}失败", "FEATURE_FAILED",
                          "检查草图是否为闭合轮廓、深度是否合理、切除方向上是否有材料", attempts=errors[:6])
        if cut:
            check_cut_walls(self, op, feat)                  # [V3.10] 孔壁不完整就撤销
        if cut and op.get("hint"):
            self.warnings.append(op["hint"])
        name = self._name(feat, op)
        self.log(f"{'切除' if cut else '拉伸'} {name}：end={end} depth={depth / MM:g}mm")

    def _cut_ok(self, f, v0) -> bool:
        """Did the cut remove material? Prefer the feature's face count (cheap), fall back to a volume comparison."""
        fc = try_call(f, "GetFaceCount")
        if isinstance(fc, int) and not isinstance(fc, bool):
            self.sess.facecount_ok = True
            return fc > 0
        self.sess.facecount_ok = False
        if v0 is None:
            return True
        return v0 - volume(self.model) > 1e-12

    def _direction_ok(self, meta, depth, want_rev):
        """Compare the part's extent along the sketch normal: True/False/None (cannot tell)."""
        box = part_box(self.model)
        if not meta or not box:
            return None
        n = meta["normal"]
        k = dominant_axis(n)
        if abs(n[k]) < 0.999:
            return None
        s = 1.0 if n[k] > 0 else -1.0
        o = meta["origin"][k]
        ext_pos = box[3 + k] if s > 0 else box[k]   # extreme along +n
        ext_neg = box[k] if s > 0 else box[3 + k]   # extreme along -n
        fwd = abs(ext_pos - (o + s * depth)) < 1e-5
        bwd = abs(ext_neg - (o - s * depth)) < 1e-5
        if fwd and not bwd:
            return not want_rev
        if bwd and not fwd:
            return want_rev
        return None

    # ---- revolve ----
    def op_revolve(self, op):
        m, fm = self.model, self.model.FeatureManager
        _, sname = self._sketch_ref(op)
        cut = bool(op.get("cut", False))
        ang = float(op.get("angle", 360)) * DEG
        v0 = volume(m) if cut and self.sess.facecount_ok is not True else None
        select_feature(m, sname)
        merge = bool(op.get("merge", True))
        f = call(fm, "FeatureRevolve2", True, True, False, cut, bool(op.get("reverse", False)), False,
                 0, 0, ang, 0.0, False, False, 0.0, 0.0, 0, 0.0, 0.0, merge, True, True)
        if f is None or (cut and not self._cut_ok(f, v0)):
            raise SwError("旋转失败", "FEATURE_FAILED",
                          "草图需包含且只包含一条 centerline 作为轴，轮廓闭合且不跨越轴线")
        self.log(f"旋转 {self._name(f, op)}：{op.get('angle', 360)}°")
