# 可以直接改的例子（V3.16）

例子里的数是示范写法，不是默认值。做自己的零件时，每个数都要有来源，没有就先问。

## 端盖：回转体加沉头孔
```json
{"name":"端盖","material":"6061 合金","ops":[
 {"op":"template","name":"revolved_part","profile":[[15,0,0.5],[27.95,0,0.5],[27.95,4],[40,4,0.5],[40,12,1],[15,12,0.5]],
  "holes":[{"type":"counterbore","size":"M5","y":12,"pcd":68,"count":6,"through":true}],
  "datums":{"安装面":4}},
 {"op":"axis","id":"主轴线","planes":["Front","Right"]},
 {"op":"save","filename":"端盖","export":["step"]}]}
```

## 阶梯轴：带键槽
```json
{"name":"输出轴","material":"合金钢","ops":[
 {"op":"template","name":"revolved_part","profile":[[0,0],[10,0,1],[10,25],[12.5,25],[12.5,60],[10,60],[10,80,1],[0,80]],
  "datums":{"轴承定位轴肩":25}},
 {"op":"plane","id":"键槽面","base":"Front","offset":12.5},
 {"op":"sketch","id":"k","on":"键槽面","entities":[{"type":"slot","start":[0,34],"end":[0,51],"width":8}]},
 {"op":"cut","sketch":"k","depth":4}]}
```
Φ25 轴的键槽宽 8、深 4，取自 GB/T 1095。

## 散热圆盘：圆周阵列
```json
{"name":"散热盘","material":"6061 合金","ops":[
 {"op":"sketch","id":"d","on":"Top","entities":[{"type":"circle","center":[0,0],"diameter":100},{"type":"circle","center":[0,0],"diameter":20}]},
 {"op":"extrude","sketch":"d","depth":10},
 {"op":"sketch","id":"s","on":{"face":"top"},"entities":[{"type":"slot","start":[22,0],"end":[42,0],"width":4}]},
 {"op":"cut","id":"槽1","sketch":"s","depth":6},
 {"op":"circular_pattern","features":["槽1"],"count":12,"angle":360}]}
```

## 方盒：抽壳加侧面孔
```json
{"name":"接线盒","material":"ABS","ops":[
 {"op":"sketch","id":"b","on":"Top","entities":[{"type":"rounded_rectangle","center":[0,0],"width":80,"height":60,"radius":4}]},
 {"op":"extrude","sketch":"b","depth":40},
 {"op":"shell","thickness":2,"remove_faces":"top"},
 {"op":"sketch","id":"h","on":{"face":"right"},"entities":[{"type":"circle","center":[20,0],"diameter":12}]},
 {"op":"cut","sketch":"h","depth":3}]}
```

## 圆变方接头：放样
```json
{"name":"过渡接头","ops":[
 {"op":"plane","id":"p1","base":"Top","offset":60},
 {"op":"sketch","id":"a","on":"Top","entities":[{"type":"circle","center":[0,0],"diameter":50}]},
 {"op":"sketch","id":"b","on":"p1","entities":[{"type":"rounded_rectangle","center":[0,0],"width":70,"height":70,"radius":8}]},
 {"op":"loft","profiles":["a","b"]}]}
```

## 安装板：螺纹孔、沉头孔、线性阵列
```json
{"name":"安装板_V36","material":"6061 合金","ops":[
 {"op":"sketch","id":"b","on":"Top","entities":[{"type":"rectangle","center":[0,0],"width":120,"height":80}]},
 {"op":"extrude","id":"板","sketch":"b","depth":15},
 {"op":"hole_wizard","id":"角孔","kind":"counterbore","size":"M6","on":"top","points":[[50,30],[-50,30],[-50,-30],[50,-30]],"through_all":true},
 {"op":"hole_wizard","id":"螺孔1","kind":"tapped","size":"M5","on":"top","points":[[-30,0]],"depth":12},
 {"op":"linear_pattern","features":["螺孔1"],"direction":"X","count":4,"spacing":20}]}
```

## 可以改尺寸的草图：约束加驱动尺寸
```json
{"name":"可调支板","ops":[
 {"op":"sketch","id":"s","on":"Top","entities":[
   {"type":"rectangle","id":"R","center":[0,0],"width":80,"height":50},{"type":"circle","id":"C","center":[20,0],"diameter":16}],
  "relations":[{"type":"horizontal","of":["C.center","origin"]}],
  "dims":[{"of":["R[2]"],"value":80,"name":"总长"},{"of":["R[1]"],"value":50,"name":"总宽"},{"of":["C"],"type":"diameter","value":16,"name":"孔径"},
          {"of":["C.center","origin"],"type":"horizontal","value":20,"name":"孔距"}],"fully_define":true},
 {"op":"extrude","sketch":"s","depth":8}]}
```
以后 set_dimensions(changes=[{"match":{"name_contains":"孔径"},"value":18}]) 就能改。

## 钣金盒边：基体加一条折边
```json
{"name":"钣金角板","ops":[
 {"op":"sketch","id":"s","on":"Top","entities":[{"type":"rectangle","center":[0,0],"width":80,"height":60}]},
 {"op":"base_flange","id":"板","sketch":"s","thickness":2,"radius":2,"k_factor":0.44},
 {"op":"edge_flange","edge":{"near":[40,2,0]},"length":25,"angle":90}]}
```

## 谐波样机：换速比，和默认样机分开存
prototype(action="plan", params={"ratio":80}) → 工程师填 questions → prototype(action="run", job="样机B_i80", params=填好的参数) → job_status(job="样机B_i80", wait_s=45) → prototype(action="report", job="样机B_i80")

## MRV 整机，按手册外径
harmonic_engineer(params={"topology":"rv","ratio":121,"housing_od":{"value":190,"source":"手册外形图"},"input_gear":false}) → 把 questions 列表给工程师，harmonic_engineer({"base":"last", 填好的键}) → harmonic_run(job="MRV_121") → job_status(job="MRV_121", wait_s=45)

## 只重做刚轮
prototype(action="run", job="样机A", only=["刚轮"], force=true)

## 单独做一个刚轮
create_component(component="CircularSpline", params={"topology":"component_set","teeth":202,"module":0.3}) → 返回 questions（外径、厚度、孔、材料等）→ 工程师填好 → 写进 params 再调，加 save_as="刚轮_z202"

## 行星减速机
reducer_design(type="planetary", ratio=5, module=1, planets=3) → 工程师填 questions（齿数、齿宽、内孔、齿圈外径、行星架厚）→ build_reducer(type="planetary", params=填好的参数)

## 摆线减速机
reducer_design(type="cycloid", ratio=29, pin_circle_diameter=120) → 工程师填 questions → build_reducer(type="cycloid", params=填好的参数)

## 轴、轴承按坐标装配
```json
[{"inst":"轴","path":"D:\\零件\\输出轴.SLDPRT","pos":[0,0,0]},
 {"inst":"轴承","path":"D:\\零件\\轴承_6204.SLDPRT","pos":[0,60,0],
  "mate":{"to":"轴","to_datum":"Top","datum":"Top","distance":60}}]
```
上面是 assemble_layout 的 layout。path 用 library_part 或 save_part 返回的真实路径。
