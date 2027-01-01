<div align="center">

# SolidWorks MCP Server

[中文](README.md) | **English**

**Describe a part in plain language and let an AI agent build it in SolidWorks: parts, assemblies, drawings and complete gear reducers.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Functions](https://img.shields.io/badge/functions-183-6A4C93)
![Tools](https://img.shields.io/badge/MCP_tools-63-E4572E)
![Templates](https://img.shields.io/badge/part_templates-35-2E86AB)
![Reducer](https://img.shields.io/badge/MRV_reducer-78_components-F3A712)
![License](https://img.shields.io/badge/license-MIT-4CAF50)

<img src="docs/images/mrv_explode.webp" alt="Exploded animation of a complete MRV reducer" width="100%">

**A complete MRV reducer**: ratio 121, 78 components, 368 solid bodies.<br>Give it a ratio. The engine proposes reference values for the other dimensions, and once you confirm them it generates every part and its position.

</div>

## How complex can it get?

| Cutaway | Cycloid disc meshing with 42 pins |
|:---:|:---:|
| <img src="docs/images/mrv_cutaway.webp" alt="Cutaway of the MRV reducer"> | <img src="docs/images/mrv_mesh.webp" alt="Close-up of the cycloid disc and pins"> |

<img src="docs/images/mrv_exploded_en.webp" alt="Labelled exploded view of the MRV reducer" width="100%">

Gear teeth, needle rollers, bearing balls, splines and threads are all real geometry, not textures. Before modelling starts, 38 design checks cover tooth interference, wall thickness, clearances, screw engagement and more. If one fails, you are told which parameter to change.

> **How these images were made:** this project's MRV engine generated the recipes and the assembly layout. They were run in the open-source geometry kernel OpenCascade and rendered in Blender. **They are not SolidWorks screenshots.** You can rebuild the reducer yourself with [`examples/mrv_reducer`](examples/mrv_reducer), without SolidWorks.

## Features

**183 functions, delivered through 63 MCP tools**, plus 43 recipe steps and 35 part templates. One tool can do several jobs: `drawing_edit` alone adds section views, dimensions, GD&T and BOM tables, which is why there are more functions than tools.

The 183 are written and have passed offline tests. Another 13 that are only partly done are not counted.

| Feature | What it does | How far it goes |
|---|---|---|
| **Part modelling** | Extrude, revolve, loft, sweep, shell, rib, draft, pattern, mirror, boolean | 43 recipe steps; one JSON recipe builds a whole part, and several parts can go in one call |
| **Standard parts and templates** | Gears, bearings, bolts, flanges, shafts, keys, oil seals, circlips | 35 parametric templates; involute and cycloid profiles are calculated from formulas |
| **Holes and threads** | Clearance, counterbore and tapped holes, hole patterns | Checks for overlap, edge breakout and missed material before cutting, then inspects the hole wall; cosmetic, ring or true helical threads |
| **Complete reducers** | Harmonic (cup, hat, component set, flat) and MRV | The sample MRV unit has 78 components and 38 checks; size it from a ratio or a maximum outer diameter |
| **Editing existing parts** | Change dimensions, move holes, turn M6 into M8, edit fillets and patterns | The original is never touched; a copy is saved, with a list of changes and of the assemblies still using the original |
| **Assembly** | Coincident, concentric, gear and other mates, exploded views, component patterns | Places parts by coordinates and reads the positions back; checks interference and minimum clearance |
| **Drawings** | GB sheet formats, section and detail views, dimensions, GD&T, surface finish | Automatic layout, PDF and DWG export, tolerance lookup, BOM tables |
| **Sheet metal** | Base flange, edge flange, bends, flat pattern | Exports DXF / DWG flat patterns; hems and miter flanges are not supported yet |
| **Measuring and comparing** | Mass, centre of gravity, wall thickness, sections, comparing two versions | Results can be exported as JSON |
| **Batch and delivery** | Batch export to STEP, STL, 3MF and PDF | Packs models, flat patterns, drawings and BOM into one manufacturing package |
| **Asking first** | Asks for missing dimensions instead of guessing | Returns `NEED_PARAMS` with a list of questions; nothing is built until the numbers are complete |
| **Reliability** | Timeouts, dialog handling, rollback on failure | Failures return an error code and a hint; files are backed up before being overwritten |

The full tool list is in the [feature tree](docs/SolidWorks_MCP_功能树.txt) (Chinese).

<a href="https://existofyan.github.io/solidworks-mcp/"><img src="docs/images/site_en.webp" alt="Interactive feature tree site" width="100%"></a>

<div align="center"><b><a href="https://existofyan.github.io/solidworks-mcp/">Open the interactive feature tree</a></b>: searchable, filterable by version, in Chinese and English (switch at the top right)</div>

## One sentence, one part

> Make a 100×60×8 mounting plate in 6061, with four M6 tapped through holes 10 mm from the edges and R4 corners

The agent writes a recipe and builds the part in a single call:

```json
{"name": "mounting_plate", "material": "6061 合金", "ops": [
  {"op": "extrude", "id": "plate", "entities": [{"type": "rounded_rectangle", "center": [0, 0], "width": 100, "height": 60, "radius": 4}], "depth": 8},
  {"op": "cut", "id": "holes", "entities": [{"type": "circle_grid", "center": [0, 0], "nx": 2, "ny": 2, "dx": 80, "dy": 40, "diameter": 5}], "end": "through_all", "thread": "M6"},
  {"op": "save", "filename": "mounting_plate", "export": ["step"]}
]}
```

To change the holes later, it sends only the step that changed, not the whole recipe. Material names follow the Chinese SolidWorks material library.

## How it works

```mermaid
flowchart LR
    A[Your request] --> B[AI + Skill]
    B -->|dimensions missing| Q[List of questions]
    Q --> A
    B -->|JSON recipe| C[MCP Server]
    C --> D[Pre-checks: syntax, hole positions, design rules]
    D --> E[Drives SolidWorks over COM]
    E --> F[Dimensions, screenshot, warnings]
    F --> B
```

## Installation

You need Windows, SolidWorks (developed for the 2024 release) and Python 3.10+.

```powershell
git clone https://github.com/ExistofYan/solidworks-mcp.git
cd solidworks-mcp
pip install -r requirements.txt
python sw_mcp_server.py --selftest
```

Add the server to your client's MCP configuration:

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

Then copy `skill/skills/solidworks-mcp` into your client's skills folder so that the agent follows the ask-first workflow. The Skill and the server's messages are written in Chinese.

<details>
<summary><b>SolidWorks runs on another computer</b></summary>

Start the server on the computer that has SolidWorks:

```powershell
python sw_mcp_server.py --host 0.0.0.0 --port 8000 --token YOUR_TOKEN
```

Connect the client on the other computer to `http://<server-ip>:8000/mcp`. The HTTP traffic is not encrypted, so use it only on a trusted local network.

</details>

## Test status

| Check | Result |
|---|---|
| Built-in `--selftest` (does not start SolidWorks) | All passed |
| Complete MRV reducer rebuilt in OpenCascade | All 14 part types built; every part with an expected size or body count matched it |
| Real SolidWorks | V3.16 has not been verified item by item yet. Run `run_verify.bat` (51 items) first, and have important parts reviewed by a person |

The reducer's reference dimensions are calculated from proportions. They are not manufacturer data and do not prove load capacity or service life.

## Layout

| Path | Contents |
|---|---|
| `sw_mcp_server.py` | Entry point; loads `swmcp/` in numbered order |
| `swmcp/` | Server source, one folder per area; new features go into `90_plugins` |
| `skill/` | Agent Skill and agent definition |
| `examples/` | Rebuild the MRV reducer offline |
| `docs/` | Usage guides, feature tree, website |

## Contributors

- [Yan Tong](https://github.com/ExistofYan): requirements, design, development and testing
- [Claude Code](https://claude.com/claude-code): AI pair programming

## License and credits

MIT. Some plugins drew on solidworks-mcp-python (ESPO Corporation) and SolidworksMCP (Samsaam Ali Baig, Arda Yeşil). Their licenses are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).

SOLIDWORKS is a trademark of Dassault Systèmes. This project is not affiliated with it.
