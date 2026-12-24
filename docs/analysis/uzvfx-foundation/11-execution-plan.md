# 11 — Execution plan

The order puts **one real effect through the whole chain first**, and only then widens. Each task has an exit test. The owner approved the
plan on 2026-12-23, and the tasks are in `.rulebook/tasks/`, where their progress is kept.

```text
Phase 1  the chain     1 render base ─► 2 package ─┬─► 3 effect renderer ──┬─► 5 materials ─► 6 review and gates ─┐
                                                   └─► 4 niagara adapter ──┘                                      ├─► 8 pilot: brazier
                                                         3 ─► 7 catalogue ────────────────────────────────────────┘
Phase 2  the quality   9 pilot: creature attack ─► 10 pilot: projectile spell
Phase 3  the scale     11 recipes and MCP ─► 12 cost measured in the game
Optional               13 smoke and fire baker, if D4 stays "no" and Blender is not enough
Later                  other targets: UzEngine, Godot, Unity
```

## Workstreams

Three streams, so that work can go on side by side. The letter in a rulebook id is the order inside the phase: tasks with the same letter do not wait for each other.

| Task | Rulebook id | Stream | Waits for |
|---|---|---|---|
| 1 | `phase1a_render-base` | A native | nothing |
| 2 | `phase1b_uzvc-package-core` | A native | the build skeleton of task 1 |
| 3 | `phase1c_effect-renderer` | A native | 1, 2 |
| 4 | `phase1c_niagara-build-adapter` | B Unreal | 2; its first two items wait for nothing |
| 5 | `phase1d_niagara-material-library` | B Unreal | 3, 4 |
| 6 | `phase1e_review-and-gates` | B Unreal | 5 |
| 7 | `phase1d_catalog-vfx-entries` | C content | 3 |
| 8 | `phase1f_pilot-abyssal-brazier` | C content | 6, 7; its flipbook can start earlier |
| 9 | `phase2a_pilot-creature-attack` | C content | 8, accepted by the owner |
| 10 | `phase2b_pilot-projectile-spell` | C content | 9 |
| 11 | `phase3a_recipe-library-and-mcp` | A and C | 10 |
| 12 | `phase3b_cost-measured-in-game` | B Unreal | 10 |

The optional task 13 is created only if its condition is met.

**Stop rule, changed by the owner on 2026-12-24.** Until then, phase 2 could start only when the owner had accepted the brazier in the engine. Now the features and the samples go on beside it:
`phase1g` (samples), `phase2c` to `phase2h` (features), `phase3c` and `phase3d`. What each one adds, and in which order: [niagara-coverage](../niagara-coverage/01-what-we-add.md).
The rule still holds for the two pilots, tasks 9 and 10. Task 13 became `phase2f_smoke-and-fire-flipbooks`, and was built without trying Blender first (F-045).

---

## Phase 1 — The chain, with one effect

### Task 1 — `render-base`

- **Why:** the owner chose UzEngine's render core as the common base, and everything native is built on the same toolchain (F-036, F-038).
- **What:** the repository skeleton in Zig 0.15.2 and C++23, with the render core and UzPainter's GPU layer brought in with their origin.
- **Items:**
  1. Build, tests, lint and quality gate in the repository that the owner creates (D5).
  2. Import of the core and the GPU layer with UzPainter's tooling: origin, hash list, log of changes. The projection fix of UzEngine is the first logged change.
  3. The core linked as a static library; a log that is really flushed (F-038).
  4. Drawing layer: graphics pipelines, blend modes, passes, indirect draw.
  5. `uzvfx selftest`: device, shader, drawing and read-back, as JSON.
- **Impact:** new code only; UzPainter and UzEngine are read, never written.
- **Exit:** the scene of the spike is drawn by the new code, byte-identical in two processes, with no message from the debug layer.

### Task 2 — `uzvc-package-core`

- **Why:** everything else reads or writes the single file, so its format must exist and be strict before any exporter (F-021, F-028, F-029).
- **What:** schemas of manifest and effect, strict validation, deterministic pack and unpack, and the operation registry behind the CLI.
- **Items:**
  1. Schemas of `manifest.json` and `effect.json`, with the five value forms, the material stages, named texture channels and shader layers.
  2. `validate`, with errors that name the field.
  3. `pack`, `unpack`, `inspect`, with deflate and the safety limits of `05-file-format.md`.
  4. Tests: same input gives the same bytes; every rule has a failing fixture; hostile archives are refused.
- **Impact:** new code only. Runs without a GPU.
- **Exit:** the hand-written brazier effect packs, unpacks and validates; two packs are identical byte by byte; Python's `zipfile` opens the result.

### Task 3 — `effect-renderer`

- **Why:** quality comes from many review rounds, and a round must take a second, not a minute (F-036).
- **What:** our renderer reads a `.uzvc` and writes poster, sheet and measurements.
- **Items:**
  1. Simulation of the modules that the brazier needs; sprites and meshes, then ribbons, distortion and decals.
  2. Material layers as HLSL functions without global names (F-039): ramp, erosion, scroll, distortion, fresnel, soft fade, flipbook.
  3. Review scene: floor half dark and half light, figure for scale, game camera, bloom and tone mapping.
  4. Measurements per frame: coverage, brightness, bounds, particles alive, overdraw.
  5. `generate`: noises, masks and gradients of `07-content-sources.md`.
- **Impact:** bounded by the limits of `12-render-base.md`: one effect, one scene.
- **Exit:** the brazier effect appears with its layers on and off, in about one second per run, and a change in one curve is visible in the sheet.

### Task 4 — `niagara-build-adapter`

- **Why:** the probe proved creation, but re-export crashes and module paths cannot be hard-coded (F-013, F-015, F-019).
- **What:** the Unreal 5.9 adapter in Python: build, verify by read-back and replace, driven by a build plan that the core writes.
- **Items:**
  1. **Prove the replacement first:** export twice over an asset used by a level, in new processes; the reference must survive.
  2. Scan of the engine into a module catalogue, with path, inputs and types.
  3. Build plan in the core and the mapping of `06-architecture.md`, starting from an empty system.
  4. Capability table and `check --target niagara`.
  5. Conformance test: read-back equals the plan, for each supported module, value form and renderer.
- **Impact:** uses an experimental API (D3). Grows out of `spikes/niagara-headless/`.
- **Exit:** the same `.uzvc` exported three times in a row leaves one correct asset, without a crash.

### Task 5 — `niagara-material-library`

- **Why:** PoE2 passes hold a median of 14 material layers, and this half of the exporter was never tested (F-003, F-030).
- **What:** the five master materials, built from the same HLSL layers as our renderer; instances; import of textures and meshes.
- **Items:**
  1. **Prove the shared layer first:** one erosion layer, same text in both, same picture.
  2. Import textures and meshes from the package with the right colour space, compression and scale.
  3. `M_UZV_Glow`, then `M_UZV_Distort`, then the other masters.
  4. Mapping of layers to instances; generated master for a layer that differs from the library; count of shader combinations.
  5. Check that every dynamic parameter is declared by its material.
  6. Parity sheet: each layer in our renderer beside Unreal, with the difference measured.
- **Impact:** new assets under one folder of the Unreal project.
- **Exit:** the parity sheet is accepted by eye, its tolerance is recorded, and the materials compile without warnings on the GPU.
- **Built:** one generated master for each structure instead of five with switches (`06-architecture.md`, "Material strategy").

### Task 6 — `review-and-gates`

- **Why:** the commandlet renders black, and the built-in preview has no scene, light or bloom (F-016, F-020, F-034).
- **What:** the final review in the full editor off screen, and the measured gates over both renderers.
- **Items:**
  1. Review level in Unreal, equal to our review scene: floor, figure, camera; frames picked around the peak.
  2. Functional measurements through `PreviewNiagaraSystemWithOptions`.
  3. Coverage, brightness and bounds over time compared between our renderer and Unreal.
  4. Gates 1 to 3 of `08-quality-gates.md` as a report with an exit code.
  5. Test with effects broken on purpose: empty, never ending, outside its bounds, loop with a jump.
- **Impact:** needs a machine with a GPU; the first run compiles shaders and is much slower.
- **Exit:** every broken effect is caught, and a good one passes.

### Task 7 — `catalog-vfx-entries`

- **Why:** the VFX tab exists and is empty (F-024, F-035).
- **What:** `uzvfx publish` and `vfx_entries()` in the panel of Assets3D. Needs task 3 for the pictures, not Unreal.
- **Items:**
  1. `publish` writes the `.uzvc`, the poster and the sheet to the agreed folder (D2).
  2. `vfx_entries()` and the categories in `index()`, agreed with the session that works on `portal.py`.
  3. Check how the viewer draws the steps of an effect.
  4. Test with a valid effect and a broken file.
- **Impact:** changes the Assets3D repository; no change in the viewer.
- **Exit:** the brazier appears in the tab, in its category, with its sheet.

### Task 8 — `pilot-abyssal-brazier`

- **Why:** the first real effect shows whether the chain reaches the quality, not only whether it works. The dungeon already asks for it (F-027).
- **What:** flame, embers, ash and heat distortion for the standing fire basket, placed in the Abyssal Dungeon.
- **Items:**
  1. Reference sheet of PoE2 fires, for review only.
  2. Flame flipbook made in Blender, or in Houdini if D4 allows it.
  3. Effect in layers, as in the recipe for fire of `13-effect-playbook.md`.
  4. Review rounds with gate 4, each with its sheet and what changed.
  5. Placement in the level, following the owner's note on the light.
- **Impact:** adds actors to a level of another project; agree with its session.
- **Exit:** **the owner accepts it in the engine.**

---

## Phase 2 — The quality

### Task 9 — `pilot-creature-attack`

- **Why:** attacks need shapes that follow the animation, which the brazier does not test (F-002, F-026).
- **What:** a slash with trail, distortion, impact and ground mark, driven by the clip markers of one creature.
- **Items:**
  1. Slash meshes and ribbons, with coordinates along the motion.
  2. Attachment points mapped to sockets; phases bound to `AnimNotify_<marker>`.
  3. Impact with flash, sparks, dust and decal.
  4. Review at game speed, with the animation.
- **Impact:** needs the creature chosen by the owner (D8).
- **Exit:** accepted by the owner, in time with the animation.

### Task 10 — `pilot-projectile-spell`

- **Why:** a spell is a set of effects in sequence, the central case of the project (F-005).
- **What:** cast, travel and impact as three systems from one `.uzvc`, in two elements.
- **Items:**
  1. Phases exported as separate systems with shared parameters.
  2. Travel with core, trail and light; impact with shockwave, debris and dissipation.
  3. A second element made only with parameters, palette and textures.
  4. A small test actor that fires it.
- **Impact:** freezes version 1 of the format, after a check against what Godot, Unity and Niagara can express.
- **Exit:** both elements accepted, the second without a new template.

---

## Phase 3 — The scale

### Task 11 — `recipe-library-and-mcp`

- **Why:** many effects at a constant level come from templates and a shared library, as in PoE2 (F-006).
- **What:** recipes extracted from the accepted pilots, and the MCP server over the same operation registry.
- **Items:**
  1. Recipes: loop fire, slash, projectile, area burst, aura, ground mark.
  2. Library with search by tag, element and technique.
  3. MCP tools from the registry; GPU work in a child process; a repeated request does not repeat the work.
  4. Batch: a list of recipes gives packages, previews and a report.
- **Impact:** no new export path.
- **Exit:** an agent makes a new spell from a recipe to the catalogue, without touching the engine by hand.

### Task 12 — `cost-measured-in-game`

- **Why:** no budget was measured, and a crowded fight is the worst case (F-008, F-010).
- **What:** measured limits per importance and quality tier, replacing the starting values.
- **Items:**
  1. Stress scene with many effects at the game camera, on the target hardware.
  2. CPU and GPU time and overdraw per effect, with Unreal Insights and the *Quad Overdraw* view.
  3. Effect types and tiers by importance; systems pooled.
  4. Gate 5 with the measured limits.
- **Impact:** may ask for changes in accepted pilots.
- **Exit:** the stress scene holds the frame rate that the owner defines.

---

## Optional — Task 13 — `smoke-and-fire-baker`

- **Why:** Houdini has no licence here (F-032), and fire and smoke of high quality need simulated flipbooks.
- **When:** only if the flipbook made in Blender for task 8 is not accepted, and D4 stays "no".
- **What:** a small gas simulation on the GPU that writes flipbook, motion vectors and light from several directions.
- **Exit:** its flame is chosen over the Blender one, side by side.

## Later — Other targets

Each one is a new capability table, an exporter and the same conformance fixtures. UzEngine waits until its own VFX part is decided, because the current one is experimental (F-022).
Nothing in phases 1 to 3 waits for them.
