# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】常量：单位、SolidWorks 枚举、选择器关键字
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
MM = 0.001                      # mm -> m
DEG = math.pi / 180.0           # deg -> rad
TOL = 1e-6                      # geometric tolerance (m)

SW_DOC_PART = 1
SW_DEFAULT_TEMPLATE_PART = 8    # swUserPreferenceStringValue_e.swDefaultTemplatePart
SW_SOLID_BODY = 0
SW_SAVE_SILENT = 1
SW_SAVE_COPY = 2
SW_REFPLANE_DISTANCE = 8
SW_REFPLANE_FLIP = 256
SW_DELETE_CHILDREN = 1
SW_DELETE_ABSORBED = 2          # [V3.8 修正] 以前误写成 1，那是“连同子特征一起删”（swDeleteSelectionOptions_e）

END_COND = {"blind": 0, "through_all": 1, "up_to_next": 2, "midplane": 6}
EXTRUDE_ENDS = {"blind", "midplane"}
CUT_ENDS = {"blind", "midplane", "through_all", "through_all_both", "up_to_next"}

VIEWS = {"front": 1, "back": 2, "left": 3, "right": 4, "top": 5, "bottom": 6,
         "isometric": 7, "trimetric": 8, "dimetric": 9}

EXPORT_EXT = {"step": ".STEP", "stp": ".STEP", "stl": ".STL", "iges": ".IGS",
              "igs": ".IGS", "x_t": ".x_t", "parasolid": ".x_t",
              "3mf": ".3MF", "sat": ".SAT",
              "pdf": ".PDF", "dwg": ".DWG", "dxf": ".DXF"}
DRAWING_FORMATS = {"pdf", "dwg", "dxf"}
MODEL_FORMATS = {"step", "stp", "stl", "iges", "igs", "x_t", "parasolid", "3mf", "sat"}
SW_DOC_ASM = 2
SW_DOC_DRW = 3
DOC_KINDS = {1: "零件", 2: "装配体", 3: "工程图"}
DOC_EXT = {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}
EXT_OF = {1: ".SLDPRT", 2: ".SLDASM", 3: ".SLDDRW"}
TEMPLATE_PREF = {1: 8, 2: 9, 3: 10}          # swDefaultTemplatePart/Assembly/Drawing
TEMPLATE_GLOB = {1: "*.prtdot", 2: "*.asmdot", 3: "*.drwdot"}
DIM_KIND = {1: "ordinate", 2: "linear", 3: "angle", 4: "arc_length", 5: "radius", 6: "diameter"}
MATE_TYPES = {"coincident": 0, "重合": 0, "concentric": 1, "同心": 1, "perpendicular": 2, "垂直": 2,
              "parallel": 3, "平行": 3, "tangent": 4, "相切": 4, "distance": 5, "距离": 5, "angle": 6, "角度": 6}
MATE_ALIGN = {"aligned": 0, "同向": 0, "anti_aligned": 1, "反向": 1, "closest": 2, "自动": 2}
PAPER = {"A4": (6, 0.297, 0.210), "A3": (8, 0.420, 0.297), "A2": (9, 0.594, 0.420),
         "A1": (10, 0.841, 0.594), "A0": (11, 1.189, 0.841)}
STD_SCALES = [(10, 1), (5, 1), (2, 1), (1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 50), (1, 100)]
VIEW_NAMES = {"front": ["*Front", "*前视"], "back": ["*Back", "*后视"], "top": ["*Top", "*上视"],
              "bottom": ["*Bottom", "*下视"], "left": ["*Left", "*左视"], "right": ["*Right", "*右视"],
              "iso": ["*Isometric", "*等轴测", "*等轴测图"]}
SW_TOL_BILAT = 2
SW_TOL_SYMMETRIC = 4
SW_DIM_TEXT_SUFFIX = 2
KNOWN_SUFFIXES = {".sldprt", ".step", ".stp", ".stl", ".igs", ".iges", ".x_t", ".json", ".3mf", ".sat", ".png", ".jpg", ".jpeg", ".bmp"}

PLANE_ALIASES = {
    "front": 0, "front plane": 0, "xy": 0, "前视": 0, "前视基准面": 0, "前视面": 0,
    "top": 1, "top plane": 1, "xz": 1, "上视": 1, "上视基准面": 1, "上视面": 1,
    "right": 2, "right plane": 2, "yz": 2, "右视": 2, "右视基准面": 2, "右视面": 2,
}
FACE_ALIASES = {
    "top": "+Y", "顶面": "+Y", "上面": "+Y", "上表面": "+Y",
    "bottom": "-Y", "底面": "-Y", "下面": "-Y", "下表面": "-Y",
    "front": "+Z", "前面": "+Z", "正面": "+Z",
    "back": "-Z", "后面": "-Z", "背面": "-Z",
    "right": "+X", "右面": "+X", "右侧面": "+X",
    "left": "-X", "左面": "-X", "左侧面": "-X",
}
AXES = {"X": 0, "Y": 1, "Z": 2}
FACE_KEYS = {"normal", "pick", "type", "radius", "index", "near"}
EDGE_KEYS = {"of_face", "type", "radius", "parallel", "index", "near"}
FACE_TYPES = {"plane", "cylinder", "cone", "sphere", "torus", "other"}
EDGE_TYPES = {"line", "circle", "other"}
