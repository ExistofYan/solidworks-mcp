SolidWorks MCP 服务（V3.16 模块化版）使用说明
================================================

一、这是什么
  SolidWorks 自动建模 MCP 服务，共 183 个功能（function），由 63 个工具提供。启动命令、参数、端口和客户端配置都没有变。
  1. 零件：草图、拉伸、旋转、放样、扫描、标准孔、带牙的螺纹孔、钣金、标准件和 35 个零件模板。
  2. 孔的位置：画之前先算，重叠、超出边缘会拦下；打完再看孔壁是否完整，不完整就撤销。
  3. 装配、干涉、最小间隙、爆炸图；工程图、公差、BOM；导入导出和制造资料包。
  4. 谐波减速机整机和基准样机：harmonic_run、prototype，步骤看 V3.16_谐波样机操作说明.md。
  5. 草图可以直接写在拉伸、切除里，多个零件可以一次提交，出错或小改只发改动的那一步（patch）；server_status(detail=true) 分开列出 AI 用时和 SolidWorks 用时。
  6. 可以指定存到哪个文件夹（没有就新建）、按条件筛选文件（folder_tools、find_files）。
  7. 可以看懂和修改工程师自己画的零件：改特征设置、挪孔、加新特征，原件不动，自动存副本（modify_part）。
  8. 减速机整机能选结构：带壳体杯形、帽形、三件组件、扁平形、MRV（RV），能按手册尺寸和最大外径做。
  9. 没给的数不猜：不开始建模，先列出清单请工程师填（V3.15）。
 10. 几块实体可以合成一整块；轴承、滚针组件可以直接做成一整块（V3.15）。
 11. 发给 AI 的内容更短，减速机参数只发新填的，AI 反应更快（V3.16）。
  写法看 V3.16_功能用法.md。
  目前只通过了离线测试，请先在装有 SolidWorks 的电脑上双击 run_verify.bat（51 项）。

  可以加在启动命令后面的选项：
    --thread-style cosmetic   螺纹只画装饰线，更快      --preview-quality high   预览截图更细，稍慢
    --output-dir-only         只许存到默认位置，不能指定别的文件夹
    --full-results            返回完整的步骤记录和全部参数，AI 会变慢        --token 口令             局域网访问口令

  螺纹孔、螺钉、螺母默认带看得见的牙。牙是一圈圈的环槽，没有螺旋升角。真螺旋写 thread:"helix"，会慢很多。

  任务文件在 输出目录\jobs\<任务名>\：
    design.json 参数和来源    recipes\ 每个零件的配方    logs\ 每个零件的日志    parts\ 零件
    <任务名>.SLDASM 装配体     manifest.json 状态          report.md 报告          bom.csv 明细表
    _backup\ 被替换的旧文件。手工改过的零件不会被覆盖（除非 force=true）。
    想手工改配方：把 recipes\CS.json 复制成 CS.override.json 再改，重跑同一任务即可。

二、怎么启动
  python sw_mcp_server.py --transport stdio
  python sw_mcp_server.py --lan-test
  python sw_mcp_server.py --selftest            自测，应显示"自测结束：全部通过"（全部项）
  python sw_mcp_server.py --acceptance          现场一键验收（先关掉正在运行的服务），等同双击 run_acceptance.bat
  python sw_mcp_server.py --verify              现场验证（51 项）（先关掉正在运行的服务），等同双击 run_verify.bat
  python sw_mcp_server.py --list-modules        新增：列出加载了哪些模块文件和插件
  注意：sw_mcp_server.py 必须和 swmcp 文件夹放在同一个目录下，整个文件夹一起拷贝。
  客户端配置里写的路径不用改，只要把 sw_mcp_server.py 换成这个入口、旁边放好 swmcp 文件夹。

三、目录结构（swmcp 下按"文件夹序号 → 文件名"顺序自动加载，共用一个命名空间）
  01_core/    基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口
      10_imports.py                      标准库导入与版本号
      12_old_files.py                    检查有没有混进旧版本的文件
      20_optional_deps.py                可选依赖：COM（pywin32）与 MCP SDK
      30_constants.py                    常量：单位、SolidWorks 枚举、选择器关键字
      40_config.py                       运行配置 CFG
      50_errors.py                       错误类型与错误码
      55_folders.py                      存放文件夹：指定位置、新建、存盘前的检查
      60_math.py                         纯数学工具
      70_bmp_png.py                      BMP 转 PNG（截图用）
      80_plugin_api.py                   插件接口（6 个装饰器）
  02_appearance/    外观数据：颜色、质感预设、程序纹理
      10_colors.py                       颜色名与颜色参数
      20_presets_textures.py             质感预设、材料→外观、程序纹理、画质与场景
  03_sketch/    草图实体展开（直线/圆/齿形/摆线等）
      10_entities.py                     草图实体展开
  04_templates/    标准件与模板（基础件、齿轮/紧固件、减速机零件、整件物体）
      10_basic_and_dispatch.py           模板列表、外观默认、基础件与总分发 expand_template
      20_industrial.py                   齿轮、齿条、螺栓螺母垫圈、键、轴承
      30_reducer_parts.py                减速机零件：柔轮、刚轮、波发生器、行星架、摆线轮、针齿壳、交叉滚子轴承
      40_objects.py                      整件物体：玩具车、杯子、桌子
  05_recipe/    配方（Recipe）校验
      10_validate.py                     配方校验与模板展开
      15_short_forms.py                  短写法：草图直接写在拉伸、切除里，一组同样的圆
      20_hole_positions.py               画之前算孔位
  06_standards/    工程数据：公差配合、标准件尺寸表、渐开线齿轮
      10_tolerances.py                   ISO 286 / GB/T 1800 公差配合
      20_part_tables.py                  紧固件、键、轴承尺寸表
      30_gears.py                        渐开线齿轮几何与齿形
  07_reducers/    减速机设计计算（行星/谐波/摆线）
      10_design.py                       行星/谐波/摆线减速机设计计算
  08_drawing_layout/    工程图排版计算（国标图框、视图布局、尺寸避让）
      10_layout.py                       国标图框、标题栏、视图布局、尺寸避让
  09_sw_api/    SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）
      10_com.py                          COM 调用辅助
      20_feature_tree.py                 特征树遍历
      30_selectors.py                    几何枚举与面/边选择器
      40_xform_context.py                草图坐标变换、零件上下文
      50_swconst.py                      从本机 SolidWorks 常量库读取枚举值
  10_builder/    建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）
      10_core.py                         Builder 核心：逐步执行与计时
      20_sketch.py                       草图操作
      30_extrude_cut_revolve.py          拉伸、切除、旋转
      35_hole_guard.py                   打完孔量孔壁
      40_generic_features.py             圆角、倒角、抽壳、基准面、材料等（多签名回退）
      50_appearance.py                   颜色、外观、一键倒圆、显示设置
      60_mirror_dome_loft_sweep.py       镜像、圆顶、放样、扫描
      90_builder_class.py                组装 Builder 类
  11_session/    SolidWorks 会话（连接、文档、保存、截图、尺寸……）
      10_connect_documents.py            连接 SolidWorks、文档管理
      20_build_query.py                  建模入口、模型查询
      30_appearance_display.py           外观库、场景、显示画质
      40_material_save_screenshot.py     材料、保存导出、截图
      50_dimensions_undo_restart.py      尺寸、撤销删除、重启
      90_session_class.py                组装 SwSession 类
  12_industrial/    工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）
      10_helpers.py                      工业场景通用函数
      20_documents.py                    打开/激活任意文档
      30_edit_parts.py                   改已有零件：尺寸、方程式、配置、压缩
      40_properties.py                   自定义属性
      50_assembly.py                     装配、配合、干涉
      60_bom.py                          BOM 导出
      70_drawing.py                      工程图：国标图框、布局、尺寸避让、公差
      80_reducers.py                     零部件定位与一键减速机
      85_batch.py                        批量处理
      90_full_session_class.py           组装 SwSessionV3 类
  13_runtime/    运行时：弹窗守护、COM 工作线程
      10_dialog_guard.py                 弹窗守护
      20_worker.py                       COM 工作线程与全局会话
  14_ai_text/    给 AI 的说明书（INSTRUCTIONS / RECIPE_REFERENCE）
      10_instructions.py                 给 AI 的说明书与配方参考
  15_tools/    MCP 工具（基础 44 个，另有 19 个在 90_plugins）
      05_quick_fix.py                    只发改动、多个零件一次提交、精简返回、用时统计
      10_basic_tools.py                  基础工具：连接、建模、查询、外观、保存
      20_industrial_tools.py             工业工具：文件、装配、工程图、BOM、批量、减速机
      90_tool_list.py                    工具清单 TOOLS
  16_server/    服务：HTTP 鉴权、日志、自测、main 入口
      10_http.py                         HTTP：口令与 IP 白名单、建服务
      20_logging.py                      日志
      30_selftest.py                     自测
      40_main.py                         命令行入口 main
  90_plugins/    插件：以后新增功能放这里（或放到对应功能文件夹）
      05_performance.py                  计时、COM 调用计数、零件缓存指纹
      10_engineering_features.py         基准轴、坐标系、圆周阵列、滚动体、螺旋线、螺纹、孔组
      15_threads.py                      螺纹：螺纹孔、螺钉螺母的牙，自动攻丝
      20_part_library.py                 螺钉、轴承、油封、挡圈、回转件模板与零件库
      30_harmonic_engine.py              谐波设计引擎：知识库、参数、校核、零件配方、装配位置（纯计算）
      40_assembly_engine.py              装配引擎：精确插入、配合、位置核对、六项验证
      50_engineering_tools.py            任务流水线与 8 个新工具
      55_reference_tables.py             公开样本尺寸表（每个值带来源和依据等级）
      60_prototype_engine.py             基准样机设计：参数、零件配方、装配布局、孔组定义、BOM、剖面
      70_acceptance.py                   验收：重开回读、孔组相位、自由度、干涉、间隙、样本对照、视图
      80_prototype_tools.py              夹具、整机、反例、一键验收和 prototype 工具
      85_sketch_tools.py                 草图约束、尺寸、编辑、文字
      86_part_features.py                标准孔、筋、拔模、线性阵列、基准面、钣金
      87_drawing_tools.py                工程图视图与标注（drawing_edit）
      88_assembly_doc_tools.py           装配编辑、测量、文档工具
      89_reference_sketch_part.py        给 AI 的补充说明和自检
      90_assembly_mates.py               居中/对称/齿轮配合、改删配合、移动、最小间隙
      91_extrude_cut_ends.py             拉伸切除的终止方式、整批撤销
      92_inspect_compare.py              inspect_model、compare_models
      93_import_export_package.py        导入导出、引用查询、资料包、剖切截图、恢复
      95_verify_basic.py                 现场验证
      96_reference_modeling.py           给 AI 的补充说明
      97_path_loft_revolve.py            三维路径、扫描、放样、旋转、倒角、基准、螺旋线、自带螺纹
      98_rays_bodies_views.py            射线壁厚、拔模检查、局部截图、实体、退回栏、标注清单、用时统计
      99_verify_more.py                  更多现场验证项目和给 AI 的补充说明
      9A_verify_holes_patch.py           现场验证（孔位检查、只发改动）和给 AI 的补充说明
      9B_fast_guide.py                   给 AI 的精简说明、按专题查写法、短写法的现场验证
      9C_folder_tools.py                 folder_tools：指定存放文件夹、新建、看内容；现场验证
      9D_read_existing.py                读现有零件：每个特征的设置、每个孔的位置
      9E_edit_existing.py                改现有零件：edit_feature、edit_hole，在原有草图里加线、挪线
      9F_modify_part.py                  modify_part：存副本、修改、检查、列出差别
      9G_verify_existing.py              以上功能的现场验证和自测
      31_harmonic_types.py               谐波的帽形、组件、扁平类型，最大外径反算，参数冲突提示
      32_rv_reducer.py                   MRV（RV）减速机设计引擎：参数、校核、零件、装配位置（纯计算）
      9H_verify_v314.py                  V3.14 的现场验证和自测
      9I_ask_first.py                    没给的数先问工程师：要问哪些、清单、放行条件、现场验证和自测
      9J_solid_parts.py                  几块实体合成一整块；轴承、滚针组件画成一整块
      9K_less_reading.py                 发给 AI 的说明和返回精简；减速机参数只发新填的
      README.txt                         插件写法说明
      示例插件.py.example                    示例（改成 .py 即启用）

四、以后加功能
  1. 推荐：在 swmcp/90_plugins/ 新建一个 .py（照"示例插件.py.example"写），不用改任何原有文件。
  2. 也可以放进对应的功能文件夹，例如新工具放 15_tools/、新的工程图功能放 12_industrial/；
     文件名用两位数字开头控制顺序（如 25_xxx.py）。
  3. 写完先 --list-modules 看是否识别，再 --selftest 确认原功能没受影响。

五、停用 / 回退
  - 停用某个插件：把文件名前加下划线（如 _20_hole_wizard.py）或改扩展名，重启服务即可。
  - 某个文件出错：启动时会提示"加载模块文件失败：swmcp/xxx"，按提示停用或改回该文件。
  - 想要单文件：运行 python 合并为单文件.py，生成 sw_mcp_server_single.py（与本目录功能完全一致）。
  - 想改代码时，先自己复制一份留底。

六、打包 exe（可选）
  双击 build_exe.bat（需要 Python 3.10+ 和网络），生成 release 文件夹和 SW_MCP_release.zip。
  打包成功后，上一次的 release 会被新的替换。
  exe 会优先读取它旁边的 swmcp 文件夹，所以以后加插件直接放进 release\swmcp\90_plugins，不用重新打包。
  启动：start_local.bat（本机）、start_lan.bat（局域网）；自检：selftest.bat；现场一键验收：run_acceptance.bat；功能现场验证：run_verify.bat。
