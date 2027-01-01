# 完整调用顺序（V3.16）

## 0. 每次开工前
1. 列出这个任务需要的全部数（get_recipe_reference("先问") 有清单）。
2. 有来源的填上来源：工程师说的、图纸或手册第几页、现有模型的哪个特征、哪个国标。
3. 没来源的列成编号表，一次发给工程师填。没填完不调用建模工具。
4. 他填好后原样写进参数。工具返回 NEED_PARAMS，说明还有漏的，再问那几项。

## 1. 第一次连接或“测试一下”
server_status() → 没连上时 open_solidworks() → 告诉用户版本和状态。不要新建零件来测试。

## 2. 公开样本的谐波样机（CSF-2UH）
1. prototype(action="plan")。看 ok 和 failed_checks；把 questions（样本里没有的内部尺寸和材料）列成表请工程师填，填好写进 params。
2. prototype(action="fixtures", detail="DETAIL")。返回两个 job，分别用 job_status(job, wait_s=45) 等到 running=false，再 prototype(action="report", job=…)。两个都 PASS 才继续。
3. prototype(action="run", detail="STANDARD", job="样机A", params=填好的参数)，再用 job_status 等到结束。工程师看过表并说“其余用参考值”，才加 accept_assumptions=true。
4. prototype(action="report", job="样机A")。
   - PASS：可以说通过。
   - PARTIAL：说清 unverified 里是哪些。
   - FAIL：把 checks 里的 problems 告诉用户，请工程师改对应的数，用同一个 job 再 run。
   - environment.native_sw=false：没有连到真实 SolidWorks，只能叫离线预检。
同一台电脑上夹具已经 PASS 过，再做别的速比时可以跳过第 2 步。

## 3. 谐波、MRV 整机，用户给了图、速比或尺寸
1. topology 由工程师定：housed_cup、housed_hat、component_set、flat_set、rv。看图觉得像哪种，说出来请他确认。
2. harmonic_engineer(params)：第一次问结构、速比、尺寸，第二次把其余尺寸和材料一次列全。列成表（名称、单位、参考值、请填写）给工程师，填好后只发新填的 params={"base":"last", 键:值}，直到 ready=true、checks 全部通过。不通过就把 adjust 里要改的参数告诉他，不要自己换一个数。
3. harmonic_run(job)，params 不用再写 → job_status 等到结束 → 看 failed 和 assembly.checks → 写法问题自己改，尺寸问题请工程师改，同名 job 再 run。
4. 交付：report.md、bom.csv 在任务文件夹里，用 folder_tools(action="copy") 复制到用户的文件夹；效果图用 render_view(save_as=完整路径)。
尺寸写法：
- 帽形：unit_od 或 max_od、mount_hole_count、mount_hole_pcd、mount_hole_size、bearing_pitch、input_bore
- MRV：housing_od 或 max_od 或 pin_circle_diameter 给一个；pins、pin_diameter、eccentricity、crank_pcd、center_bore、mount_hole_count、mount_hole_pcd、mount_hole_angles；要带中间的输入齿轮写 input_gear=true
- 轴承：main_bearing={"id":68,"od":110,"pitch":85,"width":16}，flex_bearing={"od":62,"id":46,"width":9}
- MRV 只能静态装配，不做运动

## 4. 行星或摆线减速机
reducer_design(type, …) → 把齿数、速比误差、warnings 和 questions 列成表 → 工程师填齐 → build_reducer(type, params) → check_interference() → 回复。

## 5. 任意机器
1. 列零件清单：每个零件的必备结构、定位轴线和端面、和谁配合、尺寸来源。没有来源的数一次问完，不要自己定。
2. 标准件用 library_part，回转件用 revolved_part，其余用 build_part。每个零件都保存。
3. 排坐标，assemble_layout(job, layout) → job_status。
4. 看位置、配合、自由度、干涉，有一项不过就继续修。

## 6. 改已有零件
1. modify_part(path) 只看不改 → 对上特征名、尺寸名、孔的坐标。有两个以上候选就列给用户选。
2. modify_part(path, dimensions=[…], ops=[…]) 一次改完 → 看 differences 是不是只动了该动的，看 warnings。
3. used_by.still_use_original 不为空：告诉用户哪些装配体、工程图还在用原件。用户同意后用 assembly_edit 的 replace 换成新零件，换完 check_interference。
4. 还要接着改：path 写刚得到的副本，或不写 path（用当前打开的零件）。每次都会另存一个新副本。
- 只改某个配置：dimensions 每项加 "configurations":["名称"]。
- 找不到尺寸：看 features 里的 dims；没有就改特征设置，或用 edit_hole。
用户明确说直接改原文件：open_document → apply_operations(ops, on_error="rollback") → save_document(overwrite_original=true)。

## 7. 出图和 BOM
当前文档或 source → create_drawing(sheet="auto", title={…}, export=["pdf"]) → 用户要公差时先 tolerance_lookup 再 set_tolerances → 看截图确认尺寸没有重叠。
装配体 → export_bom()。整个文件夹 → find_files → batch_process。

## 8. 后台任务
prototype、harmonic_run、assemble_layout 都是提交后立即返回。
- 只用 job_status(job, wait_s=45) 等待，中途告诉用户一次进度就够。
- 网络超时先查 job_status，不要重新提交。
- 要停：job_status(job, cancel=true)，当前这一步做完后停止。
- 中断后用同一个 job 名再运行，已完成的零件会跳过。

## 9. 工程图细节（drawing_edit）
create_drawing 出三视图 → drawing_edit(items) 一次提交全部标注 → 看 results 和 report → 只重发失败的项 → export=["pdf"]。
| do | 参数 |
|---|---|
| section | view，direction=vertical 或 horizontal [through 剖切经过的点] [line:[点,点]] [at] [label] [reverse] |
| detail | view center radius scale [at] [label]；radius 是图纸上的半径 |
| view | orientation [scale] [at] [exploded] [model] |
| dim | view type of:[点,…] [at] [expect] [prefix]；type 有 horizontal vertical aligned angle radius diameter |
| auto_dim | view [scheme] |
| note | text at，或 view attach |
| gtol | view type tol [diameter] [modifier=mmc 或 lmc] [datums] attach [at] |
| datum | view label attach [at] |
| finish | view ra 或 text，attach [at] [process] |
| center_marks / center_line | view / view of:[点,点] |
| bom / balloons | view [type=parts_only、top_level、indented] [at] / view [layout] |
| move_view | view [at] [scale:"2:1" 或 "sheet" 跟图纸比例] |
| import_annotations | [view] types:[dims_marked、dims、gtol、datums、notes、finish、threads、hole_callouts]，把零件里的标注带到图上 |
| delete、sheet_scale、sheet_format、title_block、check | 调整图面 |
| add_sheet / activate_sheet | [name] size=A3 [scale]，加完自动切过去 / name |
任何一项加 "on_sheet":"图纸2" 就画在那张图纸上。
点写 [x,y,z] 是模型坐标，自动换算到图上；写 [x,y] 是图纸坐标，原点在左下角。gtol 的 type 可以写中文名，如位置度、垂直度、圆跳动。
公差、基准、粗糙度没有依据就先问用户。

## 10. 改已有装配体（assembly_edit）
open_document(装配体) → list_components() → assembly_edit(items, save_as=…) → check_interference()。
| do | 参数 |
|---|---|
| insert | path pos [rotate] [fixed]，或 layout |
| explode | steps:[{components direction distance}]，不写为自动；distance 从外到内递减 |
| show_explode | show [name] |
| linear_pattern | components axis count spacing [id]；count 含原件 |
| circular_pattern | components axis count [angle=360] [id] |
| mirror | components plane [orientation 0 到 3] |
| replace | component path [all]；看返回的 mate_errors，有失效的配合要重加 |
| state | components，加 fixed flexible visible transparent suppressed exclude_from_bom configuration 中的几项 |
| delete | components；阵列出来的要删阵列特征 |
| move | components，translate:[x,y,z] 或 to:[x,y,z]，[rotate:{axis deg}]；固定的和被配合拉住的移不动，会报错 |
| edit_mate | mate，value（距离 mm 或角度）或 suppressed；改后出错会恢复原值 |
| delete_mate | mates:[配合名]，可用通配符 |
爆炸图放进工程图：先保存装配体，再 create_drawing，再 drawing_edit 加 {"do":"view","orientation":"iso","exploded":true}，最后 bom 和 balloons。

## 11. 钣金
build_part（base_flange → edge_flange 或 sketched_bend）→ sheet_metal(action="flatten") 看展开尺寸 → sheet_metal(action="export_dxf", include=["bend_lines"])。

## 12. 给加工厂的资料包
find_files 找到零件 → batch_process(action="package", files=[…]) → 看每件有没有 STEP 和 PDF。自动出的图没有公差，要告诉用户“必须人工审核后才能发出”。

## 13. 读数据、存 JSON、比较
inspect_model(what=[…], filename="名称")。段落读不到时在 errors 里，不要当成 0。
比较两版文件：compare_models(a, b)，identical=true 才能说没有差别。

## 14. 弯管、线缆、弹簧
弯管：build_part 里 sketch3d（折线加 radius）→ sweep 加 diameter；空心管再 sweep 一次小直径加 "cut":true。
弹簧：helix（需要时加 left、taper）→ sweep 加 diameter。

## 15. 壁厚和拔模
measure({"fan":{"center":[截面中心],"axis":"Y","count":36}})，看 thickness_mm 的 min 和 min_ray。换几个高度多量几次，只说“量过的位置”。
validate_model(expect={"draft":{"pull":"Y","min_deg":1}})：列出拔模不够的面。不检查倒扣。
