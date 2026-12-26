# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【外观数据：颜色、质感预设、程序纹理】颜色名与颜色参数
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Appearance colors (pure functions)
# --------------------------------------------------------------------------
COLOR_NAMES = {
    "红": (200, 30, 35), "大红": (215, 25, 30), "深红": (140, 20, 25), "酒红": (120, 20, 40),
    "橙": (240, 120, 20), "黄": (245, 200, 30), "浅黄": (250, 235, 160), "金": (212, 175, 55),
    "绿": (40, 150, 70), "深绿": (20, 90, 40), "浅绿": (150, 210, 140), "青": (0, 160, 170),
    "蓝": (30, 90, 200), "天蓝": (110, 180, 240), "深蓝": (20, 40, 110), "藏青": (25, 35, 80),
    "紫": (120, 60, 170), "粉": (240, 150, 180), "白": (245, 245, 245), "米": (235, 220, 190),
    "黑": (25, 25, 28), "灰": (128, 128, 128), "深灰": (60, 60, 65), "浅灰": (200, 200, 205),
    "银": (190, 192, 198), "棕": (120, 75, 40), "木": (165, 115, 65), "玻璃": (150, 200, 230),
    "red": (200, 30, 35), "orange": (240, 120, 20), "yellow": (245, 200, 30), "gold": (212, 175, 55),
    "green": (40, 150, 70), "cyan": (0, 160, 170), "blue": (30, 90, 200), "skyblue": (110, 180, 240),
    "navy": (20, 40, 110), "purple": (120, 60, 170), "pink": (240, 150, 180), "white": (245, 245, 245),
    "black": (25, 25, 28), "gray": (128, 128, 128), "grey": (128, 128, 128), "darkgray": (60, 60, 65),
    "lightgray": (200, 200, 205), "silver": (190, 192, 198), "brown": (120, 75, 40), "wood": (165, 115, 65),
    "beige": (235, 220, 190), "glass": (150, 200, 230),
}
GLASS_NAMES = {"玻璃", "glass"}


def parse_color(v) -> tuple[tuple[int, int, int], float]:
    """Color name / '#RRGGBB' / [r,g,b] (0-255) -> ((r,g,b), default transparency)."""
    if isinstance(v, str):
        s = v.strip()
        if re.fullmatch(r"#?[0-9a-fA-F]{6}", s):
            s = s.lstrip("#")
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)), 0.0
        key = s.lower().replace(" ", "").replace("色", "")
        if key in COLOR_NAMES:
            return COLOR_NAMES[key], (0.35 if key in GLASS_NAMES else 0.0)
        raise ValueError(f"无法识别的颜色 {v!r}，可用颜色名（{'、'.join(list(COLOR_NAMES)[:28])}…）、#RRGGBB 或 [r,g,b]")
    if isinstance(v, (list, tuple)) and len(v) == 3 and all(_num(x) and 0 <= x <= 255 for x in v):
        return (int(v[0]), int(v[1]), int(v[2])), 0.0
    raise ValueError(f"无法识别的颜色 {v!r}")


def color_values(color, transparency=None, shininess=None) -> list[float]:
    """SolidWorks MaterialPropertyValues: [R,G,B,Ambient,Diffuse,Specular,Shininess,Transparency,Emission]."""
    (r, g, b), t0 = parse_color(color)
    t = t0 if transparency is None else float(transparency)
    s = 0.4 if shininess is None else float(shininess)
    return [r / 255.0, g / 255.0, b / 255.0, 1.0, 1.0, 0.6, s, max(0.0, min(1.0, t)), 0.0]
