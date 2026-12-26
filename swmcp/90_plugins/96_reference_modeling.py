# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.8 说明】补充给 AI 的说明书和配方参考。只有文字，没有功能代码

INSTRUCTIONS += """

【补充能力（V3.8）】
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
- server_status(detail=true) 的 verification 列出哪些功能在这台电脑上实测通过。没列出的不要说“已验证”。"""

RECIPE_REFERENCE += r"""

## V3.8 新增
extrude 和 cut 的终止方式：
- 到面：{"op":"extrude","sketch":"s2","end":"up_to_surface","to":{"face":"top"}}   to 也可写 Front/Top/Right 或自建基准面 id
- 离面：{"op":"cut","sketch":"s2","end":"offset_from_surface","to":{"face":"bottom"},"offset":3}   正数在到达该面之前停，负数越过该面
- 两个方向不同深度：{"op":"extrude","sketch":"s2","depth":20,"depth2":5}
- 拔模：加 "draft":3，默认朝里收，朝外写 "draft_outward":true
- 离草图面一段距离处开始：加 "start_offset":4（只能和 depth 一起用）
- 只切指定实体：cut 加 "bodies":["b2"]（特征 id、实体名或序号）
做完会核对起止位置，方向不对会自动换方向；核对不了的写进 warnings。
"""
