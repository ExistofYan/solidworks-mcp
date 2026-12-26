# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【配方（Recipe）校验】孔位检查：画之前算出每个孔在不在零件上、有没有和别的孔重叠（V3.10）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
#
# 只看配方，不碰 SolidWorks：沿 X/Y/Z 三个方向各记一份零件外形，孔的圆周上取点，看是不是都落在外形里；
# 再和同方向、深度有重合的孔两两比较。算不出外形的情况（放样、扫描、外来零件……）不猜，留给画完之后的实测检查
# （10_builder/35_hole_guard.py）。确实要这样打孔时，在那一步写 "allow_edge": true 或 "allow_overlap": true。
_PLANE_NORMAL = ("Z", "Y", "X")                              # Front / Top / Right 的法向
_PLANE_ABC = {"X": ("Y", "Z"), "Y": ("X", "Z"), "Z": ("X", "Y")}
_INF = 1e9
# 不会往外加材料、也不影响孔位判断的操作；不在这里、也没有专门处理的，一律当作“外形未知”
_NEUTRAL_OPS = {"fillet", "chamfer", "smooth", "material", "appearance", "color", "render", "save", "thread", "thread_cosmetic",
                "thread_helix", "hole_axes", "axis", "coordsys", "ref_point", "helix", "sketch3d", "sketch_edit", "measure"}


class OpList(list):
    """展开后的步骤。where[k] 是第 k 步对应用户配方里的哪一步，notes 是检查时顺手处理或提醒的事。"""
    where: list = []
    notes: list = []


def sketch_loops(prims) -> tuple:
    """把图元连成闭合轮廓：返回 (圆 [(圆心, 半径)], 其他轮廓的折线点 [[…]], 有没有连不上的)。"""
    circles, polys, segs, loose = [], [], [], False
    for p in prims:
        k = p[0]
        if k == "circle":
            circles.append((p[1], p[2]))
        elif k == "line":
            segs.append([p[1], p[2]])
        elif k == "arc3":
            segs.append(_arc_points(*p[1:4]))
        elif k == "spline":
            pts = _spline_points(p[1], bool(p[2]))
            polys.append(pts) if p[2] else segs.append(pts)
        elif k == "ellipse":
            (cx, cy), a, b = p[1], p[2], p[3]
            u, v = (a[0] - cx, a[1] - cy), (b[0] - cx, b[1] - cy)
            polys.append([(cx + u[0] * math.cos(t) + v[0] * math.sin(t), cy + u[1] * math.cos(t) + v[1] * math.sin(t))
                          for t in (2 * math.pi * i / 72 for i in range(72))])
    ends: dict = {}

    def kk(q):
        return (round(q[0], 3), round(q[1], 3))
    for i, s in enumerate(segs):
        ends.setdefault(kk(s[0]), []).append(i)
        ends.setdefault(kk(s[-1]), []).append(i)
    used = set()
    for i, s in enumerate(segs):
        if i in used:
            continue
        used.add(i)
        chain = list(s)
        while kk(chain[-1]) != kk(chain[0]):
            j = next((j for j in ends.get(kk(chain[-1]), ()) if j not in used), None)
            if j is None:
                break
            used.add(j)
            t = segs[j]
            chain += (t if kk(t[0]) == kk(chain[-1]) else t[::-1])[1:]
        if len(chain) > 3 and kk(chain[-1]) == kk(chain[0]):
            polys.append(chain[:-1])
        else:
            loose = True
    return circles, polys, loose


def _arc_points(s, e, m, n=16) -> list:
    d = 2 * (s[0] * (m[1] - e[1]) + m[0] * (e[1] - s[1]) + e[0] * (s[1] - m[1]))
    if abs(d) < 1e-9:
        return [s, e]
    q = [p[0] ** 2 + p[1] ** 2 for p in (s, m, e)]
    cx = (q[0] * (m[1] - e[1]) + q[1] * (e[1] - s[1]) + q[2] * (s[1] - m[1])) / d
    cy = (q[0] * (e[0] - m[0]) + q[1] * (s[0] - e[0]) + q[2] * (m[0] - s[0])) / d
    r = math.hypot(s[0] - cx, s[1] - cy)
    a0, am, a1 = (math.atan2(p[1] - cy, p[0] - cx) for p in (s, m, e))
    sweep = (a1 - a0) % (2 * math.pi)
    if (am - a0) % (2 * math.pi) > sweep:
        sweep -= 2 * math.pi
    return [s] + [(cx + r * math.cos(a0 + sweep * i / n), cy + r * math.sin(a0 + sweep * i / n)) for i in range(1, n)] + [e]


def _spline_points(pts, closed, n=8) -> list:
    """样条只作近似（Catmull-Rom）。"""
    P, out = [tuple(p[:2]) for p in pts], []
    m = len(P)
    for i in range(m if closed else m - 1):
        a, b, c, d = ((P[(i - 1) % m], P[i], P[(i + 1) % m], P[(i + 2) % m]) if closed else
                      (P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, m - 1)]))
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                                    + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)))
    return out if closed else out + [P[-1]]


def _in_poly(q, poly) -> bool:
    x, y, hit = q[0], q[1], False
    j = len(poly) - 1
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i][:2], poly[j][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
        j = i
    return hit


def _seg_dist(q, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L)) if L else 0.0
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


def _shape_box(sh):
    if sh[0] == "c":
        (x, y), r = sh[1], sh[2]
        return x - r, y - r, x + r, y + r
    xs, ys = [p[0] for p in sh[1]], [p[1] for p in sh[1]]
    return min(xs), min(ys), max(xs), max(ys)


def _in_shape(q, sh) -> bool:
    return math.hypot(q[0] - sh[1][0], q[1] - sh[1][1]) <= sh[2] if sh[0] == "c" else _in_poly(q, sh[1])


def _shape_gap(q, sh) -> float:
    """点到轮廓线的距离。"""
    if sh[0] == "c":
        return abs(math.hypot(q[0] - sh[1][0], q[1] - sh[1][1]) - sh[2])
    P = sh[1]
    return min(_seg_dist(q, P[i][:2], P[i - 1][:2]) for i in range(len(P)))


def _nest(circles, polys) -> tuple:
    """同一草图里的轮廓分层：返回 (最外层, 里层, 单独的圆)。单独的圆 = 不包含别人、也不在别人里面。"""
    shapes = [("c", c[:2], r) for c, r in circles] + [("p", p) for p in polys]

    def inside(a, b):
        if a[0] == "c" and b[0] == "c":
            return math.dist(a[1], b[1]) + a[2] <= b[2] + 1e-6 and a[2] < b[2] - 1e-6
        q = (a[1][0] + a[2], a[1][1]) if a[0] == "c" else a[1][0]
        ba, bb = _shape_box(a), _shape_box(b)
        return ba[0] >= bb[0] - 1e-6 and ba[1] >= bb[1] - 1e-6 and ba[2] <= bb[2] + 1e-6 and ba[3] <= bb[3] + 1e-6 and _in_shape(q, b)
    par = [[j for j, b in enumerate(shapes) if j != i and inside(a, b)] for i, a in enumerate(shapes)] if len(shapes) <= 400 else [[] for _ in shapes]
    has_child = {j for p in par for j in p}
    outer = [s for s, p in zip(shapes, par) if len(p) % 2 == 0]
    inner = [s for s, p in zip(shapes, par) if len(p) % 2 == 1]
    lone = [s for i, s in enumerate(shapes) if s[0] == "c" and not par[i] and i not in has_child]
    return outer, inner, lone


def _crossed(circles, polys) -> list:
    """同一草图里互相压线的圆：[(圆1, 圆2)] 或 [(圆, None)]（压在别的轮廓线上）。"""
    out = []
    for i, (c, r) in enumerate(circles):
        for c2, r2 in circles[i + 1:]:
            d = math.dist(c[:2], c2[:2])
            if abs(r - r2) + 1e-3 < d < r + r2 - 1e-3 or (d < 1e-3 and abs(r - r2) < 1e-3):
                out.append(((c, r), (c2, r2)))
        for p in polys:
            b = _shape_box(("p", p))
            if b[0] - r < c[0] < b[2] + r and b[1] - r < c[1] < b[3] + r and _shape_gap(c, ("p", p)) < r - 1e-3 \
                    and max(math.dist(c[:2], q[:2]) for q in p) > r:
                out.append(((c, r), None))
    return out


def _num_txt(v) -> str:
    return f"{round(v, 2) + 0.0:g}"


def _hole_txt(c, r) -> str:
    return f"[{_num_txt(c[0])}, {_num_txt(c[1])}] Φ{_num_txt(2 * r)}"


class HoleMap:
    """边走配方边记：三个方向的外形、已有的孔。known=False 表示零件原来就有别的内容，外形不可信。"""

    def __init__(self, known=True):
        self.sil = {"X": [], "Y": [], "Z": []}               # {"id", "sh": 轮廓, "lo", "hi": 沿这个方向的范围}
        self.unknown = set() if known else {"X", "Y", "Z"}
        self.holes: list = []                                # {"ax","c","r","lo","hi","id","label"}
        self.void = {"X": [], "Y": [], "Z": []}
        self.planes: dict = {}
        self.axes: dict = {}
        self.sk: dict = {}
        self.notes: list = []
        self.count = 0

    # ---- 基本量 ----
    def range(self, ax):
        """零件沿 ax 的范围；不知道返回 None。"""
        if self.unknown or not self.sil[ax]:
            return None
        return min(s["lo"] for s in self.sil[ax]), max(s["hi"] for s in self.sil[ax])

    def area(self, ax):
        b = [_shape_box(s["sh"]) for s in self.sil[ax]]
        return (min(q[0] for q in b), min(q[1] for q in b), max(q[2] for q in b), max(q[3] for q in b)) if b else None

    def lose(self, axes="XYZ"):
        self.unknown |= set(axes)

    def add_sil(self, ax, sh, lo, hi, oid):
        self.sil[ax].append({"id": oid, "sh": sh, "lo": lo, "hi": hi})
        self.void[ax] = []
        # 新加的材料盖住的孔不再算数
        self.holes = [h for h in self.holes if not (h["ax"] == ax and h["id"] != oid and h["lo"] < hi - 0.01 and h["hi"] > lo + 0.01 and _in_shape(h["c"], sh))]

    def solid(self, ax, sh, lo, hi, oid):
        """一块沿 ax 拉伸的材料：自己方向是轮廓，另外两个方向是矩形。"""
        self.add_sil(ax, sh, lo, hi, oid)
        b = _shape_box(sh)
        for k in range(2):
            o = _PLANE_ABC[ax][k]                            # 看过去的方向
            a1, a2, w = _PLANE_ABC[o], (b[1 - k], b[3 - k]), (b[k], b[2 + k])
            rect = {ax: (lo, hi), _PLANE_ABC[ax][1 - k]: a2}
            (u0, u1), (v0, v1) = rect[a1[0]], rect[a1[1]]
            self.sil[o].append({"id": oid, "sh": ("p", [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]), "lo": w[0], "hi": w[1]})
            self.void[o] = []

    # ---- 每步 ----
    def feed(self, op, quiet=False) -> list:
        """记下一步。返回发现的问题（已经写好怎么改）。quiet：已经执行过的历史步骤，只记不报。"""
        fn = getattr(self, "_" + op["op"], None)
        try:
            if fn:
                bad = fn(op) or []
            else:
                if op["op"] not in _NEUTRAL_OPS:
                    self.lose()
                bad = []
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):   # 看不懂的写法不拦，交给实测检查
            self.lose()
            bad = []
        return [] if quiet else bad

    def _plane(self, op):
        on = op.get("base", "Top")
        ax, at, _ = self.where_on(on) if isinstance(on, str) else (None, None, 0)
        self.planes[op["id"]] = (ax, at + op["offset"]) if ax and at is not None and _num(op.get("offset")) and "angle" not in op and "mid" not in op else (None, None)

    def where_on(self, on):
        """返回 (法向轴, 位置, 朝向 ±1)；位置不知道为 None。"""
        if isinstance(on, dict):
            spec = on.get("face")
            if isinstance(spec, str):
                n = FACE_ALIASES.get(spec.strip().lower()) or FACE_ALIASES.get(spec.strip())
            else:
                n = spec.get("normal") if isinstance(spec, dict) and isinstance(spec.get("normal"), str) else None
            if not n:
                return None, None, 0
            sg, ax = (-1 if n.strip().startswith("-") else 1), n.strip().lstrip("+-").upper()
            rg = self.range(ax) if isinstance(spec, str) or not set(spec) - {"normal", "type"} else None
            return ax, (rg[1] if sg > 0 else rg[0]) if rg else None, sg
        if on in self.planes:
            return (*self.planes[on], 0)
        k = _plane_index(on)
        return (_PLANE_NORMAL[k], 0.0, 0) if k is not None else (None, None, 0)

    def _sketch(self, op):
        ax, at, sg = self.where_on(op.get("on"))
        prims, opaque = [], any(op.get(k) for k in ("edits", "dims", "relations"))
        for e in op.get("entities") or []:
            prims += expand_entity(e)
        k = "XYZ".index(ax) if ax else None

        def two(p):
            return tuple(v for i, v in enumerate(p) if i != k) if len(p) == 3 and k is not None else tuple(p[:2])
        flat = [(p[0], *[two(q) if isinstance(q, tuple) and q and _num(q[0]) else [two(z) for z in q] if isinstance(q, (list, tuple)) else q for q in p[1:]])
                for p in prims if p[0] in ("line", "arc3", "circle", "spline", "ellipse")]
        circles, polys, loose = sketch_loops(flat)
        sh = (0.0, 0.0)
        if op.get("origin") in ("center", "corner"):         # 相对面中心 / 面左下角写的坐标，换回零件坐标
            tops = [s for s in self.sil.get(ax, ()) if at is not None and abs((s["hi"] if sg > 0 else s["lo"]) - at) < 1e-6] if sg else self.sil.get(ax, ())
            if self.unknown or not tops or (sg and len(tops) != 1):
                opaque = True
            else:
                bs = [_shape_box(s["sh"]) for s in tops]
                b = (min(q[0] for q in bs), min(q[1] for q in bs), max(q[2] for q in bs), max(q[3] for q in bs))
                sh = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if op["origin"] == "center" else (b[0], b[1])
                circles = [((c[0] + sh[0], c[1] + sh[1]), r) for c, r in circles]
                polys = [[(p[0] + sh[0], p[1] + sh[1]) for p in q] for q in polys]
        self.sk[op["id"]] = self.sk["last"] = {"op": op, "ax": ax, "at": at, "sg": sg, "circles": circles, "polys": polys, "loose": loose, "opaque": opaque,
                                               "shift": sh, "lines": [p for p in flat if p[0] == "line"], "center": [e for e in op.get("entities") or [] if e.get("type") == "centerline"]}

    def _get(self, op):
        return self.sk.get(op.get("sketch", "last"))

    def _same_sketch(self, op, s) -> list:
        if op.get("allow_overlap") or (s["op"].get("allow_overlap")):
            return []
        out = []
        for a, b in _crossed(s["circles"], s["polys"])[:4]:
            if b is None:
                out.append(f"圆 {_hole_txt(*a)} 压在同一草图的轮廓线上，超出了边缘。{self._room(s['ax'], s['polys'])}")
            elif math.dist(a[0], b[0]) < 1e-3:
                out.append(f"圆 {_hole_txt(*a)} 画了两次，删掉一个")
            else:
                out.append(f"两个圆重叠：{_hole_txt(*a)} 和 {_hole_txt(*b)}，圆心距 {_num_txt(math.dist(a[0], b[0]))}，至少要大于 {_num_txt(a[1] + b[1])}")
        return out

    def _room(self, ax, polys=None) -> str:
        b = None
        if polys:
            bs = [_shape_box(("p", p)) for p in polys]
            b = (min(q[0] for q in bs), min(q[1] for q in bs), max(q[2] for q in bs), max(q[3] for q in bs))
        elif ax and ax not in self.unknown:
            b = self.area(ax)
        if not b:
            return ""
        if not polys and self.sil[ax] and all(s["sh"][0] == "c" for s in self.sil[ax]):
            c, r = max((s["sh"][1:] for s in self.sil[ax]), key=lambda q: q[1])
            return f"零件外形是圆心 [{_num_txt(c[0])}, {_num_txt(c[1])}] 的 Φ{_num_txt(2 * r)}"
        n = _PLANE_ABC.get(ax, ("第一个坐标", "第二个坐标"))
        return f"零件范围 {n[0]} {_num_txt(b[0])}~{_num_txt(b[2])}、{n[1]} {_num_txt(b[1])}~{_num_txt(b[3])}"

    def _extrude(self, op):
        s = self._get(op)
        if not s or s["opaque"] or not s["ax"] or s["loose"]:
            self.lose()
            return []
        bad = self._same_sketch(op, s)
        outer, inner, _ = _nest(s["circles"], s["polys"])
        lone = [x for x in outer if x[0] == "c"]
        for x in lone:                                       # 一部分圆在轮廓里、同直径的另一部分在外面：外面的不会成为孔
            if any(i[0] == "c" and abs(i[2] - x[2]) < 1e-6 for i in inner) and s["polys"] and not op.get("allow_edge"):
                bad.append(f"圆 {_hole_txt(x[1], x[2])} 在轮廓外面，会变成一根单独的圆柱而不是孔。{self._room(s['ax'], s['polys'])}")
        known = s["at"] is not None and op.get("end", "blind") in ("blind", "midplane") and _num(op.get("depth")) \
            and not any(op.get(k) for k in ("depth2", "start_offset"))
        if op.get("draft") and op.get("draft_outward"):
            known = False
        if not known or self.unknown:
            self.lose()
            return bad
        d, at = float(op["depth"]), s["at"]
        up = (s["sg"] or 1) * (-1 if op.get("reverse") else 1)
        lo, hi = (at - d / 2, at + d / 2) if op.get("end") == "midplane" else (at, at + d) if up > 0 else (at - d, at)
        for x in outer:
            self.solid(s["ax"], x, lo, hi, op.get("id"))
        for x in inner:
            if x[0] == "c":
                self.holes.append({"ax": s["ax"], "c": tuple(x[1]), "r": x[2], "lo": lo, "hi": hi, "id": op.get("id"), "label": "拉伸轮廓里的圆"})
        return bad

    def _revolve(self, op):
        s = self._get(op)
        if op.get("cut"):
            return []
        cl = s["center"] if s else []
        if not s or s["opaque"] or s["loose"] or not s["ax"] or s["at"] is None or len(cl) != 1 or s["op"].get("origin") or \
                any(op.get(k) for k in ("thin", "axis", "angle2")) or op.get("angle", 360) != 360 or len(cl[0]["from"]) != 2 or len(cl[0]["to"]) != 2:
            self.lose()
            return []
        a, b = cl[0]["from"], cl[0]["to"]
        k = 0 if abs(a[1] - b[1]) < 1e-9 else 1 if abs(a[0] - b[0]) < 1e-9 else None    # 轴沿草图的第几个坐标
        if k is None:
            self.lose()
            return []
        n = _PLANE_ABC[s["ax"]]
        axis, c0 = n[k], float(a[1 - k])
        for sh in _nest(s["circles"], s["polys"])[0]:
            P = [(sh[1][0] + sh[2] * math.cos(t * math.pi / 36), sh[1][1] + sh[2] * math.sin(t * math.pi / 36)) for t in range(72)] if sh[0] == "c" else sh[1]
            t0, t1 = min(p[k] for p in P), max(p[k] for p in P)
            R = max(abs(p[1 - k] - c0) for p in P)
            up = []
            for i in range(121):
                t = min(max(t0 + (t1 - t0) * i / 120, t0 + 1e-6), t1 - 1e-6)
                rs = [abs(P[j - 1][1 - k] + (P[j][1 - k] - P[j - 1][1 - k]) * (t - P[j - 1][k]) / (P[j][k] - P[j - 1][k]) - c0)
                      for j in range(len(P)) if (P[j - 1][k] - t) * (P[j][k] - t) <= 0 and P[j][k] != P[j - 1][k]]
                up.append((t, max(rs or [0.0])))
            pos = {s["ax"]: s["at"], n[1 - k]: c0}           # 轴线在另外两个方向的位置
            u, v = _PLANE_ABC[axis]
            self.add_sil(axis, ("c", (pos[u], pos[v]), R), t0, t1, op.get("id"))
            for o in _PLANE_ABC[axis]:                       # 从侧面看：半径轮廓对称展开
                w = next(x for x in _PLANE_ABC[axis] if x != o)
                ring = [(t, pos[w] + r) for t, r in up] + [(t, pos[w] - r) for t, r in reversed(up)]
                self.sil[o].append({"id": op.get("id"), "sh": ("p", [q if _PLANE_ABC[o][0] == axis else (q[1], q[0]) for q in ring]),
                                    "lo": pos[o] - R, "hi": pos[o] + R})
                self.void[o] = []
        return []

    def _span(self, ax, at, sg, op):
        """切除沿孔轴的范围；方向说不准返回 None。"""
        end, d, rev = op.get("end", "blind"), op.get("depth"), bool(op.get("reverse"))
        if end == "through_all_both":
            return -_INF, _INF
        if at is None:
            return None
        if end == "midplane":
            return at - d / 2, at + d / 2
        if any(op.get(k) for k in ("depth2", "start_offset")) or end not in ("blind", "through_all"):
            return None
        if not sg:                                           # 画在基准面上：朝有材料的一侧
            rg = self.range(ax)
            if not rg:
                return None
            sg = 1 if at >= rg[1] - 1e-6 else -1 if at <= rg[0] + 1e-6 else 0
            if not sg:
                return None
        elif rev:
            return None
        L = _INF if end == "through_all" else float(d)
        return (at - L, at) if sg > 0 else (at, at + L)

    def _cut(self, op):
        s = self._get(op)
        if not s or s["opaque"] or not s["ax"]:
            return []
        bad = self._same_sketch(op, s)
        outer, _, lone = _nest(s["circles"], s["polys"])
        span = self._span(s["ax"], s["at"], s["sg"], op)
        if span and span[1] - span[0] > _INF / 2 and not op.get("bodies"):
            self.void[s["ax"]] += [x for x in outer if x[0] == "p"]
        if op.get("draft") or op.get("bodies") or bad:
            return bad
        flags = {k: op.get(k) or s["op"].get(k) for k in ("allow_edge", "allow_overlap")}
        return self._check(s["ax"], [(tuple(x[1]), x[2]) for x in lone], span, op.get("id"), flags, s)

    def _hole_wizard(self, op):
        ax, at, sg = self.where_on({"face": op.get("on", "top")})
        r = wizard_radius(op)
        if not ax or not r:
            return []
        s = {"ax": ax, "op": op, "shift": (0.0, 0.0)}
        pts = [tuple(p[:2]) if len(p) == 2 else tuple(v for i, v in enumerate(p) if i != "XYZ".index(ax)) for p in _hole_points(op)]
        if op.get("origin") in ("center", "corner"):
            self._sketch({"op": "sketch", "id": "_孔位", "on": {"face": op.get("on", "top")}, "origin": op["origin"],
                          "entities": [{"type": "circle", "center": list(p), "radius": r} for p in pts]})
            t = self.sk.pop("_孔位")
            if t["opaque"]:
                return []
            pts, s["shift"] = [c for c, _ in t["circles"]], t["shift"]
        span = self._span(ax, at, sg, {"end": "through_all" if op.get("through_all") else "blind", "depth": op.get("depth")})
        return self._check(ax, [(p, r) for p in pts], span, op.get("id"), op, s)

    # ---- 判断 ----
    def outside(self, ax, c, r) -> bool:
        q = [c] + [(c[0] + (r - 1e-3) * math.cos(t * math.pi / 16), c[1] + (r - 1e-3) * math.sin(t * math.pi / 16)) for t in range(32)]
        sil, void = self.sil[ax], self.void[ax]
        return not all(any(_in_shape(p, s["sh"]) for s in sil) for p in q) or any(all(_in_shape(p, v) for p in q) for v in void)

    def _check(self, ax, holes, span, oid, flags, s=None, copies=False) -> list:
        """holes: [(圆心, 半径)]。查完把它们记下来。"""
        bad, new = [], []
        if len(holes) > 1500:
            return []
        if ax not in self.unknown and self.sil[ax] and not flags.get("allow_edge"):
            out = [(c, r) for c, r in holes if self.outside(ax, c, r)]
            if out:
                n = _PLANE_ABC[ax]
                bad.append(f"{len(out)} 个孔超出零件边缘或不在零件上：" + "、".join(_hole_txt(*h) for h in out[:4]) + ("……" if len(out) > 4 else "") +
                           f"（写法是 [{n[0]}, {n[1]}]）。{self._room(ax)}。" + (self._advice(ax, holes, s) if not copies else "") + "确实要切到边上就加 \"allow_edge\": true")
            else:
                thin = [(c, r, g) for c, r in holes for g in [self._edge_gap(ax, c) - r] if g < min(1.0, 0.4 * r)]
                if thin:
                    self.notes.append(f"{oid or '孔'}：{_hole_txt(*thin[0][:2])} 离零件边缘只剩 {_num_txt(max(thin[0][2], 0))} mm")
        for i, (c, r) in enumerate(holes):
            if span is None:
                break
            for h in [h for h in self.holes if h["ax"] == ax] + new:
                if h["lo"] >= span[1] - 0.01 or h["hi"] <= span[0] + 0.01:
                    continue
                d = math.dist(c, h["c"])
                if d >= r + h["r"] + 1.0:
                    continue
                inside = h["lo"] <= span[0] + 0.01 and h["hi"] >= span[1] - 0.01
                if d <= abs(r - h["r"]) + 1e-3:              # 同心或整个套在里面：沉头孔、台阶孔都属于正常
                    if inside and r <= h["r"] + 1e-3 and not flags.get("allow_overlap"):
                        bad.append(f"{_hole_txt(c, r)} 的位置上已经有孔 {_hole_txt(h['c'], h['r'])}（{h['label']}），" + ("重复打了一次" if abs(r - h["r"]) < 1e-3 and d < 0.02 else "切不到材料"))
                elif d < r + h["r"] - 1e-3:
                    if not flags.get("allow_overlap"):
                        bad.append(f"{_hole_txt(c, r)} 和 {_hole_txt(h['c'], h['r'])}（{h['label']}）重叠：圆心距 {_num_txt(d)}，至少要大于 {_num_txt(r + h['r'])}。确实要连通就加 \"allow_overlap\": true")
                elif d - r - h["r"] < min(1.0, 0.4 * min(r, h["r"])):
                    self.notes.append(f"{oid or '孔'}：{_hole_txt(c, r)} 和 {_hole_txt(h['c'], h['r'])} 之间只剩 {_num_txt(d - r - h['r'])} mm 壁厚")
            new.append({"ax": ax, "c": c, "r": r, "lo": span[0], "hi": span[1], "id": oid, "label": oid or "前面的孔"})
        self.holes += new
        self.count += len(holes)
        return bad[:5] + ([f"另外还有 {len(bad) - 5} 处同类问题"] if len(bad) > 5 else [])

    def _edge_gap(self, ax, c) -> float:
        """圆心到外形边线的距离；几块外形拼成一个轮廓时，内部的分界线不算。"""
        g = []
        for s in self.sil[ax]:
            if s["sh"][0] == "p" and len(s["sh"][1]) > 400:
                continue
            q = _shape_gap(c, s["sh"])
            g.append(q)
        inside = [q for q, s in zip(g, self.sil[ax]) if _in_shape(c, s["sh"])]
        return max(inside) if inside else 1e9

    def _advice(self, ax, holes, s) -> str:
        """常见的两种写错：两个坐标写反；按面中心算的坐标。换过去全都对得上才说。"""
        def fits(hs):
            return all(not self.outside(ax, c, r) for c, r in hs)
        a = self.area(ax)
        sh = (s or {}).get("shift") or (0.0, 0.0)
        if any(sh):
            return ""
        tips = []
        if fits([((c[1], c[0]), r) for c, r in holes]):
            tips.append(f"两个坐标像是写反了，改成 {', '.join(f'[{_num_txt(c[1])}, {_num_txt(c[0])}]' for c, _ in holes[:4])} 就都在零件上。")
        m = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
        if (abs(m[0]) > 1e-6 or abs(m[1]) > 1e-6) and fits([((c[0] + m[0], c[1] + m[1]), r) for c, r in holes]):
            tips.append(f"像是按面中心算的坐标，零件中心在 [{_num_txt(m[0])}, {_num_txt(m[1])}]：在草图里加 \"origin\": \"center\" 即可，坐标不用改。")
        return "也可能是".join(tips)

    # ---- 阵列、镜像 ----
    def _copy(self, op, refs, moves) -> list:
        """moves: [(轴, 圆心, 半径/轮廓, lo, hi) → 新的]，按每个副本处理。"""
        bad, src = [], [h for h in self.holes if h["id"] in refs]
        sil = {ax: [x for x in self.sil[ax] if x["id"] in refs] for ax in "XYZ"}
        got = {h["id"] for h in src} | {x["id"] for ax in "XYZ" for x in sil[ax]}
        if set(refs) - got:                                  # 有认不出的特征（放样、异形切除……）
            self.lose()
            return []
        for mv in moves:
            for ax in "XYZ":
                for x in sil[ax]:
                    y = mv(ax, x["sh"], x["lo"], x["hi"])
                    if y is None:
                        self.lose()
                        continue
                    self.sil[ax].append({"id": op.get("id"), "sh": y[0], "lo": y[1], "hi": y[2]})
        for ax in "XYZ":
            group = {}
            for mv in moves:
                for h in (h for h in src if h["ax"] == ax):
                    y = mv(ax, ("c", h["c"], h["r"]), h["lo"], h["hi"])
                    if y is None:
                        continue
                    group.setdefault((y[1], y[2]), []).append((tuple(y[0][1]), h["r"]))
            for span, hs in group.items():
                bad += self._check(ax, hs, span, op.get("id") or "阵列", op, None, copies=True)
        return bad

    def _refs(self, op):
        return list(op.get("features") or op.get("bodies") or [])

    def _circular_pattern(self, op):
        n, ang, at = op["count"], op.get("angle", 360), op.get("axis")
        ax, c = ("Y", (0.0, 0.0)) if at is None else self.axes.get(at, (None, None)) if isinstance(at, str) else (None, None)
        if ax is None or abs(ang - 360) > 1e-9:              # 转向说不准的不算，留给实测检查
            if any(x["id"] in self._refs(op) for k in "XYZ" for x in self.sil[k]):
                self.lose()
            return []
        skip = {i for i, _ in check_skip(op, n)}

        def move(k):
            t = 2 * math.pi * k / n
            cs, sn = math.cos(t), math.sin(t)

            def rot(p):
                x, y = p[0] - c[0], p[1] - c[1]
                return c[0] + x * cs - y * sn, c[1] + x * sn + y * cs

            def mv(a, sh, lo, hi):
                if a != ax:
                    return None
                return (("c", rot(sh[1]), sh[2]) if sh[0] == "c" else ("p", [rot(p) for p in sh[1]])), lo, hi
            return mv
        return self._copy(op, self._refs(op), [move(k) for k in range(1, n) if k + 1 not in skip])

    def _axis(self, op):
        pl = op.get("planes", ["Front", "Right"]) if not any(k in op for k in ("face", "edge", "points")) else None
        if pl:
            w = [self.where_on(p) for p in pl]
            if all(a and at is not None for a, at, _ in w) and w[0][0] != w[1][0]:
                ax = next(k for k in "XYZ" if k not in (w[0][0], w[1][0]))
                pos = {a: at for a, at, _ in w}
                self.axes[op["id"]] = (ax, tuple(pos[k] for k in _PLANE_ABC[ax]))
        elif "points" in op:
            p, q = op["points"]
            k = [i for i in range(3) if abs(p[i] - q[i]) > 1e-9]
            if len(k) == 1:
                self.axes[op["id"]] = ("XYZ"[k[0]], tuple(v for i, v in enumerate(p) if i != k[0]))

    def _linear_pattern(self, op):
        two = "direction2" in op
        ds = [op["direction"]] + ([op["direction2"]] if two else [])
        if any(not isinstance(d, str) or d.upper().lstrip("+-") not in ("X", "Y", "Z") for d in ds):
            if any(x["id"] in self._refs(op) for k in "XYZ" for x in self.sil[k]):
                self.lose()
            return []
        v = [("XYZ".index(d.upper().lstrip("+-")), (-1 if d.startswith("-") else 1) * float(op["spacing" + s])) for d, s in zip(ds, ("", "2"))]
        n1, n2 = op["count"], op["count2"] if two else 1
        skip = set(check_skip(op, n1, n2))
        moves = []
        for i in range(n1):
            for j in range(n2):
                if (i, j) == (0, 0) or (i + 1, j + 1) in skip:
                    continue
                t = [0.0, 0.0, 0.0]
                t[v[0][0]] += i * v[0][1]
                if two:
                    t[v[1][0]] += j * v[1][1]
                moves.append(self._shift(t))
        return self._copy(op, self._refs(op), moves)

    @staticmethod
    def _shift(t):
        def mv(a, sh, lo, hi):
            k = "XYZ".index(a)
            du, dv = (t[i] for i in range(3) if i != k)
            return (("c", (sh[1][0] + du, sh[1][1] + dv), sh[2]) if sh[0] == "c" else ("p", [(p[0] + du, p[1] + dv) for p in sh[1]])), lo + t[k], hi + t[k]
        return mv

    def _mirror(self, op):
        ax, at, _ = self.where_on(op.get("plane", "Right"))
        refs = [i for i in {h["id"] for h in self.holes} | {x["id"] for k in "XYZ" for x in self.sil[k]}] if op.get("body") else self._refs(op)
        if ax is None or at is None:
            if op.get("body") or any(x["id"] in refs for k in "XYZ" for x in self.sil[k]):
                self.lose()
            return []

        def mv(a, sh, lo, hi):
            if a == ax:
                return sh, 2 * at - hi, 2 * at - lo
            k = _PLANE_ABC[a].index(ax)

            def fl(p):
                return (2 * at - p[0], p[1]) if k == 0 else (p[0], 2 * at - p[1])
            return (("c", fl(sh[1]), sh[2]) if sh[0] == "c" else ("p", [fl(p) for p in sh[1]])), lo, hi
        bad = self._copy(op, refs, [mv])
        return [] if op.get("body") else bad                 # 整体镜像后跨过镜像面的孔本来就会合成一个

    def _shell(self, op):
        if op.get("outward"):
            self.lose()


def wizard_radius(op):
    """异形孔的孔口半径（估算，只用于检查位置）。认不出返回 None。"""
    kind = HOLE_KIND_CN.get(op.get("kind"), op.get("kind"))
    m = re.search(r"(\d+(?:\.\d+)?)", str(op.get("size", "")))
    if not m or str(op.get("standard", "iso")).lower() == "ansi_inch":
        return None
    d = float(m.group(1))
    if kind == "drill":
        return d / 2
    if kind == "tapped":
        return d / 2
    t = SOCKET_SCREWS.get(int(d) if d == int(d) else d)
    return (t[6] if kind == "counterbore" else t[5] if kind == "clearance" else 2 * d) / 2 if t else (1.8 if kind != "clearance" else 1.1) * d / 2


def drop_twins(op) -> int:
    """草图里一模一样的圆只留一个（SolidWorks 里重合的两个圆会让切除失败或多出碎面）。返回去掉的个数。"""
    if any(op.get(k) for k in ("edits", "dims", "relations")):
        return 0
    seen, keep = set(), []
    for e in op.get("entities") or []:
        if e.get("type") == "circle":
            c = tuple(round(v, 4) for v in _pt(e.get("center", [0, 0]), "center"))
            k = (c, round(_dia(e), 4))
            if k in seen:
                continue
            seen.add(k)
        keep.append(e)
    n = len(op.get("entities") or []) - len(keep)
    if n:
        op["entities"] = keep
    return n


def check_hole_positions(ops, where, history=(), known=True) -> tuple:
    """返回 (problems, notes)。history 是这个零件已经执行过的步骤；known=False 表示零件里还有配方之外的内容。"""
    hm, bad = HoleMap(known), []
    for o in history or ():
        hm.feed(o, quiet=True)
    hm.notes.clear()
    for o, w in zip(ops, where):
        for p in hm.feed(o):
            sk = o.get("sketch", "last") if o["op"] in ("cut", "extrude") else None
            sk = hm.sk.get(sk, {}).get("op", {}).get("id") if sk else None
            bad.append(f"{w} ({o['op']}{' ' + str(o['id']) if o.get('id') else ''}{'' if not sk else '，要改的是这一步的 entities' if inline_owner(sk) else '，要改的是草图 ' + sk}): {p}")
    seen, notes = set(), []
    for n in hm.notes:
        k = n.split("：")[0]
        if k not in seen:
            seen.add(k)
            notes.append(n)
    return bad, notes[:6]
