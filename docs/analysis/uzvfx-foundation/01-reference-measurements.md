# 01 — What the PoE2 effects are made of

The owner set Path of Exile 2 as the quality reference. This file measures how its effects are built, so that "PoE2 level"
becomes something UzVFX can be designed for. No game file or game data was copied: the output holds only counts, percentiles
and technique names.

- **Script:** `tools/research/poe2_fx_survey.py`, on top of the readers of `E:\UzmiGames\Assets3D\Tools\poe2-viewer`.
- **Output:** [evidence/poe2-fx-survey.json](evidence/poe2-fx-survey.json), called "survey" below.
- **Scope:** 38,286 effect files (`.pet`) of the local install in four groups; 1 file could not be parsed. Two runs gave the
  same numbers.
- **Second pass:** `tools/research/poe2_anatomy.py` → [evidence/poe2-anatomy.json](evidence/poe2-anatomy.json), called "anatomy" below. It covers
  2,029 player and 1,685 environment effects that have GPU emitters, by kind of effect. It **corrects** two numbers of the survey: particle counts (F-001) and distortion (F-042).

| Group | Effects | Emitters p50 / p90 | Mesh emitters | Continuous |
|---|---|---|---|---|
| Player and shared spells | 3,593 | 2 / 8 | 60.1% | 22.1% |
| Monster spells | 17,289 | 3 / 9 | 62.3% | 15.3% |
| Environment | 2,697 | 2 / 7 | 59.2% | 32.5% |
| Cosmetic | 14,707 | 3 / 9 | 61.4% | 28.9% |

*p50 is the middle value; p90 means that 90% of the effects are at or below it. All columns except "Effects" and
"Emitters" cover GPU emitters only. Do not use the particle counts of the survey file: see F-001.*

## F-001 — Half of the emitters draw one or two elements

- **Evidence:** anatomy, `all_player_spells.particles_per_emitter`: p25 1, p50 2, p75 16.5, p90 64, p99 640. Per effect: p50 21, p90 241.
  Environment: p50 34, p90 391 per effect.
- **Correction:** the survey read only the fixed count and gave p50 1 and p90 16 per emitter. A third of the emitters of player spells count in another way (random range 24.1%, rate 9.0%), and
  the survey took them as 0. The rate is converted with the average life of the particle; 3.1% use an expression and are left out.
- **Impact:** an effect is **one or two hero shapes** (a slash, a ring, a flash) and a supporting spray of tens of particles. UzVFX must be good at composing unequal elements. A design built
  around large simulations would aim at the wrong target.
- **Confidence:** high.

## F-002 — Six of ten emitters draw a mesh, not a sprite

- **Evidence:** survey, `emitter_kind_%`: mesh 60.1%, sprite 39.9% for player spells; 59 to 62% mesh in every group.
  `facing_%`: 53.8% of the emitters do not turn towards the camera; 16.4% face the camera.
- **Impact:** mesh import and mesh renderers belong in the first version. A sprite-only first version cannot reach the reference.
- **Confidence:** high.

## F-003 — The look is a deep material over very few textures

- **Evidence:** survey, `material_layers_per_pass`: p50 14, p90 19, max 36. `textures_per_pass`: p50 1, p90 3.
- **Impact:** GGG builds a pass from about 14 small steps (mask, move the coordinates, colour ramp, fade over life, soften
  against geometry) and usually one texture. The material model is therefore as important as the particle model, and
  UzVFX describes it as an **ordered stack of layers** (`05-file-format.md`).
- **Confidence:** high for the counts. Some layers are switches (`DisableZWrites` 61.5%, `DisableLighting` 46.0%), so fewer
  than 14 of them shape the picture.

## F-004 — A short list of techniques covers most passes

Share of player spell passes, by technique name (survey, `technique_%_of_passes`):

| Technique | Share | What it does |
|---|---|---|
| Value over life | 81.0% | size, alpha, colour or mask driven by the age of the particle |
| Colour ramp | 45.0% | a grey texture coloured through a gradient |
| Soft particle | 33.7% | fades where it meets geometry |
| Flipbook | 16.4% | animated frames in one texture |
| Fresnel | 16.2% | brighter or clearer at the edges of a mesh |
| Alpha from luminance | 10.1% | dark areas become transparent |
| Vertex displacement | 8.3% | the mesh itself moves |
| Refraction | 7.5% by name; **14.6% by blend mode** (F-042) | bends or blurs the picture behind it |
| Six-point lighting | 3.8% (7.3% in environment) | smoke that reacts to light direction |
| Scrolling coordinates | 3.8% | texture flows over the surface |

- **Impact:** this is the feature list, in order, for the material library.
- **Confidence:** medium. The classes come from patterns over the names of the graphs. **Dissolve reads 0.8% and is probably
  under-counted:** erosion most likely lives in `ALPHA_Lifetime_Mask_Texturing` (36.2% of passes), which is an inference.

## F-005 — Effects are short and composed of few parts

- **Evidence:** survey: particle life p25 0.35 s, p50 0.8 s, p90 4.0 s for player spells; render passes per effect p50 3,
  p90 10; techniques per effect p50 4. A player skill folder holds a median of 4 `.pet` files (p90 13).
- **Impact:** a "spell" is a **set** of small effects in sequence, so the format needs phases (cast, travel, impact), not one
  large particle system.
- **Confidence:** high for the numbers; medium for the reading of folders as skills.

## F-006 — The library is reused heavily

- **Evidence:** survey, `textures.distinct` 1,047 and `meshes.distinct` 530 for 3,593 player effects. One texture is used by up to
  981 effects. Longest side: 512 (33.0%), 1024 (28.0%), 2048 (18.3%), 256 (17.8%).
- **Impact:** the first content investment is a **curated library** of masks, noises, ramps, flipbooks and meshes. Making new
  textures for every effect would cost more and look less consistent.
- **Confidence:** high.

## F-007 — A vocabulary of about 80 simulation modules is enough; materials need composition

| Most used N modules | Emitters fully covered (simulation) | Passes fully covered (material) |
|---|---|---|
| 40 | 54.8% | 3.8% |
| 80 | 78.8% | 27.7% |
| 120 | 89.3% | 40.7% |
| 240 | not needed | 73.8% |

- **Evidence:** survey, `update_vocabulary` (421 distinct) and `material_vocabulary` (992 distinct).
- **Impact:** simulation can be a closed list that grows slowly. The material side needs parameterised layers instead of one
  layer per variation: GGG repeats many layers in prelight and texturing variants, which inflates its count.
- **Confidence:** high for the counts, medium for the conclusion on materials.

## F-008 — Every effect declares how important it is

- **Evidence:** survey, `culling_priority_%`: Gameplay 55.1%, Important 22.6%, Cosmetic 22.1%.
- **Impact:** importance is a **required field** in UzVFX. The exporter maps it to a Niagara effect type, which decides what is
  dropped first in a crowded fight.
- **Confidence:** high.

## F-041 — The look is alpha first, additive on top

- **Evidence:** anatomy, `blend_%_of_passes` of player spells: alpha 48.2%, purely additive 14.9%, additive with cover 11.7%, distortion or blur 14.6%, solid 6.0%, not found 4.5%.
  48.4% of the effects combine a layer that covers with a layer that adds light. Level fire is the exception: additive with cover 31.1%.
- **Impact:** an effect made only of additive sprites is the usual sign of amateur work, and it vanishes on a light floor. The main master material uses premultiplied alpha, which does both.
- **Confidence:** medium-high. The mode is taken from the first graph of the material that declares one, which is an assumption about how the game resolves it.

## F-042 — Distortion is a main tool

- **Evidence:** anatomy, `effects_with_blend_%`: 36.2% of the player effects have a distortion or blur pass; 64.7% of the slams, 43.2% of slashes and strikes, 53.7% of the level fires.
- **Impact:** the distortion material is the second one to be built, not a late extra.
- **Confidence:** medium-high, same assumption.

## Limits of this survey

- It reads files, not the screen: it says how effects are built, not how they look or what they cost.
- Trails (`.trl`, 6,500 files) were counted, not analysed in depth. The median trail file holds 2 trails.
- Lost Ark was not measured; there is no local install or reader (`02-aaa-craft-practices.md`, F-012).
