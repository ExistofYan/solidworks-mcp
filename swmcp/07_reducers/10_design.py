# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【减速机设计计算（行星/谐波/摆线）】行星/谐波/摆线减速机设计计算
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# ---- V3.1 robot-joint reducers: design calculations (pure functions, unit tested) ----
MODULES_1 = [0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
MODULES_2 = [0.35, 0.7, 0.9, 1.125, 1.375, 1.75, 2.25, 2.75, 3.5, 4.5, 5.5, 7, 9]


def nearest_module(m: float, series2: bool = False) -> float:
    cands = MODULES_1 + (MODULES_2 if series2 else [])
    return min(cands, key=lambda x: (abs(x - m) / x, x))


def planetary_design(ratio: float, module: float, planets: int = 3, sun_teeth: int | None = None,
                     planet_teeth: int | None = None, max_error: float = 0.03, min_teeth: int = 12,
                     max_sun: int = 80) -> dict:
    """NGW single-stage planetary (ring fixed, sun input, carrier output): search for tooth counts meeting the
    concentric / assembly / adjacency conditions; returns ranked candidates."""
    if not (_num(module) and module > 0):
        raise ValueError("模数必须为正数")
    if not isinstance(planets, int) or not 2 <= planets <= 8:
        raise ValueError("行星轮个数应为 2~8")
    if ratio is not None and (not _num(ratio) or ratio <= 2.5 or ratio > 13):
        raise ValueError("单级 NGW 行星速比一般在 2.5~13 之间")
    N = planets
    cands = []
    zs_rng = [sun_teeth] if sun_teeth else range(min_teeth, max_sun + 1)
    for zs in zs_rng:
        zp_rng = [planet_teeth] if planet_teeth else range(min_teeth, 4 * max_sun)
        for zp in zp_rng:
            zr = zs + 2 * zp
            i = 1 + zr / zs
            if ratio is not None and not (planet_teeth and sun_teeth) and abs(i - ratio) / ratio > max_error:
                if i > ratio * (1 + max_error):
                    break
                continue
            if (zs + zr) % N:
                continue
            if not (zs + zp) * math.sin(math.pi / N) > zp + 2:
                continue
            cands.append({"sun_teeth": zs, "planet_teeth": zp, "ring_teeth": zr, "ratio": round(i, 5),
                          "ratio_error": round((i - ratio) / ratio, 5) if ratio else 0.0})
    if not cands:
        raise ValueError("找不到同时满足同心、装配、邻接条件的齿数组合；可放宽 max_error、改变行星轮个数或指定齿数")
    cands.sort(key=lambda c: (round(abs(c["ratio_error"]), 4), c["sun_teeth"] < 17, c["ring_teeth"]))
    best = cands[0]
    zs, zp, zr = best["sun_teeth"], best["planet_teeth"], best["ring_teeth"]
    a = module * (zs + zp) / 2
    geo = {"module": module, "planets": N, "center_distance": round(a, 4),
           "sun_pitch_diameter": round(module * zs, 4), "planet_pitch_diameter": round(module * zp, 4),
           "ring_pitch_diameter": round(module * zr, 4),
           "planet_tip_diameter": round(module * (zp + 2), 4),
           "adjacent_planet_gap": round(2 * a * math.sin(math.pi / N) - module * (zp + 2), 4),
           "ring_suggested_outer_diameter": round(module * (zr + 2.5) + max(6 * module, 10), 1)}
    warn = []
    if zs < 17:
        warn.append(f"太阳轮 {zs} 齿 < 17，标准齿形会根切，建议正变位或增加齿数")
    return {"best": best, "geometry": geo, "phases": planet_phases(zs, zp, zr, N), "candidates": cands[:8],
            "warnings": warn}


def _wrap(x, period):
    """Wrap into (-period/2, period/2]."""
    y = (x + period / 2) % period - period / 2
    return y if y > -period / 2 + 1e-12 else y + period


def planet_phases(zs: int, zp: int, zr: int, n: int) -> dict:
    """Planet positions and spin angles so sun-planet-ring all mesh (sun tooth 0 at 0 deg; external profile
    'teeth' of the ring sketch are the ring's tooth spaces). Degrees, in the sketch's 2D (a,b) frame."""
    ps, pr_ = 2 * math.pi / zs, 2 * math.pi / zp
    out, ring = [], []
    for k in range(n):
        th = 2 * math.pi * k / n
        delta = _wrap(th, ps)
        phi = th + math.pi + math.pi / zp + delta * zs / zp
        eps = _wrap(th - phi, pr_)
        psi = (th - eps * zp / zr) % (2 * math.pi / zr)
        out.append({"index": k, "position_deg": round(math.degrees(th), 6), "spin_deg": round(math.degrees(phi) % 360, 6)})
        ring.append(psi)
    spread = max(abs(_wrap(r - ring[0], 2 * math.pi / zr)) for r in ring)
    return {"planets": out, "ring_rotation_deg": round(math.degrees(ring[0]), 6),
            "ring_consistent": spread < 1e-6}


def harmonic_design(ratio: float, pitch_diameter: float | None = None, module: float | None = None,
                    pressure_angle: float = 20.0) -> dict:
    """Two-wave harmonic drive (circular spline fixed, wave generator input, flexspline output, reversed)."""
    if not _num(ratio) or ratio < 30 or ratio > 320:
        raise ValueError("谐波单级速比一般在 30~320")
    zf = round(2 * ratio)
    if abs(zf - 2 * ratio) > 1e-9:
        raise ValueError("双波谐波的速比应为整数或 .5（柔轮齿数 = 2×速比）")
    if module is None:
        if not (_num(pitch_diameter) and pitch_diameter > 0):
            raise ValueError("需要 pitch_diameter（分度圆直径）或 module")
        module = nearest_module(pitch_diameter / zf, series2=True)
    m = float(module)
    zc = zf + 2
    d = m * zf
    wall = round(max(0.012 * d, 0.3), 3)
    w0 = m
    rf_flex = gear_geometry(m, zf, pressure_angle)["rf"]
    r_in = rf_flex - wall
    return {"ratio": zf / 2, "flexspline_teeth": zf, "circular_spline_teeth": zc, "module": m,
            "pitch_diameter": round(d, 4), "radial_deformation": w0,
            "flexspline": {"wall": wall, "cup_length": round(0.8 * d, 2), "tooth_width": round(0.15 * d, 2),
                           "bottom_thickness": round(2 * wall + 0.5, 2), "inner_diameter": round(2 * r_in, 4)},
            "wave_generator": {"major_axis": round(2 * (r_in + w0), 4), "minor_axis": round(2 * (r_in - w0), 4)},
            "circular_spline": {"suggested_outer_diameter": round(m * (zc + 2.5) + max(0.25 * d, 10), 1)},
            "notes": ["柔轮按未变形状态建模；实际中波发生器长轴处两轮啮合", "壁厚、杯长等为经验初值，需强度校核"]}


def cycloid_point(t, N, R, rp, e):
    psi = math.atan2(math.sin((1 - N) * t), R / (e * N) - math.cos((1 - N) * t))
    x = R * math.cos(t) - rp * math.cos(t + psi) - e * math.cos(N * t)
    y = -R * math.sin(t) + rp * math.sin(t + psi) + e * math.sin(N * t)
    return x, y


def cycloid_points(N, R, rp, e, per_lobe=24):
    n = per_lobe * (N - 1)
    return [cycloid_point(2 * math.pi * i / n, N, R, rp, e) for i in range(n)]


def cycloid_check(N, R, rp, e) -> dict:
    if not isinstance(N, int) or isinstance(N, bool) or N < 6:
        raise ValueError("针齿数应为 ≥6 的整数")
    for k, v in (("pin_circle_radius", R), ("pin_radius", rp), ("eccentricity", e)):
        if not (_num(v) and v > 0):
            raise ValueError(f"{k} 必须为正数")
    k1 = e * N / R
    if not 0.3 <= k1 < 1.0:
        raise ValueError(f"短幅系数 K1 = e·N/R = {k1:.3f}，应在 0.3~1.0（常用 0.5~0.8）")
    if rp >= R * math.sin(math.pi / N):
        raise ValueError(f"针齿直径过大，相邻针齿重叠（需 < {2 * R * math.sin(math.pi / N):.3f}）")
    pts = cycloid_points(N, R, rp, e, 40)
    n = len(pts)
    segs = [(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]) for i in range(n)]
    worst = min((a[0] * b[0] + a[1] * b[1]) / (math.hypot(*a) * math.hypot(*b) + 1e-15)
                for a, b in zip(segs, segs[1:] + segs[:1]))
    if worst < -0.2:
        raise ValueError("齿廓出现尖点/自交（根切）：减小针齿直径或偏心距")
    return {"K1": round(k1, 4), "lobes": N - 1}


def cycloid_pose(N, R, rp, e, crank_deg: float) -> dict:
    """Disc pose (centre offset + spin) relative to the pin centre at a given crank angle, chosen by numeric
    check (pin housing fixed)."""
    th = math.radians(crank_deg)
    pts = cycloid_points(N, R, rp, e, 30)
    best = None
    for sgn in (-1, 1):
        beta = sgn * th / (N - 1)
        cx, cy = e * math.cos(th), -e * math.sin(th)
        for cyy in (cy, -cy):
            cb, sb = math.cos(beta), math.sin(beta)
            moved = [(cx + x * cb - y * sb, cyy + x * sb + y * cb) for x, y in pts]
            worst = min(min(math.hypot(px - R * math.cos(2 * math.pi * k / N), py - R * math.sin(2 * math.pi * k / N))
                            for px, py in moved) - rp for k in range(N))
            if best is None or abs(worst) < abs(best[0]):
                best = (worst, cx, cyy, beta)
    return {"center": [round(best[1], 6), round(best[2], 6)], "spin_deg": round(math.degrees(best[3]), 6),
            "clearance": round(best[0], 4)}


def cycloid_design(pins: int | None = None, ratio: int | None = None, pin_circle_diameter: float | None = None,
                   pin_diameter: float | None = None, eccentricity: float | None = None) -> dict:
    N = pins if pins else (int(ratio) + 1 if ratio else None)
    if not N:
        raise ValueError("需要 pins（针齿数）或 ratio（单级速比 = 针齿数 − 1）")
    if not (_num(pin_circle_diameter) and pin_circle_diameter > 0):
        raise ValueError("需要 pin_circle_diameter（针齿中心圆直径）")
    R = pin_circle_diameter / 2
    rp = pin_diameter / 2 if pin_diameter else round(0.5 * R * math.sin(math.pi / N), 3)
    e = eccentricity if eccentricity else round(0.7 * R / N, 3)
    chk = cycloid_check(N, R, rp, e)
    root = min(math.hypot(*p) for p in cycloid_points(N, R, rp, e, 20))
    out_n = 6 if N < 30 else 8
    out_pcd = round(root * 0.9, 2)
    out_pin = round(min(0.35 * root * math.sin(math.pi / out_n) * 2, 0.25 * root), 2)
    return {"pins": N, "lobes": N - 1, "ratio": N - 1, "pin_circle_diameter": 2 * R, "pin_diameter": 2 * rp,
            "eccentricity": e, **chk, "disc_root_diameter": round(2 * root, 3),
            "suggested": {"center_bore": round(0.35 * root, 2), "output_holes": out_n, "output_pcd": out_pcd,
                          "output_pin_diameter": out_pin, "output_hole_diameter": round(out_pin + 2 * e, 3),
                          "disc_thickness": round(max(0.12 * R, 4), 1),
                          "housing_outer_diameter": round(2 * R + max(0.3 * R, 12), 1)},
            "second_disc": cycloid_pose(N, R, rp, e, 180.0)}
