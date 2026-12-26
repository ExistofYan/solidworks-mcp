# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【草图实体展开（直线/圆/齿形/摆线等）】草图实体展开
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Sketch entity expansion (pure functions, unit tested)
# Result primitives (points in mm, 2D or 3D):
#   ("line", p1, p2) ("centerline", p1, p2) ("circle", c, r) ("arc3", start, end, mid) ("point", p)
# --------------------------------------------------------------------------
def _pt(v, name, allow3=True):
    lens = (2, 3) if allow3 else (2,)
    if not isinstance(v, (list, tuple)) or len(v) not in lens or not all(_num(x) for x in v):
        raise ValueError(f"{name} 应为 [a, b]" + (" 或 [x, y, z]" if allow3 else "") + f"，收到 {v!r}")
    return tuple(float(x) for x in v)


def _posnum(d: dict, key: str, label: str | None = None) -> float:
    v = d.get(key)
    if not _num(v) or v <= 0:
        raise ValueError(f"{label or key} 必须是正数，收到 {v!r}")
    return float(v)


def _radius(e: dict) -> float:
    if "radius" in e:
        return _posnum(e, "radius")
    if "diameter" in e:
        return _posnum(e, "diameter") / 2.0
    raise ValueError("需要 diameter 或 radius")


def _closed_poly(pts):
    segs = [("line", pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    return [s for s in segs if s[1] != s[2]]


def expand_entity(e: dict) -> list[tuple]:
    if not isinstance(e, dict):
        raise ValueError(f"草图实体必须是对象，收到 {e!r}")
    t = e.get("type")
    if t in ("line", "centerline"):
        p1, p2 = _pt(e.get("from"), "from"), _pt(e.get("to"), "to")
        if p1 == p2:
            raise ValueError(f"{t} 起点与终点重合")
        return [(t, p1, p2)]
    if t == "polyline":
        pts = [_pt(p, "points[]") for p in (e.get("points") or [])]
        if len(pts) < 2:
            raise ValueError("polyline 至少需要 2 个点")
        if bool(e.get("closed", True)) and len(pts) >= 3:
            if pts[0] == pts[-1]:
                pts = pts[:-1]
            return _closed_poly(pts)
        return [("line", pts[i], pts[i + 1]) for i in range(len(pts) - 1) if pts[i] != pts[i + 1]]
    if t == "rectangle":
        if "corner1" in e or "corner2" in e:
            c1, c2 = _pt(e.get("corner1"), "corner1", False), _pt(e.get("corner2"), "corner2", False)
            a0, a1 = sorted((c1[0], c2[0]))
            b0, b1 = sorted((c1[1], c2[1]))
        else:
            c = _pt(e.get("center", [0, 0]), "center", False)
            w, h = _posnum(e, "width"), _posnum(e, "height")
            a0, a1, b0, b1 = c[0] - w / 2, c[0] + w / 2, c[1] - h / 2, c[1] + h / 2
        if a1 - a0 <= 0 or b1 - b0 <= 0:
            raise ValueError("矩形宽高必须大于 0")
        return _closed_poly([(a0, b0), (a1, b0), (a1, b1), (a0, b1)])
    if t == "circle":
        return [("circle", _pt(e.get("center", [0, 0]), "center"), _radius(e))]
    if t == "arc":
        if "mid" in e:
            s, en, m = _pt(e.get("start"), "start"), _pt(e.get("end"), "end"), _pt(e.get("mid"), "mid")
            if len({s, en, m}) < 3:
                raise ValueError("arc 的三个点不能重合")
            return [("arc3", s, en, m)]
        c = _pt(e.get("center"), "center", False)
        s = _pt(e.get("start"), "start", False)
        en = _pt(e.get("end"), "end", False)
        r = math.hypot(s[0] - c[0], s[1] - c[1])
        if r <= 0:
            raise ValueError("arc 半径为 0")
        a0 = math.atan2(s[1] - c[1], s[0] - c[0])
        a1 = math.atan2(en[1] - c[1], en[0] - c[0])
        ccw = bool(e.get("ccw", True))
        sweep = (a1 - a0) % (2 * math.pi) if ccw else -((a0 - a1) % (2 * math.pi))
        if abs(sweep) < 1e-9:
            raise ValueError("arc 起止角相同；整圆请用 circle")
        am = a0 + sweep / 2
        end = (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1))
        mid = (c[0] + r * math.cos(am), c[1] + r * math.sin(am))
        return [("arc3", s, end, mid)]
    if t == "polygon":
        c = _pt(e.get("center", [0, 0]), "center", False)
        n = e.get("sides")
        if not isinstance(n, int) or isinstance(n, bool) or n < 3:
            raise ValueError("polygon.sides 必须是 ≥3 的整数")
        if "circumradius" in e:
            R = _posnum(e, "circumradius")
        elif "across_flats" in e:
            R = _posnum(e, "across_flats") / 2.0 / math.cos(math.pi / n)
        else:
            raise ValueError("polygon 需要 circumradius 或 across_flats")
        rot = float(e.get("rotation", 0)) * DEG
        pts = [(c[0] + R * math.cos(rot + 2 * math.pi * k / n), c[1] + R * math.sin(rot + 2 * math.pi * k / n))
               for k in range(n)]
        return _closed_poly(pts)
    if t == "slot":
        p1, p2 = _pt(e.get("start"), "start", False), _pt(e.get("end"), "end", False)
        w = _posnum(e, "width")
        d = [p2[0] - p1[0], p2[1] - p1[1]]
        L = math.hypot(*d)
        if L <= 0:
            raise ValueError("slot 起止点重合")
        d = [d[0] / L, d[1] / L]
        nrm = [-d[1], d[0]]
        h = w / 2.0
        a = (p1[0] + nrm[0] * h, p1[1] + nrm[1] * h)
        b = (p2[0] + nrm[0] * h, p2[1] + nrm[1] * h)
        c2 = (p2[0] - nrm[0] * h, p2[1] - nrm[1] * h)
        c1 = (p1[0] - nrm[0] * h, p1[1] - nrm[1] * h)
        m2 = (p2[0] + d[0] * h, p2[1] + d[1] * h)
        m1 = (p1[0] - d[0] * h, p1[1] - d[1] * h)
        return [("line", a, b), ("arc3", b, c2, m2), ("line", c2, c1), ("arc3", c1, a, m1)]
    if t == "point":
        return [("point", _pt(e.get("at"), "at"))]
    if t == "circle_pattern":
        c = _pt(e.get("center", [0, 0]), "center", False)
        pcd = _posnum(e, "pcd")
        cnt = e.get("count")
        if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 1:
            raise ValueError("circle_pattern.count 必须是 ≥1 的整数")
        r = _radius(e)
        a0 = float(e.get("start_angle", 0)) * DEG
        if cnt > 1 and 2 * r >= pcd * math.sin(math.pi / cnt):
            raise ValueError("孔径过大，相邻孔会重叠")
        return [("circle", (c[0] + pcd / 2 * math.cos(a0 + 2 * math.pi * k / cnt),
                            c[1] + pcd / 2 * math.sin(a0 + 2 * math.pi * k / cnt)), r) for k in range(cnt)]
    if t == "circle_grid":
        c = _pt(e.get("center", [0, 0]), "center", False)
        nx, ny = e.get("nx", 1), e.get("ny", 1)
        for k, v in (("nx", nx), ("ny", ny)):
            if not isinstance(v, int) or isinstance(v, bool) or v < 1:
                raise ValueError(f"circle_grid.{k} 必须是 ≥1 的整数")
        dx = _posnum(e, "dx") if nx > 1 else 0.0
        dy = _posnum(e, "dy") if ny > 1 else 0.0
        r = _radius(e)
        if (nx > 1 and 2 * r >= dx) or (ny > 1 and 2 * r >= dy):
            raise ValueError("孔径过大，相邻孔会重叠")
        out = []
        for i in range(nx):
            for j in range(ny):
                out.append(("circle", (c[0] + (i - (nx - 1) / 2) * dx, c[1] + (j - (ny - 1) / 2) * dy), r))
        return out
    if t == "gear_profile":
        c = _pt(e.get("center", [0, 0]), "center", False)
        z = e.get("teeth")
        return gear_profile_prims(float(e.get("module", 0)), z, float(e.get("pressure_angle", 20)),
                                  float(e.get("profile_shift", 0)), float(e.get("addendum", 1.0)),
                                  float(e.get("clearance", 0.25)), float(e.get("rotation", 0)), c)
    if t == "cycloid_profile":
        c = _pt(e.get("center", [0, 0]), "center", False)
        N = e.get("pins")
        R, rp, ec = float(e.get("pin_circle_diameter", 0)) / 2, float(e.get("pin_diameter", 0)) / 2, float(e.get("eccentricity", 0))
        cycloid_check(N, R, rp, ec)
        rot = float(e.get("rotation", 0)) * DEG
        cr, sr = math.cos(rot), math.sin(rot)
        pts = tuple((c[0] + x * cr - y * sr, c[1] + x * sr + y * cr)
                    for x, y in cycloid_points(N, R, rp, ec, int(e.get("points_per_lobe", 24))))
        return [("spline", pts, True)]
    if t == "rack_profile":
        o = _pt(e.get("origin", [0, 0]), "origin", False)
        return rack_profile_prims(float(e.get("module", 0)), float(e.get("length", 0)), float(e.get("height", 0)),
                                  float(e.get("pressure_angle", 20)), o)
    if t == "spline":
        pts = [_pt(p, "points[]") for p in (e.get("points") or [])]
        closed = bool(e.get("closed", False))
        if closed and len(pts) >= 2 and pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < (3 if closed else 2):
            raise ValueError("spline 点数不足（开放 ≥2，闭合 ≥3）")
        return [("spline", tuple(pts), closed)]
    if t == "ellipse":
        c = _pt(e.get("center", [0, 0]), "center", False)
        A, B = _posnum(e, "major") / 2, _posnum(e, "minor") / 2
        rot = float(e.get("rotation", 0)) * DEG
        pa = (c[0] + A * math.cos(rot), c[1] + A * math.sin(rot))
        pb = (c[0] - B * math.sin(rot), c[1] + B * math.cos(rot))
        return [("ellipse", c, pa, pb)]
    if t == "rounded_rectangle":
        c = _pt(e.get("center", [0, 0]), "center", False)
        w, h = _posnum(e, "width"), _posnum(e, "height")
        r = e.get("radius", 0)
        if not _num(r) or r < 0 or r >= min(w, h) / 2:
            raise ValueError("rounded_rectangle.radius 必须 ≥0 且小于短边的一半")
        if r == 0:
            return expand_entity({"type": "rectangle", "center": list(c), "width": w, "height": h})
        a0, a1, b0, b1 = c[0] - w / 2, c[0] + w / 2, c[1] - h / 2, c[1] + h / 2

        def mid(cx, cy, deg):
            return (cx + r * math.cos(deg * DEG), cy + r * math.sin(deg * DEG))
        return [("line", (a0 + r, b0), (a1 - r, b0)),
                ("arc3", (a1 - r, b0), (a1, b0 + r), mid(a1 - r, b0 + r, -45)),
                ("line", (a1, b0 + r), (a1, b1 - r)),
                ("arc3", (a1, b1 - r), (a1 - r, b1), mid(a1 - r, b1 - r, 45)),
                ("line", (a1 - r, b1), (a0 + r, b1)),
                ("arc3", (a0 + r, b1), (a0, b1 - r), mid(a0 + r, b1 - r, 135)),
                ("line", (a0, b1 - r), (a0, b0 + r)),
                ("arc3", (a0, b0 + r), (a0 + r, b0), mid(a0 + r, b0 + r, 225))]
    if t == "mirror":
        flip = e.get("flip", "a")
        if flip not in ("a", "b"):
            raise ValueError("mirror.flip 应为 \"a\"（翻转第一个坐标）或 \"b\"（翻转第二个坐标）")
        about = float(e.get("about", 0))
        kids = e.get("entities")
        if not isinstance(kids, list) or not kids:
            raise ValueError("mirror.entities 不能为空")
        prims = [p for k in kids for p in expand_entity(k)]

        def mp(q):
            if len(q) != 2:
                raise ValueError("mirror 内的实体只能用二维点 [a, b]")
            return (2 * about - q[0], q[1]) if flip == "a" else (q[0], 2 * about - q[1])
        out, seen = list(prims), {_prim_key(p) for p in prims}
        for p in prims:
            q = _mirror_prim(p, mp)
            k = _prim_key(q)
            if k not in seen:
                seen.add(k)
                out.append(q)
        return out
    if t in ENTITY_PLUGINS:  # [插件钩子]
        return ENTITY_PLUGINS[t](e)  # [插件钩子]
    raise ValueError(f"未知的草图实体类型 {t!r}")


def _mirror_prim(p, mp):
    k = p[0]
    if k in ("line", "centerline"):
        return (k, mp(p[1]), mp(p[2]))
    if k == "circle":
        return (k, mp(p[1]), p[2])
    if k == "arc3":
        return (k, mp(p[1]), mp(p[2]), mp(p[3]))
    if k == "point":
        return (k, mp(p[1]))
    if k == "spline":
        return (k, tuple(mp(q) for q in p[1]), p[2])
    if k == "ellipse":
        return (k, mp(p[1]), mp(p[2]), mp(p[3]))
    raise ValueError(f"无法镜像 {k}")


def _prim_key(p):
    def rp(q):
        return tuple(round(v, 6) for v in q)
    k = p[0]
    if k in ("line", "centerline"):
        return (k,) + tuple(sorted((rp(p[1]), rp(p[2]))))
    if k == "circle":
        return (k, rp(p[1]), round(p[2], 6))
    if k == "spline":
        return (k, tuple(rp(q) for q in p[1]), p[2])
    return (k,) + tuple(rp(q) for q in p[1:])
