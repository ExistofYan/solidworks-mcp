# SolidWorks MCP Server

用自然语言操作 SolidWorks 的 MCP 服务，附配套 Agent Skill。
An MCP server (with a companion Agent Skill) that lets AI agents model in SolidWorks from natural language.

- **63 个工具、35 个零件模板**：零件建模、修改现有零件、装配与干涉检查、工程图与公差、BOM、减速机参数化设计
- **一次调用建完整个零件**：用一份 JSON 配方描述零件，建模、尺寸摘要、截图和保存一次返回
- **不猜尺寸**：缺少参数时返回 `NEED_PARAMS` 和问题清单，不开始建模
- **不动原件**：修改现有零件时自动另存副本
- **本机或局域网**：支持 stdio 和 Streamable HTTP，可设 token 和 IP 白名单

## 测试状态

内置自测（`--selftest`）全部通过，但自测不启动 SolidWorks。各功能在真实 SolidWorks 上的表现取决于版本和环境，使用前请先运行 `run_verify.bat`，重要零件请人工复核。按 SolidWorks 2024 开发。

## 安装

需要 Windows、SolidWorks、Python 3.10+。

```powershell
git clone https://github.com/ExistofYan/solidworks-mcp.git
cd solidworks-mcp
pip install -r requirements.txt
python sw_mcp_server.py --selftest
```

## 连接客户端

本机（stdio）：

```json
{
  "mcpServers": {
    "solidworks": {
      "command": "python",
      "args": ["C:/path/to/solidworks-mcp/sw_mcp_server.py", "--transport", "stdio"]
    }
  }
}
```

局域网：在装有 SolidWorks 的电脑上启动服务，

```powershell
python sw_mcp_server.py --host 0.0.0.0 --port 8000 --token 你的口令
```

另一台电脑的客户端连接 `http://<服务端IP>:8000/mcp`。HTTP 没有加密，只在可信的局域网里使用。

## Skill

`skill/skills/solidworks-mcp` 是配套技能，规定了“先问再做”的流程和配方写法。复制到客户端的 skills 目录即可。

## 示例

> 做一个 100×60×8 的安装板，材料 6061，四角 M6 螺纹孔打穿，孔距边 10，四角 R4

```json
{"name": "安装板", "material": "6061 合金", "ops": [
  {"op": "extrude", "id": "板", "entities": [{"type": "rounded_rectangle", "center": [0, 0], "width": 100, "height": 60, "radius": 4}], "depth": 8},
  {"op": "cut", "id": "孔", "entities": [{"type": "circle_grid", "center": [0, 0], "nx": 2, "ny": 2, "dx": 80, "dy": 40, "diameter": 5}], "end": "through_all", "thread": "M6"},
  {"op": "save", "filename": "安装板", "export": ["step"]}
]}
```

## 目录

| 路径 | 内容 |
|---|---|
| `sw_mcp_server.py` | 入口，按编号顺序加载 `swmcp/` |
| `swmcp/` | 服务源码，每个功能一个文件夹；新功能放 `90_plugins` |
| `skill/` | Agent Skill 和 Agent 定义 |
| `config/` | 基准样机参数 |
| `docs/` | 使用说明、功能用法、功能树 |

## 许可与致谢

MIT。部分插件参考了 solidworks-mcp-python（ESPO Corporation）和 SolidworksMCP（Samsaam Ali Baig、Arda Yeşil），许可见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。

SOLIDWORKS 是 Dassault Systèmes 的商标，本项目与其无关。
