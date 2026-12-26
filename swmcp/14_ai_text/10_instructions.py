# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【给 AI 的说明书（INSTRUCTIONS / RECIPE_REFERENCE）】给 AI 的说明书与配方参考
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Text for the AI: server instructions + full recipe reference
# --------------------------------------------------------------------------
INSTRUCTIONS = """你连接的是 SolidWorks 自动建模服务。用户只用自然语言描述想要的东西，你负责把它建成精致的三维模型，全程不要让用户手动操作 SolidWorks。

【速度规则】
1. 一句话需求尽量只调用 1 次工具：能匹配模板就用 create_standard_part；否则直接 build_part 写完整 Recipe（含 color，用户要保存时含 save）。
2. build_part / create_standard_part / apply_operations 会自动返回尺寸摘要和等轴测截图，不要再单独调用 get_model_info、screenshot。
3. 下面的速查已够用；只有用 loft/sweep/mirror/dome 等高级操作且不确定时才调用 get_recipe_reference。
4. 不要 dry_run；没给的尺寸不猜，一次列成表问工程师，填好再建。
5. 失败时按返回的 code/hint/candidates 只改出错的那一步（build_part 用 patch，见最后一节），最多重试 2 次。

【精致度规则】
1. 圆角、倒角按工程师给的数做，没给就问；外观这类步骤加 "optional": true，失败不影响整体。
2. 每个零件都要有材料（没给就问）：Recipe 顶层写 "material"（会自动配同质感外观），展示类/外观件再用 appearance 指定
   抛光金、拉丝不锈钢、镜面铬、阳极氧化等金属质感；不同部件用不同外观或颜色，需要单独上色的部件用 "merge": false 做成独立实体。
   追求“精致/高级/科幻/展示”效果时：顶层加 "smooth": 圆角半径 和 "render": {"shadows":true,"ambient_occlusion":true,"scene":"studio"}。
3. 对称物体用草图实体 mirror 只画一半，或用 mirror 操作镜像特征。
4. 曲线外形用 spline / arc / ellipse，渐变外形用 loft，回转体用 revolve，圆顶用 dome。
5. 看一眼返回的截图；明显不对就用 apply_operations 修正。

【Recipe 速查】{"name":"…","ops":[…]}；长度 mm、角度 °；Y 轴朝上；Front=XY  Top=XZ  Right=YZ；零件默认“站”在上视面上，高度沿 +Y。
草图点写模型坐标：法向沿 Z 写 [X,Y]，沿 Y 写 [X,Z]，沿 X 写 [Y,Z]。
ops：sketch{id,on:"Top"|自建plane id|{"face":"top"},entities}  extrude{sketch,depth,end:blind|midplane,reverse,merge}
  cut{sketch,end:blind|through_all|through_all_both,depth}  revolve{sketch,angle,cut}(草图含一条centerline作轴)
  fillet{radius,edges}  chamfer{distance,edges}  shell{thickness,remove_faces}  plane{id,base,offset}
  loft{profiles:[草图id…]}  sweep{profile,path}  mirror{plane,features:[id…]|body:true}  dome{face,height}
  color{color,target:"part"|{"feature":id或[id…]}|{"faces":选择器}}  material{name}  template{name,…}  save{filename,export:["step","stl"]}
  appearance{name,color?,target?,transparency?,texture?}  smooth{radius,edges?,min_radius?}  render{realview,shadows,ambient_occlusion,quality,scene,perspective}
  每步可带 id（供后续引用）和 "optional": true。顶层可写 "material" "appearance" "smooth" "render"（自动展开成对应步骤）。
entities：line/centerline{from,to}  polyline{points,closed}  rectangle{center,width,height}  rounded_rectangle{center,width,height,radius}
  circle{center,diameter}  arc{start,end,mid}  ellipse{center,major,minor,rotation}  polygon{center,sides,across_flats}
  slot{start,end,width}  spline{points,closed}  circle_pattern{center,pcd,count,diameter}  circle_grid{center,nx,ny,dx,dy,diameter}
  mirror{flip:"a"|"b",about,entities}（画一半自动对称，半边轮廓用 closed:false）
选择器：面 "top/bottom/front/back/left/right" 或 {normal,type,radius,near,pick}；边 "all" 或 {of_face,type,radius,parallel,near}。
模板（create_standard_part）：box cylinder tube plate_with_holes flange stepped_shaft l_bracket hex_prism；整件 toy_car mug table。
【螺纹（必须遵守）】要拧螺钉的孔一律做成螺纹孔，不要只画一个圆切下去；螺钉、螺栓、螺母用模板，不要用光圆柱代替。
- 用户说“M6 孔”“螺丝孔”“螺纹孔”：cut 加 "thread":"M6"（画 Φ5 底孔或 Φ6 都行，会自动按底孔做），或用 hole_wizard kind:"tapped"、hole_pattern type:"tapped"。
- 用户说“通孔”“过孔”“沉头孔”“螺栓穿过去”：才用下面的通孔直径，不加 thread。两个零件用螺钉连接时，螺钉头一侧做过孔或沉头孔，另一侧做螺纹孔。
- 紧固件：hex_bolt{size,length} hex_nut{size} socket_screw{size,length}，默认带牙。已经建好的光孔用 {"op":"thread","size":"M6"} 补牙。
- 默认画的是环槽牙（看得见，速度快，没有螺旋升角）；用户明确要真螺旋才写 thread:"helix"，会慢很多。
螺栓通孔：M3→3.4 M4→4.5 M5→5.5 M6→6.6 M8→9 M10→11 M12→13.5 M16→17.5 M20→22。
修改零件：get_part_recipe → 改配方 → build_part 重建。restart_solidworks 会丢失未保存工作，须先征得用户同意。

【外观与渲染（V3.3）】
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
  {"op":"appearance","name":"自发光","color":"红","target":{"feature":"lines"}}]}

【工业场景（V3）】
- 齿轮/标准件：create_standard_part 的 spur_gear{module,teeth,face_width,pressure_angle,profile_shift,bore,keyway,hub_diameter,hub_length}
  helical_gear{…,helix_angle}（实验性） internal_gear{module,teeth,face_width,outer_diameter} gear_rack{module,length,face_width}
  hex_bolt{size:"M12",length} hex_nut{size} flat_washer{size} flat_key{shaft_diameter,length} ball_bearing{code:"6205"}。
  草图实体 gear_profile{module,teeth,pressure_angle,profile_shift,center,rotation} 可在自定义 Recipe 里画渐开线齿形。
- 公差：tolerance_lookup(size, "H7" 或 "H7/g6") 直接查 ISO 286，不要凭记忆写偏差。
- 改已有零件：open_document(path) → find_dimensions(value/kind) → set_dimensions；唯一匹配才改，有歧义就把候选给用户选。
  方程式/全局变量 equations；配置 configurations；压缩 suppress_features；属性 properties；保存 save_document（覆盖原文件前自动备份）。
- 装配：create_assembly(components 或 directory) → add_mates（同心/重合/距离/角度…，面用选择器，也可配基准面）→ check_interference。
- 出图：create_drawing（自动选图幅与标准比例、国标图框标题栏、第一角三视图对齐+等轴测、尺寸自动避让）
  → set_tolerances（按数值加 H7/g6/±0.05）→ export_part pdf/dwg。标题栏信息用 title{name,code,designer,company}。
- BOM：export_bom（CSV，可加自定义属性列）。批量：find_files 找文件，batch_process 批量导出/出图/改属性。
- 路径都是装有 SolidWorks 那台电脑上的路径；新文件默认写到输出目录。

【机器人关节减速器（V3.1）】
- 先算后建：reducer_design(type=planetary|harmonic|cycloid) 得到齿数/模数/偏心等并校验条件，把关键结果告诉用户；
  用户说“建出来”就 build_reducer（一次生成全部零件 + 装配体，行星轮自动按相位旋转，摆线轮按偏心和 180° 错位定位）。
- 单个零件：create_standard_part 的 flexspline（柔轮）circular_spline（刚轮）wave_generator（波发生器凸轮）
  planet_carrier（行星架）cycloid_disc（摆线轮）pin_housing（针齿壳）crossed_roller_bearing（交叉滚子轴承，尺寸需用户给）。
- 草图实体 cycloid_profile{pins,pin_circle_diameter,pin_diameter,eccentricity} 可在自定义 Recipe 中画精确摆线齿廓。
- 不要凭记忆编造厂家型号尺寸（如某品牌谐波的具体外形）；用户没给就问。
- SolidWorks 由服务自动启动、自动新建文档，不要让用户手动打开或点确认。"""

RECIPE_REFERENCE = r"""
# Recipe 语法参考（长度 mm，角度 °）

Recipe = {"name": "零件名", "material": "可选材料名", "ops": [ ... ]}，ops 按顺序执行。
build_part 新建零件执行整份 Recipe；apply_operations 在当前零件上追加 ops（同语法）。

## 坐标约定
- Y 轴朝上。基准面：Front=XY(法向+Z)  Top=XZ(法向+Y)  Right=YZ(法向+X)；也接受 XY/XZ/YZ、前视/上视/右视、自建 plane 的 id。
- 草图点用模型坐标：法向主要沿 Z → [X,Y]；沿 Y → [X,Z]；沿 X → [Y,Z]。写 [x,y,z] 则投影到草图平面。
- on: "Top" 表示基准面；on: {"face": 选择器} 表示在实体平面上画（同时匹配多个时取面积最大的）。
- 拉伸沿草图法向（Top→+Y，Front→+Z，Right→+X，实体面→向外），reverse:true 反向；切除默认朝材料内部，方向不对会自动反向重试。

## 操作
- {"op":"sketch","id":"s1","on":"Top","entities":[...]}
- {"op":"extrude","sketch":"s1","depth":20,"end":"blind|midplane","reverse":false,"id":"可选"}
- {"op":"cut","sketch":"s2","end":"blind|through_all|through_all_both|midplane|up_to_next","depth":5}   螺纹孔加 "thread":"M6"
- {"op":"revolve","sketch":"s3","angle":360,"cut":false}      草图必须含一条 centerline 作轴
- {"op":"fillet","radius":2,"edges":边选择器}
- {"op":"chamfer","distance":1,"angle":45,"edges":边选择器}
- {"op":"shell","thickness":2,"remove_faces":面选择器,"outward":false}
- {"op":"plane","id":"p1","base":"Top","offset":30}           offset 可为负
- {"op":"material","name":"普通碳钢"}
- {"op":"template","name":"flange", ...模板参数}             就地展开标准件
- {"op":"save","filename":"零件名","export":["step","stl"],"overwrite":false}
"sketch":"last" 表示最近一个草图。

## 草图实体
- {"type":"line"|"centerline","from":[a,b],"to":[a,b]}
- {"type":"polyline","points":[[a,b],...],"closed":true}
- {"type":"rectangle","center":[a,b],"width":w,"height":h}  或 {"corner1":[..],"corner2":[..]}；width 沿第一个坐标轴
- {"type":"circle","center":[a,b],"diameter":d}  （或 radius）
- {"type":"arc","start":[..],"end":[..],"mid":[..]}  或 {"center":[..],"start":[..],"end":[..],"ccw":true}
- {"type":"polygon","center":[a,b],"sides":6,"across_flats":24}  （或 circumradius；rotation 度）
- {"type":"slot","start":[a,b],"end":[a,b],"width":w}            两端圆弧的直槽口（腰形槽）
- {"type":"point","at":[a,b]}
- {"type":"circle_pattern","center":[0,0],"pcd":90,"count":6,"diameter":11,"start_angle":0}
- {"type":"circle_grid","center":[0,0],"nx":3,"ny":2,"dx":20,"dy":20,"diameter":6}
一个草图里的多个闭合轮廓：外轮廓内的轮廓成为孔。

## 选择器
面：字符串 "top/bottom/front/back/right/left"（=+Y/-Y/+Z/-Z/+X/-X 方向最外侧的平面）；
    或对象（键可组合，取交集）：normal("+Y"或[x,y,z])  pick(extreme默认|all|largest|smallest)
    type(plane|cylinder|cone|sphere|torus)  radius(mm)  index(数字或数组)  near([x,y,z] mm)
边："all"；或对象：of_face(面选择器)  type(line|circle)  radius  parallel("X"/"Y"/"Z")  index  near
    也可以是选择器数组（取并集）。
不确定时先 query_geometry(kind="faces"/"edges") 看候选。

## 标准件模板（create_standard_part 的 kind / template 的 name）
- box: length(X) width(Z) height(Y) [fillet]
- cylinder: diameter(或radius) height
- tube: outer_diameter inner_diameter height
- plate_with_holes: length width thickness hole_diameter 或 thread:"M6" ，hole_margin 或 holes:[[x,z],...]， [corner_radius]
- flange: outer_diameter thickness bore_diameter pcd bolt_count bolt_diameter 或 thread:"M10" [hub_diameter hub_height] [start_angle]
- stepped_shaft: segments:[{"diameter":20,"length":30},...]（沿 +X） [chamfer]
- l_bracket: length(X) height(Y) width(Z) thickness
- hex_prism: across_flats height [bore_diameter]

## 示例 1：法兰
{"name":"法兰_D120","material":"普通碳钢","ops":[
 {"op":"sketch","id":"base","on":"Top","entities":[
   {"type":"circle","center":[0,0],"diameter":120},{"type":"circle","center":[0,0],"diameter":40}]},
 {"op":"extrude","sketch":"base","depth":12},
 {"op":"sketch","id":"bolts","on":{"face":"top"},"entities":[
   {"type":"circle_pattern","center":[0,0],"pcd":90,"count":6,"diameter":11}]},
 {"op":"cut","sketch":"bolts","end":"through_all"},
 {"op":"chamfer","distance":1,"edges":{"of_face":"top","type":"circle","radius":60}},
 {"op":"save","filename":"法兰_D120","export":["step"]}]}

## 示例 2：开口盒（抽壳）+ 顶面腰形槽
{"name":"盒子","ops":[
 {"op":"sketch","id":"b","on":"Top","entities":[{"type":"rectangle","center":[0,0],"width":80,"height":60}]},
 {"op":"extrude","sketch":"b","depth":40},
 {"op":"fillet","radius":3,"edges":{"type":"line","parallel":"Y"}},
 {"op":"shell","thickness":2,"remove_faces":"top"}]}
// 在实心盒顶面开槽： {"op":"sketch","id":"slot","on":{"face":"top"},"entities":[{"type":"slot","start":[-10,0],"end":[10,0],"width":10}]},
//                   {"op":"cut","sketch":"slot","depth":5}

## 示例 3：阶梯轴（旋转）
{"name":"轴","ops":[
 {"op":"sketch","id":"p","on":"Front","entities":[
   {"type":"polyline","points":[[0,0],[0,10],[30,10],[30,15],[80,15],[80,10],[110,10],[110,0]]},
   {"type":"centerline","from":[0,0],"to":[110,0]}]},
 {"op":"revolve","sketch":"p","angle":360},
 {"op":"chamfer","distance":1,"edges":[{"of_face":"left","type":"circle"},{"of_face":"right","type":"circle"}]}]}

## V2 新增
草图实体：
- {"type":"spline","points":[[a,b],...],"closed":false}
- {"type":"ellipse","center":[a,b],"major":40,"minor":20,"rotation":0}      major/minor 为全长
- {"type":"rounded_rectangle","center":[a,b],"width":w,"height":h,"radius":r}
- {"type":"mirror","flip":"a","about":0,"entities":[...]}   翻转第一个坐标（flip:"b" 翻转第二个），画一半得整体
操作：
- {"op":"loft","profiles":["s1","s2","s3"],"merge":true}   各轮廓画在不同的（偏移）基准面上
- {"op":"sweep","profile":"圆截面草图","path":"路径草图"}    实验性；截面所在平面应垂直于路径起点
- {"op":"mirror","plane":"Right","features":["boss1","hole1"]}  或 {"op":"mirror","plane":"Right","body":true}
- {"op":"dome","face":"top","height":5}
- {"op":"color","color":"天蓝","target":{"feature":"windows"},"transparency":0.3}
- {"op":"appearance","name":"抛光金","target":{"feature":"trim"}}   真实金属质感（见 INSTRUCTIONS 外观与渲染）
- {"op":"smooth","radius":2}   全部边倒圆，失败自动减小半径
- {"op":"render","shadows":true,"ambient_occlusion":true,"scene":"studio","quality":"ultra"}
- 拉伸/旋转加 "merge":false 得到独立实体（便于单独上色）
- 任一步加 "optional":true：失败时跳过并在 warnings 里说明
颜色名：红 大红 深红 酒红 橙 黄 浅黄 金 绿 深绿 浅绿 青 蓝 天蓝 深蓝 藏青 紫 粉 白 米 黑 灰 深灰 浅灰 银 棕 木 玻璃（英文名亦可）

## 示例 5：流线型手机（圆角矩形 + 圆角 + 屏幕上色）
{"name":"手机","ops":[
 {"op":"sketch","id":"b","on":"Front","entities":[{"type":"rounded_rectangle","center":[0,0],"width":72,"height":150,"radius":10}]},
 {"op":"extrude","id":"body","sketch":"b","end":"midplane","depth":8},
 {"op":"fillet","radius":2.5,"edges":[{"of_face":"front"},{"of_face":"back"}],"optional":true},
 {"op":"sketch","id":"s","on":{"face":"front"},"entities":[{"type":"rounded_rectangle","center":[0,0],"width":66,"height":142,"radius":7}]},
 {"op":"extrude","id":"screen","sketch":"s","depth":0.3,"merge":false},
 {"op":"color","color":"深灰","target":"part"},
 {"op":"color","color":"黑","target":{"feature":"screen"}}]}

## 示例 6：花瓶（放样）
{"name":"花瓶","ops":[
 {"op":"plane","id":"p1","base":"Top","offset":80},{"op":"plane","id":"p2","base":"Top","offset":160},
 {"op":"sketch","id":"a","on":"Top","entities":[{"type":"circle","diameter":60}]},
 {"op":"sketch","id":"b","on":"p1","entities":[{"type":"circle","diameter":110}]},
 {"op":"sketch","id":"c","on":"p2","entities":[{"type":"circle","diameter":50}]},
 {"op":"loft","id":"vase","profiles":["a","b","c"]},
 {"op":"shell","thickness":3,"remove_faces":"top"},
 {"op":"color","color":"天蓝","target":"part"}]}

## 示例 4：在侧面打孔（右侧面法向 +X，点写 [Y,Z]）
 {"op":"sketch","id":"side","on":{"face":"right"},"entities":[{"type":"circle","center":[20,0],"diameter":8}]},
 {"op":"cut","sketch":"side","depth":15}
"""
