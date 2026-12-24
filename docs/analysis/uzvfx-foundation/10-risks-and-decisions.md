# 10 — Risks and decisions

## Risks

| Risk | Chance | Effect | Answer |
|---|---|---|---|
| Effects work but look generic | high | high | a pilot is accepted by the owner before the next one starts; library first; review beside the reference (gate 4); one-second loop to allow many rounds |
| Materials are harder to express than systems (F-030) | low | high | answered: all thirteen layers are exported and compared (`evidence/parity.json`); a new layer gets a cell in that test |
| Our preview and Unreal show different pictures | low | high | same HLSL text in both (F-039), parity sheet (`evidence/parity.png`), each reviewed effect compared in the same scene (`evidence/niagara-review.json`), final verdict always in Unreal |
| Our renderer grows into a project of its own | medium | high | the limits of `12-render-base.md`; tasks 3 and 4 are independent, so Niagara never waits for it |
| Epic changes the experimental API (F-014) | medium | medium | thin adapter, pinned to 5.9, conformance test before an upgrade |
| Re-export breaks references or crashes (F-015) | medium | high | staging name and replacement from a new process; first item of task 4 |
| Too many shader combinations | medium | medium | one master for each structure of layers, shared by all effects and counted in each report |
| Effects too heavy in a real fight | unknown | high | measured in the game scene in task 12; importance required from the start |
| The format takes the shape of Niagara | low | medium | no Niagara names in the schema; our renderer is a second reader from the first day (F-040) |
| Three copies of the render core drift apart (engine, Painter, VFX) | high | low | origin and log of changes in each copy; D9 |
| Two sessions change `portal.py` at once | medium | low | agree before task 7 |

## Decided

| # | Decision | By |
|---|---|---|
| D1 | The file is `.uzvc`, "c" for compressed: a ZIP with models, shaders, textures and everything else that makes up the effect | owner, 2026-12-23 |
| D2 | Effects live in `Assets3D\VFX\<Category>\<Name>\`; categories Biomes, Spells, Bosses, Attacks. Spells are grouped by element: `Spells\Lightning\<Name>\`, field `group` of the manifest | owner, 2026-12-23 and 2026-12-24 |
| D5 | UzVFX becomes a git repository, created by the owner | owner, 2026-12-23 |
| D7 | The render base is UzEngine's core as vendored by UzPainter: C++23, Zig 0.15.2, DX12. UzEngine's VFX part is not followed. Each piece is taken only if useful | owner, 2026-12-23 |

## Decisions for the owner

The plan can start with the defaults.

| # | Question | Default used in this analysis | Needed before |
|---|---|---|---|
| D3 | Depend on an experimental Epic API, pinned to 5.9? | yes, behind an adapter | task 4 |
| D4 | Is there a Houdini licence to activate? | plan without Houdini | task 8, optional |
| D6 | Moving pictures in the catalogue | still sheet first | after the pilots |
| D8 | First pilot, and which creature gets the attack effect | brazier of the Abyssal Dungeon; creature to be named by the owner | tasks 8 and 9 |
| D9 | One shared repository for the render core, used by Painter and VFX, instead of a copy in each? | copy now, as UzPainter did; decide after the pilots, when it is known what both really share | not blocking |

## Not tested in this analysis

- lit materials in the light of a real level: they were compared in the review scene, with one sun, a sky and the lamps of the effect;
- replacing a system that an animation uses; one that a level uses was tested (`evidence/niagara-replacement.json`);
- simulation stages, events between emitters, lightweight emitters;
- an effect in a real level, with its shadows, fog and exposure;
- any cost on the target hardware;
- in our renderer: sorting, textures with mips, Vulkan, and UzEngine's bloom at run time;
- UzEngine, Godot and Unity as targets;
- fire or smoke simulation, in Blender or of our own.
