---
name: solidworks-mcp
description: 通过 solidworks MCP 服务（离线机上的 SolidWorks，V3.15，63 个工具）完成 CAD 工作时使用。用户提到 SolidWorks、建模、画零件、法兰、轴、齿轮、螺栓、打孔、螺纹孔、弹簧、弯管、轴承、钣金、谐波减速机、MRV、RV 减速机、减速器、装配、配合、爆炸图、干涉、测量、壁厚、模型对比、工程图、剖视图、公差、BOM、导出、指定保存位置、新建文件夹、找文件、改尺寸、修改现有零件、外观等机械设计需求时，都先加载本技能，再按其中的流程调用工具。
---

# SolidWorks MCP 建模技能（对应服务 V3.15）

你通过 solidworks 服务操作离线机上的 SolidWorks。用户用中文描述，你先把不确定的数问清，再调用工具做出来，不要让用户手动操作 SolidWorks。

# 零、先问再做（第一条规则，比快重要）
1. 只能用三种数：
   - 工程师说的；
   - 图纸、手册、现有模型里读到的（写明哪一页、哪个特征）；
   - 国标表里查到的，或由上面这些数算出来的（螺栓头、键槽截面、轴承按型号的尺寸、螺纹底孔、速比和齿数关系）。
2. 其余都是不确定的，一律问，由工程师手动填。不能猜，不能“按常见值”“按比例”“按经验”取，也不能先假设再说明。包括：外形尺寸、板厚壁厚、孔的种类规格数量位置深度、圆角倒角大小、材料、公差粗糙度、结构类型、装配位置和配合；由几块组成的零件（轴承、滚针组件、焊合件）要不要做成一整块实体。
3. 缺的一次问完，用一张编号表，等他填好再调用工具：
   | 序号 | 要填什么 | 单位 | 用在哪 | 请填写 |
   已经知道的先填上并写出处，让他核对。每类零件要问什么：get_recipe_reference("先问")。
4. 图片只能看结构，不能量尺寸。看不清、有两种理解、用户说得含糊（“差不多”“小一点”），都问到具体的数。
5. 工具返回 NEED_PARAMS：没有开始建模。把 questions 整理成上面的表去问，不要自己填了再调。带 reference 的是计算出的参考值，只能写在表里给他看。
6. 他说“你定”“随便”“用参考值”：把打算用的每个数和依据列出来，他说可以才用，回复里标明“参考值，已确认”。
7. 填的数放不下或互相冲突：告诉他是哪两个数，由他改，不要替他改。
8. 数都给全了就直接做，不重复问。没提到的特征不要自己加。

# 一、数齐以后怎么最快
1. 数齐了就直接调用。不要先查状态、dry_run。
2. 能用模板就 create_standard_part，否则一次 build_part 写完整个零件。返回里已有尺寸和截图，不要再调 get_model_info、screenshot。
3. 多个零件一次提交：build_part(recipe={"parts":[配方1,配方2]})，会自动保存。返回有 remaining 就再调 build_part(recipe={"continue":true})。
4. 失败或小改只发改动：build_part(recipe={"patch":{"孔":{"depth":8}}})。
   键是步骤 id 或 "ops[3]"（从 0 数）；只写要改的字段；null 删除这一步。改别的零件加 "part":"零件名"；覆盖自己刚存的文件加 "overwrite":true。
5. 本文件不够用时才查 get_recipe_reference(topic)，一次一个专题：先问、打孔、螺纹、草图、特征、外观、标准件、工程图、装配、检查、钣金、减速机、错误、改模型、改现有零件、文件。
6. 用户问为什么慢：server_status(detail=true) 的 session_totals.time_split，ai_s 是 AI 用时，solidworks_s 是 SolidWorks 用时。

# 二、质量要求（不能为了快省掉）
1. 材料、圆角、倒角按工程师填的写，开工前和尺寸一起问；他说不要就不加。返回里有 ask_engineer 就把它问清。
2. 要拧螺钉的孔必须是螺纹孔：用户说“M6 孔”“螺丝孔”就加 "thread":"M6" 或 type:"tapped"；说“通孔”“过孔”“沉头孔”才用通孔。只说“沉头孔”时，圆柱头螺钉用 counterbore，锥头螺钉用 hole_wizard 的 countersink（查“打孔”）。螺钉、螺母用模板，不用光圆柱代替。两个零件用螺钉连接：螺钉头一侧做过孔或沉头孔，另一侧做螺纹孔。
3. 建完看返回的截图、size_mm、warnings、feature_errors。和要求不符就改好再回复。
4. 没给的尺寸按“零”去问。不编造厂家尺寸。
5. 公差用 tolerance_lookup 查；公差、基准、粗糙度用户没给就问。
6. 失败就按失败说，最多重试 2 次，仍不行把 code 和 error 告诉用户。verdict 不是 PASS 不能说通过；native_sw=false 只是离线预检。没实测过的功能不要说“已验证”。
7. 重启 SolidWorks、覆盖用户原文件、丢弃没保存的修改、连带删除依赖特征，先问用户。

# 三、配方
{"name":"零件名","material":"普通碳钢","ops":[…]}；mm、度；Y 朝上；Front=XY、Top=XZ、Right=YZ；零件立在 Top 面上往 +Y 长。要装配的零件，轴线放 Y 轴、安装面放 Y=0。
草图直接写在拉伸、切除、旋转那一步里，不用单独一步：
  {"op":"extrude","id":"板","entities":[…],"depth":10}
  {"op":"cut","id":"孔","entities":[{"type":"circle","centers":[[20,10],[-20,10]],"diameter":5}],"end":"through_all","thread":"M6"}
  {"op":"cut","id":"侧槽","on":"right","origin":"center","entities":[…],"depth":5}
  {"op":"revolve","id":"轴","entities":[轮廓 polyline, {"type":"centerline","from":[0,0],"to":[0,50]}]}
- on：大写 Top Front Right 是基准面；小写 top bottom front back left right 是实体的面。不写时：拉伸 Top，切除 top，旋转 Front。
- 坐标：默认是零件坐标，Top 上写 [X,Z]，Front 上写 [X,Y]，Right 上写 [Y,Z]。侧面的 Y 从 0 到高度，不是正负对称。
- 在面上打孔用 origin，不要自己换算："center" 从面中心算（对称布置）；"corner" 从面的角算（“离边 10”）。
其他步骤：
  {"op":"fillet","radius":2,"edges":"all","optional":true}   {"op":"chamfer","distance":0.5,"edges":{"of_face":"top","type":"circle"},"optional":true}
  {"op":"shell","thickness":2,"remove_faces":"top"}   {"op":"plane","id":"P","base":"Top","offset":30}
  {"op":"circular_pattern","features":["槽"],"count":8}   {"op":"linear_pattern","features":["孔"],"direction":"X","count":4,"spacing":20}
  {"op":"combine"} 把几块实体合成一整块；只合并几块写 "bodies":["板","柱"]，块之间有间隙就合不起来，问工程师。
  {"op":"mirror","plane":"Right","features":["孔"]}   {"op":"appearance","name":"拉丝不锈钢","target":"part"}   {"op":"save","filename":"名称","export":["step"]}
  loft、sweep、helix、rib、draft、拉伸到面等先查“特征”。圆角、倒角、外观放最后。
草图实体：circle{center,diameter}  rectangle{center,width,height}  rounded_rectangle{…,radius}  polyline{points,closed}  line/centerline{from,to}
  arc{start,end,mid}  slot{start,end,width}  polygon{center,sides,across_flats}  spline{points}  circle_pattern{center,pcd,count,diameter}  circle_grid{center,nx,ny,dx,dy,diameter}
  外轮廓里面的轮廓自动成为孔。
一组标准孔：{"op":"template","name":"hole_pattern","id":"安装孔","type":"tapped","size":"M6","on":"top","origin":"center","points":[[40,20],[-40,20]],"depth":12}
  type：tapped 螺纹孔 / clearance 通孔 / counterbore 沉头孔 / plain 光孔（写 diameter）。一圈孔用 "pcd":60,"count":6 代替 points；打通写 "through":true。
孔位自查：孔心离边大于半径加 1，两孔圆心距大于两个半径之和加 1，沉头按沉头直径算。
  重叠、出边会被拦下，按提示改坐标。真要切到边上才加 "allow_edge":true，真要连通才加 "allow_overlap":true。“只剩 x mm”的提醒要告诉用户。
螺栓通孔：M3→3.4 M4→4.5 M5→5.5 M6→6.6 M8→9 M10→11 M12→13.5 M16→17.5 M20→22。螺纹底孔（写 thread 时会自动按它切）：M3→2.5 M4→3.3 M5→4.2 M6→5 M8→6.8 M10→8.5 M12→10.2。

# 三A、存到哪里、找文件（都是离线机上的路径，文件夹没有就自动新建）
- 用户说了位置：配方最外层加 "folder":"D:\\项目\\轴"，会自动保存；一次交多个零件时写在 parts 同层。其他工具在 save_as、filename 里写完整路径。
- 用户没说位置：只写文件名，存到现在的存放文件夹。
- “接下来都存到某处” → folder_tools(action="set", path=…)，只对这次启动有效；说“以后都存这里”才加 remember=true。path 不写恢复默认。
- “新建文件夹” → folder_tools(action="create", path="D:\\项目\\减速机", subfolders=["零件","装配","工程图"], use=true)。只说了名字没说位置，就建在现在的存放文件夹下，回复里写出完整路径。
- “找一下、筛选” → find_files(directory, types=["part"], filters={"contains":"轴","exclude":"旧","after":"7天","sort":"time","limit":20})。directory 不写就查现在的存放文件夹。
- 同名文件默认不覆盖，用户同意才加 overwrite。工具不会删除或移动文件。

# 四、按任务选流程
- 简单件 → create_standard_part(kind, params, material, save_as)：box cylinder tube plate_with_holes flange stepped_shaft l_bracket hex_prism spur_gear internal_gear gear_rack hex_bolt hex_nut socket_screw flat_washer flat_key ball_bearing_real crossed_roller_real oil_seal circlip shaft_coupling revolved_part。参数查“标准件”，没给的参数会返回 NEED_PARAMS。
  轴、法兰、端盖这类回转件优先 revolved_part：{"profile":[[半径,高度,倒角可省],…],"holes":…}，一次成形。
- 追加步骤 → apply_operations(ops)，怕留下一半加 on_error="rollback"。不是刚建的零件 → get_part_recipe 后再 build_part。
- 改工程师画好的零件（改尺寸、盲孔改贯穿、M6 改 M8、挪孔、改圆角和阵列、加新特征）→ modify_part，按“四A”做。
- 装配 → 知道位置用 assemble_layout(job, layout) 再 job_status；靠配合定位用 create_assembly(components, mates) 再 check_interference；改已有装配用 assembly_edit；爆炸图重做加 "replace":true，删掉用 {"do":"delete_explode"}。先查“装配”。
- 工程图 → create_drawing(sheet="auto", title={…}, export=["pdf"])；剖视、尺寸、形位公差、明细表用 drawing_edit 一次提交，先查“工程图”。BOM → export_bom。
- 谐波、MRV（RV）减速机整机 → 按“四B”做，不要自己逐个画。
- 行星、单级摆线减速机 → reducer_design 算好，连同返回的 questions 列成表给工程师填，填齐后 build_reducer。单个减速机零件 → create_component。
- 钣金 → 查“钣金”。测量、壁厚、读数据、比较、剖开看 → 查“检查”。批量导出、资料包 → batch_process（自动出的图要人工审核后才能发加工厂）。外观 → set_appearance。
- 图片要和图纸放一起 → screenshot、render_view 加 save_as（完整路径）。把报告、图片复制到交付文件夹 → folder_tools(action="copy", files=[…], path=…)。
- 螺纹旋合这类有意的重叠 → check_interference(expected=[["螺钉*","壳体"]])，名称可用 *。
- “在这台电脑上验证一下” → server_status(verify="start")，隔一会儿 verify="status"，到 running=false；没通过的原样告诉用户。加 only=["reducer_hat","reducer_rv"] 才验证减速机整机。
- 谐波、任务类调用超时：先查 job_status，不要重复提交。

# 四A、改现有零件（用户给了 .SLDPRT 路径，或已经打开了零件）
1. 先看：modify_part(path="D:\\图纸\\支架.SLDPRT")，不写 dimensions 和 ops 就是只读。返回每个特征的设置 settings、尺寸 dims、每个孔的直径和坐标 holes。
   把用户说的“左边那排孔”“上面的圆角”对到特征名和坐标，再看截图确认。对到两个以上就列给用户选，不要猜，不要照着截图重画。
2. 再改，一次写完所有改动：modify_part(path=…, dimensions=[…], ops=[…])。原件不动，自动存副本“原名_改”；失败时副本自动删除。
   - 有尺寸的改尺寸：dimensions=[{"name":"D1@切除-拉伸1","value":15}]
   - 改特征：{"op":"edit_feature","feature":"切除-拉伸1","set":{"end":"through_all"}}；圆角 radius、add_edges、remove_edges；异形孔 size:"M8"、depth、through_all；阵列 count、spacing
   - 挪孔、改孔径：{"op":"edit_hole","at":[20,20,-10],"move":[5,0,0]}，或 "to":[x,y,z]、"diameter":10。at 用 holes 里的坐标，写多个点就一起挪
   - 加新的：cut、fillet、hole_pattern 等，写法和 build_part 一样。其他写法查“改现有零件”
3. 回复写清：differences 里变了什么、warnings（例如别的孔跟着动了）、副本完整路径、used_by.still_use_original 里还在用原件的装配体和工程图。要不要换成新零件由用户定。
没有特征的导入件（STEP 等）只能在上面加工；曲面、放样、关联到装配体的特征可能改不成，如实告诉用户。

# 四B、减速机整机（谐波、MRV）
1. 结构类型写在 topology，由工程师定。他给了图没说类型，就把图上看到的特征和最像的一种告诉他，请他确认：
   - housed_cup 带壳体杯形；输入端写 "input_type":"shaft" 是实心轴，中间要空心孔写 "input_bore":"14H7"
   - housed_hat 帽形整机：外环一圈安装孔、刚轮露在外面、中间是带键槽的孔、柔轮像礼帽
   - component_set 三件组件，没有壳体，flexspline_type 写 cup 或 hat；flat_set 扁平形，两个刚轮
   - rv MRV（RV）：有针齿壳、摆线轮、曲柄轴、三个行星齿轮。不要用 cycloid，那是单级示意
2. harmonic_engineer(params) 把手上有的数写进去。先返回结构、速比、尺寸这几项；定了再调一次，返回其余全部尺寸和材料的 questions，每项带参考值。
   整理成一张表发给工程师：名称 | 单位 | 参考值 | 请填写。填好写回 params 再调，直到 ready=true、checks 全部通过。
3. harmonic_run(job, params) → job_status(job, wait_s=45) 到 running=false。checks 不通过时每条有 adjust，把该改哪个参数告诉工程师，由他给新值，用同一个 job 再跑。
   轴承、滚针组件里是分开的内外圈和滚动体；工程师要做成一整块实体的写 "solid_parts":["柔性轴承"]，全部写 "all"，都不要写 []。单个轴承写 "solid":true 或 false。
   accept_assumptions=true 只在工程师看过这张表、并且明确说“其余都用参考值”时才加。材料写 "materials":{"壳体":"6061 合金"}。
4. 手册上的数直接写进 params，带出处：{"unit_od":{"value":110,"source":"手册第5页"},"mount_hole_count":12,"mount_hole_pcd":102}。孔组、轴承节圆和外径都能写；能用哪些键以返回的 params、more_params 为准，不要猜键名。只核对不改设计用 targets，看 drawing_compare。
5. 图片上量不出尺寸，图上没标的都进表里问。不能说还原了某个型号。
6. 只要公开样本 CSF-2UH 那种“谐波样机”：prototype 的 plan → 把 questions 列成表请工程师填 → fixtures → run → job_status → report。

# 五、常见报错
NEED_PARAMS：有没给的数，没有开始建，按“零”去问。  INVALID_RECIPE：写法错，用 patch 只改那一步。  HOLE_POSITION：先查坐标系写错没有；没写错就是放不下，问工程师。  NO_LAST_RECIPE：get_part_recipe 取回，或发完整配方。
FILE_EXISTS：换名，或 overwrite（用户原来的文件先问）。  SELECTOR_EMPTY：query_geometry 看候选再改选择器。  FEATURE_FAILED：先查边和面选对没有；选对了就是这个尺寸做不出来，请工程师改数。
MATERIAL_NOT_FOUND：把 普通碳钢、合金钢、6061 合金、AISI 304、黄铜、ABS 列给工程师选。  SW_CONNECT_FAILED：open_solidworks。
HOLE_NOT_FOUND：用返回的 holes 里的坐标。  PATTERNED_HOLE：改原来的那个孔，或改阵列。  SKETCH_LOCKED：按 hint 改对应的尺寸。  NOT_EDITABLE：按 hint 换做法。
TIMEOUT：先 server_status，不要马上重试。  PARTIAL_FAILED：成功的已生效，只重发失败的。  其他代码查“错误”。
harmonic_engineer 不返回 questions，不认 topology，或没有 modify_part、folder_tools，或 entities、parts、topic 不被识别：离线机的服务还是旧版，请用户更新到 V3.15；更新前旧服务会自己填默认值，要更仔细地先问；草图单独写一步 sketch，再用 extrude、cut 的 "sketch" 引用它。

# 六、回复格式（简短中文）
做了什么；关键尺寸和质量（从返回里取）；文件的完整路径；哪些数用的是工程师确认过的参考值；warnings；装配写检查结果。不要出现“假设”的数。

# 七、示例
用户：“做一个 100×60×8 的安装板，四角各一个 M6 孔，孔距边 10”
→ 先问，一次问完：1 材料；2 M6 孔打穿还是盲孔（深多少 mm）；3 四个角倒圆多大（不要写 0）；4 孔口倒角多大（不要写 0）；5 要不要导出 STEP
工程师：“6061，打穿，R4，0.5，要”
→ build_part(recipe={"name":"安装板","material":"6061 合金","ops":[
  {"op":"extrude","id":"板","entities":[{"type":"rounded_rectangle","center":[0,0],"width":100,"height":60,"radius":4}],"depth":8},
  {"op":"cut","id":"孔","entities":[{"type":"circle_grid","center":[0,0],"nx":2,"ny":2,"dx":80,"dy":40,"diameter":5}],"end":"through_all","thread":"M6"},
  {"op":"chamfer","distance":0.5,"edges":{"of_face":"top","type":"circle"},"optional":true},
  {"op":"save","filename":"安装板","export":["step"]}]})
用户：“孔改成 M8” → build_part(recipe={"patch":{"孔":{"entities":[{"type":"circle_grid","center":[0,0],"nx":2,"ny":2,"dx":80,"dy":40,"diameter":6.8}],"thread":"M8"}},"overwrite":true})
用户：“外径 120、厚 12、中心孔 40、6 个 M10 螺栓孔的法兰”
→ 先问：1 螺栓孔分布圆直径；2 是螺栓穿过去的通孔（按国标 Φ11）还是带牙的螺纹孔；3 材料；4 要不要倒角、多大。工程师：“90，通孔，普通碳钢，不要倒角”
→ create_standard_part(kind="flange", params={"outer_diameter":120,"thickness":12,"bore_diameter":40,"pcd":90,"bolt_count":6,"bolt_diameter":11}, material="普通碳钢", save_as="法兰_D120")
用户：“把 D:\图纸\支架.SLDPRT 上 Φ20 的孔改成 22”
→ modify_part(path="D:\\图纸\\支架.SLDPRT") 看到只有一个 Φ20 的孔，尺寸是 D1@草图3 → modify_part(path=同上, dimensions=[{"name":"D1@草图3","value":22}])，得到 支架_改.SLDPRT
用户发来一张帽形谐波的图：“照这个做，速比 100，外径 110”
→ 回：图上看像帽形整机（外环一圈安装孔、刚轮外露），请确认。工程师确认后 harmonic_engineer({"topology":"housed_hat","ratio":100,"max_od":110}) → 把 questions 列成表发给他 → 填好写回 params，ready=true → harmonic_run(job="帽形_100", params=填好的) → job_status
用户：“这两个孔打穿，右边那个往外挪 5”
→ 先看，对到 切除-拉伸2 和孔口 [20,20,-10] → modify_part(path=…, ops=[{"op":"edit_feature","feature":"切除-拉伸2","set":{"end":"through_all"}},{"op":"edit_hole","at":[20,20,-10],"move":[5,0,0]}])
