# 02 — Practices that make an effect look AAA

What UzVFX has to make easy, gathered from Epic's guidance shipped with 5.9, public articles and the measurements in
`01-reference-measurements.md`. Each item says how strong its source is.

## F-009 — Timing and light value decide more than detail

- **Evidence (secondhand):** summary of Riot's VFX guide at
  `https://www.vfxapprentice.com/blog/10-league-of-legends-vfx-design-tips`: three stages (anticipation, action,
  dissipation), non-linear timing with the peak early in the life, the brightest value kept for the impact, no pure black or
  white, size in proportion to the gameplay importance. The original Riot page now redirects to its home page and was not read.
- **Impact:** curves are first-class data in the format, every effect has named phases, and the review sheet shows the frames
  around the peak rather than frames evenly spaced over the life.
- **Confidence:** medium (one secondary source; consistent with F-004, where 81% of passes change over life).

### Working rules for UzVFX recipes (proposal)

1. **One main shape per effect.** Secondary elements support it and use less light and contrast.
2. **Dark, mid, bright.** A dark or saturated base under the bright core. Purely additive effects disappear on light floors.
3. **Fast in, slow out.** The peak comes in the first quarter of the life; the end erodes instead of fading evenly.
4. **Break the repetition.** Random rotation, size, start frame and coordinate offset for every repeated element.
5. **Contact with the world.** Ground mark, light, dust or refraction, so that the effect belongs to the scene.
6. **Read at game distance.** Judge it at the game camera, on a dark and on a light floor, with a character for scale.

## F-010 — Epic's own 5.9 guidance: few emitters, fixed bounds, effect types

- **Evidence:** `W:\UE_5.9\Engine\Plugins\Experimental\Toolsets\NiagaraToolsets\Content\Python\skills\optimization.py`: reducing the emitter
  count is the first lever; one emitter can feed several renderers; set fixed bounds; GPU simulation pays off from roughly 100
  particles; effect types split by gameplay/environment and burst/looping; pool systems; trim unused attributes.
  `fundamentals.py` in the same folder: world space by default, masked rather than translucent when possible, material instances.
- **Impact:** 90% of the PoE2 emitters hold 64 particles or fewer (F-001), so most UzVFX emitters should be **CPU**, and the exporter should
  merge layers that share the same particle into one emitter with several renderers. Both are lowering rules, not artist work.
- **Confidence:** high that this is Epic's guidance; the 100-particle threshold is Epic's rule of thumb and was not measured here.

## F-011 — Offline simulation enters the game as textures and meshes

- **Evidence:** six-way lighting stores smoke lit from six directions in two textures plus alpha
  (`https://unity.com/blog/engine-platform/realistic-smoke-with-6-way-lighting-in-vfx-graph`); vertex animation textures replay a
  simulated mesh (`https://80.lv/articles/use-sidefx-labs-vertex-animation-textures-tool-with-houdini-s-pdg`). PoE2 uses flipbooks in
  16.4% and six-point lighting in 3.8% of the passes (F-004).
- **Impact:** UzVFX does not need a fluid solver to start (an own one is optional, task 13). It needs to **import and describe** the results:

| Asset | Metadata the format must carry |
|---|---|
| Flipbook | columns, rows, frame count, frame rate, loop, channel meaning, colour space |
| Motion vectors | the flipbook they belong to, encoding range, resolution |
| Six-way smoke | which direction is in which channel, axis convention |
| Vertex animation | mesh, position and normal textures, frame count, bounds, encoding |

- **Confidence:** high for the technique. There is no single channel order for six-way smoke in Unreal: artists report different ones that work. The format names each
  channel and the exporter reorders (`13-effect-playbook.md`, section 4).

## F-012 — There is no public breakdown to copy from Lost Ark or GGG

- **Evidence:** searches found artist portfolios, paid courses and one article that reads Lost Ark-like textures
  (`https://80.lv/articles/a-detailed-tutorial-on-how-to-create-enhanced-holy-vfx-effect-in-ue5`). No official Smilegate material and no transcript of
  a GGG talk on effects were found.
- **Impact:** the target "PoE2 / Lost Ark level" can only be checked by **looking**: our effect beside the reference, at the same
  distance, judged by the owner. Numbers catch broken effects, not dull ones (`08-quality-gates.md`).
- **Confidence:** medium (a search that finds nothing does not prove absence).
