# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.6 说明与自检】补充给 AI 的说明书、配方参考，以及不需要 SolidWorks 的自检（参数校验、孔规格、材料库解析）

INSTRUCTIONS += """

【补充能力（V3.6）】写法细节用 get_recipe_reference 查，下面是什么时候用哪个：
- 草图要能改尺寸、要完全定义：sketch 里给实体写 id，再加 relations（约束）、dims（驱动尺寸）、fully_define:true；还可用 edits 做偏移、剪裁、圆角、镜像、阵列。
  只要形状时不要加这些键，坐标直接画更快。
- 螺纹孔、过孔、沉头孔：优先配方操作 hole_wizard（真正的异形孔特征，出图能带孔标注，螺纹孔默认带看得见的牙）；孔库没有该规格时改用 hole_pattern 模板。hole_sizes 查规格。
- 筋 rib、拔模 draft、线性阵列 linear_pattern、角度基准面 plane{base,axis,angle}、面上基准面 plane{base:{"face":…}}。
- 钣金：base_flange → edge_flange / sketched_bend；工具 sheet_metal 展开、折回、导出展开图 DXF。
- 工程图细节：create_drawing 出三视图后，用 drawing_edit 一次加完剖视、局部放大、尺寸、形位公差、基准、粗糙度、中心线、明细表、球标，并看返回的 report。
  基准字母、公差值、粗糙度必须来自用户或图纸，用户没给就不要自己编。
- 装配编辑：assembly_edit（加零件、爆炸图、阵列、镜像、替换、显隐、固定、柔性）；测量 measure；document_tools 做诊断、改名、打包、另存实体、改单位、查材料库。
- 返回 PARTIAL_FAILED：成功的项已经生效，只把失败的那几项改好重发，不要整批重发。"""

RECIPE_REFERENCE += r"""

## V3.6 新增
草图约束、尺寸、编辑（写在 sketch 里；已有草图用 {"op":"sketch_edit","sketch":"id或草图名",…}）：
- 实体加 "id":"L1"；"construction":true 变构造线；{"type":"text","text":"A-01","at":[0,0],"height":5,"align":"center"} 文字（可拉伸或切除成刻字）
- 引用：L1；矩形的边 R[0]下 R[1]右 R[2]上 R[3]左；点 L1.start L1.end C.center；"origin"；{"point":[a,b]}；{"near":[a,b]}；{"edge":边选择器}
- "relations":[{"type":"horizontal|vertical|tangent|parallel|perpendicular|coincident|concentric|symmetric|midpoint|equal|fix|collinear|coradial|merge 或中文名","of":[引用…]}]
  symmetric 的第 3 个引用是中心线。
- "dims":[{"of":["R[0]"],"value":80,"name":"总长"},{"of":["C"],"type":"diameter","value":20},{"of":["C.center","origin"],"type":"horizontal","value":15}]
  type：linear（默认）horizontal vertical radius diameter angle
- "edits":[{"do":"offset","of":["C"],"distance":3},{"do":"trim","at":[a,b]},{"do":"extend","at":[a,b]},{"do":"fillet","corner":["R[0]","R[1]"],"radius":5},
  {"do":"chamfer","corner":[…],"distance":2},{"do":"convert","edges":边选择器}或{"do":"convert","face":面选择器},{"do":"mirror","of":[…],"about":"中心线id"},
  {"do":"linear_pattern","of":[…],"count":[4,2],"spacing":[10,10]},{"do":"circular_pattern","of":[…],"center":[0,0],"count":6},{"do":"construction","of":[…]},{"do":"delete","of":[…]}]
- "fully_define":true 自动补足剩余约束；"auto_relations":true 只补看得出来的水平、竖直、相切、同心。执行顺序固定为 edits → relations → dims → fully_define。
零件特征：
- {"op":"hole_wizard","id":"H1","kind":"tapped|clearance|counterbore|countersink|drill","size":"M6","standard":"iso|gb|din|jis|ansi_metric|ansi_inch","on":"top","points":[[20,10]],"depth":15,"thread_depth":12}
  通孔写 "through_all":true；一圈孔用 "pcd":60,"count":6,"start_angle":0,"center":[0,0] 代替 points
- {"op":"thread","size":"M6"} 给已有的孔或外圆攻丝：不写位置就是零件上所有 Φ5 底孔（或 Φ6 外圆）；
  可加 "points":[[20,10]],"axis":"X|Y|Z"（孔的方向，点按垂直于它的平面写）、"depth":12、"external":true|false、"mode":"auto|ring|cosmetic"。细牙写 "M10x1"
  攻丝自动排在倒角、圆角之后；一组孔很多时每个孔只切孔口几牙，全长由装饰螺纹线表示
- {"op":"rib","sketch":"s5","thickness":6,"side":"both|one|other","normal_to_sketch":false}   草图画一条开口线，两端指向实体
- {"op":"draft","angle":2,"faces":面选择器,"neutral":"bottom","taper":"in|out"}
- {"op":"linear_pattern","features":["f1"],"direction":"X|-X|Y|Z|轴id|{"edge":…}","count":4,"spacing":20,"direction2":"Z","count2":2,"spacing2":15}   bodies 代替 features 可阵列实体
- {"op":"plane","id":"P1","base":"Front","axis":"A1","angle":30}   {"op":"plane","id":"P2","base":{"face":"top"},"offset":5}
- {"op":"ref_point","id":"pt","face":"top"}   {"op":"ref_point","id":"pt","edge":…,"percent":50}
- {"op":"base_flange","id":"板","sketch":"s1","thickness":2,"radius":2,"k_factor":0.44}   开口轮廓加 "depth"
- {"op":"edge_flange","edge":{"near":[40,2,0]},"length":25,"angle":90,"flip":false}   {"op":"sketched_bend","sketch":"s2","angle":90}   {"op":"flat_pattern","flat":true}
"""


def _ok_ops(ops) -> bool:
    try:
        normalize_ops(ops)
        return True
    except SwError:
        return False


def _raises(fn, *a) -> bool:
    try:
        fn(*a)
        return False
    except (SwError, ValueError):
        return True


_BASE = [{"op": "sketch", "id": "b", "on": "Top", "entities": [{"type": "rectangle", "id": "R", "center": [0, 0], "width": 80, "height": 60},
                                                               {"type": "circle", "id": "C", "center": [10, 0], "diameter": 20}]},
         {"op": "extrude", "id": "p", "sketch": "b", "depth": 10}]


@selftest_case
def _st_v36_sketch(check):
    def sk(**k):
        return _ok_ops([{**_BASE[0], **k}, _BASE[1]])
    check("草图：约束、尺寸、编辑能通过校验", sk(relations=[{"type": "水平", "of": ["R[0]"]}, {"type": "coincident", "of": ["C.center", "origin"]}],
                                   dims=[{"of": ["R[0]"], "value": 80, "name": "长"}, {"of": ["C"], "type": "diameter", "value": 20}],
                                   edits=[{"do": "offset", "of": ["C"], "distance": 2}, {"do": "fillet", "corner": ["R[0]", "R[1]"], "radius": 3}], fully_define=True))
    check("草图：引用不存在的线被拒绝", not sk(relations=[{"type": "horizontal", "of": ["X1"]}]))
    check("草图：矩形取点不写序号被拒绝", not sk(dims=[{"of": ["R.start", "origin"], "value": 5}]))
    check("草图：尺寸名重复被拒绝", not sk(dims=[{"of": ["R[0]"], "value": 80, "name": "a"}, {"of": ["R[1]"], "value": 60, "name": "a"}]))


@selftest_case
def _st_v36_part(check):
    def op(**k):
        return _ok_ops(_BASE + [k])
    check("标准孔：螺纹孔、一圈沉头孔", op(op="hole_wizard", kind="tapped", size="M6", on="top", points=[[-20, 0]], depth=12)
          and op(op="hole_wizard", kind="counterbore", size="M5", on="top", pcd=20, count=4, center=[-24, 0], through_all=True))
    check("标准孔：“沉头孔”要求说清哪一种", not op(op="hole_wizard", kind="沉头孔", size="M5", on="top", points=[[0, 0]], through_all=True))
    check("标准孔：深度和贯穿不能都写", not op(op="hole_wizard", kind="tapped", size="M6", on="top", points=[[0, 0]], depth=12, through_all=True))
    check("孔规格写法统一", [_hole_size(a, k, "iso") for a, k in (("6", "tapped"), ("M8x1.25", "tapped"), ("M8×1", "tapped"), ("Φ6.6", "drill"))]
          == ["M6", "M8", "M8x1", "Ø6.6"])
    check("线性阵列、拔模、筋", op(op="linear_pattern", features=["p"], direction="-X", count=3, spacing=20)
          and op(op="draft", angle=2, faces={"type": "plane"}, neutral="bottom") and op(op="rib", sketch="b", thickness=4))
    check("钣金：角度、K 因子范围", op(op="base_flange", id="q", sketch="b", thickness=2) and not op(op="base_flange", sketch="b", thickness=2, k_factor=2)
          and not op(op="edge_flange", edge={"near": [0, 0, 0]}, length=20, angle=190))
    check("面偏移基准面", op(op="plane", id="q", base={"face": "top"}, offset=5))


@selftest_case
def _st_v36_docs(check):
    check("工程图项目：合法与非法", not _raises(_check_draw_items, [{"do": "section", "view": "front"}, {"do": "gtol", "view": "front", "type": "位置度", "tol": 0.05, "datums": ["A"], "attach": [0, 0, 0]}])
          and _raises(_check_draw_items, [{"do": "gtol", "type": "垂直度", "tol": 0.05}]) and _raises(_check_draw_items, [{"do": "sheet_scale", "scale": "abc"}]))
    check("装配项目：合法与非法", not _raises(_check_asm_items, [{"do": "explode", "steps": [{"components": ["螺钉*"], "direction": "-Y", "distance": 30}]},
                                                      {"do": "state", "components": "a-1", "fixed": True}])
          and _raises(_check_asm_items, [{"do": "state", "components": "a-1"}]) and _raises(_check_asm_items, [{"do": "circular_pattern", "components": ["a-1"], "axis": "Y", "count": 1}]))
    check("材料库解析", parse_sldmat('<classification name="钢"><material matid="1" name="普通碳钢"/><material name=\'A&amp;B\'/>') == [("钢", "普通碳钢"), ("钢", "A&B")])
    check("测量对象写法", not _raises(_check_measure, {"face": "top"}, "a") and _raises(_check_measure, {"face": "top", "edge": "all"}, "a"))
