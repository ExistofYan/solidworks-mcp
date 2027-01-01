# 配方（Recipe）完整写法（V3.16）

{"name":"零件名","material":"可选","ops":[步骤, …]}，按顺序执行。长度 mm，角度 °。

## 坐标
- Y 轴朝上。Front=XY（法向 +Z），Top=XZ（法向 +Y），Right=YZ（法向 +X）。
- 草图点写模型坐标：Top 写 [X,Z]，Front 写 [X,Y]，Right 写 [Y,Z]。
- on 写基准面名、自建基准面的 id，或 {"face":面选择器}。
- 拉伸沿草图法向，"reverse":true 反向。切除默认朝材料内部。

## 步骤
| op | 写法要点 |
|---|---|
| sketch | id on entities，三个都必填 |
| extrude | sketch depth [end=blind 或 midplane] [reverse] [merge=false 得到独立实体] [id]；另有到面、双向、拔模等，见下面“终止方式” |
| cut | sketch，end：blind（要 depth）、midplane、through_all、through_all_both、up_to_next，以及下面“终止方式”；[bodies:[特征 id、实体名或序号]] 只切指定实体 |
| revolve | sketch [angle=360] [cut=true 旋转切除] [angle2 反方向] [midplane=true] [axis=基准轴 id] [thin:{thickness side:outer/inner/both}]；不写 axis 时草图里要有一条 centerline |
| fillet / chamfer | radius edges / distance [angle=45] edges，不对称：distance distance2 along（X、Y、Z，distance 沿哪个方向量） |
| shell | thickness remove_faces [outward] |
| plane | id base offset（不能为 0，可为负）；或 id base axis angle 斜基准面；base 可写 {"face":面选择器}，这时 offset 可为 0；或 id mid:[面,面] 中间面，面写基准面名或 {"face":选择器} |
| axis | id planes:["Front","Right"]，两个基准面的交线；或 face:圆柱面选择器、edge:直边选择器、points:[点,点] |
| coordsys | id |
| circular_pattern | features:[特征 id] 或 bodies:[特征 id]，count [angle=360] [axis，可写 {"face":圆柱面选择器}] [skip:[序号]，从 1 数，1 是原来的] [geometry=true 几何阵列] |
| linear_pattern | features 或 bodies，direction（X、-X、Y、Z、轴 id 或 {"edge":…}）count spacing [direction2 count2 spacing2] [skip:[序号] 或 [[列,行]]] [geometry=true] |
| hole_wizard | kind size on，points 或 pcd+count[+start_angle center]，depth 或 through_all [thread_depth] [standard=iso] |
| rib | sketch thickness [side=both] [flip] [normal_to_sketch]；草图是一条开口线 |
| draft | angle faces neutral [taper=in]；先拔模再倒圆角 |
| ref_point | id，face；或 edge+percent |
| base_flange | id sketch thickness [radius] [k_factor=0.44] [depth 开口轮廓必填] |
| edge_flange | edge length [angle=90] [radius] [position] [flip] |
| sketched_bend | sketch [angle=90] [radius] [reverse]；草图是横穿整块板的一条直线 |
| flat_pattern | [flat=true]，展开或折回 |
| sketch_edit | sketch，加 edits、relations、dims、fully_define，用于已有草图 |
| mirror | plane，features:[特征 id] 或 body:true |
| combine | 几块实体合成一整块（V3.15）。bodies:"all"（不写就是全部）或 [特征 id、实体名、序号]；how:"add"、"subtract"（要写 main，从它里面减掉 bodies）、"common"（只留重叠部分）。块之间有间隙会报错并撤销 |
| loft | profiles:[草图 id,…]，至少两个，画在不同基准面上 [guides:[草图 id]] [centerline:草图 id] [closed=true] [cut=true] |
| sketch3d | id points:[[x,y,z],…] [radius 折线圆角]，或 curve:"spline"。做弯管、线缆的路径 |
| sweep | path（草图、sketch3d 或 helix 的 id），diameter 圆截面 或 profile 草图 id [cut=true]。路径圆角不能小于截面半径 |
| dome | face height |
| helix | id diameter pitch height [y0] [left=true 左旋] [taper 锥角，正数越往上越大] ；平面螺旋写 turns 和 spiral:true，不写 height、taper；都可加 [plane="Front" 等] |
| thread | size [points 或 pcd+count] [axis] [depth] [external] [mode] [turns]。给孔或外圆做牙；不写位置就是零件上所有符合底孔直径的孔。cut 里写 "thread":"M6" 效果相同 |
| thread_helix | diameter pitch y0 length，真实螺旋牙，慢，用户明确要求才用 |
| thread_cosmetic | edge_radius y diameter depth，只画装饰螺纹线，一般用 thread 代替 |
| hole_axes | id radius，pcd+count[+start_angle] 或 points，给已有的孔建命名基准轴 |
| balls | y diameter pcd count，一圈钢球 |
| crossed_rollers | y pcd count diameter length；count 要是 4k+2，如 26、30、34 |
| template | name 加模板参数，见 templates.md |
| material | name |
| color / appearance | color target [transparency] / name target [color] [texture] |
| smooth | radius，全部边倒圆，失败自动减小 |
| render | [scene] [quality] [shadows] [ambient_occlusion] |
| save | filename [export:["step"]] [overwrite=false] |

"sketch":"last" 表示最近一个草图。任何一步加 "optional":true，失败时跳过并写进 warnings，只给圆角、倒角、外观用，主体特征不要加。
target：默认 "part"，或 {"feature":id}、{"faces":面选择器}、{"body":"last"}。

## 终止方式（extrude 和 cut 通用，V3.8）
| 写法 | 作用 |
|---|---|
| "end":"up_to_surface","to":{"face":选择器} | 到面。to 也可写 Front、Top、Right 或自建基准面 id |
| "end":"offset_from_surface","to":…,"offset":3 | 到该面之前 3 mm 停；负数越过该面 |
| "depth":20,"depth2":5 | 草图两侧不同深度，不能和 end 一起写 |
| "draft":3 [,"draft_outward":true] | 拔模角，默认朝里收 |
| "start_offset":4 | 离草图面 4 mm 开始，只能和 depth 一起用 |
做完会核对起止位置，方向不对自动换；核对不了的写进 warnings，要看截图。

## 草图实体
| type | 参数 |
|---|---|
| line / centerline | from to |
| polyline | points [closed] |
| rectangle | center width height，或 corner1 corner2 |
| rounded_rectangle | center width height radius |
| circle | center diameter（或 radius） |
| arc | start end mid，或 center start end ccw |
| ellipse | center major minor [rotation]，major、minor 是全长 |
| spline | points [closed] |
| polygon | center sides across_flats（或 circumradius）[rotation] |
| slot | start end width |
| point | at |
| text | text at [height=5] [align=left 或 center] [font] |
| circle_pattern | center pcd count diameter [start_angle] |
| circle_grid | center nx ny dx dy diameter |
| gear_profile | module teeth [pressure_angle] [profile_shift] [rotation] |
| cycloid_profile | pins pin_circle_diameter pin_diameter eccentricity |
| rack_profile | module length height |
| mirror | flip:"a" 或 "b"，about，entities |
外轮廓内部的闭合轮廓自动成为孔。
任何实体都可以加 "id"（给约束和尺寸引用）、"construction":true（构造线）。

## 草图约束、尺寸和编辑（V3.6）
写在 sketch 里，执行顺序固定为 edits、relations、dims、fully_define。以后要改尺寸才加，只要形状时不加更快。
- 引用：L1；矩形边 R[0]下 R[1]右 R[2]上 R[3]左；点 L1.start、L1.end、C.center；origin；{"point":[a,b]}；{"near":[a,b]}；{"edge":边选择器}。没写 id 的实体按顺序叫 e0、e1。
- relations：{"type","of":[引用…]}。type 有 horizontal vertical tangent parallel perpendicular coincident concentric symmetric midpoint equal fix collinear coradial merge，也可以写中文名。symmetric 的第三个引用是中心线。
- dims：{"of":[引用],"value","type":"linear","name"}。type 有 linear horizontal vertical radius diameter angle。取了 name 以后可以用 set_dimensions 改。
- edits 的 do：
  offset（of distance）　trim、extend（at）　fillet（corner:[线,线] radius）　chamfer（corner distance [distance2 或 angle]）　convert（edges 或 face）
  mirror（of about）　linear_pattern（of count:[列,行] spacing:[列距,行距]）　circular_pattern（of center count）　construction、delete（of）
- fully_define:true 自动补足剩余约束；auto_relations:true 只补看得出来的水平、竖直、相切、同心。

## 选择器
面：top bottom front back right left（最外侧的平面），或对象，几个键同时满足：
  normal("+Y")　pick(extreme、all、largest、smallest)　type(plane、cylinder、cone、sphere、torus)　radius　index　near([x,y,z])
边："all"，或对象：of_face(面选择器)　type(line、circle)　radius　parallel("X"、"Y"、"Z")　index　near。写成数组表示取并集。
不确定就先 query_geometry(kind="faces") 或 query_geometry(kind="edges")。

## 减少出错和加快速度
- 回转件用 revolved_part 或一次 revolve，台阶和倒角画进截面，不要一段一段拉伸再倒角。
- 相同的孔画在一个草图里一次切除，不要一个孔一个特征。
- 圆角、倒角放最后。
- 复杂配方先 dry_run=true，确认写法没错再建。
- 要装配的零件：轴线放 Y 轴，安装端面放 Y=0，配合用到的面加命名基准面。

## V3.10 新增
- 从面上算坐标：草图或 hole_wizard 加 "origin":"center"（面中心）或 "corner"（两个坐标都最小的角）；不写是零件坐标。
- 孔组打在任意平面：hole_pattern 写 "on":"right" 代替 "y"，可加 "origin"；一圈孔可加 "center":[a,b]。
- 放行：切除、草图、阵列、镜像、hole_wizard 加 "allow_edge":true（切到边上）或 "allow_overlap":true（孔连通）。
- 只发改动：{"patch":{"ops[3]":{"depth":8},"孔草图":{"origin":"center"},"ops[6]":null}}。

## V3.11 新增（更短的写法，建出来的模型和分开写完全一样）
- 草图直接写在 extrude、cut、revolve、rib、base_flange、sketched_bend 里：写 "entities"，可加 "on"、"origin"、"edits"。不写 on 时：拉伸画在 Top 基准面，切除画在顶面，旋转画在 Front 基准面。
- on 大写 Top Front Right 是基准面，小写 top bottom front back left right 是实体的面。
- 同样大小的圆：{"type":"circle","centers":[[20,10],[-20,10]],"diameter":5}。
- 多个零件一次提交：{"parts":[配方1,配方2]}，会自动保存；返回有 remaining 就再发 {"continue":true}。一个失败不影响其他。
- 只发改动时加 "part":"零件名" 可以改之前建过的零件；加 "overwrite":true 可以覆盖自己刚存的文件。
- 老写法（草图单独一步）照样能用。

## V3.12 新增
- 配方最外层写 "folder":"D:\\项目\\轴"：这个零件存到那里，没有就新建，不用再写 save。和 parts 同层时对全部零件有效。
- save 步骤也可以写 "folder"，filename 也可以写完整路径或 "子文件夹\\名称"。

## V3.13 新增（改已经有的特征，用在 modify_part 或 apply_operations 里）
- {"op":"edit_feature","feature":"特征名或步骤 id","set":{…}}
  拉伸、切除 end depth end2 depth2 both reverse draft start_offset；旋转 angle angle2 reverse；圆角 radius add_edges remove_edges；倒角 distance distance2 angle；抽壳 thickness；
  异形孔 size standard depth through_all thread_depth；线性阵列 count spacing count2 spacing2 reverse；圆周阵列 count angle equal reverse
- {"op":"edit_hole","at":[x,y,z] 或多个点,"move":[dx,dy,dz] 或 "to":[x,y,z],"diameter":新孔径}
- sketch_edit 加 "draw":[实体…]：在原有草图里再画；"edits" 加 {"do":"move","of":[…],"by":[a,b]}、{"do":"resize","of":[…],"diameter":5}
