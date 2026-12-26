# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.7 螺纹】螺纹孔、螺钉、螺栓、螺母默认带看得见的牙
#
# 配方操作：
#   {"op":"thread","size":"M6"}                                    给零件上所有 M6 底孔（Φ5）攻丝；M6 外圆也认
#   {"op":"thread","size":"M8","points":[[20,10]],"axis":"Y","depth":12}   只做指定位置；axis 是孔的方向
#   {"op":"cut","sketch":"h","depth":15,"thread":"M6"}             切孔时顺手攻丝（画成 Φ6 也会自动改成底孔 Φ5）
# mode: auto（默认）= 装饰螺纹线 + 环槽牙；ring 只要环槽牙；cosmetic 只要装饰螺纹线（着色显示）；none 光孔
#
# 环槽牙：一次旋转切除出全部牙，同规格的孔用阵列复制。看上去是螺纹，但没有螺旋升角。真实螺旋用 thread_helix，慢很多。
# 攻丝总是排在零件的最后做：倒角、圆角先完成，选边时不会选到几百条牙边，重建也快。

THREAD_PITCH = {1.6: 0.35, 2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0, 16: 2.0, 18: 2.5,
                20: 2.5, 22: 2.5, 24: 3.0, 27: 3.0, 30: 3.5, 33: 3.5, 36: 4.0, 42: 4.5, 48: 5.0}
THREAD_MODES = ("auto", "ring", "cosmetic", "helix", "native", "none")
THREAD_TURN_LIMIT = 260         # 一组孔的总牙数超过这个数，auto 就只切孔口的几牙：再多会明显拖慢重建和显示
THREAD_SINGLE_LIMIT = 12        # 排不成圆周或矩形阵列的孔逐个切，最多这么多个
COVERED_TURNS = 4               # 装配后被螺钉占住的孔，只切孔口几牙：看得见，又不拖慢整机重建和干涉检查
CLEAR_WORDS = ("通孔", "过孔", "沉", "光孔", "螺栓孔", "安装孔", "销", "clear", "cbore", "through", "pin")
THREAD_WORDS = ("螺纹", "螺孔", "攻丝", "丝孔", "牙孔", "tapped", "thread")


def thread_spec(size, pitch=None) -> tuple:
    """"M6"、6、"M10x1" → (大径, 螺距)。"""
    mt = re.fullmatch(r"[Mm]?\s*(\d+(?:\.\d+)?)(?:\s*[xX×*]\s*(\d+(?:\.\d+)?))?", str(size).strip())
    if not mt:
        raise ValueError(f"螺纹规格 {size!r} 无法识别，应如 M6 或 M10x1")
    d = float(mt.group(1))
    d = int(d) if d == int(d) else d
    P = float(pitch or mt.group(2) or THREAD_PITCH.get(d, 0))
    if P <= 0:
        raise ValueError(f"M{d:g} 没有默认螺距，请写成 M{d:g}x螺距")
    if P * 2 >= d:
        raise ValueError(f"M{d:g} 的螺距 {P:g} 过大")
    return d, P


def thread_label(d, P) -> str:
    return f"M{d:g}" if THREAD_PITCH.get(d) == P else f"M{d:g}x{P:g}"


def tap_drill(d, P=None) -> float:
    """螺纹底孔直径。粗牙小规格用表值，其余按 d−P。"""
    row = SOCKET_SCREWS.get(d)
    if row and (P is None or P == row[0]):
        return row[7]
    return round(d - (P or THREAD_PITCH[d]), 2)


def thread_mode(v=None) -> str:
    """省略或写 auto 时听全局设置（启动参数 --thread-style）。"""
    m = str(v or "auto").lower()
    if m not in THREAD_MODES:
        raise ValueError(f"thread 应为 {'/'.join(THREAD_MODES)}")
    return CFG.thread_style if m == "auto" else m


def screw_thread_mode(v=None) -> str:
    """螺钉、螺栓、螺母的牙和本体一次旋转成形，几乎不花时间，所以 auto 就是 ring。"""
    m = thread_mode(v)
    return "ring" if m == "auto" else m


def groove_comb(root, sign, P, a, n) -> list:
    """梳齿形切除截面（一圈闭合折线），点是 (半径, 轴向位置)。sign=-1 内螺纹（从孔里往外切到大径），+1 外螺纹。
    牙底留 P/8 平台、牙型角 60°；相邻两牙的斜边在空气一侧相交，所以每牙只要 3 条线。"""
    tip, close = root + sign * 0.758 * P, root + sign * 0.98 * P
    pts = [(close, a), (tip, a)]
    for i in range(n):
        y = a + i * P
        pts += [(root, y + 0.4375 * P), (root, y + 0.5625 * P), (tip, y + P)]
    pts.append((close, a + n * P))
    return pts


def _comb_entities(pts, axis, c) -> list:
    """把 (半径, 轴向) 点放到过孔轴的平面里。Y 轴孔画在 Front [X,Y]，Z 轴孔画在 Top [X,Z]，X 轴孔画在 Front [X,Y]。"""
    ts = [t for _, t in pts]
    if axis == "X":                                         # c = [Y, Z]
        P2 = [[round(t, 5), round(c[0] + r, 5)] for r, t in pts]
        ends = [[min(ts), c[0]], [max(ts), c[0]]]
    else:                                                   # Y: c = [X, Z]；Z: c = [X, Y]
        P2 = [[round(c[0] + r, 5), round(t, 5)] for r, t in pts]
        ends = [[c[0], min(ts)], [c[0], max(ts)]]
    return [{"type": "polyline", "closed": True, "points": P2}, {"type": "centerline", "from": ends[0], "to": ends[1]}]


def ring_cut_ops(oid, d, P, a, n, axis="Y", c=(0.0, 0.0), internal=True) -> list:
    """一个孔（或一根轴）的环槽牙：必要时建过轴线的平面 → 画梳齿 → 旋转切除。a 是牙的起点，n 是牙数。"""
    base, off = {"Y": ("Front", c[1]), "Z": ("Top", c[1]), "X": ("Front", c[1])}[axis]
    ops, on = [], base
    if abs(off) > 1e-6:
        on = oid + "_轴截面"
        ops.append({"op": "plane", "id": on, "base": base, "offset": round(off, 5)})
    root, sign = (d / 2, -1) if internal else (d / 2 - 0.6134 * P, 1)
    return ops + [{"op": "sketch", "id": oid + "_牙型", "on": on, "entities": _comb_entities(groove_comb(root, sign, P, a, n), axis, c)},
                  {"op": "revolve", "id": oid, "sketch": oid + "_牙型", "angle": 360, "cut": True}]


# ---------------- 显示 ----------------
def show_threads(model) -> bool:
    """打开“装饰螺纹线”和“上色的装饰螺纹线”。只改这一个文档，零件和装配体都要各自打开。"""
    ok = True
    for pref in (41, 230):                                  # swDisplayCosmeticThreads / swDisplayShadedCosmeticThreads
        r = try_call(model.Extension, "SetUserPreferenceToggle", pref, 0, True)
        if not r:
            r = try_call(model, "SetUserPreferenceToggle", pref, True)
        ok = ok and bool(r)
    return ok


# ---------------- 找孔 ----------------
_AXK = {"X": 0, "Y": 1, "Z": 2}
_AXC = {"X": (1, 2), "Y": (0, 2), "Z": (0, 1)}              # 垂直于轴的两个坐标，和草图写法一致


def _read_cylinders(faces, accept, gap=1e-3) -> list:
    """轴线平行于坐标轴、半径被 accept 接受的圆柱面；同轴同半径、间隔不超过 gap 的几片合并（切过牙的孔壁是一圈圈的）。"""
    out = []
    for f in faces:
        c = cylinder_info(f)
        if not c or not accept(c["r"]):
            continue
        ax = max("XYZ", key=lambda k: abs(c["d"][_AXK[k]]))
        if abs(abs(c["d"][_AXK[ax]]) - 1) > 1e-6:
            continue
        b, k = floats(try_call(f, "GetBox")), _AXK[ax]
        if not b:
            continue
        uv = [c["o"][i] for i in _AXC[ax]]
        lo, hi = b[k] / MM, b[k + 3] / MM
        hit = next((q for q in out if q["axis"] == ax and abs(q["r"] - c["r"]) < 1e-3 and math.dist(q["c"], uv) < 5e-3
                    and lo < q["b"] + gap and hi > q["a"] - gap), None)
        if hit:
            hit.update(a=min(hit["a"], lo), b=max(hit["b"], hi))
            hit["faces"].append(f)
        else:
            out.append({"axis": ax, "c": [round(v, 6) + 0.0 for v in uv], "r": c["r"], "a": lo, "b": hi, "faces": [f]})
    return out


def _thread_targets(self, op, d, P) -> list:
    """要攻丝的圆柱面。先看指定特征自己的面（快），找不到再查整个零件。"""
    def accept(r):
        D = 2 * r
        inner, outer = d - 1.3 * P <= D <= d - 0.7 * P, d - 0.25 * P <= D <= d + 0.02
        ext = op.get("external")
        return (inner and ext is not True) or (outer and ext is not False)
    pts, axis = op.get("points"), op.get("axis")
    if pts is None and "pcd" in op:
        pts = _hole_centers(op)
    done = self.ctx.__dict__.setdefault("threaded", set())

    def key(q):
        return (q["axis"], round(q["c"][0], 2), round(q["c"][1], 2), round((q["a"] + q["b"]) / 2, 1), thread_label(d, P))

    def pick(cyl):
        cyl = [q for q in cyl if (axis is None or q["axis"] == axis) and key(q) not in done]
        if _num(op.get("at")):                              # 孔口所在高度（沿孔轴）；倒过角时圆柱面会短一点
            cyl = [q for q in cyl if q["a"] - 0.35 * d - 1 <= op["at"] <= q["b"] + 0.35 * d + 1]
        if pts is None:
            return cyl
        got = [next((q for q in cyl if math.dist(q["c"], p) < 0.02), None) for p in pts]
        return got if op.get("like") or all(got) else []
    cyl, got = [], []
    if op.get("of") and not op.get("like"):
        f = self._feature_by_id(op["of"])
        cyl = _read_cylinders(try_call(f, "GetFaces") or (), accept, 1.2 * P)
        got = pick(cyl)
    if not got:
        cyl = _read_cylinders((f for b in _bodies(self.model) for f in (try_call(b, "GetFaces") or ())), accept, 1.2 * P)
        got = pick(cyl)
    if op.get("like") and pts is not None:                  # 孔后面又被镜像或阵列过：把同直径、同深度的孔都算上
        seed = [q for q in got if q]
        got = [q for q in cyl if key(q) not in done and any(q["axis"] == s["axis"] and abs(q["r"] - s["r"]) < 1e-3
                                                            and abs((q["b"] - q["a"]) - (s["b"] - s["a"])) < 0.02 for s in seed)]
    if not got:
        lab = thread_label(d, P)
        if pts is None and any(k[4] == lab for k in done):  # 前面的步骤已经攻过同规格的孔
            return []
        plain = _read_cylinders((f for b in _bodies(self.model) for f in (try_call(b, "GetFaces") or ())), lambda r: abs(2 * r - d) < 0.02) \
            if op.get("external") is False else []
        raise SwError(f"没找到能攻 {lab} 的孔" + (f"：零件上有 {len(plain)} 个 Φ{d:g} 的孔，那是光孔尺寸" if plain else ""), "SELECTOR_EMPTY",
                      f"{lab} 的底孔直径是 {tap_drill(d, P):g}；外螺纹的外圆直径是 {d:g}")
    seat = self.ctx.__dict__.get("hole_mouth", {}).get(op.get("at_of"))          # 异形孔：孔位点就在孔口平面上
    for q in got:
        if _num(op.get("at")):
            q["at"] = float(op["at"])
        elif seat:
            q["at"] = seat[0][_AXK[q["axis"]]]
    for q in got:
        done.add(key(q))
    return got


def _thread_range(self, q, op, d, P, box) -> dict:
    """牙从哪头开始、多长。孔口：给了 at 用 at；没给时取离零件外表面近的一头。"""
    a, b, k = q["a"], q["b"], _AXK[q["axis"]]
    ea, eb = (abs(a - box[k]), abs(b - box[k + 3])) if box else (0.0, 0.0)
    through = bool(op.get("through")) or (box is not None and max(ea, eb) < 0.05)
    if "at" in q:
        top = abs(b - q["at"]) <= abs(a - q["at"])
        cham = abs((b if top else a) - q["at"]) > 0.05
    else:
        top, cham = eb <= ea, min(ea, eb) > 0.05
    inner = 2 * q["r"] < d - 0.5 * P
    L = b - a
    want = float(op["depth"]) if op.get("depth") else (L if through or not inner else L - P)
    lead = (0.15 if cham else 0.6) * P if inner else -0.4375 * P    # 外螺纹从端面外起刀，端部能切完整
    tail = 0.6 * P if through and inner else 0.1 * P
    n = int((min(want, L - (0 if through else 0.4 * P)) - lead - tail) / P + 1e-6)
    q.update(inner=inner, top=top, through=through, n=max(n, 0), depth=min(want, L), mouth=b if top else a,
             start=(b - lead - max(n, 0) * P) if top else (a + lead))
    return q


def _grid(cs):
    """矩形均布：返回 (nu, du, nv, dv, 起点)；不是就返回 None。"""
    us, vs = sorted({round(c[0], 3) for c in cs}), sorted({round(c[1], 3) for c in cs})
    if len(us) * len(vs) != len(cs) or len({(round(c[0], 3), round(c[1], 3)) for c in cs}) != len(cs):
        return None

    def step(v):
        ds = [y - x for x, y in zip(v, v[1:])]
        return (ds[0] if ds else 0.0) if not ds or max(ds) - min(ds) < 2e-3 else None
    du, dv = step(us), step(vs)
    return None if du is None or dv is None else (len(us), du, len(vs), dv, [us[0], vs[0]])


def _pcd_even(cs) -> bool:
    """绕零件主轴线（过原点）均布一整圈。"""
    n, rs = len(cs), [math.hypot(*c) for c in cs]
    if n < 3 or min(rs) < 1e-3 or max(rs) - min(rs) > 2e-3:
        return False
    an = sorted(math.atan2(c[1], c[0]) % (2 * math.pi) for c in cs)
    gaps = [(y - x) for x, y in zip(an, an[1:] + [an[0] + 2 * math.pi])]
    return max(abs(g - 2 * math.pi / n) for g in gaps) < 1e-4


def _cut_rings(self, op, g, d, P) -> int:
    """给一组同规格同深度的孔切环槽牙：先切一个，再阵列。返回完成的孔数。"""
    q0, n = g[0], g[0]["n"]
    names = {"X": ("Y", "Z"), "Y": ("X", "Z"), "Z": ("X", "Y")}[q0["axis"]]

    def cut(q):
        self._thread_no = getattr(self, "_thread_no", 0) + 1
        oid = f"{op.get('id') or '螺纹 ' + thread_label(d, P)}_牙{self._thread_no}"
        while oid in self.ctx.features:                     # 分几次调用时编号接着往下排
            self._thread_no += 1
            oid = oid.rsplit("_牙", 1)[0] + f"_牙{self._thread_no}"
        for o in ring_cut_ops(oid, d, P, q["start"], n, q["axis"], q["c"], q["inner"]):
            _sub(self, o)
        return oid
    if len(g) == 1:
        cut(q0)
        return 1
    grid = _grid([q["c"] for q in g])
    how = "圆周" if q0["axis"] == "Y" and _pcd_even([q["c"] for q in g]) else "线性" if grid else None
    rest = g[1:]
    if how:
        if how == "线性":
            q0 = min(g, key=lambda q: math.dist(q["c"], grid[4]))
            rest = [q for q in g if q is not q0]
        oid = cut(q0)
        try:
            if how == "圆周":
                _sub(self, {"op": "circular_pattern", "id": oid + "阵列", "features": [oid], "count": len(g)})
            else:
                dirs = [(ax, k, s) for ax, k, s in ((names[0], grid[0], grid[1]), (names[1], grid[2], grid[3])) if k > 1]
                lp = {"op": "linear_pattern", "id": oid + "阵列", "features": [oid]}
                for i, (ax, k, s) in enumerate(dirs):
                    t = "2" if i else ""
                    lp.update({"direction" + t: ax, "count" + t: k, "spacing" + t: round(s, 5)})
                _sub(self, lp)
            return len(g)
        except Exception as e:  # noqa: BLE001              # 阵列不成就逐个切
            self.log(f"螺纹{how}阵列没成功，改为逐个切：{str(e)[:120]}")
    else:
        cut(q0)
    done = 1
    for q in rest[:THREAD_SINGLE_LIMIT - 1]:
        cut(q)
        done += 1
    return done


def _cosmetic_edges(self, g) -> list:
    """每个孔的孔口圆边。先把坐标都读出来：插入一条装饰螺纹线之后，后面的边对象可能失效。"""
    out = []
    for q in g:
        k, best = _AXK[q["axis"]], None
        for f in q["faces"]:
            for e in (try_call(f, "GetEdges") or ()):
                r = EdgeRec(e, -1)
                if r["type"] != "circle" or not r["s"] or abs((r["radius"] or 0) / MM - q["r"]) > 0.01:
                    continue
                off = abs(r["s"][k] / MM - q["mouth"])
                if off < 0.05 and (best is None or off < best[0]):
                    best = (off, r)
        if best:
            best[1]["index"] = len(out)
            out.append(best[1])
    return out


def _add_cosmetic(self, op, g, d, P) -> int:
    m, fm, lab = self.model, self.model.FeatureManager, thread_label(d, P)
    note, done = str(op.get("note") or lab), 0
    for r, q in zip(_cosmetic_edges(self, g), g):
        dia = d if q["inner"] else round(d - 1.0825 * P, 3)
        end, dep = (2 if q["through"] and not op.get("depth") else 0), q["depth"]
        for args in (("InsertCosmeticThread3", 8, "Machine Threads", lab, dia * MM, end, dep * MM, note),     # ISO，机械螺纹
                     ("InsertCosmeticThread3", -2, "", "", dia * MM, end, dep * MM, note),
                     ("InsertCosmeticThread2", end, dia * MM, dep * MM, note)):
            try:
                select_records(m, [r], "EDGE", 0, "s")
            except SwError:
                break
            if try_call(fm, *args) is not None:
                done += 1
                break
    m.ClearSelection2(True)
    return done


def _check_thread(op, sketches, planes, ids):
    d, P = thread_spec(op.get("size"), op.get("pitch"))
    mode = thread_mode(op.get("mode"))
    if op.get("axis") is not None and op["axis"] not in _AXK:
        raise ValueError("thread.axis 应为 X/Y/Z（孔的方向）")
    if op.get("points") is not None:
        if not op["points"]:
            raise ValueError("thread.points 不能为空")
        for p in op["points"]:
            _pt(p, "points[]", False)
    elif "pcd" in op:
        _hole_centers(op)
    if "depth" in op and op["depth"] is not None:
        _posnum(op, "depth")
    if op.get("turns") is not None and (not isinstance(op["turns"], int) or op["turns"] < 1):
        raise ValueError("thread.turns（每个孔最多切几牙）必须是 ≥1 的整数")
    if op.get("of") is not None and op["of"] not in ids:
        raise ValueError(f"thread.of 引用了不存在的特征 id {op['of']!r}")
    if mode == "helix" and not op.get("helix"):
        raise ValueError("thread 操作不直接做螺旋牙；螺钉写 thread:\"helix\"，孔用 hole_pattern 加 thread:\"helix\"，或直接写 thread_helix")


@builder_op("thread", check=_check_thread)
def _op_thread(self, op):
    """攻丝。装饰螺纹线供工程图和验收识别，环槽牙供眼睛看；任何一种没做成都会说明，不会悄悄留下光孔。"""
    d, P = thread_spec(op["size"], op.get("pitch"))
    mode, lab = thread_mode(op.get("mode")), thread_label(d, P)
    if mode == "none":
        return
    box = part_box(self.model)
    box = [v / MM for v in box] if box else None
    groups: dict = {}
    for q in _thread_targets(self, op, d, P):
        _thread_range(self, q, op, d, P, box)
        groups.setdefault((q["axis"], round(q["r"], 3), round(q["mouth"], 2), q["top"], round(q["start"], 2), q["n"]), []).append(q)
    want_cos = mode in ("auto", "cosmetic", "helix", "native") and op.get("cosmetic", True)
    total = ring = cos = 0
    shaded, notes = False, []
    if not groups:
        self.log(f"{lab} 的孔前面已经攻过丝")
        return
    for g in groups.values():
        total += len(g)
        if want_cos:
            cos += _add_cosmetic(self, op, g, d, P)
        if mode == "native":                                # [V3.9] 试用 SolidWorks 自带的螺纹特征；做不成退回环槽牙
            try:
                ring += native_threads(self, op, g, d, P)
                continue
            except Exception as e:  # noqa: BLE001
                notes.append(f"SolidWorks 自带螺纹没做成，改用环槽牙：{str(e)[:160]}")
        todo = g[1:] if op.get("helix") else g              # 第 1 个孔另做真实螺旋牙
        n = g[0]["n"]
        cap = int(op.get("turns") or n)
        if mode == "auto" and todo and min(n, cap) * len(todo) > THREAD_TURN_LIMIT:      # 孔多：只切孔口看得见的几牙，深处由装饰螺纹线表示
            cap = max(THREAD_TURN_LIMIT // len(todo), 3)
        if cap < n:
            n = cap
            for q in todo:
                q.update(start=q["start"] + (q["n"] - n) * P if q["top"] else q["start"], n=n)
            self.log(f"{lab}：每个孔切孔口的 {n} 牙，全长由装饰螺纹线表示")
        heavy = mode == "auto" and (n * len(todo) > 2 * THREAD_TURN_LIMIT
                                    or len(todo) > THREAD_SINGLE_LIMIT and not _pcd_even([q["c"] for q in todo]) and not _grid([q["c"] for q in todo]))
        if mode in ("cosmetic", "helix") or not todo or g[0]["n"] < 1 or heavy:
            shaded = True
            if heavy:
                notes.append(f"{len(g)} 个孔太多或排列不规则，只画装饰螺纹线")
            continue
        try:
            ring += _cut_rings(self, op, todo, d, P)
        except Exception as e:  # noqa: BLE001
            shaded = True
            notes.append(f"环槽牙没切成：{str(e)[:160]}")
    if op.get("helix"):
        _sub(self, op["helix"])
        ring += 1
    if shaded and not show_threads(self.model):
        notes.append("没能打开上色的装饰螺纹线，着色视图里可能看不到")
    if want_cos and op.get("require") and cos < total:
        raise SwError(f"装饰螺纹只完成 {cos}/{total} 处", "FEATURE_FAILED", "孔已按底孔直径建好；检查孔口圆边是否完整")
    if max(ring, cos if want_cos else 0, 0 if op.get("cosmetic", True) else total) < total:
        self.warnings.append(f"{op.get('id') or lab}：{total} 处里只有 {max(ring, cos)} 处做出了螺纹。" + "；".join(notes))
    elif notes:
        self.warnings.append(f"{op.get('id') or lab}：" + "；".join(notes))
    self.log(f"螺纹 {lab} × {total}：环槽牙 {ring}，装饰螺纹线 {cos if want_cos else '由异形孔自带'}")


# ---------------- 配方整理：自动攻丝、攻丝排到最后 ----------------
def _sketch_circles(sk) -> list:
    """草图里圆类实体（可以改直径的那几种）。"""
    return [e for e in (sk or {}).get("entities") or [] if e.get("type") in ("circle", "circle_pattern", "circle_grid")]


def _dia(e) -> float:
    return float(e["diameter"]) if "diameter" in e else 2 * float(e.get("radius", 0))


def thread_followup(op: dict, sketch: dict | None) -> list:
    """一步切除（或异形孔）后面要不要跟一步攻丝。会就地把误画成大径的圆改成底孔。返回要追加的操作。"""
    if op["op"] == "hole_wizard":
        if HOLE_KIND_CN.get(op.get("kind"), op.get("kind")) != "tapped" or op.get("thread") == "none":
            return []
        try:
            d, P = thread_spec(op["size"])
        except ValueError:
            return []                                       # 英制螺纹：只用异形孔自带的装饰螺纹线
        t = {"op": "thread", "size": thread_label(d, P), "of": op["id"], "cosmetic": False, "external": False, "optional": True,
             "at_of": op["id"]}
        if op.get("thread_depth"):
            t["depth"] = op["thread_depth"]
        elif op.get("depth"):
            t["depth"] = round(op["depth"] * THREAD_SHARE, 3)
        return [t]
    cs = _sketch_circles(sketch)
    spec = op.get("thread")
    if spec in (None, "", True):
        text = f"{op.get('id', '')} {op.get('sketch', '')}".lower()
        mt = re.search(r"(?<![a-z])m\s?(\d+(?:\.\d+)?)(?:x(\d+(?:\.\d+)?))?", text)
        named = spec is True or any(w in text for w in THREAD_WORDS) or (mt and not any(w in text for w in CLEAR_WORDS))   # “M6孔”就是螺纹孔
        if not cs or not named:
            return []
        ds = {round(_dia(e), 2) for e in cs}
        fit = [d for d in THREAD_PITCH if ds & {round(tap_drill(d), 2), round(d - THREAD_PITCH[d], 2)}]
        if mt and float(mt.group(1)) in THREAD_PITCH:
            spec = mt.group(0).replace(" ", "").upper().replace("X", "x")
        elif fit:
            spec = f"M{fit[0]:g}"
        else:
            nominal = [d for d in THREAD_PITCH if ds & {float(d)}]
            if not nominal:
                return []
            spec = f"M{nominal[0]:g}"
        auto = True
    elif str(spec).lower() == "none":
        return []
    else:
        auto = False
    d, P = thread_spec(spec)
    drill, hit = tap_drill(d, P), 0
    for e in cs:
        D = _dia(e)
        if abs(D - d) < 0.02:                               # 画成了大径：改成底孔
            e.pop("radius", None)
            e["diameter"] = drill
            hit += 1
        elif d - 1.3 * P <= D <= d - 0.7 * P:
            hit += 1
    if cs and not hit:
        if auto:
            return []
        raise ValueError(f"thread={spec}：草图里没有直径 {drill:g}（{thread_label(d, P)} 底孔）的圆")
    return [{"op": "thread", "id": f"{op['id']}_螺纹", "size": thread_label(d, P), "of": op["id"], "external": False, "optional": auto,
             **({"depth": round(max(op["depth"] - P, P), 3)} if _num(op.get("depth")) and op.get("end", "blind") == "blind" else {}),
             **({"through": True} if str(op.get("end", "")).startswith("through") else {})}]


_THREAD_AFTER = {"appearance", "color", "render", "save", "material"}


def defer_threads(ops: list) -> list:
    """攻丝移到几何步骤的最后（不越过 save）。后面有镜像或阵列会复制这些孔时，改为按直径和深度把副本也找出来。"""
    out: list = []
    seg: list = []

    def flush(tail):
        th = [o for o in seg if o["op"] == "thread"]
        if th:
            body = [o for o in seg if o["op"] != "thread"]
            for t in th:
                later = seg[seg.index(t) + 1:]
                copies = [o for o in later if o["op"] in ("mirror", "circular_pattern", "linear_pattern")]
                if any(o.get("body") or o.get("bodies") or t.get("of") in (o.get("features") or ()) for o in copies):
                    t["like"] = True
                    if t.get("points") is None and "pcd" not in t:   # 没有孔位可对照，就按尺寸找
                        t.pop("of", None)
                        t.pop("like")
            k = len(body)
            while k and body[k - 1]["op"] in _THREAD_AFTER:
                k -= 1
            out.extend(body[:k] + th + body[k:])
        else:
            out.extend(seg)
        out.extend(tail)
        seg.clear()
    for o in ops:
        if o["op"] == "save":
            flush([o])
        else:
            seg.append(o)
    flush([])
    return out


def plain_hole_hint(d) -> str | None:
    """光孔直径正好是螺纹底孔时提醒一句（整数直径很可能就是普通孔，不提醒）。"""
    if abs(d - round(d)) < 1e-6:
        return None
    m = next((k for k in THREAD_PITCH if abs(tap_drill(k) - d) < 1e-6), None)
    return f"Φ{d:g} 是 M{m:g} 的底孔直径，这里建成了光孔。要装螺钉的话，在这一步加 \"thread\":\"M{m:g}\"" if m else None


@selftest_case
def _st_threads(check):
    check("螺纹规格识别", [thread_spec(v) for v in ("M6", 8, "M10x1", "m12×1.5")] == [(6, 1.0), (8, 1.25), (10, 1.0), (12, 1.5)])
    check("螺纹底孔", [tap_drill(6), tap_drill(8), tap_drill(16), tap_drill(10, 1.0)] == [5.0, 6.8, 14.0, 9.0])
    c = groove_comb(3.0, -1, 1.0, -8.0, 5)
    check("环槽截面：每牙 3 条线，外到大径", len(c) == 3 + 3 * 5 and max(r for r, _ in c) == 3.0 and min(r for r, _ in c) > 1.9 and c[-1][1] == -3.0)
    base = [{"op": "sketch", "id": "b", "on": "Top", "entities": [{"type": "rectangle", "center": [0, 0], "width": 60, "height": 60}]},
            {"op": "extrude", "id": "p", "sketch": "b", "depth": 20}]
    hole = {"op": "sketch", "id": "h", "on": {"face": "top"}, "entities": [{"type": "circle", "center": [10, 0], "diameter": 6}]}
    end = [{"op": "chamfer", "distance": 0.5, "edges": {"of_face": "top", "type": "circle"}}, {"op": "color", "color": "red"}]
    o = normalize_ops(base + [hole, {"op": "cut", "id": "c", "sketch": "h", "depth": 15, "thread": "M6"}] + end)
    check("切孔带 thread：大径改成底孔，攻丝排在倒角后、上色前", o[2]["entities"][0]["diameter"] == 5.0 and [q["op"] for q in o[-3:]] == ["chamfer", "thread", "color"])
    o = normalize_ops(base + [dict(hole, id="螺纹孔草图"), {"op": "cut", "id": "M6螺纹孔", "sketch": "螺纹孔草图", "depth": 15}])
    check("名字里写了螺纹孔就自动攻丝", o[-1]["op"] == "thread" and o[-1]["size"] == "M6")
    o = normalize_ops(base + [hole, {"op": "cut", "id": "c", "sketch": "h", "depth": 15}])
    check("普通孔不受影响", o[-1]["op"] == "cut" and o[2]["entities"][0]["diameter"] == 6)
    o = normalize_ops(base + [dict(hole, id="M6孔"), {"op": "cut", "sketch": "M6孔", "end": "through_all"}])
    check("“M6孔”按螺纹孔做，“M6通孔”按过孔做", o[-1]["op"] == "thread" and normalize_ops(
        base + [dict(hole, id="M6通孔"), {"op": "cut", "sketch": "M6通孔", "end": "through_all"}])[-1]["op"] == "cut")
    o = normalize_ops([{"op": "template", "name": "plate_with_holes", "length": 80, "width": 60, "thickness": 10, "thread": "M6"}])
    check("安装板和法兰模板可以直接写 thread", o[-1]["op"] == "thread" and o[-1]["size"] == "M6")
    if "hole_wizard" in OP_NAMES:                           # 86 停用时没有这个操作
        o = normalize_ops(base + [{"op": "hole_wizard", "kind": "tapped", "size": "M6", "on": "top", "points": [[0, 0]], "depth": 12}])
        check("异形孔向导的螺纹孔也带牙", o[-1]["op"] == "thread" and o[-1]["of"] == o[-2]["id"])
    for k in ("hex_bolt", "hex_nut", "socket_screw"):
        o = normalize_ops([{"op": "template", "name": k, "size": "M10", **({} if k == "hex_nut" else {"length": 30})}])
        n = max(len(e.get("points") or ()) for q in o if q["op"] == "sketch" for e in q["entities"])
        check(f"{k} 默认带牙", n > 12)
    o = normalize_ops(base + [{"op": "template", "name": "hole_pattern", "type": "tapped", "size": "M16", "y": 20, "points": [[0, 0]], "through": True}])
    check("hole_pattern 螺纹孔默认带牙，支持到 M48", o[-1]["op"] == "thread")
