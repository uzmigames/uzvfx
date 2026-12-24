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
- No compile errors, checked by the export, and by `uzvfx review --target niagara` for the scripts of the GPU, which only the whole editor compiles (F-016). What the engine warns about the
  assets of the effect is in the report.
- Re-exporting over an existing asset works and keeps its references (F-015).

## Gate 3 — The movement

Measured first in our renderer, in seconds. What fails there is not taken to Unreal.

| `uzvfx review` looks at every step, and fails when | Limit |
|---|---|
| the effect is never seen | less than 0.01% of the picture in every step |
| something remains alive after the last phase | longer than 2 s; what is meant to stay, such as a mark on the ground, needs a phase |
| an emitter jumps where a loop starts again | a quarter of what it shows changes in one step, and at most one other step of the loop has a change half as large. More of them are a rhythm |
| particles leave the declared bounds, or are thrown out of range by a force | any |

The jump is measured on each emitter alone: a bed of coals that goes out for a moment is lost in the flicker of the flame above it. An emitter that shows nothing when it
is alone is a warning, because a distortion may need another emitter behind it. The report has the first, the last and the fullest moment, to be read beside the phases.

`uzvfx review --target niagara` then plays the exported effect in Unreal, in the same scene, and measures the same 16 frames from the same camera: the share of the picture that the effect
changes, and the light that it adds. It fails when

| In Unreal | Limit |
|---|---|
| the effect was exported from another state of its files, or not at all | any difference |
| coverage or light of a frame is not ours | 8% of the fullest frame, beyond what chance does |
| the scene without the effect is not ours, because the project has its own settings for light or colour | 2% |
| a system is still active half a second after its last particle should be gone | any |

**What chance does.** Each engine throws its own dice, so five puffs at random places cover more of the picture in one than in the other. Our renderer draws the effect eight more times with other
random numbers. A frame of Unreal may be anywhere in the range of those nine, widened by its own width on both sides. An effect without chance has only the 8%; there the two were at most 5% apart
([numbers](evidence/niagara-review.json)).

**What the pictures do not tell from chance.** A brazier with half of its flames and smoke passes this gate. Its lamp lights the floor and makes up most of both numbers, and even a comparison by blocks of the picture found nothing
beyond chance. A wrong number of particles is found by the read-back of gate 2. Particles smaller than a pixel are the other limit: Unreal draws them one pixel wide and our renderer does not, so an effect must be seen from
where its particles have a size.

The bounds are not measured again in Unreal: the exporter fixes them to the declared box, and the places of the particles were compared with our simulator step by step
([evidence](evidence/niagara-conformance.json)). The picture comes from our own scene and not from Epic's `PreviewNiagaraSystemWithOptions`, which has no floor, no light and no bloom (F-020).

## Gate 4 — The look

A review scene, always the same in our renderer and in Unreal: neutral floor half dark and half light, a character for scale, game camera, bloom. Rounds of work use our renderer;
**the verdict is given on the Unreal picture.** `uzvfx review --target niagara` writes `unreal_sheet.png`, the 16 frames from close; `unreal_game.png`, the fullest moment from the game camera;
and `unreal_row.png`, the effect five times in a row to expose repetition. The two scenes without an effect are 1% apart; ours is on the left of [this picture](evidence/lit.png).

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

`uzvfx preview --cost` gives the milliseconds of the graphics card for our renderer at 1920 x 1080 from the camera of a game: the picture with the effect less the one without it, the shortest of
twelve runs, for 16 moments and for each emitter at the worst of them. On an RTX 4090 the large spells take 0.2 to 0.5 ms. **Measure when nothing else uses the card**: with another program at work on it, the same effect took from one to three times as long, and only the shortest of several runs says something.
This compares effects with each other. It is not the cost in Unreal, which draws them with other materials.

What it found: a decal and a volume were drawn as the whole picture, once for each particle. Seventy spots of blood took 4 ms. They are now drawn as the part of the picture that their box covers, and the whole effect takes less than 0.05 ms.

Overdraw (how many times the same pixel is painted) is the usual cost of effects seen from above; it needs a measurement in the engine
and has its own task in the plan.
