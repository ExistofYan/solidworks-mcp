插件文件夹（90_plugins）
========================
以后新增功能，推荐写在这里，一个功能一个 .py 文件，例如：
    90_plugins/91_my_feature.py       自己的新操作
    90_plugins/92_planetary_engine.py 行星减速机整机（照 60_prototype_engine.py 的格式写，验收和一键流程直接能用）

写法：用 6 个装饰器登记（定义在 01_core/80_plugin_api.py）：
    @mcp_tool                      新增 MCP 工具
    @builder_op("名称", check=函数)  新增配方操作 {"op":"名称"}
    @template("名称")               新增标准件模板
    @session_method                给 SolidWorks 会话加方法
    @sketch_entity("名称")          新增草图实体 {"type":"名称"}
    @selftest_case                 新增离线自测
照着"示例插件.py.example"写即可。

依赖关系：10、15、20 是基础，不能停用；30 用到 10、15、20；40、50 用到前面全部；05 最先加载，55~80 依赖 05~50；85~89 依赖 10 和 40。停用时请从 89 往前停，不要只停中间的。

规则：
  - 程序启动时自动加载本文件夹里所有 .py，不需要改其他任何文件。
  - 文件名以 _ 开头（如 _test.py）或扩展名不是 .py 的不会加载——临时停用一个插件就给它改名。
  - 写完先运行：python sw_mcp_server.py --list-modules   看插件是否被识别
          再运行：python sw_mcp_server.py --selftest       确认原有功能没受影响
  - 插件出错时，启动会提示是哪个文件出错；把那个文件改名停用即可恢复。
