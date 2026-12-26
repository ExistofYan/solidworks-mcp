# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工程数据：公差配合、标准件尺寸表、渐开线齿轮】ISO 286 / GB/T 1800 公差配合
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# V3 engineering data and calculations (pure functions, unit tested)
# --------------------------------------------------------------------------
# ---- ISO 286-1/-2 (GB/T 1800) limits and fits, nominal size 0-500 mm, values in micrometres ----
ISO_RANGES = [3, 6, 10, 18, 30, 50, 80, 120, 180, 250, 315, 400, 500]
IT_TABLE = {
    4: [3, 4, 4, 5, 6, 7, 8, 10, 12, 14, 16, 18, 20],
    5: [4, 5, 6, 8, 9, 11, 13, 15, 18, 20, 23, 25, 27],
    6: [6, 8, 9, 11, 13, 16, 19, 22, 25, 29, 32, 36, 40],
    7: [10, 12, 15, 18, 21, 25, 30, 35, 40, 46, 52, 57, 63],
    8: [14, 18, 22, 27, 33, 39, 46, 54, 63, 72, 81, 89, 97],
    9: [25, 30, 36, 43, 52, 62, 74, 87, 100, 115, 130, 140, 155],
    10: [40, 48, 58, 70, 84, 100, 120, 140, 160, 185, 210, 230, 250],
    11: [60, 75, 90, 110, 130, 160, 190, 220, 250, 290, 320, 360, 400],
    12: [100, 120, 150, 180, 210, 250, 300, 350, 400, 460, 520, 570, 630],
}
# Shaft upper deviation es (negative, absolute values listed): d e f g; h = 0
SHAFT_ES = {
    "d": [20, 30, 40, 50, 65, 80, 100, 120, 145, 170, 190, 210, 230],
    "e": [14, 20, 25, 32, 40, 50, 60, 72, 85, 100, 110, 125, 135],
    "f": [6, 10, 13, 16, 20, 25, 30, 36, 43, 50, 56, 62, 68],
    "g": [2, 4, 5, 6, 7, 9, 10, 12, 14, 15, 17, 18, 20],
    "h": [0] * 13,
}
# Shaft lower deviation ei (positive): k (IT4-IT7 only, otherwise 0) m n p
SHAFT_EI = {
    "k": [0, 1, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5],
    "m": [2, 4, 6, 7, 8, 9, 11, 13, 15, 17, 20, 21, 23],
    "n": [4, 8, 10, 12, 15, 17, 20, 23, 27, 31, 34, 37, 40],
    "p": [6, 12, 15, 18, 22, 26, 32, 37, 43, 50, 56, 62, 68],
}
# r s use finer size steps: (upper bound, r, s)
SHAFT_RS = [(3, 10, 14), (6, 15, 19), (10, 19, 23), (18, 23, 28), (30, 28, 35), (50, 34, 43), (65, 41, 53),
            (80, 43, 59), (100, 51, 71), (120, 54, 79), (140, 63, 92), (160, 65, 100), (180, 68, 108),
            (200, 77, 122), (225, 80, 130), (250, 84, 140), (280, 94, 158), (315, 98, 170), (355, 108, 190),
            (400, 114, 208), (450, 126, 232), (500, 132, 252)]


def _iso_index(size: float) -> int:
    if not _num(size) or size <= 0 or size > 500:
        raise ValueError("ISO 286 公差计算支持的基本尺寸范围为 (0, 500] mm")
    return next(i for i, ub in enumerate(ISO_RANGES) if size <= ub)


def _shaft_ei(letter: str, size: float, i: int, grade: int) -> float:
    if letter == "k":
        return SHAFT_EI["k"][i] if 4 <= grade <= 7 else 0
    if letter in SHAFT_EI:
        return SHAFT_EI[letter][i]
    row = next(r for r in SHAFT_RS if size <= r[0])
    return row[1] if letter == "r" else row[2]


def iso286(size: float, code: str) -> dict:
    """Upper/lower deviation (mm) for a single tolerance zone, e.g. iso286(50, "H7") -> +0.025 / 0."""
    m = re.fullmatch(r"\s*(JS|js|[A-Za-z])(\d{1,2})\s*", str(code))
    if not m:
        raise ValueError(f"公差代号 {code!r} 无法识别，应如 H7、g6、JS8、k6")
    letter, grade = m.group(1), int(m.group(2))
    if grade not in IT_TABLE:
        raise ValueError(f"支持的公差等级为 IT{min(IT_TABLE)}~IT{max(IT_TABLE)}")
    i = _iso_index(size)
    it = IT_TABLE[grade][i]
    hole = letter.isupper()
    lo = letter.lower()
    if lo == "js":
        half = it / 2 if it % 2 == 0 else (it - 1) / 2
        es, ei = half, -half
    elif lo in SHAFT_ES:
        es = -SHAFT_ES[lo][i]
        ei = es - it
        if hole:  # A-H holes: EI = -es
            ei, es = -es, -es + it
    elif lo in ("k", "m", "n", "p", "r", "s"):
        ei_shaft = _shaft_ei(lo, size, i, grade)
        if not hole:
            ei, es = ei_shaft, ei_shaft + it
        else:
            limit = 8 if lo in ("k", "m", "n") else 7
            if grade > limit and lo in ("k", "n"):
                es_h = 0.0
            elif grade <= limit:
                if grade - 1 not in IT_TABLE:
                    raise ValueError(f"{code} 超出支持范围")
                delta = it - IT_TABLE[grade - 1][i]
                es_h = -ei_shaft + delta
            else:
                es_h = -ei_shaft
            es, ei = es_h, es_h - it
    else:
        raise ValueError(f"暂不支持基本偏差 {letter}（支持 D E F G H JS K M N P R S 及对应小写轴）")
    return {"code": f"{letter}{grade}", "size": size, "kind": "孔" if hole else "轴", "it_um": it,
            "upper": round(es / 1000, 4), "lower": round(ei / 1000, 4)}


def fit_lookup(size: float, code: str) -> dict:
    """'H7' -> single zone; 'H7/g6' -> hole + shaft + clearance/interference."""
    if "/" not in str(code):
        return iso286(size, code)
    hc, sc = [c.strip() for c in str(code).split("/", 1)]
    h, s = iso286(size, hc), iso286(size, sc)
    if h["kind"] != "孔" or s["kind"] != "轴":
        raise ValueError("配合代号应为 孔/轴，如 H7/g6（孔大写，轴小写）")
    cmax = round(h["upper"] - s["lower"], 4)
    cmin = round(h["lower"] - s["upper"], 4)
    kind = "间隙配合" if cmin >= 0 else ("过盈配合" if cmax <= 0 else "过渡配合")
    return {"code": f"{hc}/{sc}", "size": size, "hole": h, "shaft": s, "max_clearance": cmax,
            "min_clearance": cmin, "fit_type": kind}
