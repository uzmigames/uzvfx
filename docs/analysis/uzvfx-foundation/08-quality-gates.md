# 08 — How we know an effect is good

Two different questions: "does it work?" is answered by the machine; "is it at the level of PoE2?" is answered by eyes.

## F-034 — Numbers catch broken effects, not dull ones

- **Evidence:** the emitter built by the probe compiles, appears and ends on time, and is plainly not AAA (the grey blobs in
  [evidence/niagara-probe-sheet.png](evidence/niagara-probe-sheet.png)).
- **Impact:** no effect is called finished because its checks are green. The visual review is a required step with a recorded verdict.
- **Confidence:** high.

## Gate 1 — The file (no engine)

- The schema, the hashes and the origin of assets are valid.
- Every material parameter used by an emitter exists in the material.
- Bounds, seed, duration, importance and category are present.
- The target supports every feature used, or the report lists the approximation.

## Gate 2 — The engine

- The read-back equals the plan: same emitters, values, curves and renderers; nothing extra (F-019).
- No compile errors or warnings, checked in the preview stage, where the GPU is present (F-016).
- Re-exporting over an existing asset works and keeps its references (F-015).

## Gate 3 — The movement

Measured first in our renderer, in about a second, and again in Unreal, which returns coverage, luminance and bounds per frame (F-020). The two must agree within the tolerance of task 6:

| `uzvfx review` looks at every step, and fails when | Limit |
|---|---|
| the effect is never seen | less than 0.01% of the picture in every step |
| something remains alive after the last phase | longer than 2 s; what is meant to stay, such as a mark on the ground, needs a phase |
| an emitter jumps where a loop starts again | a quarter of what it shows changes in one step, and at most one other step of the loop has a change half as large. More of them are a rhythm |
| particles leave the declared bounds, or are thrown out of range by a force | any |

The jump is measured on each emitter alone: a bed of coals that goes out for a moment is lost in the flicker of the flame above it. An emitter that shows nothing when it
is alone is a warning, because a distortion may need another emitter behind it. The report has the first, the last and the fullest moment, to be read beside the phases.

## Gate 4 — The look

A review scene, always the same in our renderer and in Unreal: neutral floor half dark and half light, a character for scale, game camera, bloom. Rounds of work use our renderer;
**the verdict is given on the Unreal picture.**
The sheet holds the frames around the peak, a close view, and the effect repeated five times to expose repetition.

| Question | Fails when |
|---|---|
| Silhouette | the main shape is not recognisable in black and white |
| Value | everything is equally bright, or it vanishes on the light floor |
| Timing | the energy is constant, without a peak |
| Detail | visible tiling, flat sprites, hard cuts against geometry |
| World | it floats: no light, mark, dust or shadow where it touches |
| Colour | outside the palette of the biome or element |
| Reference | placed beside the PoE2 reference, it is clearly the weaker one |

An agent makes the first pass and must describe what it sees per question. **The owner gives the final verdict.** The comparison
picture stays in the review folder and never enters the `.uzvc` or the catalogue.

## Gate 5 — The cost

No budget was measured, so there is none to impose yet. Starting values, taken from the shape of PoE2 effects (p90, survey and anatomy)
and **to be replaced by measurements on the target hardware**:

| Item | Warn above |
|---|---|
| Emitters per effect | 8 |
| Render passes per effect | 10 |
| Particles alive | 250 for spells, 400 for environment |
| Textures per material | 3 |
| Distinct shader combinations in the project | reported, no limit yet |

Overdraw (how many times the same pixel is painted) is the usual cost of effects seen from above; it needs a measurement in the engine
and has its own task in the plan.
