# UzVFX

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![C++23](https://img.shields.io/badge/C%2B%2B-23-blue.svg)]()
[![Zig](https://img.shields.io/badge/Zig-0.15.2-orange.svg)]()
[![DX12](https://img.shields.io/badge/DX12-SM_6.6-green.svg)]()
[![Unreal](https://img.shields.io/badge/Unreal-5.9_Niagara-purple.svg)]()
[![Platform](https://img.shields.io/badge/Windows-10%2F11_x64-lightgrey.svg)]()

Visual effects tool for AI agents and automated pipelines. **Describe an effect once, keep it in one file, export it to the engine.**

UzVFX is a C++23 effect compiler, renderer and exporter on a render core vendored from UzEngine. Spells, attacks and level effects are written as an engine-neutral description, packed with their models, shaders and textures into a single `.uzvc` file, and exported to Niagara in Unreal Engine 5.9. The goal is to produce effects at the level of Path of Exile 2 and Lost Ark for the UzmiGames Assets3D pipeline, without opening an editor. UzVFX is in its first phase: an effect can be written by hand, checked, drawn, packed into one file and exported to Niagara with its materials, textures and meshes.

## Contents

- [Key Features](#key-features)
- [Project Status](#project-status)
- [Capabilities](#capabilities)
- [Repository Layout](#repository-layout)
- [Getting Started](#getting-started)
- [Command-Line Reference](#command-line-reference)
- [File Formats](#file-formats)
- [Effect Catalogue](#effect-catalogue)
- [Architecture](#architecture)
- [Conventions](#conventions)
- [AI-Driven Development](#ai-driven-development)
- [Quality](#quality)
- [Thirdparty Dependencies](#thirdparty-dependencies)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## Key Features

What UzVFX is designed to be. [Capabilities](#capabilities) says what exists today.

- **Headless** — every operation runs from the command line, and later through MCP; none opens a window
- **Preview window** — a program of its own, `uzvfx-view`, to look at effects while they move, turn around them and try their parameters
- **One file per effect** — a `.uzvc` holds the description, models, shaders, textures and preview, and needs no outside library
- **Engine-neutral** — the file carries no Niagara names; each engine is an exporter with a table of what it supports
- **One-second preview** — our own renderer draws an effect off screen, so a change can be judged at once
- **Shared shaders** — each material layer is one HLSL function, used by our renderer and by the Unreal master materials
- **AAA composition** — sprites, meshes, ribbons, distortion, flipbooks and layered materials, guided by measurements of real effects
- **Judged by eye** — automatic gates catch broken effects; an effect is finished when it is accepted in the engine

## Project Status

UzVFX is **in development** (no release yet). The foundation analysis was finished on 2026-12-23.

| Target | Status |
|--------|--------|
| **Niagara, Unreal 5.9** | First target. Emitters, movement, curves, renderers, materials, textures and meshes are exported |
| **Godot / Unity / UzEngine** | Planned after the three phases below; nothing waits for them |

| Platform | Status |
|----------|--------|
| **Windows 10/11 x64** | Only target. DX12 with Shader Model 6.6 |
| **Vulkan, Linux, macOS** | Out of scope for now |

### Phases

| Phase | State | What it establishes |
|-------|-------|---------------------|
| **1** — The chain | In progress | Render base, package, renderer, Niagara export, materials, catalogue, and one real effect accepted in the engine: a brazier |
| **2** — The quality | Open | A creature attack and a projectile spell, accepted in the engine |
| **3** — The scale | Open | Recipe library, MCP server, cost measured in the game |

**Active work:** samples of many kinds of effect, compared with Unreal (`phase1g_sample-library`), then the features that they lack ([map of Niagara](docs/analysis/niagara-coverage/README.md)). Waiting: the brazier in the game and the VFX tab of the catalogue. Plan: [execution plan](docs/analysis/uzvfx-foundation/11-execution-plan.md).

## Capabilities

| Area | State | Evidence and limits |
|------|-------|---------------------|
| **Render base** | Working | `uzvfx selftest`: six blend modes checked by their pixels; a scene of 900 GPU particles, a mesh emitter, depth fade, bloom and tone mapping, byte-identical between processes, no message from the D3D12 debug layer. Measured on one machine only, with an RTX 4090 |
| **Effect renderer** | Working | `uzvfx preview`: sprites, meshes, ribbons, decals, lights, distortion and the eleven simulation modules; under a second for the brazier, byte-identical between runs ([what was built](docs/analysis/uzvfx-foundation/12-render-base.md)). No tiers or OpenEXR; collision only with the floor of the effect |
| **Preview window** | Working | `uzvfx-view`: every effect of a folder with a small picture, in a set of stone by night or day; time line, single steps and slow motion, emitters one by one, parameters, overdraw and measurements. An effect is read again when its file changes. Windows only |
| **Texture generator** | Working | `uzvfx generate`: tiling noise, masks, cracks, lightning, ramps, flow maps, and flipbooks of smoke, fire and splashing water from a simulation of its own on the GPU, from a JSON source ([how](docs/analysis/uzvfx-foundation/07-content-sources.md)) |
| **Niagara export** | Working | `uzvfx export`: builds the systems without a window, reads them back and compares every value; what was there stays if anything is wrong. The particles were compared with our simulator step by step ([numbers](docs/analysis/uzvfx-foundation/evidence/niagara-conformance.json)). `uzvfx check` lists what is approximated or missing |
| **Materials, textures and meshes in Unreal** | Working | One master material for each different stack of layers, shared by all effects; instances with the numbers and textures. Compared with our renderer picture by picture ([sheet](docs/analysis/uzvfx-foundation/evidence/parity.png), [numbers](docs/analysis/uzvfx-foundation/evidence/parity.json)), the lit ones in the review scene ([picture](docs/analysis/uzvfx-foundation/evidence/lit.png)) |
| **Review in Unreal** | Working | `uzvfx review --target niagara` plays the exported effect in a scene equal to ours, and compares coverage and light frame by frame. Of eight effects broken on purpose, seven are caught; half as many particles look like chance, and the export finds them ([numbers](docs/analysis/uzvfx-foundation/evidence/niagara-review.json)). No real level, and no cost |
| **`.uzvc` package** | Working | `validate`, `pack`, `unpack` and `inspect`; same content, same bytes; hostile archives refused. Every rule has a test that breaks it ([format](docs/analysis/uzvfx-foundation/05-file-format.md)) |
| **Material layers** | Started | Thirty-two HLSL functions, drawn by our renderer and by Unreal from the same files |
| **Catalogue** | Started | `uzvfx publish` puts an effect with its pictures into a folder of the catalogue. UzCatalog does not read that folder yet, so its VFX tab is empty |

## Repository Layout

| Package | Description | Build |
|---------|-------------|-------|
| [`src/core/`](src/core/) | Strict JSON with one canonical form, PNG, SHA-256, XXH64, files | C++23 |
| [`src/package/`](src/package/) | Schemas, rules, ZIP, folder form | C++23 |
| [`src/render/`](src/render/) | Simulation, materials, review scene, sheet and measurements; their shaders are in [`shaders/review/`](shaders/review/) | C++23 / HLSL |
| [`src/view/`](src/view/) | The preview window: its set, camera, time line and panels; their shaders are in [`shaders/view/`](shaders/view/) | C++23 / HLSL |
| [`src/generate/`](src/generate/) | Noise, masks, ramps and flow maps | C++23 |
| [`src/niagara/`](src/niagara/) | From an effect to a plan for Niagara, the table of what Niagara supports, the call of the adapter | C++23 |
| [`targets/niagara/`](targets/niagara/) | Unreal 5.9 adapter: catalogue of modules, build, read-back, safe replacement | Python |
| [`src/registry/`](src/registry/) | The operations, from which the command line is made | C++23 |
| [`src/gpu/`](src/gpu/) | Device, drawing layer, shader cache, read-back | C++23 |
| [`src/selftest/`](src/selftest/) | The checks of `uzvfx selftest`; their shaders are in [`shaders/selftest/`](shaders/selftest/) | C++23 / HLSL |
| [`schemas/`](schemas/) | JSON Schema of manifest, effect, recipe and texture source; built into the program | JSON |
| [`shaders/layers/`](shaders/layers/) | One HLSL function per material layer, and their contract | HLSL |
| [`tests/`](tests/) | Native tests, tests of the program and the tooling, and the brazier effect | C++23 / Python |
| [`thirdparty/`](thirdparty/) | Vendored render core and libraries | C++ |
| [`tools/`](tools/) | Vendoring tool; the scripts that measured the reference | Python |
| [`docs/`](docs/) | Art direction, foundation analysis, plan and effect playbook | Markdown |
| [`spikes/`](spikes/) | Feasibility tests, kept as evidence; not product code | Zig / Python |
| [`.rulebook/`](.rulebook/) | Tasks, project rules and learnings | Rulebook |

Planned by the [architecture](docs/analysis/uzvfx-foundation/06-architecture.md), and added by the tasks that need them:

```
UzVFX/
├── src/              also: MCP
└── library/          Recipes, curves, ramps, textures and meshes of our own
```

## Getting Started

### Prerequisites

- Windows 10/11 x64
- **[Zig 0.15.2](https://ziglang.org/download/0.15.2/release-notes.html) exactly**; it brings the C++ compiler
- A GPU and driver with DX12 and Shader Model 6.6
- For the export: Unreal Engine 5.9, and a project with the plugins ToolsetRegistry and NiagaraToolsets
- For the quality gate: Python 3.13 with `ruff`, `mypy`, `pytest` and `jsonschema`

### Build and check

```powershell
zig build                                             # zig-out\bin\uzvfx.exe and its DLLs
.\zig-out\bin\uzvfx.exe selftest --out zig-out\selftest
```

The report is printed as JSON; the folder gets the six frames of the test scene and the log.

The brazier of the tests is a complete effect to start from:

```powershell
.\zig-out\bin\uzvfx.exe preview tests\fixtures\brazier --out zig-out\brazier    # look at sheet.png
.\zig-out\bin\uzvfx.exe pack tests\fixtures\brazier --out zig-out\brazier.uzvc
.\zig-out\bin\uzvfx.exe inspect zig-out\brazier.uzvc
```

The same effect in an Unreal project, which must not be open in an editor (one to three minutes):

```powershell
.\zig-out\bin\uzvfx.exe export tests\fixtures\brazier --target niagara --project C:\Game\Game.uproject --engine C:\UE_5.9
```

| Command | Runs |
|---------|------|
| `zig build test` | Native tests |
| `zig build gate` | Everything: warnings as errors, ruff, mypy, vendored files, native and Python tests |

Build output, shader cache and test files stay inside `.zig-cache/` and `zig-out/`.

## Command-Line Reference

Exit codes: 0 passed, 1 invalid input, 2 a check failed. Every command prints a JSON report.

| Command | Description |
|---------|-------------|
| `uzvfx validate <folder or .uzvc>` | Every rule of the format; errors name the file and the field |
| `uzvfx pack <folder> --out <file> [--update-hashes]` | Checks and writes the single file |
| `uzvfx unpack <file> --out <folder>` | Checks and writes the folder form; never over something |
| `uzvfx inspect <folder or .uzvc>` | Identity, emitters, parameters, files and sizes |
| `uzvfx preview <folder or .uzvc> --out <folder> [--breakdown] [--cost] [--validate]` | Poster, sheet of 16 frames, view from the game camera, and measurements. `--breakdown` adds the effect without each emitter and each layer; `--cost` the milliseconds of the graphics card at 1920 x 1080, and of each emitter |
| `uzvfx review <folder or .uzvc> --out <folder>` | The preview, and a verdict on the movement: the effect is seen, it ends, its loop closes, and it stays inside its bounds |
| `uzvfx review <folder or .uzvc> --out <folder> --target niagara --project <.uproject>` | Then also the exported effect in Unreal, in the same scene: its sheet, the view from the game camera, five in a row, and an error where it is not what our renderer shows. About a minute |
| `uzvfx publish <folder or .uzvc> --to <folder>` | Draws the effect and writes `<Category>/<Name>/` there: the `.uzvc`, `preview.png` and `sheet.png`. Nothing changes when the effect is broken |
| `uzvfx generate <source.json> --out <file.png>` | A texture: tiling noise, masks, cracks, lightning, ramps, flow maps, simulated smoke, fire and drops ([source](schemas/texture.schema.json)) |
| `uzvfx check <folder or .uzvc> --target niagara [--plan <file>]` | What Niagara gets as it is, approximated or not at all, without opening Unreal |
| `uzvfx export <folder or .uzvc> --target niagara --project <.uproject> [--folder /Game/VFX] [--engine <folder>]` | Systems in the Unreal project, read back and compared. The engine can also come from `UZVFX_UNREAL`. `over` in the answer names the material that the game puts over a character; `--stand-ins` exports also what only the preview shows |
| `uzvfx selftest [--out <folder>] [--validate] [--no-cache]` | Device, shaders, blend modes, drawing and read-back. `--validate` turns the D3D12 debug layer on, and any message fails the test |

The window is another program, so that `uzvfx` stays without one:

| Command | Description |
|---------|-------------|
| `uzvfx-view [folder or .uzvc]` | Opens the window. Without a path it shows `library/` beside the folder of the program. A file or a folder can be dropped on it |
| `uzvfx-view [folder or .uzvc] --screenshot <file.png> [--size 1600x900] [--time <seconds>] [--set night\|day\|review] [--camera near\|review\|game] [--panels] [--validate]` | The same picture without a window. `--panels` draws the panels too |

Planned:

| Command | Description |
|---------|-------------|
| `uzvfx new`, `render-recipe` | An effect from a template and parameters |

## File Formats

| File | Encoding | Content |
|------|----------|---------|
| `.uzvc` | ZIP, deflate | The whole effect: description, models, shaders, textures, preview |
| `manifest.json` | JSON | Identity, category, tags, and every file with its hash, origin and licence |
| `recipe.json` | JSON | Optional: the template and parameters that generated the effect |
| `effect.json` | JSON | Phases, emitters, curves, material layers, quality tiers |

```
flame.uzvc
├── manifest.json
├── recipe.json
├── effect.json
├── models/       GLB
├── shaders/      HLSL source of the material layers
├── textures/     PNG and EXR: masks, ramps, flipbooks
└── preview/      Poster, sheet of frames, measurements
```

An unpacked folder is equivalent to the file, so git shows readable changes. Details: [file format](docs/analysis/uzvfx-foundation/05-file-format.md).

## Effect Catalogue

Published effects live in `Assets3D\VFX\<Category>\<Name>\` and appear in the VFX tab of UzCatalog, the viewer of [UzToolbox](https://github.com/uzmigames/uztoolbox).

| Category | Content |
|----------|---------|
| **Biomes** | Level design: fire, fog, dust, water, portals |
| **Spells** | Casts, projectiles, areas, beams, auras |
| **Bosses** | Slams, warnings, storms |
| **Attacks** | Slashes, impacts, trails |

## Architecture

```
person / agent ──CLI, later MCP──→ uzvfx.exe
                                     │  core     recipe → effect → validate → pack         no GPU
                                     │  render   simulate → draw → sheet and measurements  off screen
                                     │
                                     ├──.uzvc, poster, sheet──→ Assets3D catalogue
                                     │
                                     └──build plan, assets────→ Unreal 5.9 adapter (Python)
                                                                build → verify → replace → review
```

- **Inner loop** — our renderer, about a second: change, draw, look
- **Outer loop** — Unreal, about a minute: export, check, final verdict

The render core is UzEngine's, as vendored by UzPainter. UzEngine's own VFX system is not used. More: [architecture](docs/analysis/uzvfx-foundation/06-architecture.md),
[render base](docs/analysis/uzvfx-foundation/12-render-base.md).

## Conventions

| Category | Convention |
|----------|------------|
| Units | Centimetres, seconds, degrees |
| Axes | Left-handed, +Z up, +X forward |
| Colour | Linear Rec. 709; masks and noises are linear, only colour textures are sRGB |
| Texture channels | Named by content; the exporter reorders them for the engine |
| Packages | Same input, same bytes |
| Reading | Strict: unknown fields, missing files and wrong hashes are errors |
| Assets | Origin and licence are required; nothing from another game may enter |

## AI-Driven Development

- **Agents are the first users** — typed operations, JSON reports and exit codes; no step needs a window
- **Rulebook** — tasks, decisions and memory via the `rulebook` MCP server ([`.mcp.json`](.mcp.json)). Rules live in [`AGENTS.md`](AGENTS.md) and [`AGENTS.override.md`](AGENTS.override.md); tasks in `.rulebook/tasks/`
- **Evidence** — every claim of the analysis points to a file, a measurement or a test; what was not tested is listed

## Quality

An effect passes five gates: the file, the engine, the movement, the look and the cost ([quality gates](docs/analysis/uzvfx-foundation/08-quality-gates.md)). The first three are automatic; the look is judged by the owner, on the Unreal picture.

### CI

| Workflow | Runner | Runs |
|----------|--------|------|
| `codespell.yml` | Ubuntu | Codespell on the tree |

GitHub-hosted runners have no suitable GPU and no Unreal, so `zig build gate` and the export checks run on the owner's machine. The comparison with Niagara is separate, because it needs Unreal and some minutes:
`python -B -m targets.niagara.tests.conformance <.uproject>` for the particles, `targets.niagara.tests.parity` for the materials, and `targets.niagara.tests.review_proof` for the review itself.

## Thirdparty Dependencies

Vendored in [`thirdparty/`](thirdparty/) from one commit of UzPainter, and Dear ImGui from its own release, with a hash per file. `python tools/vendoring/vendor.py check` fails when a file differs from its record. Attribution: [`NOTICE`](NOTICE).

| Package | Version | Licence |
|---------|---------|---------|
| UzEngine render core | commit `380c142e`, with UzPainter's 13 changes and [3 of our own](thirdparty/MODIFICATIONS.md) | Apache-2.0 |
| DirectX 12 Agility SDK | 1.619.2 | Microsoft; headers MIT |
| DirectX Shader Compiler | 1.9.2602 | NCSA, MIT, Microsoft |
| DirectX-Headers | 1.619.1 | MIT |
| DirectXMath | apr2025 | MIT |
| D3D12 Memory Allocator | 3.1.0 | MIT |
| Dear ImGui | 1.93.1 | MIT |
| spdlog | 1.17.0 | MIT |
| Tracy | 0.13.1 | BSD-3-Clause |
| SPIRV-Reflect | vulkan-sdk-1.4.309.0 | Apache-2.0 |
| Vulkan-Headers | 1.4.342 | Apache-2.0 |
| volk | vulkan-sdk-1.4.304.1 | MIT |
| Vulkan Memory Allocator | 3.2.1 | MIT |
| zlib | 1.3.2 | Zlib |

The Vulkan packages are there because the core does not compile without them; UzVFX uses DX12 only.

## Documentation

| Where | What |
|-------|------|
| [Art direction](docs/art-direction.md) | What an effect for Tales of Shadowland looks like, and what it never does |
| [Foundation analysis](docs/analysis/uzvfx-foundation/README.md) | Summary, index and evidence |
| [Effect playbook](docs/analysis/uzvfx-foundation/13-effect-playbook.md) | How each kind of effect is built; Houdini and Unreal practice |
| [Architecture](docs/analysis/uzvfx-foundation/06-architecture.md) | Components, material strategy, mapping to Niagara |
| [Execution plan](docs/analysis/uzvfx-foundation/11-execution-plan.md) | Tasks, order and exit tests |
| [Risks and decisions](docs/analysis/uzvfx-foundation/10-risks-and-decisions.md) | What is decided, open and untested |

## Contributing

Read the [foundation analysis](docs/analysis/uzvfx-foundation/README.md) and the rules in [`AGENTS.md`](AGENTS.md) first. Path of Exile 2 and Lost Ark are studied as references only: never commit a file,
texture, mesh or picture from them. Commits follow Conventional Commits (`feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`).

## License

[Apache License 2.0](LICENSE) — Copyright 2026 UzmiGames.
