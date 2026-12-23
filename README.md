# UzVFX

**Headless creation of game visual effects: one engine-neutral file, exported to the engine.**

UzVFX is made to be operated by AI agents and automated pipelines. An effect (spell, attack, fire, fog, portal) is described once, packed with its models, shaders and textures in a
single `.uzvc` file, and exported to the target engine. The first target is **Niagara, in Unreal Engine 5.9**. The quality reference is Path of Exile 2 and Lost Ark.

> **Status: planning.** The analysis is finished and two feasibility tests passed. There is no product code and no release yet; everything under "How it will work" is design.

## How it will work

```text
recipe ─► effect ─► .uzvc ─┬─► our renderer     preview in about a second, no window
                           ├─► Niagara (UE 5.9) final look, approved in the engine
                           └─► Toolbox catalogue, listed by category
```

- **Headless.** Everything runs from the command line, and later through MCP. No operation opens a window.
- **Engine-neutral.** The file has no Niagara names. Godot, Unity and UzEngine can be added later as new exporters.
- **One implementation per material layer.** The same HLSL function runs in our renderer and in Unreal, so the preview and the final look stay close.
- **Shared base.** The render core comes from UzEngine, as in UzPainter: C++23, Zig 0.15.2 and DirectX 12.
- **Judged by eye.** Automatic checks catch broken effects, not dull ones. An effect is finished when it is accepted in the engine.

## The `.uzvc` file

A compressed ZIP with everything that makes up the effect. No outside library is needed to open, draw or export it.

```text
flame.uzvc
├─ manifest.json   identity, category, list of files with hash, origin and licence
├─ recipe.json     template and parameters (optional)
├─ effect.json     phases, emitters, curves and materials
├─ models/         GLB
├─ shaders/        HLSL source of the material layers
├─ textures/       PNG and EXR: masks, ramps, flipbooks
└─ preview/        poster, sheet of frames and measurements
```

Details: [the file format](docs/analysis/uzvfx-foundation/05-file-format.md).

## What was tested

| Test | Result |
|---|---|
| Create, save and read back a Niagara system in Unreal 5.9 without opening the editor | passed |
| Draw 900 particles off screen with UzEngine's render core | passed, 0.72 s for the whole run on an RTX 4090 |
| Same pictures in repeated runs of our renderer | passed, byte for byte |
| Export materials, textures and meshes to Unreal | **not tested yet**; the largest open risk |

## Roadmap

| Phase | Content |
|---|---|
| **1. The chain** | render base, `.uzvc` package, renderer, Niagara export, materials, catalogue, and a first real effect: a brazier |
| **2. The quality** | a creature attack and a projectile spell |
| **3. The scale** | library of recipes, MCP server, cost measured in the game |

The twelve tasks, each with its exit test, are in the [execution plan](docs/analysis/uzvfx-foundation/11-execution-plan.md).

## Documentation

| Start here | |
|---|---|
| [Foundation analysis](docs/analysis/uzvfx-foundation/README.md) | summary and index of the 13 files |
| [Effect playbook](docs/analysis/uzvfx-foundation/13-effect-playbook.md) | how each kind of effect is built, with Houdini and Unreal practice |
| [Architecture](docs/analysis/uzvfx-foundation/06-architecture.md) | components, materials and the mapping to Niagara |
| [Render base](docs/analysis/uzvfx-foundation/12-render-base.md) | what is taken from UzEngine and UzPainter, and what is not |
| [Risks and decisions](docs/analysis/uzvfx-foundation/10-risks-and-decisions.md) | what is decided, open and untested |

## Repository

```text
docs/analysis/   the analysis and its evidence
spikes/          feasibility tests, not product code
tools/research/  scripts that measured the reference
.rulebook/       project rules and learnings
```

The spikes and the research scripts contain paths of the development machine (Unreal 5.9, UzPainter, Assets3D). They are kept as evidence and do not run elsewhere without changes.

## Content rule

Path of Exile 2 and Lost Ark are studied as references only. Nothing from them, or from any other game, enters this repository or a `.uzvc`: the measurements hold counts, shares and
percentiles. Every asset records its origin and licence.

## License

Not defined yet.
