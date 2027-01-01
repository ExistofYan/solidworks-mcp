# 排查（V3.16）

先按 SKILL.md“五、错误处理”改，最多重试 2 次。这里是还没解决时的排查方法。

## 连接
| 现象 | 处理 |
|---|---|
| 客户端里看不到工具 | 请用户看离线机服务窗口是否开着；mcp.json 的地址、端口是否和窗口显示的一致，以 /mcp 结尾 |
| 401 | 服务设了口令，客户端没带或写错 |
| 403 | 客户端 IP 不在服务允许的名单里 |
| SW_CONNECT_FAILED | open_solidworks() 试一次。仍失败就请用户手动打开 SolidWorks，看有没有许可证或弹窗，再试 |
| 报“无效的类字符串” | 这台电脑没有装 SolidWorks，或没有注册。服务要在装了 SolidWorks 的电脑上运行 |
| 工具数不是 63 | 服务是旧版本。请用户更新离线机的 release 文件夹并重启服务 |
不要让用户改防火墙或关安全软件。

## 建模
| 现象 | 处理 |
|---|---|
| FEATURE_FAILED，圆角或倒角 | 减到最小邻边的一半以下，或加 "optional":true |
| FEATURE_FAILED，拉伸或切除 | 查草图是否闭合、是否自交、切除方向有没有材料 |
| SELECTOR_EMPTY | query_geometry 看真实的面和边，改用 near 或 radius 定位 |
| 到面、离面失败 | 终止面要完全盖住轮廓，方向上要有材料；不行就改用 depth |
| 尺寸改了又报失败 | 尺寸被方程式、配置或草图约束控制，看 hint；这时模型已恢复原样 |
| 特征都是灰的、改了不重算 | server_status 看 freeze_bar；用户同意后 document_tools(action="recover", value="unfreeze") |
| 扫描失败 | 路径圆角小于截面半径，或路径自己相交；加大 radius 或减小 diameter |
| 特征清单里 no_geometry=true | 特征没有留下面，多半没起作用；检查草图位置和方向，删掉重做 |
| 模型少了后面的特征 | 退回栏没有移回：document_tools(action="rollback", value="end") |
| 切除后没有变化 | 草图画在了实体外，或坐标的两个轴写反了，对照 recipe.md 的坐标规则 |
| 旋转失败 | 缺 centerline，或轮廓跨过了轴线 |
| MATERIAL_NOT_FOUND | 用普通碳钢、合金钢、6061 合金、AISI 304、黄铜、ABS |
| hole_wizard 失败 | 孔库没有这个标准或规格：hole_sizes 查，换 "standard":"iso"，再不行用 hole_pattern 模板 |
| 约束或尺寸加不上 | 多半是和已有约束冲突：先去掉 fully_define 和最后加的那条，看返回的状态 |
| linear_pattern 方向反了 | direction 前加负号 |
| 钣金操作返回 WRONG_DOC_TYPE | 普通实体不能折弯，要用 base_flange 重建 |
| 质量明显不对 | 没设材料，或零件里有多个没合并的实体 |

## 螺纹
| 现象 | 处理 |
|---|---|
| 孔没有牙 | 建孔时没写 thread。补一步 {"op":"thread","size":"M6"}；孔径要等于底孔（M6 是 Φ5） |
| 提示“建成了光孔” | 孔径正好是某个螺纹的底孔。要装螺钉就加 thread，不装就忽略 |
| 提示只画了装饰螺纹线 | 孔太多或排列不规则。可以分几组建，或只给看得见的几个孔用 points 做牙 |
| 旧零件还是光杆 | 服务升级到 V3.7 后标准件库会自动重建；已经存盘的老零件要重新生成 |

## 工程图和装配编辑
| 现象 | 处理 |
|---|---|
| PARTIAL_FAILED | 看 results，成功的已生效，只重发失败的项 |
| 图纸上没有选到边线 | 点要落在视图里看得见的边上，用模型坐标 [x,y,z]，再换同一条边上的另一点 |
| 标出的数值和预期不同 | 选错了边。dim 里写 expect 会提醒，用 undo 撤销后换点 |
| 剖视图、明细表没地方放 | sheet_scale 缩小比例，或换大图幅重新出图 |
| add_mates 返回 MATE_ERROR 或过定义 | 新加的那条和已有配合冲突，已撤掉。inspect_model(what=["mates"]) 看已有的，去掉重复约束 |
| 干涉检查 NOT_CHECKED | 先 diagnose，再查。不能说“没有干涉” |
| 替换零件后配合失效 | 看 mate_errors，用 add_mates 重加 |
| 阵列出来的零件删不掉 | 删阵列特征：delete_feature(阵列名) |

## 后台任务
| 现象 | 处理 |
|---|---|
| 提交后客户端超时 | 任务多半还在跑，用 job_status 查，不要重新提交 |
| JOB_RUNNING | 同名任务在跑，等它结束，或 cancel=true |
| running=false 但 failed 不为空 | 看 failed 里的 error 和 failed_op，只改相关参数，用同一个 job 再运行 |
| report 返回 JOB_NOT_FOUND | 任务还没跑到验收，先看 job_status |
| FILE_BUSY | 文件在 SolidWorks 里开着且没保存，请用户保存或关闭 |
| 改了参数但零件没变 | kept_user_edits 里有它：用户手工改过，要先问用户再 force=true |
| 长时间停在同一步 | 请用户看离线机屏幕上有没有弹窗。确认卡死、用户同意后才 restart_solidworks(confirm=true) |

## 验收结果
| 结果 | 意思 |
|---|---|
| PASS | 全部检查通过 |
| PARTIAL | 有项目没能验证，看 unverified。不能说通过 |
| FAIL | 看 problems，里面有零件和数值 |
| native_sw=false | 没有连到真实 SolidWorks，只是离线预检 |
| 干涉“未验证” | 干涉接口报错，不等于没有干涉 |
| mate_fallback 不为空 | 这些零件位置正确，但改成了固定，不是真实配合 |

## 日志在哪
- 新功能现场验证：离线机双击 run_verify.bat，结果在 输出目录\verify\，把 verify_report.json 发回来。
- 任务文件夹：输出目录\jobs\<任务名>\，里面有 logs（每个零件的日志）、recipes、manifest.json。
- 基准样机另有 验收报告.md、acceptance.json、perf.json。
- 一键验收结果：输出目录\acceptance\，里面的 zip 可以带回来分析。
默认输出目录是离线机的 文档\SW_MCP_Output。新零件存到哪里可以用 folder_tools 改，日志、任务文件和备份仍在默认输出目录。

## 文件夹报错（V3.12）
| code | 意思 | 怎么改 |
|---|---|---|
| PATH_NOT_ALLOWED | 系统文件夹、软件文件夹或 \\\\服务器 路径 | 换自己的文件夹；网络位置先映射成盘符 |
| INVALID_PATH | 路径没写完整、名称里有不能用的字符，或太长 | 写成 D:\\项目\\轴 这样的完整路径 |
| FOLDER_NOT_FOUND | 那台电脑上没有这个盘 | 检查盘符或移动硬盘 |
| FOLDER_NOT_WRITABLE | 没有写入权限 | 换文件夹 |
| INVALID_FILTER | 筛选条件写错 | 看 hint 里的写法 |

## 报告给用户的格式
哪一步、code 原文、error 原文、试过什么、需要用户做什么。不要只说“失败了”。

## 孔位报错（V3.10）
| 提示 | 意思 | 怎么改 |
|---|---|---|
| 超出零件边缘或不在零件上 | 画之前算出来的 | 看写出的零件范围；提示“坐标写反”就对调；提示“按面中心算的坐标”就加 "origin":"center" |
| 重叠：圆心距 x，至少要大于 y | 两个孔（或阵列后的孔）碰到一起 | 加大间距、减少个数或减小孔径 |
| 位置上已经有孔 | 同一个孔打了两次，或打在大孔里面 | 删掉这一步 |
| HOLE_POSITION | 打完后实测孔壁缺一块 | 孔已撤销，改坐标后用 patch 重建 |
| 只剩 x mm | 只是提醒，没有拦 | 告诉用户壁太薄，问要不要挪 |

## 改现有零件报错（V3.13）
| code | 意思 | 怎么改 |
|---|---|---|
| HOLE_NOT_FOUND | 那个坐标没有孔 | 用返回的 holes 里的 at |
| PATTERNED_HOLE | 孔是阵列或镜像带出来的 | 改原来的那个孔，或用 edit_feature 改阵列 |
| SKETCH_LOCKED | 草图被尺寸或约束定死 | 按 hint 改对应的尺寸，或告诉用户 |
| NOT_EDITABLE | 这类特征或设置不能直接改 | 按 hint 换做法 |
| HOLE_POSITION | 挪过去以后孔不完整，已恢复 | 换位置；真要切到边上才加 "allow_edge":true |
| FEATURE_FAILED，写着“没有改成” | SolidWorks 没有接受这个值 | 先问用户，再删掉这个特征重做 |

## 减速机报错（V3.14）
- checks 里有 ok=false：看 adjust 改哪个参数，不要硬建。
- 最大外径放不下：返回里写了最小要多大，把它告诉用户，由用户决定放大还是换速比。
- NEED_PARAMS：有没给的数，没有开始建模。把 questions 列成表，一次请工程师填，不要自己填。
- NO_LAST_PARAMS：服务重启过，没有上一次的参数，把已知的参数完整发一次。
- WHICH_PARAMS：这个任务上次的参数和刚算的不一样，写 {"base":"last"} 或 {"base":"job"} 说明用哪份。
- mass_problem：重量读得不对（例如没有设材料），先设材料再导出 BOM。
