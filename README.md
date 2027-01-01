<div align="center">

# SolidWorks MCP Server

**中文** | [English](README_EN.md)

**用一句话，让 AI 在 SolidWorks 里把零件、装配体和减速机建出来。**

An MCP server and Agent Skill that turn natural language into native SolidWorks parts, assemblies and drawings.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Functions](https://img.shields.io/badge/functions-183-6A4C93)
![Tools](https://img.shields.io/badge/MCP_tools-63-E4572E)
![Templates](https://img.shields.io/badge/part_templates-35-2E86AB)
![Reducer](https://img.shields.io/badge/MRV_reducer-78_components-F3A712)
![License](https://img.shields.io/badge/license-MIT-4CAF50)

<img src="docs/images/mrv_explode.webp" alt="MRV 减速机整机爆炸动画" width="100%">

**MRV 减速机整机**：速比 121，78 个零部件，368 个实体。<br>输入速比，其余尺寸由引擎给出参考值，确认后生成全部零件和装配位置。

</div>

## 能建多复杂的东西

| 剖开看内部 | 摆线轮与 42 根针齿销啮合 |
|:---:|:---:|
| <img src="docs/images/mrv_cutaway.webp" alt="MRV 减速机剖切图"> | <img src="docs/images/mrv_mesh.webp" alt="摆线针轮啮合特写"> |

<img src="docs/images/mrv_exploded.webp" alt="MRV 减速机零件爆炸图" width="100%">

齿形、滚针、钢球、花键、螺纹牙都是真实几何，不是贴图。建模前先做 38 项设计校核（齿形干涉、壁厚、间隙、螺钉旋入长度等），不通过就告诉你该改哪个参数。

> **图片怎么来的**：配方和装配位置由本项目的 MRV 引擎生成，在开源几何内核 OpenCascade 里执行，再用 Blender 渲染，**不是 SolidWorks 截图**。你可以用 [`examples/mrv_reducer`](examples/mrv_reducer) 自己重建一遍，不需要装 SolidWorks。

## 功能一览

**183 个功能（function），由 63 个 MCP 工具提供**，另有 43 种配方步骤、35 个零件模板。一个工具能做多件事，例如 `drawing_edit` 一个工具就能加剖视、尺寸、形位公差和明细表，所以功能数比工具数多。

183 是已经写好并通过离线测试的功能，只做了一部分的 13 个不算在内。

| 功能 | 能做什么 | 能做到什么程度 |
|---|---|---|
| **零件建模** | 拉伸、旋转、放样、扫描、抽壳、筋、拔模、阵列、镜像、布尔 | 43 种配方步骤；一份 JSON 配方一次建完整个零件，多个零件可一次提交 |
| **标准件与模板** | 齿轮、轴承、螺栓、法兰、轴、键、油封、挡圈等 | 35 个参数化模板；渐开线和摆线齿形按公式计算 |
| **孔与螺纹** | 通孔、沉头孔、螺纹孔、孔组 | 打孔前检查重叠、出边和打空，打完检查孔壁；螺纹可选装饰线、环形牙、真实螺旋 |
| **减速机整机** | 谐波（杯形、帽形、组件、扁平）、MRV | 示例 MRV 整机 78 个零部件、38 项校核；可按速比或最大外径反算尺寸 |
| **改现有零件** | 改尺寸、挪孔、M6 改 M8、改圆角和阵列 | 原件不动，自动存副本；列出改了什么，以及哪些装配体还在用原件 |
| **装配** | 重合、同心、齿轮等配合，爆炸图，零部件阵列 | 按坐标装配后读回位置；检查干涉和最小间隙 |
| **工程图** | 国标图框、剖视、局部放大、尺寸、形位公差、粗糙度 | 自动出图，导出 PDF 和 DWG；查公差带；生成明细表和 BOM |
| **钣金** | 基体法兰、边线法兰、折弯、展开 | 导出 DXF / DWG 展开图；褶边和斜接法兰暂不支持 |
| **测量与对比** | 质量、重心、壁厚、截面，两个版本对比 | 结果可导出 JSON |
| **批量与交付** | 批量导出 STEP、STL、3MF、PDF | 一键打包制造资料：模型、展开图、图纸、BOM |
| **参数把关** | 缺尺寸先问，不猜 | 返回 `NEED_PARAMS` 和问题清单，数不全不开始建模 |
| **稳定运行** | 超时保护、弹窗处理、失败回退 | 失败时返回错误码和修正提示；覆盖文件前自动备份 |

全部工具和版本说明见 [功能树](docs/SolidWorks_MCP_功能树.txt)。

<a href="https://existofyan.github.io/solidworks-mcp/"><img src="docs/images/site.webp" alt="交互式功能树网站" width="100%"></a>

<div align="center"><b><a href="https://existofyan.github.io/solidworks-mcp/">打开交互式功能树</a></b>：可搜索、按版本筛选，支持中英文</div>

## 一句话建模

> 做一个 100×60×8 的安装板，材料 6061，四角 M6 螺纹孔打穿，孔距边 10，四角 R4

AI 把它写成一份配方，一次调用建完：

```json
{"name": "安装板", "material": "6061 合金", "ops": [
  {"op": "extrude", "id": "板", "entities": [{"type": "rounded_rectangle", "center": [0, 0], "width": 100, "height": 60, "radius": 4}], "depth": 8},
  {"op": "cut", "id": "孔", "entities": [{"type": "circle_grid", "center": [0, 0], "nx": 2, "ny": 2, "dx": 80, "dy": 40, "diameter": 5}], "end": "through_all", "thread": "M6"},
  {"op": "save", "filename": "安装板", "export": ["step"]}
]}
```

想改孔，只发改动的那一步，不用重写整份配方。

## 工作方式

```mermaid
flowchart LR
    A[你说需求] --> B[AI + Skill]
    B -->|缺尺寸| Q[列出问题清单]
    Q --> A
    B -->|配方 JSON| C[MCP Server]
    C --> D[预检：语法、孔位、设计校核]
    D --> E[COM 接口驱动 SolidWorks]
    E --> F[尺寸、截图、警告]
    F --> B
```

## 安装

需要 Windows、SolidWorks（按 2024 版开发）、Python 3.10+。

```powershell
git clone https://github.com/ExistofYan/solidworks-mcp.git
cd solidworks-mcp
pip install -r requirements.txt
python sw_mcp_server.py --selftest
```

在客户端的 MCP 配置里加入：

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

再把 `skill/skills/solidworks-mcp` 复制到客户端的 skills 目录，AI 就会按“先问再做”的流程调用工具。

<details>
<summary><b>SolidWorks 在另一台电脑上</b></summary>

在装有 SolidWorks 的电脑上启动：

```powershell
python sw_mcp_server.py --host 0.0.0.0 --port 8000 --token 你的口令
```

另一台电脑的客户端连接 `http://<服务端IP>:8000/mcp`。HTTP 没有加密，只在可信的局域网里使用。

</details>

## 测试状态

| 检查 | 结果 |
|---|---|
| 内置自测 `--selftest`（不启动 SolidWorks） | 全部通过 |
| MRV 整机在 OpenCascade 里重建 | 14 种零件全部建成；写明了预期尺寸或实体数的，结果都相符 |
| 真实 SolidWorks | V3.16 还没有逐项验证。请先运行 `run_verify.bat`（51 项），重要零件由人复核 |

减速机的参考尺寸按比例计算，不是厂家数据，也不能证明承载能力和寿命。

## 目录

| 路径 | 内容 |
|---|---|
| `sw_mcp_server.py` | 入口，按编号顺序加载 `swmcp/` |
| `swmcp/` | 服务源码，每个功能一个文件夹；新功能放 `90_plugins` |
| `skill/` | Agent Skill 和 Agent 定义 |
| `examples/` | MRV 减速机离线重建示例 |
| `docs/` | 使用说明、功能用法、功能树、网站 |

## 贡献者

- [童颜（Yan Tong）](https://github.com/ExistofYan)：需求、设计、开发与测试
- [Claude Code](https://claude.com/claude-code)：AI 编程协作

## 许可与致谢

MIT。部分插件参考了 solidworks-mcp-python（ESPO Corporation）和 SolidworksMCP（Samsaam Ali Baig、Arda Yeşil），许可见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。

SOLIDWORKS 是 Dassault Systèmes 的商标，本项目与其无关。
