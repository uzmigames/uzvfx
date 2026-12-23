# UzVFX — Foundation analysis

Planning of UzVFX: a headless system to create visual effects, stored in a single engine-neutral file, exported to Niagara
(Unreal 5.9) first and listed by category in the Toolbox catalogue. Quality reference: Path of Exile 2 and Lost Ark.

**Status:** analysis finished on 2026-12-23. No product code exists yet; only research scripts and two feasibility probes.

## Summary

1. **It is viable, on both sides.** A complete Niagara system was created, saved and read back in Unreal 5.9 without opening the editor ([03](03-niagara-5.9-headless.md)).
   UzEngine's render core, as UzPainter uses it, drew a test effect off screen in 0.7 s ([12](12-render-base.md)).
2. **The base is the same as UzPainter's:** C++23, Zig and UzEngine's render core. The engine's VFX part is not followed (owner's direction). UzPainter never drew with
   the core, only computed, so the drawing layer is new code.
3. **Two loops.** Our renderer answers in about a second and is for working; Unreal gives the final picture and the final verdict. The same HLSL layers run in both
   ([06](06-architecture.md)).
4. **PoE2 quality is composition, not mass.** Half of the emitters of player spells hold up to 2 particles, 60% draw meshes, and a pass has about 14 material steps over a single texture.
   Only 15% of the passes are purely additive, and 36% of the effects distort the picture behind them ([01](01-reference-measurements.md)). A working guide by kind of effect is in
   [13](13-effect-playbook.md).
5. **The materials look the same in Unreal.** This was the largest open risk. The same layer files draw the same picture in both renderers, layer by layer
   ([sheet](evidence/parity.png), [numbers](evidence/parity.json)). Lit materials under the sun, the sky and the lamps of an effect agree too ([picture](evidence/lit.png)).
6. **The file is a `.uzvc`** (compressed): a ZIP with everything that makes up the effect, models, shaders and textures included ([05](05-file-format.md)).
7. **The catalogue is almost ready.** The VFX tab exists and is empty; it needs one function in the panel. It shows still pictures only ([09](09-catalog-integration.md)).
8. **Machine checks do not prove beauty.** Each pilot is finished only when the owner accepts it in the engine ([08](08-quality-gates.md)).

## Files

| File | Theme | Findings |
|---|---|---|
| [01-reference-measurements.md](01-reference-measurements.md) | what the PoE2 effects are made of | F-001 to F-008, F-041, F-042 |
| [02-aaa-craft-practices.md](02-aaa-craft-practices.md) | where the craft rules come from | F-009 to F-012 |
| [03-niagara-5.9-headless.md](03-niagara-5.9-headless.md) | what was tested in Unreal 5.9, and its limits | F-013 to F-020 |
| [04-existing-ecosystem.md](04-existing-ecosystem.md) | UzEngine, UzPainter, Toolbox, Assets3D | F-021 to F-027 |
| [05-file-format.md](05-file-format.md) | the single file | F-028, F-029 |
| [06-architecture.md](06-architecture.md) | components, material strategy, mapping to Niagara | F-030, F-031 |
| [07-content-sources.md](07-content-sources.md) | textures, meshes, Houdini and Blender | F-032, F-033 |
| [08-quality-gates.md](08-quality-gates.md) | what makes an effect accepted | F-034 |
| [09-catalog-integration.md](09-catalog-integration.md) | the VFX tab | F-035 |
| [10-risks-and-decisions.md](10-risks-and-decisions.md) | risks, **owner decisions**, what was not tested | |
| [11-execution-plan.md](11-execution-plan.md) | twelve tasks in three phases, plus an optional one | |
| [12-render-base.md](12-render-base.md) | UzEngine's render core as the base: what was tested, what is taken | F-036 to F-040 |
| [13-effect-playbook.md](13-effect-playbook.md) | **working guide:** attacks, spells, level design; textures; Houdini and Unreal practice | |

## Evidence

| Item | Content |
|---|---|
| [evidence/poe2-fx-survey.json](evidence/poe2-fx-survey.json) | counts and percentiles; made by `tools/research/poe2_fx_survey.py` |
| [evidence/poe2-anatomy.json](evidence/poe2-anatomy.json) | composition by kind of effect, blend modes, real particle counts; made by `tools/research/poe2_anatomy.py` |
| [evidence/niagara-probe.json](evidence/niagara-probe.json), [sheet](evidence/niagara-probe-sheet.png) | steps, times, compile state and frames; made by `spikes/niagara-headless/` |
| [evidence/render-core-spike.json](evidence/render-core-spike.json), [sheet](evidence/render-core-spike-sheet.png) | times, checks and frames; made by `spikes/render-core/` |
| [evidence/niagara-replacement.json](evidence/niagara-replacement.json) | ways to replace a system that a level uses; made by `targets/niagara/tests/replacement_proof.py` |
| [evidence/niagara-conformance.json](evidence/niagara-conformance.json) | how far the particles of Niagara are from those of our simulator; made by `targets/niagara/tests/conformance.py` |

**Assumption:** written in English, as `.rulebook/rulebook.json` sets (`outputLanguage: "en"`) and as the analyses of the sister projects are.
