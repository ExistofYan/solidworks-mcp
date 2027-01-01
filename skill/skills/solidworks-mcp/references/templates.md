# 模板与标准件参数（V3.16）

用法有两种：create_standard_part(kind, params)，或在配方里写 {"op":"template","name":"flange", …参数}。
方括号里的参数可以不写，等号后是默认值，不写就没有这个特征。没有方括号的都要给：没给就不建，返回 NEED_PARAMS 和 questions，拿去问工程师。长度 mm。默认立在 Top 面上，高度沿 +Y，底面 Y=0，例外会写明。

## 基础零件
| 名称 | 参数 | 说明 |
|---|---|---|
| box | length(X) width(Z) height(Y) [fillet] | |
| cylinder | diameter 或 radius，height | |
| tube | outer_diameter inner_diameter height | |
| plate_with_holes | length width thickness hole_diameter，hole_margin 或 holes:[[x,z],…] [corner_radius] | 不写 holes 就是四角孔 |
| flange | outer_diameter thickness bore_diameter pcd bolt_count bolt_diameter [hub_diameter hub_height] [start_angle=0] | bolt_diameter 是通孔直径 |
| stepped_shaft | segments:[{"diameter":20,"length":30},…] [chamfer] | 沿 +X |
| l_bracket | length(X) height(Y) width(Z) thickness | |
| hex_prism | across_flats height [bore_diameter] | |
| revolved_part | profile:[[r,y] 或 [r,y,倒角],…] [holes:[孔组参数,…]] [datums:{名称:高度}] | 轴、法兰、端盖、壳体、隔套优先用它，一次成形 |
| hole_pattern | type，on（面，推荐）或 y，origin，pcd+count[+start_angle] 或 points；size 或 diameter；depth 或 through:true | 只在配方里用，见下 |

出图要带孔标注时，标准孔优先用配方步骤 hole_wizard，见 recipe.md；hole_pattern 不依赖孔库，兼容性最好。
hole_pattern 的 type：clearance 通孔、counterbore 沉头孔、tapped 螺纹孔（默认带看得见的牙），这三种写 size（如 "M4"）；plain 光孔写 diameter。
y 是孔口高度，孔朝实体内。每种都要写 depth 或 through:true。加 "axes":"名称前缀" 会给每个孔建命名基准轴。

## 齿轮、紧固件、键、轴承
| 名称 | 参数 | 说明 |
|---|---|---|
| spur_gear | module teeth face_width bore keyway chamfer [hub_diameter hub_length] [pressure_angle=20 profile_shift=0] | 没有孔写 bore:0；keyway 写 true 或 false，截面查国标；chamfer 写倒角大小，不倒写 0 |
| helical_gear | 同上，另加 helix_angle，hand:"right" 或 "left" | |
| internal_gear | module teeth face_width outer_diameter | |
| gear_rack | module length face_width height | |
| hex_bolt / hex_nut | size [length，只有螺栓] [thread] [thread_length] | 默认带环槽牙。螺栓末端 Y=0，头朝 +Y |
| flat_washer | size | 平垫圈 |
| socket_screw | size length [thread] | 带牙内六角螺钉。头下支承面 Y=0，螺杆朝 −Y |
| flat_key | shaft_diameter 或 width+height，length | |
| ball_bearing | code 或 d+D+B | 简化版 |
| ball_bearing_real | code 或 d+D+B，solid [balls] | solid:false 带沟道和钢球，solid:true 是外形一样的一整块实体 |
| crossed_roller_real | code 或 d+D+B+dp+roller，solid | solid:false 带 V 形滚道和滚子，solid:true 是外形一样的一整块实体 |
| oil_seal | shaft_diameter [outer_diameter width] | |
| circlip | shaft_diameter | |
| shaft_coupling | shaft_diameter outer_diameter length set_screw set_screw_at | 套筒式。set_screw 如 "M5"，set_screw_at 是每个紧定螺钉离左端的距离，如 [10,30] |

可用规格（不在表里的不要编，问用户要尺寸）：
- 六角螺栓、螺母、垫圈：M3 M4 M5 M6 M8 M10 M12 M14 M16 M20 M24 M30 M36
- 内六角螺钉、过孔和沉头孔：M2 M2.5 M3 M4 M5 M6 M8 M10 M12
- 螺纹孔（tapped、thread）：M1.6 到 M48，细牙写 "M10x1"
- plate_with_holes、flange 可以用 "thread":"M6" 代替孔径，做成螺纹孔
- 深沟球轴承：6000~6010、6200~6210、6300~6310
- 交叉滚子轴承：RB2008 RB2508 RB3010 RB3510 RB4010 RB4510 RB5013 RB6013 RB7013 RB8016 RB9016 RB10020 RB11020 RB12025
- 挡圈轴径：8 10 12 15 17 20 25 30 35 40
- 油封轴径：8 10 12 15 17 20 25 30，其他轴径要给外径和宽
- 平键：轴径 6~130，按 GB/T 1095 自动取截面
具体尺寸用 design_knowledge(topic="standards") 查。

## 减速机零件（行星、摆线用）
| 名称 | 参数 |
|---|---|
| planet_carrier | center_distance thickness pin_hole_diameter planets outer_diameter center_bore [pin_length] |
| cycloid_disc | pins pin_circle_diameter pin_diameter eccentricity thickness center_bore output_holes output_pcd output_pin_diameter（没有输出孔写 output_holes:0） |
| pin_housing | pins pin_circle_diameter pin_diameter thickness outer_diameter |
flexspline、circular_spline、wave_generator、crossed_roller_bearing 是旧的简化版，只为兼容保留。谐波零件改用下面的 create_component。

## create_component 的零件
| component | 必填参数 |
|---|---|
| CircularSpline 刚轮、Flexspline 柔轮、WaveGenerator 波发生器、InputShaft 输入轴、OutputFlange 输出法兰、Housing 壳体、InputCover、OutputCover、SealCover | topology；ratio 或 teeth；pitch_diameter 或 module；还有哪些影响这个零件，会一次列在 questions 里 |
| Bearing | code |
| Screw | size length |
| Key | shaft_diameter length |
| Circlip、OilSeal、Coupling | shaft_diameter |
| Shaft | profile |
| BoltPattern（加在当前零件上） | y，其余同 hole_pattern |
有没给的就不建，返回 NEED_PARAMS 和 questions。只问影响这个零件的数，带参考值。

## library_part 能取的种类
socket_screw hex_bolt hex_nut flat_washer flat_key circlip ball_bearing_real crossed_roller_real oil_seal shaft_coupling revolved_part（要加 name） spur_gear internal_gear flange

## 整件物体
toy_car{length,width,height,wheel_diameter}、mug{diameter,height,wall}、table{length,width,height,top_thickness,leg_size}。主要尺寸要给，造型细节按这些尺寸画。
