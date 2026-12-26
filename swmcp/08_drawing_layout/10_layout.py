# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工程图排版计算（国标图框、视图布局、尺寸避让）】国标图框、标题栏、视图布局、尺寸避让
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# ---- V3.2 drawing standardization: GB frames / title blocks / view layout / dimension collision avoidance (pure functions, unit tested) ----
# Sheet size (mm, width, height, margin c); binding margin a = 25. A4 portrait, others landscape (GB/T 14689)
GB_SHEETS = {"A4": (210.0, 297.0, 5.0), "A3": (420.0, 297.0, 5.0), "A2": (594.0, 420.0, 10.0),
             "A1": (841.0, 594.0, 10.0), "A0": (1189.0, 841.0, 10.0)}
GB_PAPER_ENUM = {"A4": 7, "A3": 8, "A2": 9, "A1": 10, "A0": 11}   # swDwgPaperSizes_e (A4 portrait = 7)
GB_SCALES = [(10, 1), (5, 1), (2, 1), (1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 50), (1, 100)]  # GB/T 14690 preferred
TITLE_W, TITLE_H = 180.0, 56.0


def gb_frame(sheet: str) -> dict:
    key = str(sheet).upper()
    if key not in GB_SHEETS:
        raise ValueError(f"不支持图幅 {sheet}，可用 {', '.join(GB_SHEETS)} 或 auto")
    W, H, c = GB_SHEETS[key]
    a = 25.0
    fr = (a, c, W - c, H - c)
    tb = (fr[2] - TITLE_W, fr[1], fr[2], fr[1] + TITLE_H)
    return {"sheet": key, "width": W, "height": H, "frame": fr, "title": tb}


def gb_title_block(tb, values: dict | None = None):
    """GB/T 10609.1-style title block (180×56, simplified): returns (thick lines, thin lines, texts).
    Line = (x1, y1, x2, y2); text = (x, y, height, content) where (x, y) is the text's lower-left corner (mm)."""
    v = values or {}
    x0, y0, x1, y1 = tb
    X = lambda dx: x0 + dx  # noqa: E731
    Y = lambda dy: y0 + dy  # noqa: E731
    thick = [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0),
             (X(80), y0, X(80), y1), (X(130), y0, X(130), y1), (x0, Y(28), X(80), Y(28)),
             (X(130), Y(20), x1, Y(20)), (X(130), Y(38), x1, Y(38)), (X(80), Y(36), X(130), Y(36)),
             (X(80), Y(9), X(130), Y(9))]
    thin = []
    for k in (7, 14, 21, 35, 42, 49):                      # left zone rows every 7 mm
        thin.append((x0, Y(k), X(80), Y(k)))
    for dx in (10, 20, 36, 52, 64):                         # change-record zone columns
        thin.append((X(dx), Y(28), X(dx), y1))
    for dx in (12, 24, 40, 52, 64):                         # signature zone columns
        thin.append((X(dx), y0, X(dx), Y(28)))
    thin.append((X(80), Y(27), X(130), Y(27)))              # stage / weight / scale header
    for dx in (86.5, 93, 99.5, 106, 118):
        thin.append((X(dx), Y(9), X(dx), Y(36)))
    t = []

    def lab(dx, dy, s, h=2.5, max_w=None):
        s = str(s)
        if max_w:
            units = sum(1.0 if ord(ch) > 127 else 0.62 for ch in s) or 1
            if units * h > max_w:
                h = max(1.8, max_w / units)
            while sum(1.0 if ord(ch) > 127 else 0.62 for ch in s) * h > max_w + 1e-6 and len(s) > 1:
                s = s[:-1]
        t.append((X(dx), Y(dy), round(h, 2), s))
    for dx, s in ((1, "标记"), (11, "处数"), (21, "分区"), (37, "更改文件号"), (53, "签名"), (65, "年、月、日")):
        lab(dx, 29.5, s)
    for dy, s in ((22.5, "设计"), (15.5, "审核"), (8.5, "工艺"), (1.5, "批准")):
        lab(1, dy, s)
    lab(41, 22.5, "标准化")
    lab(81, 28.5, "阶段标记")
    lab(107, 28.5, "重量")
    lab(119, 28.5, "比例")
    lab(81, 37.5, "材料")
    lab(131, 39.5, "单位名称")
    lab(131, 21.5, "图样名称")
    lab(131, 1.5, "图样代号")
    if v.get("designer"):
        lab(13, 22.5, v["designer"], 3.0, 10.5)
    if v.get("date"):
        lab(25, 22.5, v["date"], 2.5, 14.5)
    if v.get("material"):
        lab(90, 42.5, v["material"], 5.0, 38)
    if v.get("weight"):
        lab(107, 15, v["weight"], 3.5, 10.5)
    if v.get("scale"):
        lab(119.5, 15, v["scale"], 3.5, 10)
    lab(82, 2.5, f"共 {v.get('sheets', 1)} 张  第 {v.get('sheet_no', 1)} 张", 3.0)
    if v.get("company"):
        lab(134, 44, v["company"], 5.0, 44)
    if v.get("name"):
        lab(134, 25.5, v["name"], 5.0, 44)
    if v.get("code"):
        lab(134, 7, v["code"], 5.0, 44)
    return thick, thin, t


def _rects_overlap(a, b, gap=0.0):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def _inside(r, outer):
    return r[0] >= outer[0] - 1e-9 and r[1] >= outer[1] - 1e-9 and r[2] <= outer[2] + 1e-9 and r[3] <= outer[3] + 1e-9


def plan_layout(sheet: str, sizes: dict, views: list[str], projection: str = "first",
                scale: tuple | None = None, pad: float = 16.0) -> dict | None:
    """Return the best layout on this sheet: prefer the largest scale; if the isometric view only fits one
    standard step lower (≥ 1/2.5 of the largest scale), take that step to keep all views."""
    plans = list(_plans_by_scale(sheet, sizes, views, projection, scale, pad))
    if not plans:
        return None
    best = plans[0]
    best_full = next((p for p in plans if "iso" not in views or "iso" in p["centers"]), None)
    if best_full is not None:
        s_any = best["scale"][0] / best["scale"][1]
        s_full = best_full["scale"][0] / best_full["scale"][1]
        if s_full >= s_any / 2.5 - 1e-12:
            best = best_full
    # with the scale fixed, enlarge view spacing step by step so views spread evenly instead of bunching in a corner
    full = "iso" in best["centers"]
    for k in (1.35, 1.7, 2.1, 2.6, 3.2, 4.0):
        cand = next(iter(_plans_by_scale(sheet, sizes, views, projection, best["scale"], pad * k)), None)
        if cand is None or ("iso" in cand["centers"]) != full:
            break
        if full and (cand["iso_factor"] or 0) < (best["iso_factor"] or 0):
            break
        best = cand
    return best


def _plans_by_scale(sheet, sizes, views, projection, scale, pad):
    """Layout at a fixed sheet: front + top (below in 1st angle / above in 3rd) + side view (right) + iso view;
    each view reserves pad on every side for dimensions. sizes: real view size at 1:1, {view: (w, h)} (mm).
    Returns the largest standard scale that fits and each view's centre / reserved rectangle; None if it can't fit."""
    fr = gb_frame(sheet)
    area = (fr["frame"][0] + 4, fr["frame"][1] + 4, fr["frame"][2] - 4, fr["frame"][3] - 4)
    tb = fr["title"]
    first = str(projection).lower() in ("first", "1", "第一角")
    has_top, has_side, has_iso = "top" in views, "side" in views, "iso" in views
    for num, den in ([scale] if scale else GB_SCALES):
        s = num / den
        wF, hF = sizes["front"][0] * s, sizes["front"][1] * s
        wT, hT = (sizes["top"][0] * s, sizes["top"][1] * s) if has_top else (0, 0)
        wS, hS = (sizes["side"][0] * s, sizes["side"][1] * s) if has_side else (0, 0)
        colw0 = max(wF, wT) + 2 * pad
        colw1 = (wS + 2 * pad) if has_side else 0
        rowF = max(hF, hS) + 2 * pad
        rowT = (hT + 2 * pad) if has_top else 0
        Bw, Bh = colw0 + colw1, rowF + rowT
        aw, ah = area[2] - area[0], area[3] - area[1]
        if Bw > aw or Bh > ah:
            continue
        # candidate anchors for the main block's lower-left corner: centred / top-left / centred along the top / left of the title block
        cands = [(area[0] + (aw - Bw) / 2, area[1] + (ah - Bh) / 2), (area[0], area[3] - Bh),
                 (area[0] + (aw - Bw) / 2, area[3] - Bh), (area[0] + (tb[0] - area[0] - Bw) / 2, area[3] - Bh),
                 (area[0], area[1] + (ah - Bh) / 2)]
        first_ok = None
        for bx, by in cands:
            if bx < area[0] - 1e-9 or by < area[1] - 1e-9:
                continue
            rects, centers = {}, {}
            yF0, yT0 = (by + rowT, by) if first else (by, by + rowF)
            centers["front"] = (bx + colw0 / 2, yF0 + rowF / 2)
            rects["front"] = (bx, yF0, bx + colw0, yF0 + rowF)
            if has_top:
                centers["top"] = (bx + colw0 / 2, yT0 + rowT / 2)
                rects["top"] = (bx, yT0, bx + colw0, yT0 + rowT)
            if has_side:
                centers["side"] = (bx + colw0 + colw1 / 2, yF0 + rowF / 2)
                rects["side"] = (bx + colw0, yF0, bx + colw0 + colw1, yF0 + rowF)
            if not all(_inside(r, area) and not _rects_overlap(r, tb) for r in rects.values()):
                continue
            plan = {"sheet": fr["sheet"], "scale": (num, den), "centers": centers, "rects": rects,
                    "iso_factor": None, "frame": fr}
            if not has_iso:
                first_ok = plan
                break
            first_ok = first_ok or plan
            free = [(bx + Bw, tb[3] + 2, area[2], area[3]), (bx + colw0, area[1], tb[0] - 2, yF0),
                    (bx + Bw, area[1], tb[0] - 2, area[3]), (area[0], area[1], bx, area[3]),
                    (bx + Bw, area[1], area[2], area[3]) if bx + Bw <= tb[0] else (0, 0, 0, 0)]
            for kk in (1.0, 0.75, 0.5, 0.35):
                wi, hi = sizes["iso"][0] * s * kk + pad, sizes["iso"][1] * s * kk + pad
                for fx0, fy0, fx1, fy1 in free:
                    if fx1 - fx0 >= wi and fy1 - fy0 >= hi:
                        cx, cy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
                        r = (cx - wi / 2, cy - hi / 2, cx + wi / 2, cy + hi / 2)
                        if _inside(r, area) and not _rects_overlap(r, tb) and \
                                not any(_rects_overlap(r, q) for q in rects.values()):
                            plan["centers"]["iso"], plan["rects"]["iso"], plan["iso_factor"] = (cx, cy), r, kk
                            first_ok = plan
                            break
                    if "iso" in first_ok["centers"]:
                        break
                if "iso" in first_ok["centers"]:
                    break
        if first_ok:
            yield first_ok


def choose_sheet(sizes: dict, views: list[str], projection: str, scale=None) -> dict:
    """Choose a sheet automatically: prefer ≥1:1 at A4/A3; otherwise the smallest sheet reaching ≥1:2; prefer
    plans where every requested view fits; otherwise the plan with the largest scale."""
    plans = []
    for sh in ("A4", "A3", "A2", "A1", "A0"):
        p = plan_layout(sh, sizes, views, projection, scale)
        if p is not None:
            p["_s"] = p["scale"][0] / p["scale"][1]
            p["_complete"] = "iso" not in views or "iso" in p["centers"]
            plans.append(p)
    if not plans:
        raise ValueError("零件太大，A0 图幅在 1:100 下也放不下")
    rules = [lambda p: p["sheet"] in ("A4", "A3") and p["_s"] >= 1 and p["_complete"],
             lambda p: p["_s"] >= 0.5 and p["_complete"],
             lambda p: p["sheet"] in ("A4", "A3") and p["_s"] >= 1,
             lambda p: p["_s"] >= 0.5]
    for rule in rules:
        for p in plans:
            if rule(p):
                return p
    return max(plans, key=lambda p: (p["_s"], p["_complete"]))


def place_labels(labels: list[dict], view_rect, blockers: list, frame_rect, margin: float = 7.0,
                 step: float = 6.0, gap: float = 1.2) -> dict:
    """Dimension-text collision avoidance: every label is moved outside its view outline (+margin), along the side it
    sits on (linear dimensions snap to horizontal/vertical, radial dimensions go along the radius), then pushed
    outward step by step until it overlaps nothing already placed, no other view and not the title block.
    labels: [{id, x, y, w, h, radial}] (mm, x/y = text centre). Returns {id: (x, y)}."""
    vx0, vy0, vx1, vy1 = view_rect
    cx, cy = (vx0 + vx1) / 2, (vy0 + vy1) / 2
    hw, hh = max((vx1 - vx0) / 2, 1e-6), max((vy1 - vy0) / 2, 1e-6)
    out = {}

    def box(x, y, L):
        return (x - L["w"] / 2, y - L["h"] / 2, x + L["w"] / 2, y + L["h"] / 2)
    order = sorted(labels, key=lambda L: (max(abs(L["x"] - cx) / hw, abs(L["y"] - cy) / hh)))
    fan = [45, 135, 315, 225, 20, 160, 340, 200, 70, 110, 290, 250]
    fan_i = 0
    for L in order:
        dx, dy = L["x"] - cx, L["y"] - cy
        if L.get("radial"):
            inside = abs(dx) < hw and abs(dy) < hh
            if inside:
                a = math.radians(fan[fan_i % len(fan)])
                fan_i += 1
                d = (math.cos(a), math.sin(a))
            else:
                n = math.hypot(dx, dy)
                d = (dx / n, dy / n) if n > 1e-9 else (0.7071, 0.7071)
        elif abs(dx) / hw > abs(dy) / hh:
            d = (1.0 if dx >= 0 else -1.0, 0.0)
        else:
            d = (0.0, 1.0 if dy >= 0 else -1.0)
        x, y = L["x"], L["y"]
        grow = (vx0 - margin, vy0 - margin, vx1 + margin, vy1 + margin)
        if d == (0.0, 1.0):
            y = max(y, grow[3] + L["h"] / 2)
        elif d == (0.0, -1.0):
            y = min(y, grow[1] - L["h"] / 2)
        elif d == (1.0, 0.0):
            x = max(x, grow[2] + L["w"] / 2)
        elif d == (-1.0, 0.0):
            x = min(x, grow[0] - L["w"] / 2)
        else:
            for _ in range(400):
                if not _rects_overlap(box(x, y, L), grow):
                    break
                x, y = x + d[0], y + d[1]
        best = (x, y)
        for _ in range(60):
            b = box(x, y, L)
            if not any(_rects_overlap(b, q, gap) for q in blockers) and _inside(b, frame_rect):
                best = (x, y)
                break
            x, y = x + d[0] * step, y + d[1] * step
            if not _inside(box(x, y, L), frame_rect):
                # off the sheet: go back to the near side and slide sideways to find a gap
                x, y = best
                d = (-d[1], d[0]) if not L.get("radial") else (-d[0], -d[1])
        out[L["id"]] = best
        blockers = blockers + [box(best[0], best[1], L)]
    return out


def label_size(value: float, kind: str, char_h: float = 3.5) -> tuple[float, float]:
    txt = f"{value:g}"
    n = len(txt) + (1 if kind in ("diameter", "radius") else 0)
    return 0.62 * char_h * n + 2.0, 1.6 * char_h


def prim_ends(p):
    k = p[0]
    if k in ("line", "centerline"):
        return p[1], p[2]
    if k == "arc3":
        return p[1], p[2]
    if k == "spline":
        return p[1][0], p[1][-1]
    return None, None
