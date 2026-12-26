# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【给 AI 的说明】常用的放在 INSTRUCTIONS，每次连接都会读；少用的按专题放在这里，用 get_recipe_reference(topic) 查（V3.11）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间。
# ---- 以上为模块说明 ----
#
# AI 每次开工都要读一遍服务说明，说明越长，开始得越慢。所以这里只留最常用的写法。
# 前面各文件里的 INSTRUCTIONS += 是完整旧版，合起来存在 FULL_INSTRUCTIONS，查“全部”时返回。
FULL_INSTRUCTIONS = INSTRUCTIONS
FULL_REFERENCE = RECIPE_REFERENCE

GUIDE_TOPICS = {
    "打孔": r"""## 打孔位置（最容易错，按这里写）
1. 草图坐标默认是零件坐标，不是面中心坐标。零件从 Y=0 往上长，所以侧面（front、back、left、right）的 Y 是 0 到高度，不是正负对称；画在 right、left 上写 [Y,Z]，画在 front、back 上写 [X,Y]，画在 top、bottom 上写 [X,Z]。
2. 在面上打孔，优先从面上算坐标，不要自己换算：
   - 草图加 "origin":"center"：(0,0) 是这个面的中心，对称布置的孔用它。
   - 草图加 "origin":"corner"：(0,0) 是面上两个坐标都最小的角，图纸标“离边 10”时用它。
3. 一组孔一步写完，不用分开写草图和切除：
  {"op":"template","name":"hole_pattern","id":"安装孔","type":"tapped","size":"M6","on":"top","origin":"center","points":[[40,20],[-40,20],[40,-20],[-40,-20]],"depth":12}
  {"op":"template","name":"hole_pattern","id":"法兰孔","type":"clearance","size":"M8","on":"top","origin":"center","pcd":90,"count":6,"through":true}
   on 可写 top bottom front back left right 或面选择器；type 可写 tapped 螺纹孔、clearance 通孔、counterbore 沉头孔（这三种写 "size"）、plain 光孔（写 "diameter"）。
4. 写完在心里过一遍：孔心到边的距离要大于孔半径加 1；两孔圆心距要大于两个半径之和加 1；沉头孔按沉头直径算。
5. 服务会检查每个孔，重叠、超出边缘、打在零件外都会拦下，并写明是哪个孔、零件范围、怎么改。照提示改坐标，不要随手加放行。
   真要切到边上才加 "allow_edge":true，真要让孔连通才加 "allow_overlap":true。warnings 里“只剩 x mm”是离边或离孔太近，告诉用户。

标准孔（异形孔向导）：
- {"op":"hole_wizard","id":"H1","kind":"tapped|clearance|counterbore|countersink|drill","size":"M6","standard":"iso|gb|din|jis|ansi_metric|ansi_inch","on":"top","points":[[20,10]],"depth":15,"thread_depth":12}
  通孔写 "through_all":true；一圈孔用 "pcd":60,"count":6,"start_angle":0,"center":[0,0] 代替 points
- {"op":"thread","size":"M6"} 给已有的孔或外圆攻丝：不写位置就是零件上所有 Φ5 底孔（或 Φ6 外圆）；
  可加 "points":[[20,10]],"axis":"X|Y|Z"（孔的方向，点按垂直于它的平面写）、"depth":12、"external":true|false、"mode":"auto|ring|cosmetic"。细牙写 "M10x1"
  攻丝自动排在倒角、圆角之后；一组孔很多时每个孔只切孔口几牙，全长由装饰螺纹线表示

- 草图坐标从面上算：{"op":"sketch","id":"h","on":{"face":"right"},"origin":"center","entities":[…]}   center 面中心；corner 两个坐标都最小的角；不写是零件坐标。hole_wizard 也可以写 origin
- 孔组打在任意平面：{"op":"template","name":"hole_pattern","id":"P","type":"tapped","size":"M5","on":"front","origin":"center","points":[[-15,0],[15,0]],"depth":12}   原来的 "y":高度 写法照旧，两种选一种；一圈孔可加 "center":[a,b]
- 孔位检查：cut、hole_wizard、hole_pattern、阵列和镜像都查。放行写 "allow_edge":true（切到边上）、"allow_overlap":true（孔连通），写在切除、草图或阵列那一步
- 只发改动：build_part(recipe={"patch":{"ops[3]":{"depth":8},"孔草图":{"origin":"center"},"ops[6]":null,"ops[4]":[步骤,步骤]}})   不带 op 只改写到的字段，带 op 整步替换，null 删除，数组换成多步；同层可写 name、material""",
    "螺纹": r"""【螺纹（必须遵守）】要拧螺钉的孔一律做成螺纹孔，不要只画一个圆切下去；螺钉、螺栓、螺母用模板，不要用光圆柱代替。
- 用户说“M6 孔”“螺丝孔”“螺纹孔”：cut 加 "thread":"M6"（画 Φ5 底孔或 Φ6 都行，会自动按底孔做），或用 hole_wizard kind:"tapped"、hole_pattern type:"tapped"。
- 用户说“通孔”“过孔”“沉头孔”“螺栓穿过去”：才用下面的通孔直径，不加 thread。两个零件用螺钉连接时，螺钉头一侧做过孔或沉头孔，另一侧做螺纹孔。
- 紧固件：hex_bolt{size,length} hex_nut{size} socket_screw{size,length}，默认带牙。已经建好的光孔用 {"op":"thread","size":"M6"} 补牙。
- 默认画的是环槽牙（看得见，速度快，没有螺旋升角）；用户明确要真螺旋才写 thread:"helix"，会慢很多。
螺栓通孔：M3→3.4 M4→4.5 M5→5.5 M6→6.6 M8→9 M10→11 M12→13.5 M16→17.5 M20→22。

- 试用 SolidWorks 自带螺纹：{"op":"thread","size":"M6","of":"底孔","mode":"native"}，真螺旋、较慢，只在用户要求时用
- {"op":"thread_helix","diameter":10,"pitch":1.5,"y0":0,"length":20} 真实螺旋外螺纹，慢""",
    "草图": r"""草图约束、尺寸、编辑（写在 sketch 里；已有草图用 {"op":"sketch_edit","sketch":"id或草图名",…}）：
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

草图要能改尺寸时才加约束；只要形状就直接写坐标，更快。
  {"op":"sketch","id":"s1","on":"Front","entities":[{"type":"rectangle","id":"R","center":[0,0],"width":80,"height":50},{"type":"circle","id":"C","center":[0,0],"diameter":20}],
   "edits":[{"do":"fillet","corner":["R[0]","R[1]"],"radius":5}],
   "relations":[{"type":"coincident","of":["C.center","origin"]}],
   "dims":[{"of":["R[2]"],"value":80,"name":"总长"},{"of":["C"],"type":"diameter","value":20}],"fully_define":true}
  引用：矩形边 R[0]下 R[1]右 R[2]上 R[3]左；点 L1.start、L1.end、C.center、origin。
  edits.do：offset trim extend fillet chamfer convert mirror linear_pattern circular_pattern construction delete。
  relations.type：horizontal vertical tangent parallel perpendicular coincident concentric symmetric midpoint equal fix collinear。
  dims.type：linear horizontal vertical radius diameter angle。给已有草图补约束用 {"op":"sketch_edit","sketch":"草图1",…}。
  刻字：实体 {"type":"text","text":"A-01","at":[0,0],"height":5}，再 cut 或 extrude。""",
    "特征": r"""零件特征：
- 几块实体合成一整块：{"op":"combine"} 全部合并；只合并几块写 "bodies":["板","柱"]（特征 id、实体名或序号）。
  从一块里减掉另一块：{"op":"combine","how":"subtract","main":"板","bodies":["柱"]}；只留重叠部分 how:"common"。画好的零件用 modify_part(path, ops=[{"op":"combine"}])。
  块和块之间有间隙就合不起来，会报错：问工程师怎么改，不要自己挪。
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

extrude 和 cut 的终止方式：
- 到面：{"op":"extrude","sketch":"s2","end":"up_to_surface","to":{"face":"top"}}   to 也可写 Front/Top/Right 或自建基准面 id
- 离面：{"op":"cut","sketch":"s2","end":"offset_from_surface","to":{"face":"bottom"},"offset":3}   正数在到达该面之前停，负数越过该面
- 两个方向不同深度：{"op":"extrude","sketch":"s2","depth":20,"depth2":5}
- 拔模：加 "draft":3，默认朝里收，朝外写 "draft_outward":true
- 离草图面一段距离处开始：加 "start_offset":4（只能和 depth 一起用）
- 只切指定实体：cut 加 "bodies":["b2"]（特征 id、实体名或序号）
做完会核对起止位置，方向不对会自动换方向；核对不了的写进 warnings。

- 三维路径：{"op":"sketch3d","id":"p","points":[[0,0,0],[0,60,0],[50,60,0],[50,60,40]],"radius":10}   过点样条写 "curve":"spline"（不写 radius）
- 圆截面扫描：{"op":"sweep","id":"管","path":"p","diameter":6}   path 可用草图、sketch3d、helix 的 id；"cut":true 为扫描切除；路径圆角必须不小于截面半径
- 螺旋线：{"op":"helix","id":"h","diameter":20,"pitch":5,"height":30,"left":true,"taper":-5}   taper 正数越往上越大；画在别的面上写 "plane":"Front"
- 平面螺旋：{"op":"helix","id":"h","diameter":10,"pitch":4,"turns":3,"spiral":true}
- 基准轴：{"op":"axis","id":"a","face":{"type":"cylinder","radius":5}} / "edge":直边选择器 / "points":[[0,0,0],[0,9,0]]
- 中间面：{"op":"plane","id":"m","mid":["Top",{"face":"top"}]}
- 旋转：加 "angle2":30（反方向）、"midplane":true（两侧对称）、"axis":"a"（用基准轴，草图里就不用画 centerline）、"thin":{"thickness":2,"side":"outer|inner|both"}（轮廓可以不封闭）
- 不对称倒角：{"op":"chamfer","distance":3,"distance2":1,"along":"Y","edges":…}   along 说明 distance 沿哪个方向量
- 放样：加 "guides":["g1"]、"centerline":"c"、"closed":true、"cut":true
- 阵列：加 "skip":[3,5]（从 1 数，1 是原来的），双向线性阵列写 "skip":[[2,1]]；"geometry":true 为几何阵列（重建快，不重新计算终止条件）；圆周阵列的 "axis" 可写 {"face":圆柱面选择器}
- 试用 SolidWorks 自带螺纹：{"op":"thread","size":"M6","of":"底孔","mode":"native"}   真实螺旋牙，比默认做法慢，做不成会自动退回环槽牙；只在用户要求时用

- 新配方操作：axis{id,planes} coordsys{id} circular_pattern{features|bodies,count,angle} balls{y,diameter,pcd,count} helix{id,diameter,pitch,height,y0}
  thread_helix{diameter,pitch,y0,length} thread_cosmetic{edge_radius,y,diameter,depth} crossed_rollers{y,pcd,count,diameter,length}；
  新模板：hole_pattern{type:clearance|counterbore|tapped（带牙）|plain,size,pcd,count,y,depth} socket_screw ball_bearing_real crossed_roller_real oil_seal circlip
  revolved_part{profile:[[r,y,倒角?]…],holes,datums}。""",
    "外观": r"""【外观与渲染】
- appearance.name 预设：抛光金 拉丝金 镜面铬 抛光钢 拉丝不锈钢 机加工钢 喷砂铝 抛光铝 阳极氧化(可配 color) 抛光黄铜 抛光紫铜 钛合金
  枪灰金属 铸铁 钢琴黑 高光塑料(可配 color) 哑光塑料(可配 color) 橡胶 透明玻璃 茶色玻璃 陶瓷白 碳纤维 木纹 金属漆(可配 color) 自发光(可配 color)；
  "auto" = 按材料自动选；也可写 SolidWorks 外观文件 .p2m 路径或英文关键词（list_appearances 搜索本机外观库）。
  优先使用 SolidWorks 自带外观库（RealView 下有真实反射）；找不到时退回颜色+高光参数。
- texture 纹理：{"pattern":"wavy_stripes|stripes|knurl|carbon_weave","period":12,"amplitude":8,"waves":3,"angle":0,"color2":"深灰","scale_mm":20}
  会生成纹理图并作为外观贴图和表面凹凸，适合拉丝/波纹/滚花/碳纤维装饰面。
- smooth：一次性给所选边（默认全部边）倒圆，失败自动减半重试，比 fillet 更省心。
- render：RealView、阴影、环境光遮蔽、图像品质（draft/normal/high/ultra）、场景（studio/white/reflective/dark/factory/outdoor）、透视。
  阴影和环境光遮蔽是 SolidWorks 系统设置，会保留到下次。render_view 工具可在任何时候重新出一张高质量效果图。
- 示例（金银相间的科幻护甲片）：{"name":"护甲片","material":"6061 合金","smooth":1.5,
  "render":{"shadows":true,"ambient_occlusion":true,"scene":"studio"},"ops":[…外形…,
  {"op":"appearance","name":"拉丝不锈钢","target":{"feature":"plate"},"texture":{"pattern":"wavy_stripes","period":6,"amplitude":5,"waves":3}},
  {"op":"appearance","name":"抛光金","target":{"feature":"trim"}},
  {"op":"appearance","name":"自发光","color":"红","target":{"feature":"lines"}}]}""",
    "先问": r"""开工前问什么（只问还不知道的，一次列成编号表：要填什么 | 单位 | 用在哪 | 工程师填）
- 每个零件：外形长宽高或各段直径长度；板厚、壁厚；材料；外露棱边要不要圆角倒角、多大；存到哪、要不要导出 STEP（没说就存在当前存放文件夹，不导出）。
- 每组孔：螺纹孔、通孔还是沉头孔；规格；数量；每个孔的位置（离哪条边多远，或分布圆和起始角）；打通还是多深。
- 轴：各段直径和长度、轴肩、键槽（位置和长度）、挡圈槽、和谁配合、配合代号。
- 齿轮：模数、齿数、齿宽、压力角不是 20° 时、变位、螺旋角和旋向、内孔、键槽、倒角。
- 钣金：板厚、折弯内半径、K 因子、折弯角度、朝哪边折。
- 减速机：结构类型、速比、外径或分度圆、输入端形式；其余由 harmonic_engineer 列表。
- 由几块组成的零件（轴承、滚针组件、焊合件）：要不要做成一整块实体。
- 装配：零件的位置或配合关系、间隙、谁固定。  工程图：图幅、要标的公差、基准、粗糙度、标题栏内容。
- 改现有零件：改哪个特征、改到多少；对到两个以上候选就列出来让他选。
不用问的：国标查得到的（螺栓头、平键截面、挡圈槽、轴承按型号的尺寸、螺纹底孔、压力角 20°）；由已知数算得出的；现有模型里读得到的。
工程师填好以后，按他填的原样写进参数。他填错（放不下、和别的数冲突）就把冲突的两个数告诉他，由他改。
用户说“你定”“随便”：把打算用的每个数和依据列出来，他说可以才用，回复里标明“参考值，已确认”。""",
    "标准件": r"""没给的参数不会自动补：返回 NEED_PARAMS 和 questions，拿去问工程师。
- 轴承 ball_bearing_real、crossed_roller_real 都要写 "solid"：true 是一整块实体，false 是分开的内外圈和滚动体。让工程师选。
- 齿轮/标准件：create_standard_part 的 spur_gear{module,teeth,face_width,pressure_angle,profile_shift,bore,keyway,hub_diameter,hub_length}
  helical_gear{…,helix_angle}（实验性） internal_gear{module,teeth,face_width,outer_diameter} gear_rack{module,length,face_width}
  hex_bolt{size:"M12",length} hex_nut{size} flat_washer{size} flat_key{shaft_diameter,length} ball_bearing{code:"6205"}。
  草图实体 gear_profile{module,teeth,pressure_angle,profile_shift,center,rotation} 可在自定义 Recipe 里画渐开线齿形。

## 标准件模板（create_standard_part 的 kind / template 的 name）
- box: length(X) width(Z) height(Y) [fillet]
- cylinder: diameter(或radius) height
- tube: outer_diameter inner_diameter height
- plate_with_holes: length width thickness hole_diameter 或 thread:"M6"，hole_margin 或 holes:[[x,z],...]，[corner_radius]
- flange: outer_diameter thickness bore_diameter pcd bolt_count bolt_diameter 或 thread:"M10" [hub_diameter hub_height] [start_angle]
- stepped_shaft: segments:[{"diameter":20,"length":30},...]（沿 +X） [chamfer]
- l_bracket: length(X) height(Y) width(Z) thickness
- hex_prism: across_flats height [bore_diameter]

A. 新建简单零件，能匹配模板的 → create_standard_part(kind, params, material, save_as)
   模板：box cylinder tube plate_with_holes flange stepped_shaft l_bracket hex_prism；整件 toy_car mug table；
   齿轮与标准件 spur_gear internal_gear gear_rack hex_bolt（带牙）hex_nut（带牙）flat_washer flat_key ball_bearing；
   plate_with_holes 和 flange 写 "thread":"M6" 就是螺纹孔，写孔径就是通孔；
   减速机零件 planet_carrier cycloid_disc pin_housing；
    hole_pattern（孔组）socket_screw（带牙内六角螺钉）ball_bearing_real（带沟道和钢球）crossed_roller_real（带滚子）oil_seal circlip shaft_coupling revolved_part（任意回转件）。

L. 标准件 → 先 library_part(search="轴承 6002") 搜库；没有再 library_part(kind, params) 新建，存成 .SLDPRT 和 .STEP，下次直接复用。
   用户自己下载的厂家 STEP 放进 Mechanical_Library 对应分类文件夹，也能搜到。""",
    "工程图": r"""drawing_edit 的 items（view 写 front、top、side、iso 或视图名；点写 [x,y,z] 是模型坐标，写 [x,y] 是图纸坐标）：
  {"do":"section","view":"front","direction":"vertical"}   {"do":"detail","view":"front","center":[20,10,0],"radius":8,"scale":"2:1"}   {"do":"view","orientation":"iso","exploded":true}
  {"do":"dim","view":"front","type":"diameter","of":[[10,0,0]],"expect":20}   {"do":"datum","view":"front","label":"A","attach":[0,0,0]}
  {"do":"gtol","view":"front","type":"位置度","tol":0.05,"diameter":true,"datums":["A"],"attach":[10,0,0]}   {"do":"finish","view":"front","ra":3.2,"attach":[0,30,0]}
  {"do":"note","text":"技术要求…","at":[40,60]}   {"do":"center_marks","view":"front"}   {"do":"bom","view":"front"}   {"do":"balloons","view":"front"}
  做完看返回的 report，有出界、重叠、压标题栏就用 move_view 或 sheet_scale 调整。

drawing_edit：{"do":"add_sheet","name":"图纸2","size":"A3"}   其他项加 "on_sheet":"图纸2"   导出 PDF 含全部图纸

drawing_edit：{"do":"move_view","view":"iso","scale":"1:2"}   {"do":"import_annotations","types":["dims_marked"]}   标注清单看 inspect_model(what=["annotations"])

- 出图：create_drawing（自动选图幅与标准比例、国标图框标题栏、第一角三视图对齐+等轴测、尺寸自动避让）
  → set_tolerances（按数值加 H7/g6/±0.05）→ export_part pdf/dwg。标题栏信息用 title{name,code,designer,company}。

基准字母、公差值、粗糙度必须来自用户或图纸，用户没给就不要自己编。公差偏差用 tolerance_lookup(size, "H7/g6") 查。""",
    "装配": r"""E. 装配
   - 知道每个零件的位置（自己设计的机器）→ assemble_layout(job, layout)，再 job_status。它按坐标精确插入，加配合后逐个核对位置，最好用。
   - 用户给一堆零件、位置靠配合决定 → create_assembly(components 或 directory, mates, save_as) → check_interference()。
     配合写法：{"type":"concentric","a":{"component":"轴-1","face":{"type":"cylinder"}},"b":{"component":"轴承-1","face":{"type":"cylinder"}}}；
     类型 concentric 同心、coincident 重合、distance 距离、parallel 平行、angle 角度、perpendicular 垂直、tangent 相切。
     还有 width 居中、symmetric 对称、gear 齿轮，写法见对应专题。配合报错会自动撤掉并返回失败，按提示改，不要原样重发。
     零部件名是“文件名-序号”，不确定就先 list_components。
   - 改已有装配体（加零件、爆炸图、零部件阵列、镜像、替换、移动、改或删配合、固定、隐藏、压缩、删除）→ assembly_edit(items)。

assembly_edit 的 items（components 可用通配符 "螺钉*"；方向 X、Y、Z，反向加负号）：
  {"do":"insert","path":"D:\\件\\端盖.SLDPRT","pos":[0,60,0]}   {"do":"circular_pattern","components":["螺钉-1"],"axis":"Y","count":6}   {"do":"mirror","components":["支架-1"],"plane":"Right"}
  {"do":"explode","steps":[{"components":["螺钉*"],"direction":"Y","distance":60},{"components":["端盖-1"],"direction":"Y","distance":30}]}   不写 steps 是自动爆炸；加 "replace":true 先清掉旧的再做；{"do":"show_explode","show":false} 收起
  {"do":"delete_explode"} 删掉全部爆炸步骤，加 "steps":["爆炸步骤1"] 只删指定的。爆炸图不能用 undo 撤销，要用它删
  {"do":"replace","component":"轴-1","path":"D:\\件\\轴_新.SLDPRT"}   {"do":"state","components":["壳体-1"],"transparent":true}   其他状态 fixed flexible visible suppressed exclude_from_bom configuration

add_mates（a、b 的写法和其他配合一样，下面的“面”都是 {"component":"…","face":…}）：
  {"type":"width","width":[面,面],"tab":[面,面]}   {"type":"symmetric","a":面,"b":面,"plane":{"component":"底板-1","plane":"Right"}}
  {"type":"gear","a":面,"b":面,"ratio":[20,60]}   同心加 "lock_rotation":true 锁住转动
assembly_edit：{"do":"move","components":["块-1"],"translate":[0,5,0]}（或 "to":[x,y,z]，"rotate":{"axis":"Y","deg":90}）
  {"do":"edit_mate","mate":"距离1","value":12}   {"do":"delete_mate","mates":["距离1"]}   配合名用 inspect_model(what=["mates"]) 查
check_interference(clearance_pairs=[["转子-1","壳体-1",0.5]], expected=[["螺钉","壳体"]])   查最小间隙；有意重叠的写进 expected
  expected 写零部件名、文件名或通配符都行（"内六角螺钉*"）；返回 expected_overlaps 是对上的，expected_not_used 是没对上任何重叠的名字，要检查是不是写错了

assemble_layout 的 layout 每项：
{"inst":"轴承","path":"D:\\…\\轴承.SLDPRT","pos":[0,20,0],"rotate":{"axis":"X","deg":180},"mate":{"to":"轴","to_datum":"轴承定位轴肩","datum":"Top","distance":0}}
pos 是零件原点的位置；第一项默认固定；螺钉、键写 "host":"壳体" 就行，不写 mate；mate 引用的零件排在前面。""",
    "检查": r"""【补充能力】
- 读模型用 inspect_model（只读）：what 可选 mass bodies features dimensions sketches equations properties references components mates sheets selection，或 all。
  要把数据给别的程序用，加 filename，写成 JSON。用户说“我选中的这个面”时用 what=["selection"]，返回里有可以直接填进配方的选择器。
- 比较两个文件，或检查修改前后差别：compare_models(a, b)。
- 改尺寸只改某个配置：set_dimensions 每项加 configurations:["名称"] 或 "all"。返回的是改后从模型读回的值；报失败时，已改的都恢复了。
- 往已有零件追加多步、又不想失败后留下一半：apply_operations(on_error="rollback")。看返回的 rollback.restored，是 true 才算恢复。
- 装配：add_mates 新增 width（居中）、symmetric、gear，concentric 可加 lock_rotation。配合报错会自动撤掉并返回失败。
  assembly_edit 新增 move、edit_mate、delete_mate。先用 inspect_model(what=["mates"]) 看配合名。
- check_interference：返回 NOT_CHECKED 表示没检查成，不能说“没有干涉”。要最小间隙时加 clearance_pairs；有意重叠的零件对写进 expected。
- 工程图多张图纸：drawing_edit 的 add_sheet、activate_sheet；其他项目加 "on_sheet":"图纸名"。
- open_document 可以直接打开 STEP、IGES、Parasolid 等文件。export_part 的 STEP 版本用 step_ap，STL 精细度用 stl_quality。
- 给加工厂的一套文件：batch_process(action="package")。查哪些装配体用了某个零件：find_files(uses=路径)。
- 剖开看内部：screenshot(section={"plane":"Front","offset":0})，任何零件、装配体都行，不改模型。
- 关闭文档时有没保存的修改会被拒绝（UNSAVED_CHANGES）。先问用户是保存还是放弃，再传 save=true 或 discard=true。
- 删除特征时有别的特征依赖它会被拒绝（HAS_DEPENDENTS），返回里有清单。用户同意一起删才传 children=true。
- 操作没反应时先 document_tools(action="recover")，不行再考虑重启。
- server_status(detail=true) 的 verification 列出哪些功能在这台电脑上实测通过。没列出的不要说“已验证”。
- 现场验证：server_status(verify="start") 在后台把功能逐项实测（跑的时候不能建模，先问用户），verify="status" 看进度，verify="cancel" 停；只测几项写 only=["drawing","reducer_parts"]。
- mass_kg 为空并带 mass_problem：材料或密度没读到，不要自己估一个数。

measure：{"ray":{"from":[0,50,0],"dir":"-Y"}}、{"rays":[…]}、{"fan":{"center":…,"axis":"Y","count":36}}，返回 walls_mm、gaps_mm
document_tools：{action:"body", name:实体名, value:"show|hide", new_name}；{action:"rollback", value:"before", name:特征}，看完必须 value:"end" 再保存
  features 里 no_geometry=true 的特征没有留下任何面，多半没起作用，要查原因

- 量壁厚：measure({"fan":{"center":[0,10,0],"axis":"Y","count":36}}) 或 {"rays":[…]}。结果只代表射线经过的位置，不要说成“整件最小壁厚”。
- 铸件、注塑件：validate_model(expect={"draft":{"pull":"Y","min_deg":1}}) 找拔模不够的面。不检查倒扣，要如实告诉用户。
- 看清局部：screenshot(focus={"feature":"id"})，换角度用 direction=[1,0.5,1]。
- 实体显隐、改名：document_tools(action="body")；看某一步之前的样子：document_tools(action="rollback", value="before", name=特征)，看完必须移回 value="end" 再保存。
- 特征清单里 no_geometry=true 表示这个特征没有留下任何面，多半没起作用，要查原因。
- 工程图：move_view 可写 scale；import_annotations 把零件里的尺寸和标注带到图上；inspect_model(what=["annotations"]) 列出图上全部标注。
- job_status() 不写任务名，列出全部任务。

P. 量壁厚 → measure({"fan":{"center":[0,10,0],"axis":"Y","count":36}})，写法见对应专题；只代表射线经过的位置，不要说成“整件最小壁厚”。
   量尺寸 → measure({"face":"top"},{"face":"bottom"})；装配体里每个对象加 "component":"轴-1"。只给第一个时量面积、半径或长度。
Q. 模型有报错 → document_tools(action="diagnose")，从最靠前的一个修起。
R. 把装配体连同零件拷走 → document_tools(action="pack", filename="文件夹名")。特征改名 rename、实体另存 save_body、改单位 units、查材料库 materials 也是这个工具。""",
    "钣金": r"""- {"op":"base_flange","id":"板","sketch":"s1","thickness":2,"radius":2,"k_factor":0.44}   开口轮廓加 "depth"
- {"op":"edge_flange","edge":{"near":[40,2,0]},"length":25,"angle":90,"flip":false}   {"op":"sketched_bend","sketch":"s2","angle":90}   {"op":"flat_pattern","flat":true}

O. 钣金件 → build_part 里用 base_flange 起头，再 edge_flange 或 sketched_bend → sheet_metal(action="export_dxf", include=["bend_lines"]) 导出展开图。""",
    "减速机": r"""## 先选类型（谐波和 MRV 都用 harmonic_engineer → harmonic_run，类型写在 params.topology）
- housed_cup 带壳体杯形。输入端写 "input_type":"shaft" 是实心轴；中间要空心孔就写 "input_bore":"14H7"。
- housed_hat 帽形整机：一圈安装孔的外环、外露的刚轮、中间带键槽的孔、柔轮像一顶礼帽。用户说“帽形、礼帽形”就是它。
- component_set 三件组件（没有壳体），flexspline_type 写 cup 或 hat；flat_set 扁平形（两个刚轮）。
- rv MRV（RV）减速机：有针齿壳、摆线轮、曲柄轴、三个行星齿轮。不要用 cycloid，那是单级示意。
用户没说类型：把图上看到的特征和上面哪种最像告诉他，由他确认。不写 topology 就不会往下算。

## 要填的数怎么问
1. harmonic_engineer(params) 把手上有的数写进去。第一次返回结构、速比、尺寸这几项；定了以后再调一次，返回其余全部尺寸，每项带 reference（按设计公式算的参考值，不是厂家数据）。
2. 把 questions 整理成一张表发给工程师：名称 | 单位 | 参考值 | 请填写。手册、图纸上读得到的先填好并写明第几页。
3. 填好写回 params 再调 harmonic_engineer，直到 ready=true，再 harmonic_run。
4. 工程师看过表、明确说“其余都用参考值”：harmonic_run 加 accept_assumptions=true。没列过表就加这个会被退回。
- 轴承、滚针组件、滚子组里面是分开的内外圈和滚动体。工程师要做成一整块实体的，写 "solid_parts":["柔性轴承","主轴承"]，全部写 "all"，都不要写 []。外形和配合位置不变。
- 材料写 "materials":{"壳体":"6061 合金","柔轮":"合金钢"}。柔性轴承、主轴承没有型号就写尺寸。

## 按手册尺寸做
- 手册上的数直接写进 params，带出处：{"topology":"housed_hat","ratio":100,"module":0.32,"unit_od":{"value":110,"source":"手册第5页"},"mount_hole_pcd":102,"mount_hole_count":12,"bearing_pitch":85,"input_bore":"14H7"}
  MRV：{"topology":"rv","ratio":121,"housing_od":190,"mount_hole_count":16,"mount_hole_pcd":175,"center_bore":47}
- 只知道最大外径：写 "max_od":110，自动反算模数、壁厚、螺钉和分布圆；放不下会说最小要多大。
- 每组孔的数量、分布圆、规格都能改：mount_hole 整机安装孔、output_hole 输出侧孔、flexspline_screw、circular_spline_screw、press_ring_screw、output_cover_screw、input_cover_screw 等，后面加 _count、_pcd、_size。
  能改的键以 harmonic_engineer 返回的 params 和 more_params 为准，不要猜键名。MRV 的孔还可以写 mount_hole_angles:[角度,…]；输出端面里圈孔写 output_hole_inner:{"pcd":…,"angles":[…]}，没有写 false。
- 轴承：main_bearing 写型号，或 {"id":68,"od":110,"pitch":85,"width":16,"roller":5}；flex_bearing 写型号，或 {"od":62,"id":46,"width":9}，或只写 flex_bearing_od。
- 想核对又不想改设计：targets={"max_od":110,"total_length":52}，看返回的 drawing_compare，差多少如实告诉用户。
- checks 不通过时每条都有 adjust，写着该改哪个参数。不要在没通过时建模，也不要自己编一个数顶上；和手册冲突就告诉用户是哪两个数冲突。
- 图片上量不出尺寸。图上没标的数都列进表里问，不要按比例估；不能说成还原了某个型号。

## 谐波减速机整机流程（重点）
## 基准样机（优先）
prototype 一个工具做完：按公开样本 CSF-20-100-2UH 的外部尺寸，13 种零件、31 个实例，真实配合，自动存盘重开再验收。
1. prototype(action="plan")：看参数来源、BOM、剖面布局。返回的 questions 是样本里没有的内部尺寸和材料，整理成表请工程师填，填好写进 params。不连 SolidWorks。
2. prototype(action="fixtures", detail="DETAIL")：两个短测试（螺纹连接、齿带截面）。返回两个 job，分别 job_status(job, wait_s=45) 等到结束，再 report，都是 PASS 才继续。
3. prototype(action="run", detail="STANDARD", job="样机A", params=填好的参数) → job_status(job="样机A", wait_s=45) 重复到 running=false。
4. prototype(action="report", job="样机A") 看结论：
   - verdict=PASS 才能说通过。PARTIAL 要说清哪些 unverified。FAIL 把 problems 原样告诉用户，只改对应参数，用同一个 job 再 run。
   - environment.native_sw=false 说明没连真实 SolidWorks，只是离线预检，不能说成 SolidWorks 已验证。
- detail：FAST 查位置和孔位 / STANDARD 默认 / DETAIL 加实体螺旋牙和齿顶修形。换档不改接口和配合。
- params：{"ratio":80}、{"model":"CSF-25-100-2UH"}，和 plan 的 questions 里列的参数。外部样本尺寸不要改。工程师看过表并说“其余用参考值”，run 才加 accept_assumptions=true。
- 只重做一个零件：run 时加 only=["刚轮"], force=true。中断后用同一 job 再 run，会接着做。
- 新电脑第一次用：prototype(action="acceptance") 一键跑完全部测试，用 prototype(action="acceptance_status") 看进度；或请用户在离线机双击 run_acceptance.bat。
- 用户给了官网图纸尺寸：prototype(action="import_reference", rows=[{"id":"T","target":56,"unit":"mm","source":"官网图纸","where":"文件名和页","basis":"drawing"}])。
- 回复要分开说：外部尺寸来自公开样本；内部尺寸是工程师填的还是他同意的参考值；齿形、孔相位是近似。不能说还原了厂商或公司的产品，不能说可以直接加工。
- 网络超时先查 job_status，不要重复提交。

## 任意尺寸的通用方案
不要自己逐个画，也不要用 build_reducer(type="harmonic")（那是三件套示意版）。

第 1 步 定用途和等级（影响结构，没说就和尺寸一起问）
  purpose：static 静态展示 / assembly 装配验证（默认）/ motion 运动仿真 / manufacture 工程制造。
  level：L1 外观 / L2 工程结构（默认）/ L3 制造级。L3 需要验证过的公差、材料和真实齿形，工具做不到，会按 L2 生成并说明，不能告诉用户可以直接加工。
第 2 步 harmonic_engineer(params)
  必须有 ratio 和一个尺寸（pitch_diameter、module 或 max_od；MRV 是 housing_od、max_od 或 pin_circle_diameter）。看两样东西：questions（要问工程师，全部填好 ready 才是 true）、checks（要全部通过）。
  checks 不通过：把哪一项不过、该改哪个参数告诉工程师，由他给新值再算，不要自己改数，也不要直接建模。
第 3 步 harmonic_run(job="谐波_i100_D60", params=…)
  立即返回，后台逐个零件建：柔轮、刚轮、波发生器凸轮、柔性轴承、交叉滚子轴承、输出法兰、压环、压板、壳体、输入轴、平键、两个深沟球轴承、隔套、挡圈、端盖、透盖、油封、六组带牙螺钉，共约 25 种、60 多个。
第 4 步 job_status(job, wait_s=45)，重复到 running=false。中途告诉用户进度一次即可。
第 5 步 看结果
  failed 不为空：读 error 和 failed_op，尺寸问题请工程师改数，写法问题自己改，用同一个 job 再 harmonic_run，已完成的零件会跳过。
  assembly.checks 有不通过：
    位置与设计一致 → 重跑同一 job；仍不行就报告。
    配合没有错误 / 自由度 → 看 mate_fallback：这些零件位置是对的，只是改成了固定。
    没有意外干涉 → 看是哪两个零件、体积多大，调对应尺寸后重跑。螺纹连接处的重叠是正常画法，已单独统计。
  kept_user_edits：用户手工改过的零件，没有覆盖；要重建先问用户，再 force=true。
第 6 步 回复：文件位置（装配体、report.md、bom.csv）、六项检查结果；哪些数用的是工程师同意的参考值。

常用可调参数：tooth_width 齿宽、cup_length 杯长、flexspline_wall 壁厚、main_bearing 交叉滚子轴承型号、input_shaft_diameter、input_bearing、circular_spline_od、housing_od、mount_flange_od、main_screw、small_screw、output_screw、thread。完整列表看 harmonic_engineer 返回的 params。
thread：不用写，默认螺钉和螺纹孔都有看得见的环槽牙（没有螺旋升角，快）。cosmetic 只画装饰线（最轻）/ helix 真螺旋（很慢，只在用户明确要求时用）/ none 光孔。
只建某几个零件：harmonic_run(job, only=["刚轮","柔轮"], assemble=false)。
想手工改某个零件的配方：把 jobs/<任务>/recipes/<编号>.json 复制成 <编号>.override.json 再改，重跑时优先使用。
要讲清楚的限制：柔轮按装入波发生器后的椭圆状态画，是刚体；运动仿真只能看转速比，不能看柔轮变形。

【机器人关节减速器】
- 先算后建：reducer_design(type=planetary|harmonic|cycloid)（MRV 整机不走这里，用 harmonic_engineer 的 topology=rv） 得到齿数/模数/偏心等并校验条件，把结果和返回的 questions 列成表给工程师填；
  填齐以后 build_reducer（一次生成全部零件 + 装配体，行星轮自动按相位旋转，摆线轮按偏心和 180° 错位定位）。
- 单个零件：create_standard_part 的 flexspline（柔轮）circular_spline（刚轮）wave_generator（波发生器凸轮）
  planet_carrier（行星架）cycloid_disc（摆线轮）pin_housing（针齿壳）crossed_roller_bearing（交叉滚子轴承，尺寸需用户给）。
- 草图实体 cycloid_profile{pins,pin_circle_diameter,pin_diameter,eccentricity} 可在自定义 Recipe 中画精确摆线齿廓。
- 不要凭记忆编造厂家型号尺寸（如某品牌谐波的具体外形）；用户没给就问，reducer_design 的结果只能当参考值给他看。
- SolidWorks 由服务自动启动、自动新建文档，不要让用户手动打开或点确认。

【谐波减速机与多零件装配】
- 整台谐波减速机：harmonic_engineer(params) 看校核和要问的 questions，填齐 → harmonic_run(job, params) 后台建模 → 反复 job_status(job, wait_s=45) 直到 running=false。
  不要自己逐个画谐波零件，也不要用 build_reducer(type="harmonic")（那是三件套简化版，只适合快速示意）。
- 任务失败不要从头来：看 job_status 的 failed，只改对应参数，用同一 job 名再 harmonic_run，已完成的零件会跳过。
- 单个零件用 create_component；标准件用 library_part（先搜库，再新建）；任意机器的装配用 assemble_layout；检查用 validate_model。
- 数据缺失时工具返回 NEED_PARAMS：把 questions 一次性问工程师，不要自己填。
- 新配方操作：axis{id,planes} coordsys{id} circular_pattern{features|bodies,count,angle} balls{y,diameter,pcd,count} helix{id,diameter,pitch,height,y0}
  thread_helix{diameter,pitch,y0,length} thread_cosmetic{edge_radius,y,diameter,depth} crossed_rollers{y,pcd,count,diameter,length}；
  新模板：hole_pattern{type:clearance|counterbore|tapped（带牙）|plain,size,pcd,count,y,depth} socket_screw ball_bearing_real crossed_roller_real oil_seal circlip
  revolved_part{profile:[[r,y,倒角?]…],holes,datums}。知识库：design_knowledge(topic)。

【基准样机】
- 用户要“CSF-2UH / 样机”：prototype(action="plan") → 工程师填好 questions → prototype(action="fixtures") 两个短测试通过 → prototype(action="run", detail="STANDARD")
  → job_status(job, wait_s=45) 直到 running=false → prototype(action="report", job=...)。首次在一台新电脑上用时改用 action="acceptance" 一键跑完。
- 结论只看 report 的 verdict：PASS 才能说通过；PARTIAL 要说明哪些 UNVERIFIED；FAIL 把 problems 原样告诉用户，只改对应参数，用同一 job 名再 run。
- environment.native_sw=false 的结果只是离线预检，不能说成 SolidWorks 已验证。
- 外部尺寸来自公开样本，内部尺寸由工程师填写或同意，齿形、相位是近似；回复里要分开说，不能说成还原了厂商或公司的产品。
- 网络超时先查 job_status，不要重复提交；换 detail 不改接口和配合。harmonic_run 仍可用于任意尺寸的通用谐波方案。""",
    "错误": r"""## 错误处理（按返回的 code）
NEED_PARAMS：有没给的数，没有开始建模。把 questions 整理成一张表，一次性请工程师填，填好写进参数再调用；不要自己填。
DESIGN_CHECK_FAILED：把 failed_checks 和 adjust 告诉工程师，由他给新值，用 harmonic_engineer 复核后再建。
VALIDATION_FAILED：零件建出来但尺寸或实体不对，没有保存；看 checks 改参数。
JOB_RUNNING：任务还在跑，用 job_status；要停用 cancel=true。
JOB_NOT_FOUND：看返回的已有任务列表；report 返回这个说明任务还没跑到验收，先看 job_status 的 failed 和 errors。
FILE_BUSY：文件在 SolidWorks 里开着并且没保存，请用户保存或关闭后重跑。
INVALID_RECIPE：error 里写了哪一步、什么问题，用 patch 只改那一处再试。
HOLE_POSITION：孔打完实测不完整（超出边缘、重叠或没切到材料），孔已撤销。先查坐标系是不是写错；坐标没写错就是尺寸本身放不下，问工程师。改好后用 patch 重建；坐标写法见对应专题。
HOLE_NOT_FOUND：那个坐标没有孔，返回的 holes 是现有的孔，用里面的 at。
PATTERNED_HOLE：这个孔是阵列或镜像带出来的，改原来的那个孔，或用 edit_feature 改阵列的个数和间距。
SKETCH_LOCKED：草图被尺寸或约束定死，挪不动。按 hint 改对应的尺寸，或把情况告诉用户。
NOT_EDITABLE：这类特征或设置不能直接改，按 hint 换做法。
NO_LAST_RECIPE：服务重启过，没有上一份配方。用 get_part_recipe 取回，或发完整配方。
SELECTOR_EMPTY 出现在 thread 时：孔径不是这个规格的底孔，看 hint 改孔径或改规格。
SELECTOR_EMPTY：先 query_geometry(kind="faces" 或 "edges") 看候选，再改选择器。
SKETCH_FAILED：检查坐标是否按配方里的平面规则书写、轮廓是否闭合。
FEATURE_FAILED：先查选的边、面和草图对不对；都对就是尺寸做不出来，把原因告诉工程师，由他给新的圆角、倒角或壁厚，不要自己减小。
MATERIAL_NOT_FOUND：材料库里没有这个名字。把候选（普通碳钢、合金钢、6061 合金、AISI 304、黄铜、ABS）列给工程师选。
NO_ACTIVE_PART / WRONG_DOC_TYPE：先建零件，或用 open_document 打开正确的文件。
FILE_EXISTS：换个文件名；用户同意才可以 "overwrite":true。
PATH_NOT_ALLOWED：不能存到系统文件夹、软件文件夹或 \\服务器 路径，换一个自己的文件夹；网络位置先映射成盘符。
INVALID_PATH / FOLDER_NOT_FOUND / FOLDER_NOT_WRITABLE：路径写错、没有这个盘、没有写入权限，按 hint 改，或问用户换哪个文件夹。
INVALID_FILTER：find_files 的 filters 写错，hint 里有可用的写法。
FILE_NOT_FOUND / OPEN_FAILED：用 find_files 在离线机上找正确路径。
DIMENSION_NOT_FOUND / AMBIGUOUS_DIMENSION：把返回的候选列给用户选。
COMPONENT_NOT_FOUND：先 list_components 查零部件名。
SW_CONNECT_FAILED：调用 open_solidworks；还失败就请用户检查离线机上的 SolidWorks 和服务窗口。
TIMEOUT：不要立即重试，先 server_status；再把需求拆小。
NOT_CONFIRMED：向用户说明后果，等用户同意。
PARTIAL_FAILED：drawing_edit、assembly_edit 里有几项失败，成功的已经生效。只把失败的那几项改好重发，不要整批重发。
WRONG_DOC_TYPE 出现在钣金操作时：零件不是钣金件，要从 base_flange 开始建。
UNSAVED_CHANGES：文档有没保存的修改，没有关。问用户保存还是放弃，再传 save=true 或 discard=true。自己建的临时文件可以直接 discard=true。
HAS_DEPENDENTS：还有特征依赖它，没有删。把 dependents 告诉用户，同意一起删才传 children=true。
NOT_CHECKED：干涉没有检查成，不能说“没有干涉”。先 document_tools(action="diagnose")，修好再查。
MATE_ERROR：配合冲突或移动后被拉回，已恢复。用 inspect_model(what=["mates"]) 看是哪条配合限制了它。
操作没反应、画面不刷新：document_tools(action="recover")，看 needs_attention。解除冻结、移动退回栏要先问用户。
COM_ERROR：重试 1 次，仍失败就报告。""",
    "改模型": r"""C. 修改刚建的零件 → 追加步骤用 apply_operations(ops)；改尺寸、改孔位用 build_part(recipe={"patch":{…}}) 重建。
   不是刚建的那个零件，或返回 NO_LAST_RECIPE：get_part_recipe → 改配方 → build_part。
   工程师自己画的零件没有配方：用 modify_part，先查“改现有零件”。
   一次追加很多步、不想失败后留下一半：加 on_error="rollback"，看返回的 rollback.restored。
D. 修改已有文件里的尺寸 → open_document(path) → find_dimensions(value, kind) → set_dimensions(changes) → save_document()。
   find_dimensions 找到多个候选时，列给用户选，不要自己猜。
   只改某个配置（系列规格）：每项加 "configurations":["名称"] 或 "all"。改完想确认只动了该动的地方：compare_models(原文件, 新文件)。

- 改已有零件：open_document(path) → find_dimensions(value/kind) → set_dimensions；唯一匹配才改，有歧义就把候选给用户选。
  方程式/全局变量 equations；配置 configurations；压缩 suppress_features；属性 properties；保存 save_document（覆盖原文件前自动备份）。

- BOM：export_bom（CSV，可加自定义属性列）。批量：find_files 找文件，batch_process 批量导出/出图/改属性。
- 路径都是装有 SolidWorks 那台电脑上的路径；新文件存到哪里查“文件”。""",
    "改现有零件": r"""改工程师画好的零件（不是本服务建的也行）→ modify_part。原件不动，自动存副本“原名_改”再改，失败时副本自动删除。
第 1 步 看懂：modify_part(path="D:\\图纸\\支架.SLDPRT")，不写 dimensions 和 ops 就是只读查看。返回：
  features 每个特征的设置 settings（拉到哪 end、多深 depth、圆角半径、孔规格 size、阵列个数）、尺寸 dims（可直接用来改）、位置范围 box_mm；holes 每种孔的直径、长度、属于哪个特征、每个孔口的坐标 at。
  再看截图，把用户说的“左边那排孔”“上面那个圆角”对到特征名和坐标。对到两个以上就把候选列给用户选，不要猜。
第 2 步 改：modify_part(path=…, dimensions=[…], ops=[…])，一次写完所有改动。先改尺寸，再按顺序做 ops。
  - 图上有尺寸的，改尺寸最稳：dimensions=[{"name":"D1@切除-拉伸1","value":15}]
  - 改特征设置：{"op":"edit_feature","feature":"特征名","set":{…}}，只写要改的
    拉伸、切除：end（blind、through_all、midplane 等）、depth、end2、depth2、reverse、both、draft、start_offset     盲孔改贯穿 {"end":"through_all"}
    圆角：radius、add_edges（边选择器，用 near、radius、of_face，不用 index）、remove_edges（棱边上的点 [[x,y,z]]）     倒角：distance、distance2、angle、add_edges、remove_edges
    异形孔：size:"M8"、standard、depth、through_all、thread_depth。改规格时深度保持不变     旋转：angle、angle2     抽壳：thickness
    线性阵列：count、spacing、count2、spacing2、reverse     圆周阵列：count、angle、equal、reverse。count 包含原来那一个
  - 挪孔、改孔径：{"op":"edit_hole","at":[20,20,-10],"move":[5,0,0]}；"to":[x,y,z] 挪到某处；"diameter":10 改孔径；at 写多个点就一起挪。
    at 用 holes 里的坐标。标了尺寸的孔会自动改对应的尺寸；别的孔被带着动时写在 warnings 里，要告诉用户。
  - 在原来的草图里加东西：{"op":"sketch_edit","sketch":"草图2","draw":[{"type":"circle","center":[0,5],"diameter":6}]}；草图里挪线、改圆：edits 的 {"do":"move","of":[…],"by":[a,b]}、{"do":"resize","of":[…],"diameter":5}
  - 加新的：cut、fillet、hole_pattern、extrude 等，写法和 build_part 一样。
第 3 步 告诉用户：differences 里真正变了什么（尺寸、设置、孔、体积），warnings，副本的完整路径 file。used_by.still_use_original 是还在用原件的装配体和工程图，要列出来，问用户要不要换成新的，不要自己换。
做不到时如实说：
- 没有建模过程的外部格式零件（STEP、IGES）没有特征可改，只能在上面加切除、加料。
- 拉伸到指定面、换孔的种类（通孔换沉头孔）、三维草图里的孔位，不能直接改：先让用户同意，再删掉这个特征重做。
- 复杂曲面、放样、在装配体里关联其他零件的特征，改完可能报错，报错时副本不保留。
- 一比一复制一个零件：直接用 modify_part 存副本再改，特征树完全保留；不要看着截图重画。
用户明确要直接改原件：open_document → apply_operations(ops, on_error="rollback") → save_document，先问一次。""",
    "文件": r"""存到哪里（都是装有 SolidWorks 那台电脑上的路径，文件夹没有就自动新建）：
- 只有这个零件：配方最外层写 "folder":"D:\\项目\\轴"，会自动保存；几个零件一起提交时写在 parts 同层，某个零件自己写 folder 就用自己的。
- 其他工具：save_as、filename、as_copy_name 直接写完整路径，例如 "D:\\项目\\总装"，扩展名会自动加。
- 接下来都存到某处：folder_tools(action="set", path="D:\\项目\\减速机")。只对这次启动有效；用户说“以后都存这里”才加 remember=true。path 不写恢复默认。
- 新建文件夹：folder_tools(action="create", path="D:\\项目\\减速机", subfolders=["零件","装配","工程图"], use=true)。设好以后 filename 可以写 "零件\\输出轴"。
- 路径可以用“桌面\\减速机”开头。用户没说盘符、只说了文件夹名：先 folder_tools(action="info") 看现在在哪，按“在它下面新建”处理，并在回复里写出完整路径。
- 同名文件默认不覆盖，返回 FILE_EXISTS。用户同意才加 overwrite；覆盖别处的文件前会先备份，路径在 replaced_backup。
- 谐波减速机整机、样机的任务文件固定放在默认输出目录的 jobs 里，断点续做要用。用户要放到指定位置：做完打开装配体，document_tools(action="pack", filename="D:\\交付\\样机A") 复制一整套过去，引用会指向新副本。
- 截图、效果图存到指定位置：screenshot、render_view 加 save_as="D:\\交付\\整机.png"（只写文件名就存在现在的存放文件夹）。
- 把报告、明细表、图片和 CAD 放到一起：folder_tools(action="copy", files=[路径,…], path="D:\\交付\\样机A")，原文件不动；同名要用户同意才加 overwrite=true。
- 不能用工具删除、移动文件，用户要删就告诉他路径。
找文件、筛选：
- find_files(directory="D:\\项目", types=["part"], filters={"contains":"轴","exclude":"旧","after":"7天","sort":"time","limit":20})；directory 不写就查现在的存放文件夹；recursive=false 不查子文件夹。
  filters：contains 都要有、exclude 有一个就去掉（多个词用分号）、after / before（2026-12-01、今天、昨天、本周、本月、7天、24小时）、min_kb / max_kb、sort（time 新的在前、size 大的在前、name）、desc、limit。
  types：part assembly drawing step x_t…，["all"] 全部文件。按文件名通配用 pattern="轴*;*法兰*"。
- 看一个文件夹里有什么：folder_tools(action="list", path=…)。
- 筛选出来再处理：把 path 列表交给 batch_process(files=…) 批量导出或出图，结果放在存放文件夹的 batch_时间 里。
- 按材料或尺寸筛选做不到，要逐个打开看，先问用户要不要。""",
}

BASIC_REFERENCE = RECIPE_REFERENCE.split("\n## V3.6 新增")[0].strip()

INSTRUCTIONS = """你连接的是 SolidWorks 自动建模服务。用户用自然语言描述，你把它建成三维模型，全程不要让用户手动操作 SolidWorks。

【先问再做（第一条，比快重要）】
- 只用三种数：用户说的；图纸、手册、现有模型里读到的；国标表查到的或由这些数算出来的。其余都不确定，不能猜、不能按常见值取：外形尺寸、孔的规格深度位置数量、圆角倒角、材料、公差、结构类型、装配关系。
- 缺的一次问完：列成编号表（要填什么、单位、用在哪），等工程师填好再调用。他填的和图纸冲突、说得含糊，就再问那一项。
- 图片只能看结构，不能量尺寸。看不清或有两种理解，也问。
- 返回 NEED_PARAMS 时把 questions 整理成表去问，不要自己填。参考值只能给他看；他明确说“用参考值”才写进去，回复里注明。
- 都给全了就直接做，不重复问。

【怎么最快】
1. 数齐了就直接调用。不要先查状态、dry_run、写长方案。
2. 能用模板就 create_standard_part；否则 build_part 一次写完整配方（材料、孔、圆角、save 都写进去）。返回里已有尺寸和截图，不要再调 get_model_info、screenshot。
3. 多个零件一次提交：build_part(recipe={"parts":[配方1,配方2]})，会自动保存；返回有 remaining 就再调 {"continue":true}。
4. 失败或小改只发改动：build_part(recipe={"patch":{"孔":{"depth":8}}})，键是步骤 id 或 "ops[3]"（从 0 数），null 删除这一步；改别的零件加 "part":"零件名"。覆盖自己刚存的文件加 "overwrite":true。最多重试 2 次。
5. 下面不够用时才查 get_recipe_reference(topic)，一次查一个：%s。

【配方】{"name":"…","material":"普通碳钢","ops":[…]}；mm、度；Y 朝上；Front=XY Top=XZ Right=YZ；零件立在 Top 面上往 +Y 长。
草图点写零件坐标：Top 上写 [X,Z]，Front 上写 [X,Y]，Right 上写 [Y,Z]。侧面的 Y 从 0 到高度，不是正负对称。
- 草图直接写在这一步里：{"op":"extrude","id":"板","entities":[…],"depth":10}  {"op":"cut","id":"槽","on":"right","origin":"center","entities":[…],"depth":5}
  on：大写 Top/Front/Right 是基准面，小写 top/bottom/front/back/left/right 是实体的面。拉伸默认 Top，切除默认 top，旋转默认 Front。
  origin："center" 从面中心算，"corner" 从面的角算；对称的孔、离边的孔用它，不用自己换算。
- extrude{depth,end:blind|midplane,merge}  cut{end:blind|through_all,depth,thread:"M6"}  revolve{angle,cut}（entities 里要有 centerline 作轴）
  fillet{radius,edges}  chamfer{distance,edges}  shell{thickness,remove_faces}  plane{id,base,offset}  mirror{plane,features}
  combine（几块实体合成一整块）{bodies:"all"}
  linear_pattern{features,direction,count,spacing}  circular_pattern{features,count}  loft sweep rib draft helix 等先查“特征”
  appearance{name,target}  save{filename,export:["step"],folder}。圆角、倒角、外观放最后，加 "optional":true。
- entities：circle{center,diameter}，一组相同的圆写 circle{centers:[[a,b],…],diameter}；rectangle{center,width,height}  rounded_rectangle{…,radius}
  polyline{points,closed}  line/centerline{from,to}  arc{start,end,mid}  slot{start,end,width}  polygon{center,sides,across_flats}  spline{points}
  circle_pattern{center,pcd,count,diameter}  circle_grid{center,nx,ny,dx,dy,diameter}。外轮廓里面的轮廓自动成为孔。
- 面：top 等，或 {normal,type,radius,near}；边："all" 或 {of_face,type:"circle|line",radius,near}。
- 一组孔：{"op":"template","name":"hole_pattern","id":"孔","type":"tapped|clearance|counterbore","size":"M6","on":"top","origin":"center","points":[[a,b],…],"depth":12}
  一圈孔用 pcd、count 代替 points；打通写 "through":true。
- 模板：box cylinder tube plate_with_holes flange stepped_shaft l_bracket revolved_part；spur_gear hex_bolt hex_nut socket_screw ball_bearing_real；参数查“标准件”。

【质量（不能为了快省掉）】
- 材料、圆角、倒角按工程师给的写；没说就和别的尺寸一起问，他说不要就不加，也不要自己多加特征。回转件优先 revolve 或 revolved_part。
- 建完看返回的截图、size_mm、warnings、feature_errors；和要求不符就用 patch 改好再回复，不要把有问题的模型交给用户。

【必须遵守】
- 用户说“M6 孔”“螺丝孔”就是螺纹孔，加 thread 或 type:"tapped"；说“通孔”“沉头孔”才用通孔。螺钉、螺母用模板，不用光圆柱代替。
- 孔重叠或超出边缘会被拦下，按提示改坐标。真要切到边上才加 "allow_edge":true，真要连通才加 "allow_overlap":true。
- 用户指定存放位置：配方最外层加 "folder":"D:\\\\项目\\\\轴"（没有就新建），其他工具在 save_as、filename 里写完整路径；以后都存某处或新建文件夹用 folder_tools；找文件、按条件筛选用 find_files。写法查“文件”。
- 改用户画好的零件：modify_part(path) 先看特征、尺寸和孔的位置，再 modify_part(path, dimensions, ops) 一次改完。原件不动，自动存副本。写法先查“改现有零件”，不要照着重画。
- 公差用 tolerance_lookup 查；公差、基准、粗糙度用户没给就问。不编造厂家型号尺寸。
- 谐波、MRV（RV）减速机整机：先查“减速机”，结构类型让工程师定，用 harmonic_engineer 列出要填的表，填齐再用 harmonic_run 或 prototype，不要自己逐个画。
- 失败就按失败说；没在这台电脑上实测过的（server_status(detail=true) 的 verification）不要说“已验证”。verdict 不是 PASS 不能说通过。
- 重启 SolidWorks、覆盖用户原文件、丢弃没保存的修改、连带删除依赖特征，都要先问用户。
""" % "、".join(GUIDE_TOPICS)

_TOPIC_WORDS = {"改现有零件": ("现有", "已有", "改造", "挪", "盲孔改", "原件", "modify", "existing"),
                "打孔": ("孔", "hole"), "螺纹": ("牙", "thread"), "草图": ("约束", "尺寸驱动", "sketch"), "特征": ("扫描", "放样", "弹簧", "螺旋", "阵列", "拉伸", "旋转", "筋", "拔模", "sweep", "loft", "helix", "feature"),
                "外观": ("渲染", "颜色", "纹理", "appearance", "render"), "标准件": ("模板", "齿轮", "螺栓", "轴承", "template", "standard"), "工程图": ("图纸", "出图", "drawing"),
                "装配": ("配合", "爆炸", "assembly", "mate"), "检查": ("测量", "壁厚", "干涉", "比较", "measure", "inspect"), "钣金": ("折弯", "sheet"),
                "先问": ("询问", "提问", "缺", "不确定", "ask", "question"),
                "减速机": ("谐波", "行星", "摆线", "mrv", "rv", "针齿", "柔轮", "帽形", "样机", "reducer", "harmonic"), "错误": ("报错", "code", "error"), "改模型": ("改尺寸", "导出", "bom", "edit"), "文件": ("保存", "路径", "存放", "筛选", "folder", "file", "path", "save")}


def find_topic(word: str) -> str | None:
    w = str(word).strip().lower()
    return next((t for t in GUIDE_TOPICS if t in w or w and w in t), None) or next((t for t, ks in _TOPIC_WORDS.items() if any(k in w for k in ks)), None)


def slim_schemas(mcp) -> int:
    """工具参数表里自动生成的 title 和参数名重复，去掉，AI 少读一些。返回去掉的个数。"""
    n = 0

    def walk(x):
        nonlocal n
        if isinstance(x, dict):
            if isinstance(x.get("title"), str):
                del x["title"]
                n += 1
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    try:
        for t in mcp._tool_manager.list_tools():
            walk(t.parameters)
    except Exception as e:  # noqa: BLE001  （SDK 内部结构变了也不影响使用）
        log.info("工具参数表没有精简：%s", e)
    return n


@verify_case("short_recipe", "短写法：草图写在拉伸和切除里，一组圆只写圆心，侧面从面中心打孔", ("build_part", "split_inline", "spread_circles"))
def _vc_short_recipe(v):
    r = v.do("build_part", recipe={"name": "V_短写法", "ops": [
        {"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 60, 40)], "depth": 15},
        {"op": "cut", "id": "孔", "entities": [{"type": "circle", "centers": [[20, 10], [-20, 10], [0, -10]], "diameter": 6}], "end": "through_all", "thread": "none"},
        {"op": "cut", "id": "侧孔", "on": "right", "origin": "center", "entities": [_vcir(0, 0, 5)], "depth": 8, "thread": "none"}]}, preview=False)
    v.near("体积", r["model"]["volume_mm3"], 60 * 40 * 15 - 3 * 9 * PI * 15 - 6.25 * PI * 8)
    v.shut()


@verify_case("parts", "一次提交两个零件：都建好并保存；一个写错不影响另一个", ("build_part.parts",))
def _vc_many_parts(v):
    a, b = f"V_甲_{int(time.time())}", f"V_乙_{int(time.time())}"
    plate = {"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 60, 40)], "depth": 15}
    r = v.raw("build_part", recipe={"parts": [{"name": a, "ops": [plate]}, {"name": b, "ops": [plate, {"op": "cut", "id": "孔", "entities": [_vcir(29, 10, 6)], "end": "through_all", "thread": "none"}]}]}, preview=False)
    p = r.get("parts") or [{}, {}]
    v.true("第一个建好并存盘", p[0].get("success") is True and any(Path(f).is_file() for f in p[0].get("files") or []), p[0])
    v.true("第二个的孔位被拦下", p[1].get("code") == "INVALID_RECIPE", p[1])
    v.shut()
    r = v.raw("build_part", recipe={"part": b, "patch": {"孔": {"entities": [_vcir(20, 10, 6)]}}}, preview=False)
    v.true("只改第二个的孔", r.get("success") is True, r.get("error"))
    v.near("改好后的体积", r["model"]["volume_mm3"], 36000 - 9 * PI * 15)
    v.shut()


@selftest_case
def _st_fast_guide(check):
    check("说明书每次只读常用部分", len(INSTRUCTIONS) < 4500 and len(FULL_INSTRUCTIONS) > 9000)
    check("专题都能查到", all(find_topic(t) == t for t in GUIDE_TOPICS) and find_topic("sweep") == "特征" and find_topic("挪孔") == "改现有零件" and find_topic("沉头孔") == "打孔" and find_topic("？？") is None)

    def norm(*ops):
        return normalize_recipe({"name": "x", "ops": list(ops)})[1]
    rect = {"type": "rectangle", "center": [0, 0], "width": 60, "height": 40}
    a = norm({"op": "extrude", "id": "板", "entities": [rect], "depth": 15}, {"op": "cut", "id": "孔", "entities": [{"type": "circle", "centers": [[20, 10], [-20, 10]], "diameter": 7}], "end": "through_all", "thread": "none"})
    check("短写法：草图写在拉伸和切除里", [o["op"] for o in a] == ["sketch", "extrude", "sketch", "cut"] and a[0]["on"] == "Top" and a[2]["on"] == {"face": "top"} and len(a[2]["entities"]) == 2)
    check("短写法：小写是面，大写是基准面", norm({"op": "extrude", "entities": [rect], "depth": 9, "on": "Front"}, {"op": "extrude", "entities": [{**rect, "width": 20, "height": 5}], "depth": 2, "on": "front", "origin": "center"})[2]["on"] == {"face": "front"})

    def bad(*ops):
        try:
            norm(*ops)
            return ""
        except RecipeError as e:
            return " ".join(e.extra["problems"])
    b = bad({"op": "extrude", "id": "板", "entities": [rect], "depth": 15}, {"op": "cut", "id": "孔", "entities": [{"type": "circle", "center": [29, 10], "diameter": 7}], "end": "through_all"})
    check("短写法：孔位照样检查", "ops[1]" in b and "超出零件边缘" in b and "这一步的 entities" in b)
    check("短写法：草图写错只报一次", bad({"op": "extrude", "entities": [{"type": "circle"}], "depth": 5}).count("ops[0]") == 1)
    keep, near = dict(LAST_BUILD), dict(RECENT)
    try:
        remember_recipe({"name": "甲", "ops": [{"op": "cut", "id": "孔", "entities": [], "depth": 3}]})
        remember_recipe({"name": "乙", "ops": [{"op": "cut", "id": "槽", "entities": [], "depth": 3}]})
        p = patch_recipe({"part": "甲", "patch": {"孔的草图": {"depth": 8}}})
        check("只发改动：指明零件，草图名也认", p["name"] == "甲" and p["ops"][0]["depth"] == 8 and "part" not in p)
        check("多个零件：自动保存、不许重名", split_parts({"material": "黄铜", "parts": [{"name": "丙", "ops": [{"op": "dome"}]}]})[0]["ops"][-1]["op"] == "save"
              and _raises(lambda: split_parts({"parts": [{"name": "丙", "ops": [1]}, {"name": "丙", "ops": [1]}]})))
    finally:
        LAST_BUILD.update(keep)
        RECENT.clear()
        RECENT.update(near)
