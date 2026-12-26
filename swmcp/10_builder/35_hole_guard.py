# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】孔打完马上实测：孔壁是不是完整的一圈（V3.10）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
#
# 配方检查（05_recipe/20_hole_positions.py）算不出外形的零件靠这里兜底。孔完整地落在材料里时，孔壁是一整圈圆柱面，只有两条边；
# 超出边缘或和别的孔重叠时，圆柱面缺一块。只有既读到缺口、又读到完整部分时才判错并撤销这一步，读不清楚只给提醒，不影响建模。
_HOLE_RAYS = 12


def sketch_hole_circles(self, xf, op, prims) -> list:
    """草图里会成为孔的圆：[(圆心 mm，零件坐标), 半径]。改过线的草图、圆环不算。"""
    cs = [p for p in prims if p[0] == "circle"]
    if not cs or len(cs) > 200 or any(op.get(k) for k in ("edits", "dims", "relations")):
        return []
    at = [([v / MM for v in xf.to_model(p[1])], p[2]) for p in cs]
    k = dominant_axis(xf.normal)
    flat = [tuple(v for i, v in enumerate(c) if i != k) for c, _ in at]
    others = [p for p in prims if p[0] not in ("circle", "centerline", "point")]
    out = []
    for i, (c, r) in enumerate(at):
        if any(j != i and math.dist(flat[i], flat[j]) < r + at[j][1] for j in range(len(at))):
            continue                                         # 圆环或已放行的重叠圆，孔壁本来就不完整
        out.append((c, r))
    return [] if others else out


def _wall_gaps(faces, c, d, r) -> tuple:
    """在孔壁一圈取点，返回（缺口方向数，完整方向数，缺口的平均方向）。同一方向在任一高度碰到孔壁就算有。"""
    k = dominant_axis(d)
    e = [0.0, 0.0, 0.0]
    e[(k + 1) % 3] = 1.0
    def cross(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    u = v_norm(cross(d, e))
    w = cross(d, u)
    levels = []
    for f in faces:
        b = floats(try_call(f, "GetBox"))
        if not b:
            continue
        lo, hi = b[k] / MM, b[k + 3] / MM
        levels += [((lo + (hi - lo) * t) - c[k]) / d[k] for t in (0.1, 0.5, 0.9)]
    miss, tol = [], max(0.02 * r, 0.01)
    for i in range(_HOLE_RAYS):
        t = 2 * math.pi * (i + 0.37) / _HOLE_RAYS
        ray = [math.cos(t) * u[j] + math.sin(t) * w[j] for j in range(3)]
        for h in levels:
            p = [c[j] + d[j] * h + ray[j] * r for j in range(3)]
            if any((q := floats(try_call(f, "GetClosestPointOn", *[x * MM for x in p]))) and math.dist([x / MM for x in q[:3]], p) < tol for f in faces):
                break
        else:
            miss.append(ray)
    return len(miss), _HOLE_RAYS - len(miss), [sum(m[j] for m in miss) for j in range(3)]


def check_hole_walls(self, op, feat, want):
    """want: [(圆心, 半径或 None)]；None 表示半径不限（异形孔）。有问题就撤销特征并报 HOLE_POSITION。"""
    if not getattr(self, "guard", False) or feat is None or not want or (op.get("allow_edge") and op.get("allow_overlap")):
        return
    cyl = [(f, c) for f in (try_call(feat, "GetFaces") or ()) if (c := cylinder_info(f))]
    if not cyl:
        return
    broken, missing, good = [], [], 0
    for c, r in want:
        own = [(f, i) for f, i in cyl if (r is None or abs(i["r"] - r) < 1e-3) and _axis_gap(i, c) < 5e-3]
        if not own:
            missing.append((c, r))
            continue
        for rr in sorted({round(i["r"], 3) for _, i in own}):
            fs = [(f, i) for f, i in own if abs(i["r"] - rr) < 2e-3]
            if any(try_call(f, "GetEdgeCount") == 2 for f, _ in fs):
                good += 1
                continue
            gap, full, way = _wall_gaps([f for f, _ in fs], c, fs[0][1]["d"], fs[0][1]["r"])
            good += gap == 0
            if gap >= 2 and full >= 2:
                broken.append((c, rr, gap, way))
    if not broken and not (missing and good):
        return
    d = cyl[0][1]["d"]
    k = dominant_axis(d)
    ax = "XYZ"[k]

    def txt(c, r):
        uv = [round(v, 3) + 0.0 for i, v in enumerate(c) if i != k]
        return f"[{uv[0]:g}, {uv[1]:g}]" + (f" Φ{2 * r:g}" if r else "")
    msg = []
    if broken:
        def side(w):
            j = max(range(3), key=lambda i: abs(w[i]))
            return ("+" if w[j] > 0 else "-") + "XYZ"[j]
        msg.append("、".join(f"{txt(c, r)}（{side(w)} 一侧缺 {round(360 * g / _HOLE_RAYS)}° 孔壁）" for c, r, g, w in broken[:4]) + " 不是完整的孔：超出了边缘，或者和别的孔、槽重叠")
    if missing and good:
        msg.append("、".join(txt(c, r) for c, r in missing[:4]) + " 的位置没有切到材料")
    if broken and (op.get("allow_edge") or op.get("allow_overlap")):
        return
    b = part_box(self.model)
    n = _PLANE_ABC[ax]
    room = ""
    if b:
        i, j = "XYZ".index(n[0]), "XYZ".index(n[1])
        room = f"零件范围 {n[0]} {b[i] / MM:.4g}~{b[i + 3] / MM:.4g}、{n[1]} {b[j] / MM:.4g}~{b[j + 3] / MM:.4g}，坐标写法是 [{n[0]}, {n[1]}]。"
    delete_feature_obj(self.model, feat, absorbed=True)
    raise SwError("；".join(msg), "HOLE_POSITION",
                  room + "孔和它的草图已撤销，前面的步骤都在，改好孔位用同样的 id 再做。确实要这样打孔就加 \"allow_edge\": true 或 \"allow_overlap\": true",
                  bad_holes=[{"center": [round(v, 3) for v in c], "diameter": round(2 * r, 3) if r else None} for c, r in [(x[0], x[1]) for x in broken] + missing][:20])


def _axis_gap(info, c) -> float:
    q = v_sub(c, info["o"])
    return v_len(v_sub(q, v_scale(info["d"], v_dot(q, info["d"]))))


def forget_sketch(self, sid):
    """撤销孔的时候草图跟着删了，名字要让出来，改好后能用同一个 id 再画。"""
    self.ctx.sketches.pop(sid, None)
    self.ctx.sketch_meta.pop(sid, None)
    self.ctx.ids.discard(sid)
    self.ctx.ops[:] = [o for o in self.ctx.ops if not (o["op"] == "sketch" and o.get("id") == sid)]
    if self.ctx.last_sketch == sid:
        self.ctx.last_sketch = next(reversed(self.ctx.sketches), None)


def check_cut_walls(self, op, feat):
    sid = self.ctx.last_sketch if op.get("sketch", "last") == "last" else op["sketch"]
    want = (self.ctx.sketch_meta.get(sid) or {}).get("holes")
    if not want or op.get("draft"):
        return
    sk = next((o for o in reversed(self.ctx.ops) if o["op"] == "sketch" and o.get("id") == sid), {})
    flags = {k: True for k in ("allow_edge", "allow_overlap") if op.get(k) or sk.get(k)}
    try:
        check_hole_walls(self, {**op, **flags}, feat, want)
    except SwError as e:
        e.extra["sketch"] = sid                              # 要改的是草图，不是切除
        forget_sketch(self, sid)
        raise
    if op.get("id"):
        self.ctx.__dict__.setdefault("hole_cuts", {})[op["id"]] = sorted({r for _, r in want})


def check_copy_walls(self, op, feat):
    """阵列、镜像出来的孔：只查种子孔半径的圆柱面有没有缺口。"""
    seeds = self.ctx.__dict__.get("hole_cuts", {})
    rs = {r for i in (op.get("features") or ()) for r in seeds.get(i, ())}
    if not rs or not getattr(self, "guard", False):
        return
    want, seen = [], set()
    for f in (try_call(feat, "GetFaces") or ()):
        c = cylinder_info(f)
        if c and any(abs(c["r"] - r) < 1e-3 for r in rs):
            foot = v_sub(c["o"], v_scale(c["d"], v_dot(c["o"], c["d"])))
            key = tuple(round(v, 2) for v in foot)
            if key not in seen:
                seen.add(key)
                want.append((c["o"], c["r"]))
    check_hole_walls(self, op, feat, want[:80])
