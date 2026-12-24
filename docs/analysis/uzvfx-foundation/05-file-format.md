# 05 — The single file: `.uzvc`

**Owner's decision, 2026-12-23 (D1):** the extension is `.uzvc`, "c" for compressed. It is a ZIP with the models, the shaders, the textures and everything else that makes up the effect,
in one place.

**Built on 2026-12-23** (`phase1b_uzvc-package-core`). The exact fields, limits and defaults are in [`schemas/`](../../../schemas/), which `uzvfx` itself reads;
this file explains them. A complete example is [`tests/fixtures/brazier/`](../../../tests/fixtures/brazier/).

## F-028 — No engine-neutral particle format exists to adopt

- **Evidence:** the search found formats tied to their own runtime, such as Effekseer (`https://effekseer.github.io/en`) and PopcornFX. No
  common exchange format with import into Niagara, Godot and Unity was found.
- **Impact:** UzVFX defines its own format and one exporter per engine.
- **Confidence:** medium (based on a search, not on a full market survey).

## F-029 — A ZIP serves this file better than UzPainter's SQLite

- **Evidence:** `.uzp` is SQLite because it keeps a revision history and writes in transactions
  (`UzPainter\docs\architecture\09-project-file-format.md`, sections 1 and 4). A `.uzvc` is written whole and then **read** by others: Unreal's Python and
  `portal.py` read ZIP with the standard library, and any person can open it.
- **Compression:** UzPainter's ZIP writer only stores, without compressing (`src\store\bundle_codec.h`, method 0). UzVFX adds deflate with the zlib that UzPainter already vendors.
- **Impact:** every consumer can open the file without a UzVFX library. History stays in git, as the source is text.
- **Confidence:** high.

## Three levels, one file

| Level | What it is | Who writes it |
|---|---|---|
| **Recipe** | few artistic parameters over a template: "fire projectile, large, 0.9 s, abyssal palette" | person or agent |
| **Effect** | the full description: phases, emitters, curves, materials, attachments. Contains no engine names | generated from the recipe, or written directly |
| **Target** | what an exporter produced: Niagara system, material instances | only the exporter; never the source of truth |

The recipe and the effect are stored. The target is not stored: it can always be rebuilt.

## Contents

```text
flame.uzvc                   ZIP with deflate, entries sorted by name, fixed dates
├─ manifest.json             format, version, identity, category, list of every asset with its hash
├─ recipe.json               optional: template and parameters that generated the effect
├─ effect.json               the full engine-neutral description, with curves and gradients
├─ models/                   meshes (GLB)
├─ shaders/                  HLSL source of every material layer that the effect uses
├─ textures/                 masks, noises, ramps, flipbooks, motion vectors (PNG, EXR)
└─ preview/                  poster.png, sheet.png, report.json (measurements, exporter and engine version)
```

**The file is complete.** It opens, draws and exports on a machine that has only UzVFX and the target engine: no path to a library, no download. What is **not** inside: working files (`.blend`, `.hip`),
which the manifest only names as origin, and what an exporter produced, which can always be rebuilt.

**Compression.** PNG is already compressed and gains nothing (976 KB → 975 KB in the sheet of the spike), so PNG entries are stored. JSON and HLSL do shrink
(24.2 → 3.9 KB; 10.4 → 3.8 KB). The zlib version and level are fixed, because rule 2 depends on them.

**What the hashes cover.** The manifest has the SHA-256 of every model, shader and texture. The JSON files and the preview have no hash there: the checksums of the ZIP catch damage, and the hash of
the whole file identifies a version. After an asset is changed on purpose, `uzvfx pack --update-hashes` writes the new hash; nothing does it silently.

**Folder form.** The same files, unpacked. `sources/` may hold working files, such as the source of a generated texture; it never enters the package, and the report of `pack` lists what stayed out.
`uzvfx preview <folder> --out <folder>/preview` may write into the effect itself: the poster, the sheet and the report enter the package, and the rest stays out.

### Shaders in the package

- They are **source**, never compiled code: compiled shaders depend on the engine, its version and the graphics API.
- Each one is a layer function (F-039) with name, version, stage, inputs and hash. The contract is [`shaders/layers/layer.hlsl`](../../../shaders/layers/layer.hlsl): `void Name(inout Layer l, <inputs>)`,
  and nothing from outside its own text. The words `include`, `register` and the names of the resource heaps are refused, even in a comment. `effect.json` says which layers are used, in which order and with which values; the shader says how a layer is computed.
- **An old effect does not change when the library changes**, because it carries the version it was made with.
- On export, effects whose materials have the same layers with the same content share one master material. A layer that differs gives another master, and the report lists them, because each costs shader combinations.
- An effect may bring a layer of its own, written for it alone.
- An input is a number (`float` to `float4`), a whole `texture`, one `channel` of a texture, a `flipbook`: one channel, and the grid, the number of frames and the speed of its sheet, or a `book`: the
  same with all channels, for the sheet of a simulation. A flipbook with `loop` plays at its `fps`; without it, once over the life of the particle.
- Beside colour and opacity a layer may give `glow`, light of its own that neither a lamp nor the colour of the particle changes; `bump`, where lit smoke faces; `normal`, the relief of a lit surface; and `gloss`, how it shines.
  A lit sprite or ribbon that is seen through is smoke, unless a layer gives a `normal`: then it is a surface, as a drop of water is.
- Godot does not read HLSL as it is. The names and values of the layers in `effect.json` stay the neutral part, and each target translates or replaces the source.

```json
{
  "format": "uzvc", "version": 1,
  "id": "biomes/abyssal-brazier-flame", "name": "Brazier flame", "category": "Biomes",
  "tags": ["fire", "loop"], "importance": "cosmetic",
  "conventions": {"length": "cm", "time": "s", "angle": "deg", "up": "+Z", "forward": "+X", "handedness": "left", "color": "linear-rec709"},
  "assets": [{"id": "flame_book", "file": "textures/flame_book.png", "sha256": "3f…c1", "kind": "flipbook",
              "columns": 8, "rows": 8, "frames": 64, "fps": 30, "loop": true, "color_space": "linear",
              "channels": {"r": "density", "g": "temperature", "b": "edge", "a": "mask"},
              "origin": {"tool": "blender", "source": "sources/flame.blend", "license": "own"}},
             {"id": "layer.erosion", "file": "shaders/erosion.hlsl", "sha256": "a7…09", "kind": "layer", "layer_version": 1,
              "stage": "shape", "function": "Erosion", "inputs": [{"name": "threshold", "type": "float"}, {"name": "softness", "type": "float"}],
              "origin": {"tool": "uzvfx", "source": "shaders/layers/erosion.hlsl", "license": "own"}}]
}
```

## The effect

| Part | Content |
|---|---|
| `duration`, `loop`, `seed`, `bounds` | explicit, never guessed by the exporter |
| `parameters` | what the game may change while the effect plays: colour, intensity, scale, target point, how far a state has come. `preview` names a curve that our preview plays as the game would |
| `attachments` | named points: `root`, `hand_r`, `impact`; the project maps them to bones or sockets |
| `phases` | of kind `anticipation`, `cast`, `travel`, `impact`, `sustain` or `dissipation`: duration, and the second or the event that starts them |
| `emitters` | phase, importance, space, spawn, start values, simulation modules in order, renderers. Drawn in the order written |
| `materials` | an ordered stack of layers in fixed stages (below) |
| `curves` | shared curves, with 1 to 4 values per key, and interpolation `smooth`, `linear` or `step` |
| `tiers` | what changes at `low`, `medium` and `high`: spawn multiplier, emitters turned off (never one of `gameplay` importance), cheaper material |

**One value, five forms.** Every number of a module accepts a constant, a random range, a curve over life, a parameter, or an
attachment, where each makes sense. A curve runs from 0 to 1: over the phase in `spawn`, `life` and `init`, because a particle that is being born has no age yet, and over the life of the particle
everywhere else. This keeps the format small while covering "value over life", present in 81.0% of the PoE2 passes (F-004).

**Eleven simulation modules** in version 1: `acceleration`, `drag`, `curl_noise`, `vortex`, `attract`, `limit_speed`, `spin`, `scale_size`, `scale_color`, `scale_opacity` and `collide`, which is the floor of the effect. **Six renderers:** `sprite`,
`mesh`, `ribbon`, `decal`, `light` and `volume`. Both lists are closed and grow with the pilots.
A volume is a box that stands on its particle and is looked into, for fog and mist: `size` is its ground and `height` its height, and its material needs a layer that goes through it, as `mist` does.
A light has `on_smoke`: with `false` it leaves lit smoke alone, because a light inside a cloud shines through it as a ball.

**Ten shapes** in which particles are born: `point`, `disc`, `sphere`, `box`, `line`, `cylinder`, `cone`, `torus`, `grid` and `surface`, which is anywhere on a mesh, with its normal as the way out. A round one may be only an `arc` of so many degrees around forward, as for a slash or a
breath. Only `grid` has no chance: one particle after another takes the next place.

**Three ways to count.** `spawn` accepts a fixed number, a random range or a rate per second. PoE2 uses the three (F-001), so none of them is an extra.

**Born of others.** `{"from": "rocks", "at": "path", "rate": 20}` lets each particle of the emitter `rocks` leave particles behind on its `path`; `hit` and `death` give a `count` of them where it first touches
the floor of its `collide`, and where it ends. `inherit_velocity` and `inherit_color` say what they take from it. Both emitters have the same phase and the same space, and one that comes from another cannot give birth itself.

**One effect, many mixes.** `share` lets only a part of the particles of an emitter be born, by what the game has set: `[{"parameter": "fire"}, {"parameter": "ice"}]` gives none without fire or without ice, all with
both, and a part in between. `none` and `all` say at which values, so `{"parameter": "ice", "none": 1, "all": 0}` is what ice puts out. An emitter of which none are born costs next to nothing.

**On a creature.** A state such as burning or poison lives on a body that belongs to the game. In the package a mesh marked `carrier` stands for it:

| Emitter | In our preview | In the engine |
|---|---|---|
| with `stand_in` | drawn: the body, a lamp, a fire that the spell crosses | left out; `uzvfx export --stand-ins` brings them too, for the photographs of the review |
| that draws the `carrier` mesh, without `stand_in` | a cover over the body: char, rime, veins, blood | the overlay material of the character. So it is `local`, unmoved, and `alpha`, `additive` or `cover` |
| born on the shape `surface` of it | flames, drops, boils that come out of the skin | born on the character |

In Unreal the game attaches the system to the skeletal mesh component of the character: Niagara finds the skin there. The mesh needs `Allow CPU Access`, and `Support Uniformly Distributed Sampling` if its triangles
differ much in size. No system can put a material over a character, so `uzvfx export` names it by system in `over`, and the game does three things with a dynamic instance of it:

1. It sets `Began` to the time of the game in seconds, or `Seconds` at each moment by a clock of its own.
2. It gives the instance to `SetOverlayMaterial` of the mesh component, and takes it away when the state is over.
3. It sets the parameters of the effect, such as `amount`, in the instance as in the system.

A mesh has room for one overlay, so all covers of a system are one material. Two states at once need two components, or the game chooses the stronger one.

**What the words mean**, exactly, is in the descriptions of [`schemas/effect.schema.json`](../../../schemas/effect.schema.json): which way a rotation turns, where the top of a decal points, what `drag` and
`curl_noise` measure. Our renderer follows them, and `tests/test_preview_parts.py` checks the directions in the picture; an exporter has to give the same.

**Six blend modes:** `solid`, `masked`, `alpha`, `additive`, `cover` and `distort`. `cover` is premultiplied alpha, where one layer can darken and glow. The mode is always written in the file,
because an effect that is additive by omission is a common defect (F-041).

**Channels have names, not positions.** A texture says what each channel holds (`density`, `motion_x`, `light_top`), and the exporter reorders them for the engine. Six-way smoke has no
single order that is right in Unreal (`13-effect-playbook.md`, section 4).

**Material stages**, in this order: `coordinates` (tile, scroll, distort, polar, flipbook) → `source` (texture, noise, shape) → `shape` (mask, erode,
fresnel) → `color` (ramp, tint, intensity) → `fade` (soft against geometry, camera distance, over life) → `output` (blend, lighting,
refraction, vertex displacement). Several layers may share a stage and are applied in order.

```json
{
  "id": "flame_body", "phase": "burn", "importance": "important", "space": "local",
  "spawn": {"rate": 14}, "life": {"random": [0.7, 1.1]},
  "init": {"shape": {"kind": "disc", "radius": 18}, "position": {"attachment": "bowl"}, "size": {"random": [55, 80]}, "rotation": {"random": [-12, 12]}},
  "simulate": [{"module": "acceleration", "value": [0, 0, 140]}, {"module": "curl_noise", "strength": 35, "scale": 0.02}, {"module": "drag", "value": 0.8}],
  "render": [{"kind": "sprite", "material": "flame", "facing": "camera", "pivot": [0.5, 0.15]}]
}
```

## Rules

1. **Strict reading.** Unknown fields, missing assets, wrong hashes and wrong units are errors, reported with the file and the place of the field. Nothing is corrected silently. What is allowed but
   unusual, such as 120 particles in one frame or a curve that nothing uses, is a warning.
2. **Same input, same bytes.** Sorted keys and entries, fixed dates, fixed number format, fixed compression; so a hash identifies a version.
3. **Versioned.** `version` grows on any incompatible change, and the reader will migrate older files explicitly. There is only version 1, so no migration exists yet.
4. **Safe to open.** Names use only `a-z 0-9 _ - .`, without `..`, absolute paths or device names of Windows. At most 256 files, 256 MiB per file, 512 MiB in all, and 250 times of compression above
   1 MiB; these are checked before anything is unpacked. A shader is code: it may include nothing, it has at most 64 KiB, and it runs under the time limit of the GPU work.
5. **Origin on every asset.** Tool, source and licence are required. Nothing taken from PoE2 or another game may enter.
6. **An unpacked folder is equivalent.** `uzvfx pack` and `uzvfx unpack` convert between them, so git shows readable changes.
