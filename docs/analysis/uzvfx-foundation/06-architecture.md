# 06 — Architecture

A proposal built on two tested paths: Niagara without the editor (`03-niagara-5.9-headless.md`) and effects drawn by UzEngine's render core
(`12-render-base.md`). The owner chose the render base on 2026-12-23.

```text
 person / agent
      │  CLI · MCP (later)
      ▼
┌──────────────────────── uzvfx.exe (C++23, Zig) ─────────────────────────┐
│ operation registry                                                      │
│ core    : recipe → effect → validate → pack (.uzvc) → plan for target   │  no GPU
│ generate: noise, masks, ramps and flow maps, as PNG                     │  no GPU
│ render  : simulate → draw → sheet, measurements                         │  GPU, off screen
└───────────────┬────────────────────────────────┬────────────────────────┘
                │ build plan (JSON) + assets     │ .uzvc + poster + sheet
                ▼                                ▼
   Unreal 5.9 adapter (Python)           Assets3D catalogue
   1 build   : commandlet                portal.py lists it
   2 verify  : new process, read back
   3 replace : new process, swap assets
   4 review  : full editor, off screen ──► sheet of the final look + report.json
```

**Two loops.** The inner loop is ours and takes about a second: change, draw, look. The outer loop goes through Unreal and takes about a minute: export, check, final verdict.
An effect enters the outer loop only when it already looks right in the inner one.

## The parts

| Part | Base | Needs a GPU |
|---|---|---|
| `core`: model, validation, package, recipes, plan | new; JSON and hash code from UzPainter, compression with its zlib (F-038) | no |
| `gpu`: device, queue, shader cache, read-back | UzPainter's GPU layer over the vendored UzEngine core | yes |
| `generate`: textures from their source | new | no |
| `render`: simulation, sprites, meshes, ribbons, decals, distortion, review scene, bloom | **new**; nothing comes from UzEngine's VFX part | yes |
| `layers`: one HLSL function per material layer | **new**; shared with Unreal (F-039) | – |
| `targets/niagara` | new, grows out of `spikes/niagara-headless/` | preview only |

`validate`, `pack` and `check` must run on a machine without a GPU. Work on the GPU runs with a time limit and, once there is an MCP server, in a child process, as in UzPainter, so
that a driver failure does not take the server down.

## F-030 — Half of the exporter is materials, not Niagara

- **Evidence:** 14 material layers per pass at the median against 3 simulation modules per emitter (survey, F-003 and F-007). The Niagara probe
  covered systems only. Creating material graphs by script already works in Assets3D
  (`Environments\Abyssal Dungeon\Project\arena\unreal\ue_materials.py:41-55`, including `Custom` nodes).
- **Impact:** materials get their own phase and their own tests. This is where the remaining technical risk is.
- **Confidence:** high.

### Material strategy

A **small set of master materials with instances**, not one generated material per effect. The same five exist in our renderer:

| Master | Use | Order of work |
|---|---|---|
| `M_UZV_Glow` | unlit, premultiplied alpha: one material can brighten and darken, so flame core and dark edge share a draw | 1 |
| `M_UZV_Distort` | refraction and blur of the picture behind. Present in 36% of the PoE2 player effects (F-042) | 2 |
| `M_UZV_Surface` | lit, masked: debris, rock, ice | 3 |
| `M_UZV_Decal` | ground marks | 4 |
| `M_UZV_Smoke` | lit translucent, flipbook and six-way | 5 |

- Each layer is one HLSL function, compiled by our renderer and placed as text in a `Custom` node of the Unreal master (F-039). One source, two hosts.
- Layers are switched on per instance. Each different set of switches compiles another shader, so the exporter **counts and reports them**.
- A layer stack that a master cannot express is an export **error** that names the layer. A generated master is made only for a layer that is not in the library, or that has another version in the package
  (`05-file-format.md`, "Shaders in the package").
- Values that change per particle use the dynamic parameters of Niagara. Their meaning is fixed for all masters, because a missing one is dropped silently (F-018):

| Slot | x | y | z | w |
|---|---|---|---|---|
| 0 | erosion | intensity | distortion | ramp offset |
| 1 | scroll U | scroll V | random | frame offset |
| 2, 3 | free, declared by the effect | | | |

## F-031 — Each target declares what it supports

- **Evidence:** Niagara has gaps on this path (F-018); Godot, Unity and UzEngine will each have their own.
- **Impact:** every exporter ships a **capability table**: supported, approximated or missing, the last two with a note in the report. `uzvfx check --target niagara`
  answers before Unreal is opened. A missing feature does not stop the export. No feature is ever dropped without a message. Our renderer has the same table, so a preview never hides a missing feature.
- **Confidence:** high.

## How the effect becomes Niagara

| UzVFX | Niagara 5.9 |
|---|---|
| effect | `NS_<Name>`, one system |
| emitter with several renderers | one emitter with the same renderers (F-010); a copy for each one that needs other attributes, such as a second light |
| up to about 100 particles alive, or a ribbon, light or decal | CPU simulation |
| more | GPU simulation with fixed bounds |
| spawn, first values, noise, last step of the movement | modules of Epic |
| other simulation modules | "Set Parameters" with the formulas of our simulator, because Epic's modules have others |
| parameters, attachments | user variables `User.*` |
| curve | dynamic input with curve keys (tested) |
| tier | quality levels and spawn scale of each emitter; importance is missing, it needs an effect type of the game |
| texture, mesh, material | `T_`, `SM_`, `MI_`, as in Assets3D |
| channels of a texture | reordered from the names in the format (`13-effect-playbook.md`, section 4) |
| phases started by an event | separate systems for cast, travel and impact, started by the game |

**Why separate systems for the phases:** a projectile leaves the hand and hits somewhere else, possibly never. Three small systems
match how PoE2 splits a skill (F-005) and do not need events between emitters, which were not tested.

**What "equal" means between our renderer and Niagara:** the same layers give the same picture for the same particle (parity sheet). The path of each random particle does not have to
match; coverage, brightness and bounds over time do, within a tolerance measured in task 6. Particles without chance are compared one by one
([evidence](evidence/niagara-conformance.json)): place, speed, size, colour and age.

## Operations

| Operation | Result |
|---|---|
| `new`, `render-recipe` | an effect from a template and parameters |
| `validate` | errors with the path of the field |
| `pack`, `unpack`, `inspect` | the single file and its folder form |
| `preview` | poster, sheet and measurements by our renderer, without Unreal |
| `generate` | noise, masks, ramps and flow maps |
| `check --target` | capability report, without opening the engine |
| `export --target niagara` | assets in the Unreal project and a report |
| `review --target niagara` | sheet of the final look in Unreal |
| `publish` | copy to the folder of the catalogue |

Exit codes follow the Toolbox: 0 passed, 2 a check failed, 1 invalid input. Each operation writes a JSON report. No operation opens a window.

## Folders

```text
UzVFX/
├─ src/             core, gpu, render, registry, CLI, MCP
├─ shaders/layers/  one HLSL function per material layer, used by our renderer and by Unreal
├─ targets/niagara/ build, verify, replace, review; module catalogue; masters
├─ library/         recipes, curves, ramps, textures and meshes of our own
├─ schemas/         JSON Schema of manifest, recipe and effect
├─ thirdparty/      render core and libraries, each with origin, hashes and log of changes
├─ tests/           fixtures, package tests, conformance per target, parity sheets
├─ tools/           research scripts, import of third-party code
└─ docs/
```

## Left out on purpose

- **UzEngine's VFX part** (`runtime\engine\vfx`): the owner's direction. Its render core is the base; its particle system is not.
- **A general renderer.** Ours draws one effect in one review scene (`12-render-base.md`, limits).
- **Own Unreal plugin in C++.** The Python path works. It is reconsidered if compile waiting, speed or an API change demands it.
- **Graphical editor.** The owner asked for 100% headless at first.
