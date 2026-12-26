# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【外观数据：颜色、质感预设、程序纹理】质感预设、材料→外观、程序纹理、画质与场景
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# V3.3 appearance presets / material → appearance / procedural textures (pure, unit tested)
# MaterialPropertyValues = [R,G,B, Ambient, Diffuse, Specular, Shininess, Transparency, Emission]
# "files" are keywords matched against SolidWorks' own appearance library (*.p2m under data\graphics\Materials);
# when no library file is found the preset falls back to the tuned colour/specular values below.
# --------------------------------------------------------------------------
APPEARANCE_PRESETS = {
    # key: (中文名, rgb, ambient, diffuse, specular, shininess, transparency, emission, library keywords, aliases)
    "polished_gold": ("抛光金", (255, 200, 80), .55, .75, 1.0, .95, 0, 0, ["polished gold", "gold"],
                      ["金", "金色金属", "镜面金", "亮金", "镀金", "gold"]),
    "brushed_gold": ("拉丝金", (225, 180, 85), .55, .8, .7, .55, 0, 0, ["brushed gold", "satin gold", "gold"],
                     ["拉丝金色", "哑光金", "香槟金"]),
    "chrome": ("镜面铬", (235, 236, 240), .4, .5, 1.0, 1.0, 0, 0, ["chrome", "chromium", "mirror"],
               ["铬", "镀铬", "电镀", "镜面", "镜面银", "亮银"]),
    "polished_steel": ("抛光钢", (200, 204, 210), .5, .7, .95, .9, 0, 0, ["polished steel", "polished stainless"],
                       ["抛光不锈钢", "亮钢"]),
    "brushed_steel": ("拉丝不锈钢", (190, 193, 198), .5, .8, .7, .5, 0, 0,
                      ["brushed stainless steel", "brushed steel", "stainless steel", "stainless"],
                      ["拉丝钢", "不锈钢", "拉丝银", "拉丝金属", "银灰金属"]),
    "satin_steel": ("机加工钢", (165, 168, 172), .5, .85, .45, .35, 0, 0,
                    ["machined steel", "satin finish steel", "cast carbon steel", "cast steel"],
                    ["钢", "碳钢", "喷砂钢", "钢件", "银", "金属", "金属银"]),
    "satin_aluminum": ("喷砂铝", (205, 208, 212), .55, .85, .5, .4, 0, 0,
                       ["satin finish aluminum", "sandblasted aluminum", "brushed aluminum", "aluminum"],
                       ["铝", "铝合金", "喷砂铝合金", "磨砂铝"]),
    "polished_aluminum": ("抛光铝", (225, 228, 232), .5, .7, .95, .9, 0, 0, ["polished aluminum"], ["亮铝"]),
    "anodized": ("阳极氧化", (40, 90, 190), .5, .85, .6, .5, 0, 0, ["anodized"],
                 ["阳极氧化铝", "氧化铝色", "anodised"]),
    "polished_brass": ("抛光黄铜", (225, 180, 90), .5, .75, .95, .85, 0, 0, ["polished brass", "brass"], ["黄铜"]),
    "polished_copper": ("抛光紫铜", (205, 120, 80), .5, .75, .95, .85, 0, 0, ["polished copper", "copper"],
                        ["紫铜", "铜", "红铜"]),
    "titanium": ("钛合金", (150, 150, 155), .5, .8, .6, .55, 0, 0, ["titanium"], ["钛"]),
    "gunmetal": ("枪灰金属", (70, 72, 78), .4, .7, .85, .8, 0, 0, ["black chrome", "dark chrome", "gunmetal"],
                 ["枪灰", "黑镍", "黑铬", "深灰金属"]),
    "cast_iron": ("铸铁", (85, 85, 88), .5, .9, .2, .15, 0, 0, ["cast iron"], ["灰铸铁", "球墨铸铁"]),
    "black_gloss": ("钢琴黑", (15, 15, 18), .3, .8, 1.0, .95, 0, 0, ["black high gloss plastic", "high gloss"],
                    ["高光黑", "亮黑", "黑色高光"]),
    "gloss_plastic": ("高光塑料", (240, 240, 240), .5, .85, .8, .8, 0, 0, ["high gloss plastic"], ["亮光塑料"]),
    "matte_plastic": ("哑光塑料", (220, 220, 220), .6, .9, .15, .1, 0, 0, ["low gloss plastic", "matte plastic"],
                      ["塑料", "磨砂塑料", "工程塑料"]),
    "rubber": ("橡胶", (30, 30, 32), .5, .9, .05, .05, 0, 0, ["rubber"], ["黑橡胶", "硅胶"]),
    "clear_glass": ("透明玻璃", (200, 225, 240), .3, .4, 1.0, 1.0, .75, 0, ["clear glass", "glass"],
                    ["玻璃", "透明", "亚克力"]),
    "tinted_glass": ("茶色玻璃", (80, 90, 100), .3, .4, 1.0, 1.0, .5, 0, ["tinted glass", "smoked glass"],
                     ["墨色玻璃", "烟灰玻璃"]),
    "ceramic_white": ("陶瓷白", (245, 245, 240), .6, .85, .7, .75, 0, 0, ["porcelain", "ceramic"], ["陶瓷", "白瓷"]),
    "carbon_fiber": ("碳纤维", (35, 35, 38), .4, .8, .8, .7, 0, 0, ["carbon fiber", "carbon fibre"], ["碳纤"]),
    "wood": ("木纹", (165, 115, 65), .6, .9, .2, .15, 0, 0, ["oak", "maple", "wood"], ["木", "木头", "实木"]),
    "metallic_paint": ("金属漆", (180, 20, 25), .5, .85, .9, .8, 0, 0, ["metallic paint", "car paint"],
                       ["车漆", "烤漆"]),
    "glow": ("自发光", (230, 30, 40), .6, .9, .6, .6, 0, .9, [], ["发光", "荧光", "灯光", "发光条"]),
}
_APPEARANCE_ALIAS = {}
for _k, _v in APPEARANCE_PRESETS.items():
    for _a in [_k, _v[0]] + list(_v[9]):
        _APPEARANCE_ALIAS.setdefault(_a.lower().replace(" ", ""), _k)

# order matters: alloy steel before gold, brass before copper, aluminium alloys before generic "合金"
MATERIAL_APPEARANCE_RULES = [
    (("不锈", "stainless", "304", "316", "17-4"), "brushed_steel"),
    (("铝", "alumin", "6061", "7075", "1060", "2024", "5052", "6063", "adc12"), "satin_aluminum"),
    (("黄铜", "brass"), "polished_brass"),
    (("紫铜", "青铜", "铜", "copper", "bronze"), "polished_copper"),
    (("钛", "titan", "tc4"), "titanium"),
    (("铸铁", "cast iron", "灰铁", "球墨", "ht200", "qt"), "cast_iron"),
    (("钢", "steel", "45#", "40cr", "q235", "1045", "4340", "20crmnti", "gcr15", "铁"), "satin_steel"),
    (("黄金", "gold"), "polished_gold"),
    (("橡胶", "rubber", "硅胶", "tpu", "tpe", "elastomer"), "rubber"),
    (("玻璃", "glass", "亚克力", "pmma", "acrylic"), "clear_glass"),
    (("abs", "pc", "尼龙", "nylon", "pom", "塑料", "plastic", "peek", "pa6", "acetal", "缩醛", "聚丙烯", "聚乙烯"),
     "matte_plastic"),
    (("木", "wood", "oak", "pine", "balsa"), "wood"),
    (("陶瓷", "ceramic", "porcelain"), "ceramic_white"),
    (("碳纤", "carbon fiber", "cfrp"), "carbon_fiber"),
]


def resolve_appearance(name) -> str | None:
    """Preset key for a Chinese/English appearance name, or None (then it is used as a library keyword / file)."""
    if not isinstance(name, str) or not name.strip():
        return None
    k = name.strip().lower().replace(" ", "").replace("_", "_")
    return _APPEARANCE_ALIAS.get(k) or _APPEARANCE_ALIAS.get(k.replace("色", ""))


def material_appearance(material) -> str | None:
    if not isinstance(material, str) or not material.strip():
        return None
    m = material.lower()
    for keys, preset in MATERIAL_APPEARANCE_RULES:
        if any(k in m for k in keys):
            return preset
    return None


def appearance_values(key: str, color=None, transparency=None) -> list[float]:
    p = APPEARANCE_PRESETS[key]
    rgb = parse_color(color)[0] if color is not None else p[1]
    t = p[6] if transparency is None else float(transparency)
    return [rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, p[2], p[3], p[4], p[5],
            max(0.0, min(1.0, t)), p[7]]


def colorref(rgb) -> int:
    """Windows COLORREF (0x00BBGGRR) used by RenderMaterial.PrimaryColor."""
    r, g, b = rgb
    return int(r) | (int(g) << 8) | (int(b) << 16)


TEXTURE_PATTERNS = ("stripes", "wavy_stripes", "knurl", "carbon_weave")


def texture_pixels(pattern: str, size: int = 256, period: float = 16, amplitude: float = 6, waves: float = 2,
                   duty: float = 0.5, angle: float = 0.0):
    """Grey-level (0..255) tileable pattern as list of rows; used for colour texture / bump (surface finish)."""
    if pattern not in TEXTURE_PATTERNS:
        raise ValueError(f"texture.pattern 可选 {TEXTURE_PATTERNS}")
    size = int(max(16, min(1024, size)))
    period = max(2.0, float(period))
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    rows = []
    for y in range(size):
        row = bytearray(size)
        for x in range(size):
            u, v = x * ca + y * sa, -x * sa + y * ca
            if pattern == "stripes":
                ph = (u / period) % 1.0
            elif pattern == "wavy_stripes":
                ph = ((u + amplitude * math.sin(2 * math.pi * waves * v / size)) / period) % 1.0
            elif pattern == "knurl":
                a = ((u + v) / period) % 1.0
                b = ((u - v) / period) % 1.0
                ph = min(a, b)
            else:  # carbon_weave: 2x2 twill-like checker of directional stripes
                cell = (int(u // (period * 2)) + int(v // (period * 2))) % 2
                ph = ((v if cell else u) / (period / 2)) % 1.0
            # smooth rounded ridges (cosine profile); duty < 0.5 narrows the dark grooves
            g = 0.5 + 0.5 * math.cos(2 * math.pi * ph)
            g = g ** (2 * (1 - max(0.05, min(0.95, duty))))
            row[x] = int(30 + 225 * g)
        rows.append(row)
    return rows


def texture_png(pattern: str, color_a=(255, 255, 255), color_b=(0, 0, 0), **kw) -> bytes:
    """Tileable RGB PNG for the pattern: grey level blends color_b (0) → color_a (255)."""
    rows = texture_pixels(pattern, **kw)
    h, w = len(rows), len(rows[0])
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for g in row:
            t = g / 255.0
            raw += bytes(int(color_b[i] + (color_a[i] - color_b[i]) * t) for i in range(3))

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


# SetTessellationQuality: 0 < QualityNum < 106 (higher = finer tessellation of curved faces)
RENDER_QUALITY = {"draft": 20, "normal": 50, "high": 80, "ultra": 105}


def render_quality_num(q) -> int | None:
    if q is None or q is False:
        return None
    if isinstance(q, str):
        if q not in RENDER_QUALITY:
            raise ValueError(f"quality 可选 {list(RENDER_QUALITY)} 或 1~105 的数字")
        return RENDER_QUALITY[q]
    if _num(q) and 1 <= q <= 105:
        return int(q)
    raise ValueError(f"quality 可选 {list(RENDER_QUALITY)} 或 1~105 的数字，收到 {q!r}")


SCENE_KEYWORDS = {
    "studio": ["studio", "photo studio", "soft box", "backdrop"], "工作室": ["studio", "backdrop"],
    "white": ["plain white", "white"], "白": ["plain white", "white"],
    "reflective": ["reflective", "reflection", "gloss floor"], "反光地板": ["reflective", "reflection"],
    "dark": ["black", "dark", "night"], "黑": ["black", "dark"],
    "factory": ["factory", "warehouse", "workshop"], "车间": ["factory", "warehouse", "workshop"],
    "outdoor": ["courtyard", "outdoor", "sky", "park"], "户外": ["courtyard", "outdoor", "sky"],
    "kitchen": ["kitchen"], "厨房": ["kitchen"],
}


def match_library(stems: list[str], keywords: list[str]) -> int | None:
    """Best match index of a library file stem for the keywords (earlier keyword wins, exact > prefix > contains)."""
    low = [s.lower() for s in stems]
    for kw in keywords:
        k = kw.lower().strip()
        if not k:
            continue
        best = None
        for i, s in enumerate(low):
            rank = 0 if s == k else 1 if s.startswith(k) else 2 if k in s else None
            if rank is None:
                continue
            cand = (rank, len(s), i)
            if best is None or cand < best:
                best = cand
        if best is not None:
            return best[2]
    return None
