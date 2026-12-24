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
│           smoke and fire, simulated, as flipbooks                       │  GPU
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
| `generate`: textures from their source | new | only for the simulations |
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

**One generated master for each structure, shared by all effects that have it.** The structure is the blend mode, lit or not, one or two sides, the kind of surface, the
sequence of layers, and which of their numbers belong to the particle. Everything else is in the instances.

- Each layer is one HLSL function, compiled by our renderer and placed as text in the `Custom` node of the master (F-039). One source, two hosts, and the same picture
  ([sheet](evidence/parity.png), [numbers](evidence/parity.json)).
- A master has its name from its content: `M_UZV_<Solid, Masked, Alpha, Glow, Cover or Distort>_<12 digits>`. It is never replaced, because another content has another name.
- Each master is one more set of shaders that the game compiles and loads, so the reports of `check` and `export` list them. This is the same number that a few masters with switches
  would need, and the layers may come in any order.
- Values that change per particle use the four dynamic parameters of Niagara, number after number in the order of the layers; 16 at most. The exporter compares what the
  material reads with what the emitter sets, because Niagara drops a missing one silently (F-018).
- A decal is a box that reads the depth of the scene, because Niagara's own decals take almost nothing from their particle.
- What is lit and can be seen through gets the light at each pixel ("Surface ForwardShading"). Unreal's cheaper modes keep the light in a grid with blocks of about 75 cm at the distance of our
  cameras, and 93% of the light of a small fire was lost in them. Smoke, which is a lit sprite or ribbon, has the shading model `Subsurface` and the normals of a ball or a tube; our
  renderer has the formula of that model. This costs more for each painted pixel, so lit smoke belongs in few, large sprites, and may be switched off in the low tier.

The first plan had five masters with a switch for each layer. Why it changed, and all measurements: `design.md` of the task `phase1d_niagara-material-library`.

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
| decal | mesh renderer with a box, see "Material strategy" |
| spawn, first values, noise, last step of the movement | modules of Epic |
| other simulation modules | "Set Parameters" with the formulas of our simulator, because Epic's modules have others |
| a value of ours that lives from step to step | named in the emitter's `AttributesToPreserve`, see below |
| parameters, attachments | user variables `User.*` |
| curve | dynamic input with curve keys (tested) |
| tier | quality levels and spawn scale of each emitter; importance is missing, it needs an effect type of the game |
| texture, mesh, material | `T_`, `SM_`, `MI_`, as in Assets3D; masters `M_UZV_`, in one folder for all effects |
| cheaper material of a tier | a second renderer that is on only at its quality levels |
| channels of a texture | reordered from the names in the format (`13-effect-playbook.md`, section 4) |
| phases started by an event | separate systems for cast, travel and impact, started by the game |

**Why separate systems for the phases:** a projectile leaves the hand and hits somewhere else, possibly never. Three small systems
match how PoE2 splits a skill (F-005) and do not need events between emitters, which were not tested.

**Particles that come from other particles** need no event either, which the toolset of Unreal could not add. Chance is the same sum in every emitter, so each child finds the way of the particle it comes from by
itself: it is born together with it, moves by the modules of that emitter without being seen, and at the hit, the end or its own point on the way it becomes itself. It costs the movement of particles that nobody sees yet, for as
long as the other one lives; so give a long-lived emitter few children.

**What Unreal forgets.** Niagara leaves out the particle attributes that nobody reads, and to find them it follows only the last writer of each value. When two of our formulas change
the velocity one after the other, what only the first one reads (such as a random drag) is lost after the first step, without a warning. So the exporter lists for each emitter what a step reads before it
writes it. Nothing else is kept, and the memory of a particle stays small.

**What "equal" means between our renderer and Niagara:** the same layers give the same picture for the same particle (parity sheet). Particles are the
same one by one, also where chance made them: the exporter writes the sums of our random numbers into Niagara ([evidence](evidence/niagara-conformance.json): place, speed, size, colour and age). `curl_noise` too is one field on both sides: the simplex noise that
Niagara computes with "Evaluated (Ultra)", so an ember or a snowflake takes the same way in the preview and in the game. An emitter in the space of the world meets another part of the field at each place of the level.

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
| `review` | the preview, and a verdict on the movement |
| `review --target niagara` | also the exported effect in Unreal, in the same scene: pictures, and a comparison with ours |
| `publish` | copy to the folder of the catalogue |

Exit codes follow the Toolbox: 0 passed, 2 a check failed, 1 invalid input. Each operation writes a JSON report. No operation opens a window: that is `uzvfx-view`, a program of its own over the same renderer (`12-render-base.md`, F-044).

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
