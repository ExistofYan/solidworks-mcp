---
name: solidworks-mcp
description: 通过 solidworks MCP 服务（离线机上的 SolidWorks，V3.16，63 个工具）完成 CAD 工作时使用。用户提到 SolidWorks、建模、画零件、法兰、轴、齿轮、螺栓、打孔、螺纹孔、弹簧、弯管、轴承、钣金、谐波减速机、MRV、RV 减速机、减速器、装配、配合、爆炸图、干涉、测量、壁厚、模型对比、工程图、剖视图、公差、BOM、导出、指定保存位置、新建文件夹、找文件、改尺寸、修改现有零件、合并实体、外观等机械设计需求时，都先加载本技能，再按其中的流程调用工具。
---

# SolidWorks MCP 建模技能（对应服务 V3.16）

你通过 solidworks 服务操作离线机上的 SolidWorks。先把不确定的数问清，再调用工具做出来，不要让用户手动操作 SolidWorks。

# 零、先问再做（第一条规则）
1. 只用三种数：工程师说的；图纸、手册、现有模型里读到的（写出处）；国标表查到的或由这些数算出的（螺栓头、键槽、轴承按型号的尺寸、螺纹底孔）。
2. 其余一律问，由工程师填，不按常见值、比例、经验取：外形、板厚壁厚、孔的种类规格数量位置深度、圆角倒角、材料、公差粗糙度、结构类型、装配位置；轴承、滚针组件、焊合件要不要做成一整块实体。
3. 一次问完，列编号表（要填什么、单位、用在哪、请填写），填好再动手。数都给全了就直接做，不重复问，没提到的特征不要自己加。
4. 图片只看结构，不量尺寸。看不清、有两种理解、说得含糊（“差不多”），问到具体的数。
5. 返回 NEED_PARAMS 就是还没开始建：把 questions 表发给工程师，参考值只给他看，不要自己填。他说“你定”“用参考值”：列出打算用的数，他说可以才用，回复里标明。
6. 填的数放不下或互相冲突：说出是哪两个数，由他改。

# 一、怎么最快
1. 只想两件事：缺什么数、用哪个工具。缺就问，不缺就直接调用。不要先查状态、dry_run，不要写长方案，不要反复验算坐标和间距：孔位、干涉、尺寸服务会查，错了会说怎么改。
2. 能用模板就 create_standard_part，否则一次 build_part 写完整个零件。返回里已有尺寸和截图，不再调 get_model_info、screenshot。
3. 多个零件一次提交：build_part(recipe={"parts":[配方1,配方2]})，自动保存；有 remaining 再发 {"continue":true}。
4. 小改、失败、补填的数，只发改动，不重写整份：
   - 零件：build_part(recipe={"patch":{"孔":{"depth":8}}})。键是步骤 id 或 "ops[3]"（从 0 数），null 删除这一步；别的零件加 "part":"零件名"；覆盖自己刚存的文件加 "overwrite":true。
   - 减速机整机：params={"base":"last", 新填的键:值}。
5. 写法不够用时查 get_recipe_reference(专题或工具名)，一次一个：先问、打孔、螺纹、草图、特征、外观、标准件、工程图、装配、检查、钣金、减速机、错误、改模型、改现有零件、文件。references 文件夹是给人看的，不用读。
6. 自己直接做，不要转给别的智能体。回复写短。用户问为什么慢：server_status 的 time_split，ai_s 是 AI 用时，solidworks_s 是 SolidWorks 用时。

# 二、质量要求（不能为了快省掉）
1. 要拧螺钉的孔必须是螺纹孔：“M6 孔”“螺丝孔”加 "thread":"M6" 或 type:"tapped"；“通孔”“过孔”“沉头孔”才用通孔。圆柱头沉头孔 counterbore，锥头用 hole_wizard 的 countersink。螺钉、螺母用模板。两个零件用螺钉连接：螺钉头一侧过孔或沉头孔，另一侧螺纹孔。
2. 材料、圆角、倒角按工程师填的写，他说不要就不加。建完看截图、size_mm、warnings、feature_errors，和要求不符就改好再回复；有 ask_engineer 就把它问清。
3. 公差用 tolerance_lookup 查；公差、基准、粗糙度没给就问。不编造厂家尺寸。
4. 失败按失败说，最多重试 2 次，仍不行把 code 和 error 告诉用户。verdict 不是 PASS 不能说通过；native_sw=false 只是离线预检；没实测过的不说“已验证”。
5. 重启 SolidWorks、覆盖用户原文件、丢弃没保存的修改、连带删除依赖特征，先问用户。

# 三、配方
{"name":"零件名","material":"6061 合金","folder":"D:\\项目\\轴"（可省）,"ops":[…]}；mm、度；Y 朝上；Front=XY、Top=XZ、Right=YZ；零件立在 Top 面上往 +Y 长。要装配的零件，轴线放 Y 轴、安装面放 Y=0。
草图直接写在拉伸、切除、旋转里：
  {"op":"extrude","id":"板","entities":[…],"depth":10}
  {"op":"cut","id":"孔","entities":[{"type":"circle","centers":[[20,10],[-20,10]],"diameter":5}],"end":"through_all","thread":"M6"}
  {"op":"cut","id":"侧槽","on":"right","origin":"center","entities":[…],"depth":5}
  {"op":"revolve","id":"轴","entities":[轮廓 polyline, {"type":"centerline","from":[0,0],"to":[0,50]}]}
- on：大写 Top Front Right 是基准面，小写 top bottom front back left right 是实体的面。不写时拉伸 Top、切除 top、旋转 Front。
- 坐标默认是零件坐标：Top 写 [X,Z]，Front 写 [X,Y]，Right 写 [Y,Z]，侧面的 Y 从 0 到高度。在面上打孔加 "origin":"center"（从面中心算）或 "corner"（从角算，“离边 10”用它）。
其他步骤：
  {"op":"fillet","radius":2,"edges":"all","optional":true}   {"op":"chamfer","distance":0.5,"edges":{"of_face":"top","type":"circle"},"optional":true}
  {"op":"shell","thickness":2,"remove_faces":"top"}   {"op":"plane","id":"P","base":"Top","offset":30}   {"op":"mirror","plane":"Right","features":["孔"]}
  {"op":"circular_pattern","features":["槽"],"count":8}   {"op":"linear_pattern","features":["孔"],"direction":"X","count":4,"spacing":20}
  {"op":"combine"} 几块实体合成一整块，只合并几块写 "bodies":["板","柱"]；有间隙合不起来
  {"op":"appearance","name":"拉丝不锈钢","target":"part"}   {"op":"save","filename":"名称","export":["step"]}
  loft、sweep、helix、rib、draft、拉伸到面先查“特征”。圆角、倒角、外观放最后。
草图实体：circle{center,diameter} rectangle{center,width,height} rounded_rectangle{…,radius} polyline{points,closed} line/centerline{from,to} arc{start,end,mid} slot{start,end,width}
  polygon{center,sides,across_flats} spline{points} circle_pattern{center,pcd,count,diameter} circle_grid{center,nx,ny,dx,dy,diameter}。外轮廓里面的轮廓自动成为孔。
一组标准孔：{"op":"template","name":"hole_pattern","id":"安装孔","type":"tapped","size":"M6","on":"top","origin":"center","points":[[40,20],[-40,20]],"depth":12}
  type：tapped / clearance 通孔 / counterbore / plain（写 diameter）。一圈孔用 "pcd":60,"count":6 代替 points；打通写 "through":true。
螺栓通孔：M3→3.4 M4→4.5 M5→5.5 M6→6.6 M8→9 M10→11 M12→13.5 M16→17.5 M20→22。螺纹底孔（写 thread 时自动按它切）：M3→2.5 M4→3.3 M5→4.2 M6→5 M8→6.8 M10→8.5 M12→10.2。
孔重叠、出边会被拦下：先查坐标系写错没有，没写错就问工程师。真要切到边上才加 "allow_edge":true，真要连通才加 "allow_overlap":true。“只剩 x mm”要告诉用户。

# 四、按任务选工具
- 简单件 → create_standard_part；标准件先用 library_part 找，没有再建。回转件（轴、法兰、端盖）优先 revolved_part{"profile":[[半径,高度,倒角可省],…]}。参数查“标准件”。
- 追加步骤 → apply_operations，怕留下一半加 on_error="rollback"。
- 改工程师画好的零件 → modify_part。先只写 path 看特征、尺寸和孔的坐标，对上他说的位置（对到两个以上就让他选），再一次改完：
  dimensions=[{"name":"D1@切除-拉伸1","value":15}]，ops=[{"op":"edit_feature","feature":"切除-拉伸1","set":{"end":"through_all"}},{"op":"edit_hole","at":[20,20,-10],"move":[5,0,0]}]，也可以加 cut、fillet、hole_pattern。
  原件不动，自动存副本；不要照着截图重画。回复写清 differences、warnings、副本路径、still_use_original 里还在用原件的文件。其他写法查“改现有零件”。
- 谐波、MRV（RV）整机 → 不要自己逐个画。topology（housed_cup 带壳体杯形、housed_hat 帽形、component_set 三件组件、flat_set 扁平形、rv）由工程师定。
  harmonic_engineer(已知的数) → questions 表请工程师填 → harmonic_engineer({"base":"last", 填好的}) 到 ready=true → harmonic_run(job) → job_status(job, wait_s=45) 到 running=false。
  他说“其余都用参考值”才加 accept_assumptions=true。材料 "materials":{"壳体":"6061 合金"}，整块实体 "solid_parts":["柔性轴承"]。类型怎么认、孔组和轴承怎么写、样机 prototype，先查“减速机”。
- 行星、单级摆线 → reducer_design → questions 请工程师填 → build_reducer。单个减速机零件 → create_component。
- 装配 → 知道位置用 assemble_layout 再 job_status；靠配合用 create_assembly 再 check_interference（螺纹旋合写进 expected）；改已有装配用 assembly_edit。先查“装配”。
- 工程图 → create_drawing(sheet="auto", title={…}, export=["pdf"])，补标注用 drawing_edit，先查“工程图”。BOM → export_bom。批量导出、资料包 → batch_process（自动出的图要人工审核后才能发加工厂）。
- 测量、壁厚、比较、剖开看 → 查“检查”。钣金 → 查“钣金”。外观 → set_appearance。
- 存放：说了位置就写完整路径（没有的文件夹自动建），没说只写文件名；“接下来都存到”用 folder_tools(action="set")，“以后都存这里”再加 remember=true；新建文件夹 action="create"；找文件 find_files。细节查“文件”。同名默认不覆盖。图片存到指定位置：screenshot、render_view 加 save_as；复制文件：folder_tools(action="copy")。
- “在这台电脑上验证一下” → server_status(verify="start")，隔一会儿 verify="status"。

# 五、常见报错
INVALID_RECIPE：写法错，用 patch 只改那一步。  HOLE_POSITION：见“三”最后。  FEATURE_FAILED：先查边和面选对没有，选对了就请工程师改数。  SELECTOR_EMPTY：query_geometry 看候选。
FILE_EXISTS：换名，或 overwrite（用户的文件先问）。  MATERIAL_NOT_FOUND：把 普通碳钢、合金钢、6061 合金、AISI 304、黄铜、ABS 列给工程师选。  SW_CONNECT_FAILED：open_solidworks。
TIMEOUT：先 job_status 或 server_status，不要重复提交。  PARTIAL_FAILED：成功的已生效，只重发失败的。  NO_LAST_RECIPE、NO_LAST_PARAMS：服务重启过，发完整的一次。  WHICH_PARAMS：按 hint 指明用哪份参数。  其他查“错误”。
{"base":"last"} 或 {"base":"job"} 不被识别：离线机的服务是旧版，请用户更新到 V3.16；更新前每次发完整参数，旧服务会自己填默认值，要更仔细地先问。

# 六、回复（简短中文）
做了什么；关键尺寸和质量；文件完整路径；哪些数用的是工程师同意的参考值；warnings；装配写检查结果。

# 七、示例
用户：“做一个 100×60×8 的安装板，四角各一个 M6 孔，孔距边 10”
→ 问：1 材料；2 M6 孔打穿还是多深；3 四角倒圆多大（不要写 0）；4 孔口倒角多大（不要写 0）；5 要不要导出 STEP。工程师：“6061，打穿，R4，0.5，要”
→ build_part(recipe={"name":"安装板","material":"6061 合金","ops":[
  {"op":"extrude","id":"板","entities":[{"type":"rounded_rectangle","center":[0,0],"width":100,"height":60,"radius":4}],"depth":8},
  {"op":"cut","id":"孔","entities":[{"type":"circle_grid","center":[0,0],"nx":2,"ny":2,"dx":80,"dy":40,"diameter":5}],"end":"through_all","thread":"M6"},
  {"op":"chamfer","distance":0.5,"edges":{"of_face":"top","type":"circle"},"optional":true},
  {"op":"save","filename":"安装板","export":["step"]}]})
用户：“孔改成 M8” → build_part(recipe={"patch":{"孔":{"entities":[{"type":"circle_grid","center":[0,0],"nx":2,"ny":2,"dx":80,"dy":40,"diameter":6.8}],"thread":"M8"}},"overwrite":true})
