# What of Niagara UzVFX covers, adds and leaves out

Asked by the owner on 2026-12-24: map everything, so that our effects have as many means as possible. Base: the modules that Unreal 5.9 really has, read from the engine
([`targets/niagara/catalogue/ue-5.9.json`](../../../targets/niagara/catalogue/ue-5.9.json)), not from memory.

## Result

| Of the 265 modules of Niagara | Number | Share |
|---|---|---|
| **Have:** the format gives the same | 74 | 28% |
| **Planned:** in a task, below | 87 | 33% |
| **Left out:** with a reason | 104 | 39% |

Of the 161 that matter for an effect, **74 are there (46%)**. When the tasks below are done, all 161 are. The list, module by module, is
[`evidence/modules.json`](evidence/modules.json); [`tests/test_coverage.py`](../../../tests/test_coverage.py) fails if a module of the engine has no decision.

- **How it was judged:** by what a module does for an effect, read from its name, inputs and description. An old version of a module counts as the new one. It is a judgement, not a measurement: what is
  measured is in the conformance and parity files of the [foundation](../uzvfx-foundation/evidence/).
- **100% is not a goal.** What is left out is debugging, sound, blueprints, helpers of other modules, and resources that only Unreal has. An effect that used them could not go to Godot or Unity.

## Files

| File | Content |
|---|---|
| [01-what-we-add.md](01-what-we-add.md) | Every feature to come, why, in which task, and with which part of Niagara |
| [02-samples.md](02-samples.md) | The samples, what each one proves, and which feature it waits for |
| [evidence/modules.json](evidence/modules.json) | Module by module |

## Renderers

| Niagara | UzVFX |
|---|---|
| Sprite, mesh, ribbon, light, decal | have |
| Volume | started: a box with a march through it, ours; its cost in Unreal is to be measured in `phase3c_volumes` |
| Component | left out: it starts objects of the game; the game does that |
| Geometry cache | left out: a format of one engine. Mesh animation kept in a texture gives the same (`phase2g`) |

## Values: 280 dynamic inputs

Niagara builds a value from small operations. Our format gives every value one of five forms (number, random, curve, parameter, attachment), and the exporter writes the expression. That covers the groups
random, range, curve, scale by curve, arithmetic, angles, rotation, vectors and conversion. Values by distance to the camera and by level of quality come with `phase2e` and `phase3d`; values
from a bone or a socket with `phase2g`. Arrays, matrices, split screen and identifiers are left out.

## Sources of data: the data interfaces

| Group | State |
|---|---|
| Curves, curl noise, camera, sprite, mesh and ribbon renderer, emitter and system properties | have, used by the exporter |
| Collision query, asynchronous trace, particle reader | `phase2c` |
| Spline, ribbon | `phase2d` |
| Static mesh, skeletal mesh, socket | `phase2g` |
| Material parameter collection, for the wind of a level | `phase2h` |
| Volume texture | `phase3c` |
| Platform set, data channels (many small bursts through one system) | `phase3d` |
| Grids, neighbour grids, render targets, simulation cache | left out at run time. `phase2f` simulates smoke and fire once and keeps the pictures: the reference does the same, and it costs a texture instead of a simulation for every effect on the screen |
| Audio, blueprint export, actors, physics bodies, user interface, mouse, landscape, distance fields, G-buffer | left out: the game, or one engine only |
