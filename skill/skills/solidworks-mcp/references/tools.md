# 工具清单（V3.16，共 63 个）

长度 mm，角度 °。带 = 的是默认值，可以不写。返回里 success=false 时看 code、error、hint。

## 连接与文档
| 工具 | 说明 |
|---|---|
| server_status(detail=false, verify=null, only=null) | 看服务版本、SolidWorks 是否已连接、正在执行的任务、正在等待的对话框。detail=true 另外列出支持的操作，以及哪些功能在这台电脑上实测通过（verification），以及本次启动以来的调用次数和耗时（session_totals）。不会启动 SolidWorks。verify="start" 在这台电脑上跑功能验证，"status" 看进度，"cancel" 停止；only 写只验证哪几项 |
| open_solidworks() | 启动或连接 SolidWorks，最多等 180 秒 |
| restart_solidworks(confirm=false) | 强制重启，会丢失未保存的工作。用户同意后才传 confirm=true |
| list_documents() | 列出打开的文档和当前文档 |
| open_document(path, preview=true, read_only=false, configuration=null, lightweight=false) | 打开已有零件、装配体或工程图；也能导入 STEP、IGES、Parasolid、SAT 等 |
| close_document(title=null, save=false, discard=false) | 关闭文档，默认当前文档。只关自己打开或生成的。有没保存的修改时会拒绝，save=true 保存后关，discard=true 放弃修改 |
| save_document(as_copy_name=null, overwrite_original=false) | 默认另存副本。overwrite_original=true 写回原文件（先自动备份），要用户明确要求 |

## 建零件
| 工具 | 说明 |
|---|---|
| create_standard_part(kind, params, material=null, save_as=null, export=null, preview=true) | 模板零件，最快。kind 和参数见 templates.md。没给全返回 NEED_PARAMS |
| build_part(recipe, dry_run=false, on_error="keep", preview=true) | 新建零件并执行整份配方。recipe 也可以是 {"patch":{…}} 只发改动、{"parts":[…]} 一次建多个零件、{"continue":true} 接着建剩下的 |
| apply_operations(ops, dry_run=false, preview=true, on_error="keep") | 在当前零件上追加步骤。on_error="rollback"：有一步失败就整批撤销 |
| modify_part(path=null, dimensions=null, ops=null, save_as=null, used_by=true, preview=true) | 改现有零件，原件不动，自动存副本。不写 dimensions 和 ops 是只读查看：特征设置、尺寸、每个孔的位置。返回 differences 和还在用原件的装配体、工程图 |
| create_component(component, params, save_as=null, preview=true) | 单独建减速机里的一个零件，component 见 templates.md |
| library_part(kind=null, params=null, search=null) | 标准件库：search 搜已有的，kind+params 没有才新建 |
| hole_sizes(kind="tapped", size=null, standard="iso") | 查标准孔规格和尺寸，配合 hole_wizard 用。不连 SolidWorks 时返回内置的 M2 到 M12 |
| sheet_metal(action="flatten", filename=null, include=null, preview=true) | 钣金件：flatten 展开、fold 折回、export_dxf、export_dwg。include 可选 bend_lines、sketches |
| new_part(name=null) | 新建空白零件，一般用不到 |
| get_part_recipe() | 取回当前零件的配方，改完用 build_part 重建 |
| get_recipe_reference(topic=null) | 按专题查写法：打孔、螺纹、草图、特征、外观、标准件、工程图、装配、检查、钣金、减速机、错误、改模型、改现有零件。不写 topic 只列目录 |

## 查询与修改
| 工具 | 说明 |
|---|---|
| get_model_info() | 外形尺寸、体积、质量、特征、出错特征数 |
| query_geometry(kind="faces", selector=null, limit=60) | 列出面（faces）或边（edges），用来调选择器 |
| find_dimensions(value=null, kind=null, feature=null, name_contains=null, tolerance=0.01) | 找尺寸。kind：linear、diameter、radius、angle |
| set_dimensions(changes, preview=true) | 批量改尺寸。[{"name":"D1@凸台-拉伸1","value":15}] 或 [{"match":{"value":20,"kind":"diameter"},"value":22}]；有一条找不到或没改成就整批不改。每项可加 "configurations":["A"] 或 "all" |
| list_dimensions() / set_dimension(name, value, unit="mm") | 列尺寸全名 / 改单个尺寸 |
| equations(action="list", name=null, expression=null, index=null) | 方程式和全局变量：list、add、set、delete |
| configurations(action="list", name=null) | 配置：list、add、activate、delete（当前配置不能删） |
| suppress_features(names=null, type=null, suppress=true) | 按名称或类型压缩、解除压缩 |
| properties(action="get", values=null, configuration="", path=null) | 读写自定义属性，action="delete" 时 values 写名称数组；写完要 save_document 才存盘 |
| set_material(name, database="SOLIDWORKS Materials") | 设材料，名称要和本机材料库一致 |
| delete_feature(name, children=false) / undo(steps=1) | 删特征（有别的特征依赖它时先拒绝并列出，children=true 一起删）/ 撤销，零件、装配体、工程图都能用 |
| inspect_model(what="mass", filename=null, overwrite=false, limit=60) | 读详细数据，可存 JSON。what：features、bodies、mass（含惯量、主惯量）、settings（每个特征的设置）、holes（每个孔的位置和大小）、dimensions、sketches、equations、properties、references、components、mates、sheets、annotations、selection，或 all |
| compare_models(a, b=null) | 比较两个零件或装配体文件，只列不同的地方。b 不写就和当前文档比 |
| measure(a, b=null) | 测量，单位 mm、°。对象写 {"face":选择器}、{"edge":选择器}、{"plane":"Top"} 或 {"feature":"名称"}，装配体里加 "component"；必须只选中一个。壁厚用射线：{"ray":{"from":[x,y,z],"dir":"-Y"}}、{"rays":[…]}、{"fan":{"center":[…],"axis":"Y","count":36}} |
| document_tools(action="info", name=null, new_name=null, filename=null, value=null, preview=false) | action：info、features、diagnose、rename（name→new_name）、save_body（name=实体名或序号）、units（value=mmgs/cgs/mks/ips）、materials（name=关键字）、save_template、pack（filename=文件夹名）、activate（name=标题，切换文档）、recover（清理卡住的状态，value 可写 unfreeze 或 rollback_end，要先问用户）、body（name=实体，value=show/hide，new_name 改名）、rollback（value=end/before/after，name=特征） |
| validate_model(expect=null) | 检查当前零件或装配体，含 SolidWorks 自带的实体检查（坏面、坏边）。零件可给 {"size_mm":[X,Y,Z],"bodies":1}，拔模检查 {"draft":{"pull":"Y","min_deg":1}} |

## 保存、导出、截图
| 工具 | 说明 |
|---|---|
| save_part(filename, export=null, overwrite=false) | 存 SLDPRT，可同时导出 step、stl、iges、x_t |
| export_part(format="step", filename=null, overwrite=false, step_ap=null, stl_quality=null, configuration=null) | 导出 step、stl、iges、x_t、sat、3mf；工程图可导 pdf（全部图纸）、dwg、dxf。step_ap：203、214、242；stl_quality：coarse、fine 或 {"deviation_mm":0.02,"angle_deg":5} |
| screenshot(view="isometric", width=1024, height=768, section=null, focus=null, direction=null, save_as=null, overwrite=false) | 截图自检。focus={"feature":"id"}（或 body、component、face、box）放大看一处；direction 写 "Y" 或 [1,0.5,1]。section={"plane":"Front","offset":0,"reverse":false} 剖开看内部。save_as 写完整路径就存到那里。建模工具已经返回截图时不要再调 |

## 装配
| 工具 | 说明 |
|---|---|
| assemble_layout(job, layout, expected_contacts=null, key_distances=null) | 知道每个零件坐标时用。后台运行，用 job_status 查 |
| create_assembly(components=null, directory=null, pattern="*", recursive=false, name="装配体", mates=null, save_as=null, preview=true) | 位置靠配合决定时用 |
| add_mates(mates, preview=true) | 加配合：concentric、coincident、distance、parallel、angle、perpendicular、tangent、lock、width、symmetric、gear；同心可加 lock_rotation。报错的那条会自动撤掉；align 可写 closest、aligned、anti_aligned |
| assembly_edit(items, save_as=null, preview=true) | 改已有装配体，一次多项。do：insert、explode（重做加 replace:true）、delete_explode（写 steps 只删指定的步骤，不写全删）、show_explode、linear_pattern、circular_pattern、mirror、replace、state、delete、move、edit_mate、delete_mate。写法见 workflows.md 第 10 节 |
| list_components(top_level_only=false) | 零部件名称、路径、是否固定、是否压缩 |
| check_interference(clearance_pairs=null, expected=null) | 干涉检查。clearance_pairs=[["转子-1","壳体-1",0.5]] 查最小间隙；expected 写有意重叠的零件对，可写零件名、文件名、任务里的编号，或用 *，没对上的会列在 expected_not_used。返回 NOT_CHECKED 表示没检查成 |

## 工程图、BOM、批量
| 工具 | 说明 |
|---|---|
| create_drawing(source=null, sheet="auto", projection="first", views=null, scale=null, import_dimensions=true, frame="auto", sheet_format=null, title=null, save_as=null, export=null, preview=true) | 国标工程图。sheet：auto、A4 到 A0；views 可选 front、top、side、iso |
| drawing_edit(items, save_as=null, export=null, preview=true) | 给当前工程图加视图和标注，一次多项。写法见 workflows.md 第 9 节 |
| set_tolerances(items) | 按尺寸数值加公差：fit、symmetric 或 upper+lower |
| tolerance_lookup(size, code) | 查公差，code 如 "H7"、"g6"、"H7/g6" |
| export_bom(filename=null, top_level_only=false, columns=null) | 导出 CSV |
| find_files(directory=null, pattern="*", types=null, recursive=true, references=false, uses=null, filters=null) | 找文件、按条件筛选。不写 directory 就查现在的存放文件夹。filters 可写 contains、exclude、after、before、min_kb、max_kb、sort、desc、limit。references=true 列出每个文件引用了谁；uses=零件路径 查谁在用它 |
| folder_tools(action="info", path=null, subfolders=null, use=false, remember=false, files=null, overwrite=false) | set 指定以后存到哪里、create 新建文件夹、list 看文件夹内容、info 现在存到哪里、copy 把 files 复制到 path（原文件不动） |
| batch_process(action, files=null, directory=null, pattern="*", recursive=false, formats=null, values=null, sheet="A3", projection="first") | action：export、drawing_pdf、set_properties、package（每件一个文件夹：STEP、PDF、展开图、BOM 和校验清单），最多 500 个文件 |

## 减速机
| 工具 | 说明 |
|---|---|
| prototype(action="plan", detail="STANDARD", params=null, job=null, only=null, force=false, rows=null, repeat=1, regress=false, accept_assumptions=false) | 谐波整机基准样机。plan 返回 questions，填齐才能 run。action：plan、fixtures、run、report、acceptance、acceptance_status、reference、import_reference |
| harmonic_engineer(params, detail=false) | 谐波和 MRV（RV）的参数计算和校核。topology 选类型，max_od 按最大外径反算，图纸值带 source，targets 只对照，不连 SolidWorks。questions 是要工程师填的数，填齐 ready=true。第二次起只发新填的：params={"base":"last", 键:值}。detail=true 返回全部参数的来源、校核和零件结构 |
| harmonic_run(job, params=null, only=null, force=false, assemble=true, accept_assumptions=false, export_step=false) | 按刚才算好的参数后台建整机，params 不用再写；{"base":"last"} 用刚算的，{"base":"job"} 用任务自己的，后面可接要改的键。没填齐返回 NEED_PARAMS。accept_assumptions=true 只在工程师看过 questions 并说“其余用参考值”后传，没列过清单会被退回。材料写 params.materials，做成一整块的零件写 params.solid_parts |
| job_status(job=null, wait_s=0, cancel=false, detail=false) | 后台任务进度和结果。wait_s 最多 50；job 不写列出全部任务 |
| reducer_design(type, ratio=null, module=null, pitch_diameter=null, planets=null, sun_teeth=null, planet_teeth=null, pins=null, pin_circle_diameter=null, pin_diameter=null, eccentricity=null, max_error=0.03) | 行星、摆线、谐波的设计计算；type="rv" 会转到 harmonic_engineer |
| build_reducer(type, params=null, name=null, preview=true) | 行星、摆线整机；type="rv" 会转到 harmonic_run。谐波不要用它，那是三件套示意版 |
| design_knowledge(topic="harmonic") | 知识库：harmonic、levels、threads、standards、components |

## 外观
| 工具 | 说明 |
|---|---|
| set_appearance(name, color=null, target="part", texture=null, transparency=null, preview=true) | 质感预设，或 "auto" 按材料自动选 |
| render_view(view="isometric", width=1600, height=1200, realview=true, shadows=true, ambient_occlusion=true, quality="ultra", scene=null, perspective=null, save_as=null, overwrite=false) | 效果图。scene：studio、white、reflective、dark、factory、outdoor。save_as 写完整路径就存到那里 |
| list_appearances(query=null, limit=40) | 列预设，搜本机外观库（英文关键词） |
