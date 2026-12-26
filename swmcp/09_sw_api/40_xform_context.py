# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）】草图坐标变换、零件上下文
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Sketch coordinate transform
# --------------------------------------------------------------------------
class Xform:
    """Convert model coordinates to sketch coordinates via ModelToSketchTransform, and
    get the sketch plane's model-space origin and normal."""

    def __init__(self, app, sketch):
        self.mu = call(app, "GetMathUtility")
        self.m2s = sketch.ModelToSketchTransform
        inv = call(self.m2s, "Inverse")
        self.origin = self._pt([0.0, 0.0, 0.0], inv)
        self.normal = v_norm(self._vec([0.0, 0.0, 1.0], inv))
        self._local = self._local_matrix()
        self.shift = None                                   # [V3.10] 草图 origin=center/corner：两个数的坐标要加上的量（mm）

    def _pt(self, p, xf):
        mp = call(self.mu, "CreatePoint", arr_r8(p))
        return floats(call(mp, "MultiplyTransform", xf).ArrayData)[:3]

    def _vec(self, v, xf):
        mv = call(self.mu, "CreateVector", arr_r8(v))
        return floats(call(mv, "MultiplyTransform", xf).ArrayData)[:3]

    def _local_matrix(self):
        """[V3.4 提速] 把变换矩阵读到 Python 里自己算，画齿形这类上千条线的草图时省掉大部分 COM 往返。
        先用 4 个点和 SolidWorks 的结果比对，任何一个不一致就返回 None，继续用原来的 COM 算法。"""
        try:
            a = floats(self.m2s.ArrayData)
            if not a or len(a) < 13:
                return None
            for p in ([0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.1, 0.0], [0.0, 0.0, 0.1]):
                if v_len(v_sub(self._mul(a, p), self._pt(p, self.m2s))) > 1e-9:
                    return None
            return a
        except Exception:
            return None

    @staticmethod
    def _mul(a, p):
        k = a[12] or 1.0
        return [k * (p[0] * a[i] + p[1] * a[3 + i] + p[2] * a[6 + i]) + a[9 + i] for i in range(3)]

    def to_model(self, pt_mm):
        if self.shift and len(pt_mm) == 2:
            pt_mm = (pt_mm[0] + self.shift[0], pt_mm[1] + self.shift[1])
        return map_point_to_model(pt_mm, self.origin, self.normal)

    def anchor(self, box, origin):
        """[V3.10] 把 (0,0) 放到 box（m）的中心或左下角（两个坐标都最小的角）。"""
        k = dominant_axis(self.normal)
        ij = [i for i in range(3) if i != k]
        self.shift = tuple(round((box[i] + box[i + 3]) / 2 / MM if origin == "center" else box[i] / MM, 4) for i in ij)

    def to_sketch(self, pt_mm):
        q = self.to_model(pt_mm)
        s = self._mul(self._local, q) if self._local else self._pt(q, self.m2s)
        return s[0], s[1]


# --------------------------------------------------------------------------
# Per-document context (the recipe is the part's "source code")
# --------------------------------------------------------------------------
class PartCtx:
    def __init__(self, title: str, foreign: bool = False):
        self.title = title
        self.name = Path(title).stem
        self.ops: list[dict] = []
        self.sketches: dict[str, str] = {}       # recipe id -> feature name
        self.sketch_meta: dict[str, dict] = {}   # recipe id -> {origin, normal}
        self.planes: dict[str, str] = {}
        self.ids: set[str] = set()
        self.last_sketch: str | None = None
        self.in_sync = not foreign
        self.foreign = foreign
        self.saved_path: str | None = None
        self.material: str | None = None
        self.features: dict[str, str] = {}      # recipe id -> feature name
