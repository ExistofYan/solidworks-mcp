# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.5 独立参考表】公开型号的样本尺寸。只放“外部证据”，不放生成器算出来的数，也不引用任何建模代码。
#
# 证据等级 basis：
#   catalog        公开样本尺寸表，并且含义由同一样本的另一张表互证，可以当验收目标
#   catalog_leader 公开样本尺寸表里有这个数，但没有看到图形引线，含义是推断的；只做对照，不判合格
#   formula        公式推导        assumed  演示假设        unknown  没有数据
# 拿到官网图纸后，用 import_reference（工具 prototype，action="import_reference"）写入 reference/<型号>.json 覆盖这里的值。
#
# 来源文件：Harmonic Drive “CSF & CSG Series Component Sets / Housed Units” 样本，封底标注 CSF-CSG rev 03-06。
# 数值由网页文本抽取得到，不是从原图量的；官网 csf-20-xx-2uh.pdf 与 STEP 在开发环境里打不开，图号、版本、视图没有核对。
REF_SOURCE = "Harmonic Drive CSF/CSG 样本 rev 03-06"

# 符号 → 数值。tables：28/29=整机外形表(p.30-31) 30=交叉滚子(p.31) 32/33=整机螺钉表(p.35) 8=三件套外形表(p.18) 22/26=三件套螺钉表(p.27-28)
CATALOG_2UH = {
    "CSF-20-100-2UH": {
        "size": 20, "ratio": 100, "variant": "标准型（不是 LW / ULW）",
        "28": {"A": 93, "B": 45.5, "C": 38, "D": 7.5, "E": 28, "F": 10, "G": 3, "H": 5, "I": 16.5, "J": 4, "K": 12.5, "L": 0.5, "M1": 9,
               "N": 20.1, "O": 72, "P": 70, "Q": 58, "R1": 14, "S": 14, "T": 56, "U": 12, "V": 13.8, "W": 4, "X": 32},
        "29": {"Y": 8, "Z": [6, 9], "a": 1.5, "b": 82, "c": 6, "d": 5.5, "e": 53, "f": 6, "g": 5, "h": "40.64×1.14", "i": "S67", "k": 45,
               "m": 15.5, "r": 23, "t": 2.4, "u": 7.4, "v": 10, "y": 21, "weight_kg": 0.98},
        "30": {"dp": 50, "R": 9.5}, "32": {"count": 8, "screw": 6, "pcd": 32}, "33": {"count": 6, "screw": 5, "pcd": 82},
        "8": {"A": 70, "B": 33.5, "F": 7.5, "H1": 20.1, "I": 55, "J": 32, "K": 16, "Q": 62, "T1": 24, "a": 53},
        "22": {"count": 8, "screw": 5, "pcd": 24}, "26": {"count": 12, "screw": 3, "pcd": 62}},
    "CSF-25-100-2UH": {
        "size": 25, "ratio": 100, "variant": "标准型（不是 LW / ULW）",
        "28": {"A": 107, "B": 52, "C": 46, "D": 6, "E": 36, "F": 10, "G": 3, "H": 5, "I": 18.5, "J": 4.5, "K": 14, "L": 0.5, "M1": 12,
               "N": 20.2, "O": 86, "P": 85, "Q": 73, "R1": 20, "S": 20, "T": 67, "U": 14, "V": 16.3, "W": 5, "X": 42},
        "29": {"Y": 8, "Z": [8, 12], "a": 1.5, "b": 96, "c": 8, "d": 5.5, "e": 66, "f": 8, "g": 5, "h": "53.28×0.99", "i": "S80", "k": 58,
               "m": 20, "r": 29, "t": 2.8, "u": 8.8, "v": 15, "y": 26, "weight_kg": 1.5},
        "30": {"dp": 62, "R": 11.5}, "32": {"count": 8, "screw": 8, "pcd": 42}, "33": {"count": 8, "screw": 5, "pcd": 96},
        # 三件套表 J、K 两格读出来与 20 号相同，疑似串列，这里不采用（None = 未知，不是 0）
        "8": {"A": 85, "B": 37, "F": None, "H1": 20.2, "I": 68, "J": None, "K": None, "Q": 75, "T1": 30, "a": 66},
        "22": {"count": 8, "screw": 6, "pcd": 30}, "26": {"count": 12, "screw": 4, "pcd": 75}}}

FIT_TEXT = {"h6": {93: "0/-0.022", 107: "0/-0.022"}, "h7": {72: "0/-0.030", 86: "0/-0.035", 56: "0/-0.030", 67: "0/-0.030"},
            "H7": {12: "+0.018/0", 14: "+0.018/0", 20: "+0.021/0"}}


def _ref_row(pid, iface, target, unit, where, basis, tol, method, note="", drawing_tol=""):
    return {"id": pid, "interface": iface, "target": target, "unit": unit, "source": REF_SOURCE, "where": where, "basis": basis,
            "check_tol": tol, "drawing_tol": drawing_tol, "method": method, "note": note}


def builtin_reference(model: str) -> dict:
    """型号 → 参考表。method 只描述“去真实模型哪里量、怎么量”，不带任何生成参数。"""
    if model not in CATALOG_2UH:
        raise ValueError(f"没有 {model} 的公开样本数据，已有：{', '.join(CATALOG_2UH)}")
    c = CATALOG_2UH[model]
    a, b, s = c["28"], c["29"], c["size"]
    z = b["Z"]
    rows = [
        _ref_row("A", "壳体最大外径", a["A"], "mm", f"表28 øA h6，{s} 号列", "catalog", 0.02, {"kind": "dia", "part": "HS", "pick": "max"},
                 "与官网系列页外径一致", FIT_TEXT["h6"].get(a["A"], "h6")),
        _ref_row("B", "总长（含波发生器）", a["B"], "mm", f"表28 B，{s} 号列", "catalog", 0.02, {"kind": "span"},
                 "B = C + D，三个数自洽", "0/-1.0"),
        _ref_row("C", "输出端面到输入安装端面", a["C"], "mm", f"表28 C，{s} 号列", "catalog", 0.02,
                 {"kind": "faces", "hi": ["OF", "max"], "lo": ["CS", "min"]}, "C = E + F，自洽"),
        _ref_row("D", "波发生器伸出输入安装端面", a["D"], "mm", f"表28 D，{s} 号列", "catalog", 0.02,
                 {"kind": "faces", "hi": ["CS", "min"], "lo": ["HUB", "min"]}, "D = B − C"),
        _ref_row("N", "波发生器长度", a["N"], "mm", f"表28 N；表8 H1 同值", "catalog", 0.02,
                 {"kind": "faces", "hi": ["HUB", "max"], "lo": ["HUB", "min"]}, "", "0/-0.1"),
        _ref_row("O", "壳体安装止口外径", a["O"], "mm", f"表28 øO h7，{s} 号列", "catalog_leader", 0.02, {"kind": "dia", "part": "HS", "pick": "near"},
                 "推断：法兰后方的定位止口；与孔分布圆、三件套外径在几何上相容", FIT_TEXT["h7"].get(a["O"], "h7")),
        _ref_row("P", "刚轮外径（输入端可见）", a["P"], "mm", f"表28 øP；表8 øA 同值", "catalog", 0.02, {"kind": "dia", "part": "CS", "pick": "max"}),
        _ref_row("T", "输入端定位凸缘外径", a["T"], "mm", f"表28 øT h7，{s} 号列", "catalog_leader", 0.02, {"kind": "dia", "part": "CS", "pick": "near"},
                 "推断：刚轮输入侧凸缘，用来定心电机法兰", FIT_TEXT["h7"].get(a["T"], "h7")),
        _ref_row("F", "安装法兰基准面到输出端面", a["F"], "mm", f"表28 F，{s} 号列", "catalog_leader", 0.02,
                 {"kind": "face_z", "part": "OF", "end": "max"}, "推断：安装面 Z=0 到输出端面"),
        _ref_row("U", "输入孔直径", a["U"], "mm", f"表28 øU H7，{s} 号列", "catalog", 0.02, {"kind": "dia", "part": "HUB", "pick": "min"},
                 "样本注明可按电机轴改", FIT_TEXT["H7"].get(a["U"], "H7")),
        _ref_row("W", "输入键槽宽", a["W"], "mm", f"表28 W JS9，{s} 号列", "catalog", 0.02, {"kind": "key_width", "part": "HUB"}, "", "JS9"),
        _ref_row("V", "输入孔底到键槽顶", a["V"], "mm", f"表28 V，{s} 号列", "catalog", 0.02, {"kind": "key_height", "part": "HUB"}, "", "+0.10/0"),
        _ref_row("R1", "输出端中心孔直径", a["R1"], "mm", f"表28 øR1 H7，{s} 号列", "catalog_leader", 0.02, {"kind": "dia", "part": "OF", "pick": "near"},
                 "深度按 J 推断", FIT_TEXT["H7"].get(a["R1"], "H7")),
        _ref_row("OUT.count", "输出法兰螺纹孔数", b["Y"], "个", "表29 Y；表32 同值", "catalog", 0, {"kind": "holes", "group": "输出螺纹孔", "get": "count"}),
        _ref_row("OUT.pcd", "输出法兰螺纹孔分布圆", a["X"], "mm", "表28 øX；表32 同值", "catalog", 0.02, {"kind": "holes", "group": "输出螺纹孔", "get": "pcd"}),
        _ref_row("OUT.thread", "输出法兰螺纹规格", f"M{z[0]}", "", "表29 Z；表32 同值", "catalog", 0, {"kind": "holes", "group": "输出螺纹孔", "get": "thread"},
                 "旋向按普通右旋粗牙，样本没有写螺距"),
        _ref_row("OUT.depth", "输出法兰有效牙深", z[1], "mm", f"表29 Z = M{z[0]}×{z[1]}", "catalog", 0.05, {"kind": "holes", "group": "输出螺纹孔", "get": "thread_depth"},
                 "底孔深度样本没有给"),
        _ref_row("CASE.count", "壳体安装孔数", b["c"], "个", "表29 c；表33 同值", "catalog", 0, {"kind": "holes", "group": "壳体安装孔", "get": "count"}),
        _ref_row("CASE.dia", "壳体安装孔径", b["d"], "mm", "表29 ød（对应 M5 通孔）", "catalog", 0.02, {"kind": "holes", "group": "壳体安装孔", "get": "dia"}),
        _ref_row("CASE.pcd", "壳体安装孔分布圆", b["b"], "mm", "表29 øb；表33 同值", "catalog", 0.02, {"kind": "holes", "group": "壳体安装孔", "get": "pcd"}),
        _ref_row("CASE.tap", "壳体附加螺纹孔", f"{b['f']}×M{b['g']}", "", "表29 f、g", "catalog_leader", 0, {"kind": "holes", "group": "壳体螺纹孔", "get": "label"},
                 "推断：与安装孔同一分布圆、相间排列"),
        _ref_row("CASE.phase", "壳体孔与输出孔的相位", None, "°", "样本表格没有给", "unknown", 0, None, "需要看端视图"),
        _ref_row("CRB.dp", "交叉滚子节圆直径", c["30"]["dp"], "mm", f"表30 dp，{s} 号", "catalog", 0.05, {"kind": "roller_pcd", "part": "CR"}),
        _ref_row("CRB.R", "输出端面到滚子中心", c["30"]["R"], "mm", f"表30 R，{s} 号", "catalog", 0.05, {"kind": "roller_z", "part": "CR", "from": ["OF", "max"]}),
        _ref_row("FS.screw", "柔轮螺钉", f"{c['22']['count']}×M{c['22']['screw']}", "", "表22（三件套）", "catalog", 0, {"kind": "holes", "group": "柔轮连接孔", "get": "label_host"},
                 "三件套数据，整机内部沿用是推断"),
        _ref_row("FS.pcd", "柔轮螺钉分布圆", c["22"]["pcd"], "mm", "表22（三件套）", "catalog", 0.02, {"kind": "holes", "group": "柔轮连接孔", "get": "pcd"}),
        _ref_row("CS.screw", "刚轮螺钉", f"{c['26']['count']}×M{c['26']['screw']}", "", "表26（三件套）", "catalog", 0, {"kind": "holes", "group": "刚轮连接孔", "get": "label_host"},
                 "三件套数据，整机内部沿用是推断"),
        _ref_row("CS.pcd", "刚轮螺钉分布圆", c["26"]["pcd"], "mm", "表26（三件套）", "catalog", 0.02, {"kind": "holes", "group": "刚轮连接孔", "get": "pcd"}),
        _ref_row("MASS", "质量", b["weight_kg"], "kg", "表29 weight", "catalog_leader", 0.15, {"kind": "mass"}, "内部结构和材料是假设，只看量级"),
        _ref_row("TEETH", "柔轮/刚轮齿数", f"{2 * c['ratio']}/{2 * c['ratio'] + 2}", "", "官网原理页的 200/202 例子 + 速比公式", "formula", 0, None,
                 "厂商没有公布这个型号的实际齿数")]
    used = {"A", "B", "C", "D", "N", "O", "P", "T", "F", "U", "W", "V", "R1", "X", "J"}
    pend = [f"表28 {k} = {v}" for k, v in a.items() if k not in used] + [
        f"表29 {k} = {v}" for k, v in b.items() if k not in ("Y", "Z", "b", "c", "d", "f", "g", "k", "weight_kg")]
    missing = ["官网二维图 csf-20-xx-2uh.pdf 的图号、版本、视图和引线", "官网 STEP（只用于外形对照）", "端视图上的孔起始角", "输出孔底孔深度",
               "O 形圈槽位置（样本写明 O 形圈随机附带）", "内部齿形、修形、柔性轴承内部尺寸"]
    return {"model": model, "variant": c["variant"], "source": REF_SOURCE, "rows": rows, "leader_unknown": pend, "missing": missing}


def reference_file(model: str) -> Path:
    return CFG.output_dir / "reference" / f"{safe_name(model)}.json"


def load_reference(model: str) -> dict:
    """内置表 + 用户导入的图纸值（同 id 覆盖）。导入值必须写来源，否则拒绝。"""
    ref = builtin_reference(model)
    imp = _jread(reference_file(model))
    if imp:
        by = {r["id"]: r for r in ref["rows"]}
        for r in imp.get("rows", []):
            by.setdefault(r["id"], _ref_row(r["id"], r.get("interface", r["id"]), None, "mm", "", "unknown", 0.02, None)).update(r)
        ref["rows"] = list(by.values())
        ref["imported"] = str(reference_file(model))
    return ref


def import_reference(model: str, rows: list) -> dict:
    ok_basis = ("drawing", "reference_model", "catalog", "catalog_leader", "formula", "assumed", "unknown")
    out = []
    for i, r in enumerate(rows or []):
        if not isinstance(r, dict) or not r.get("id") or "target" not in r:
            raise SwError(f"rows[{i}] 缺少 id 或 target", "INVALID_RECIPE", "每行 {id, target, source, where, basis}")
        if r["target"] is not None and (not r.get("source") or not r.get("where")):
            raise SwError(f"rows[{i}]（{r['id']}）没有写 source 和 where", "INVALID_RECIPE", "参考值必须写明来源文件和图中位置")
        if r.get("basis", "drawing") not in ok_basis:
            raise SwError(f"rows[{i}].basis 应为 {ok_basis}", "INVALID_RECIPE", "")
        out.append(dict(r, basis=r.get("basis", "drawing")))
    builtin_reference(model)
    old = (_jread(reference_file(model)) or {}).get("rows", [])
    keep = [r for r in old if r["id"] not in {q["id"] for q in out}]
    _jwrite(reference_file(model), {"model": model, "imported": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": keep + out})
    return {"success": True, "file": str(reference_file(model)), "rows": len(keep + out)}


@selftest_case
def _st_reference(check):
    for model in CATALOG_2UH:
        r = builtin_reference(model)
        c = CATALOG_2UH[model]
        a = c["28"]
        check(f"参考表 {model}：样本尺寸自洽（B=C+D，C=E+F，两张螺钉表与外形表一致）",
              abs(a["B"] - a["C"] - a["D"]) < 1e-9 and abs(a["C"] - a["E"] - a["F"]) < 1e-9 and a["X"] == c["32"]["pcd"]
              and c["29"]["b"] == c["33"]["pcd"] and c["29"]["Y"] == c["32"]["count"] and c["29"]["c"] == c["33"]["count"] and a["P"] == c["8"]["A"])
        check(f"参考表 {model}：{len(r['rows'])} 项都有来源和依据等级", all(q["source"] and q["basis"] for q in r["rows"]))
