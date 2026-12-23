# 13 — Effect playbook: how each kind of effect is built

The working guide for whoever writes a recipe, person or agent. Every statement carries its source:

- **[M]** measured in Path of Exile 2, [evidence/poe2-anatomy.json](evidence/poe2-anatomy.json) (script `tools/research/poe2_anatomy.py`);
- **[S]** published source, listed at the end;
- **[P]** our proposal, to be confirmed by the pilots.

## 1. Rules for any effect

| Rule | Source |
|---|---|
| **Alpha first, additive on top.** 48% of the passes of player spells use alpha blending, 15% are purely additive, 12% are additive with cover. 48% of the effects combine a layer that covers with a layer that adds light. | [M] |
| **Distortion is a main tool, not a finish.** 36% of the player effects bend or blur the picture behind them: 43% of slashes and strikes, 65% of slams. | [M] |
| **Few emitters, unequal roles.** 2 emitters at the median, 7 at p90. Half of the emitters hold up to 2 particles; a quarter hold more than 16. One or two hero shapes, then the supporting spray. | [M] |
| **Peak in the first quarter** of the life; the end erodes. No linear curves. Brightest value only at the impact. | [S1] |
| **A warning needs time:** at least 0.25 s to be noticed, 0.65 s if the player must react. | [S2] |
| **Three of everything:** small, medium and large sizes; fast, moderate and slow speeds. The same for brightness and life. | [S2] |
| **Check in greyscale** before colour, on a dark and on a light floor. | [S3], [P] |
| **Random start** of rotation, size, frame and noise offset for every repeated element. | [P] |

## 2. Measured anatomy

Middle value / p90 for emitters and particles; life of the particle at p25, p50 and p90.

| Kind | Effects | Emitters | Particles alive | Life (s) | Mesh | Alpha | Additive | Additive with cover | Distortion | Effects with distortion |
|---|---|---|---|---|---|---|---|---|---|---|
| Slash and strike | 185 | 3 / 8 | 32 / 266 | 0.29, 0.5, 3.0 | 62% | 57% | 12% | 7% | 18% | 43% |
| Slam | 116 | 4 / 12 | 77 / 488 | 0.43, 1.0, 6.5 | 66% | 44% | 10% | 10% | 20% | 65% |
| Projectile | 238 | 2 / 7 | 28 / 214 | 0.3, 0.6, 3.0 | 58% | 51% | 11% | 15% | 12% | 31% |
| Nova and explosion | 95 | 3 / 9 | 71 / 713 | 0.28, 0.7, 4.0 | 56% | 45% | 17% | 15% | 14% | 44% |
| Storm and ground area | 168 | 3 / 6 | 38 / 269 | 0.3, 0.55, 3.0 | 62% | 54% | 13% | 12% | 13% | 36% |
| Beam and channel | 72 | 2 / 5 | 18 / 172 | 0.3, 0.65, 2.0 | 59% | 32% | 24% | 27% | 14% | 36% |
| Aura and buff | 443 | 2 / 5 | 8 / 137 | 0.35, 0.75, 4.0 | 56% | 43% | 18% | 16% | 12% | 28% |
| Fire and embers (level) | 108 | 3 / 6 | 48 / 167 | 1.4, 2.25, 5.0 | 23% | 31% | 12% | 31% | 17% | 54% |
| Smoke, fog, dust (level) | 158 | 2 / 5 | 70 / 428 | 1.0, 2.0, 8.0 | 42% | 62% | 12% | 3% | 12% | 24% |
| Water (level) | 91 | 3 / 7 | 81 / 512 | 1.0, 1.6, 5.0 | 58% | 70% | 5% | 1% | 16% | 35% |

*Columns from "Mesh" to "Distortion" are shares of emitters or passes. The remainder is solid geometry or a blend mode that was not found. Kinds come from the names
of folders and files, so a few effects are in the wrong row. One skill is made of several files (4 at the median), so a whole spell holds more than one row shows.*

**What it teaches:** level fire is the only kind made mostly of sprites, and the one that uses additive with cover the most. Slams are the richest effects in layers and in
distortion. Water is almost never additive.

## 3. Recipes by kind [P]

Layer order is drawing order. "Cover" is premultiplied alpha: the same layer can darken and glow.

### Slash and strike — attacks

| Layer | Drawn as | Material | Time |
|---|---|---|---|
| Dark sweep | arc mesh | alpha, noise eroded along the arc | whole swing |
| Bright edge | same mesh, thinner | cover, ramp, coordinates scrolled along the motion | appears at the peak, gone in 0.15 s |
| Air distortion | wider arc | refraction | peak only |
| Sparks or drops | stretched sprites, 10 to 30 | additive with cover | 0.2 to 0.5 s |
| Hit flash, at the impact | one sprite, 1 to 3 frames | additive | 0.05 to 0.1 s |
| Dust and mark | sprites and decal | lit alpha | 0.5 to 3 s |

The arc follows the clip: phases start at the `AnimNotify_<marker>` events (F-026). *Fails when* the arc is a flat band of constant width, or when it lasts longer than the swing.

### Slam and area burst — bosses and heavy attacks

Warning on the ground (≥ 0.65 s when the player must react) → crack or decal → flash → shockwave ring with refraction → rock pieces as meshes with gravity → dust that rolls outwards →
marks that stay for 3 s or more. *Fails when* everything starts in the same frame: dust begins after the flash, and pieces land after the dust rises.

### Projectile — spells

Three separate systems: **cast** (muzzle flash, gathered light), **travel** (solid core, shell with fresnel, ribbon or eroded trail, few embers, light), **impact** (flash, ring, spray along the direction of travel, mark).
The core is readable as a dark and light shape without the glow. *Fails when* the trail is brighter than the head.

### Beam and channel

Start piece, repeated middle and end piece, never one stretched texture. Two noise layers that scroll at different speeds; width that flickers with noise; sparks at both ends. The contact point needs its own effect.

### Storm and persistent area

One ground layer that always shows the exact edge of the danger, plus events that repeat at random inside it. The edge is the information; the rest is decoration and is dropped first on low quality.

### Aura and buff

Quiet: it lives on screen for minutes. Low contrast, slow, mostly on the floor or behind the character, `cosmetic` importance. A short burst when it starts. *Fails when* it hides the attack of an enemy.

### Fire, torch, brazier — level design

Body (flipbook, cover) → hot core (smaller, brighter, random start frame) → separated tongues → embers (stretched, curl noise) → heat distortion above the flame → thin smoke → light with small, irregular changes.
Loop without a visible restart: continuous emission, not a repeated burst. *Fails when* two torches side by side move in step.

### Fog, dust, ash — level design

Large soft sprites or cards, lit, 5 to 8 s of life, faded near the camera and against geometry. Few and large instead of many and small, because the cost is the painted area.

### Portal, altar, magic object — level design

Mesh with scrolling masks and fresnel for the shape; distortion inside; particles that flow **towards** or **away from** the object, which tells what it does.

## 4. Textures

| Rule | Source |
|---|---|
| Flipbook sheet of 2048 with 8 × 8 frames gives 256 px per frame. With motion vectors, far fewer frames are needed: one published case went from 121 frames to a 6 × 6 sheet with close to double the resolution per frame. | [S4] |
| Motion vectors can be exported at 50% of the size with the SideFX Labs encoding; it needs an uncompressed, unfiltered texture in the engine. The simple 8-bit encoding is the safe default. | [S5] |
| Erosion and progression maps are **linear**. Imported as sRGB, the erosion speeds up. | [S6] |
| The finest detail goes in the alpha channel, which DXT5 compresses apart. Pack channels only when they share tiling and size. | [S6] |
| Powers of two; rows and columns also in powers of two when possible. | [S7] |
| **No single channel order for six-way smoke exists:** two artists reported two orders that work in Unreal, and one tool exported a swapped order. | [S4], [S8] |

**Consequence for the format:** the `.uzvc` names the content of each channel (`top`, `left`, `motion_x`), and the exporter reorders it for the engine. Nobody has to remember an order.

## 5. Houdini practice, and what we use without it

| Practice | What it gives | Without a licence |
|---|---|---|
| Pyro → Labs Flipbook Textures: final colour, separate alphas, light from several directions, motion vectors, depth in one render [S5] | fire, smoke, explosion | Blender smoke and fire to flipbook; later our own GPU baker (F-040) |
| Simulate more than needed, then choose and stretch the best part; a loop needs a longer source than the result [S7] | rhythm and clean loops | the same rule applies to any source |
| Vertex animation textures | broken rock, cloth, liquid as a mesh | Blender simulation exported as positions; not in version 1 |
| Procedural meshes with coordinates along the motion | slash, spiral, ring | generators in UzVFX and Blender |

## 6. Unreal practice (Epic, 5.9)

| Practice | How UzVFX applies it |
|---|---|
| Every emitter costs CPU, even when its particles run on the GPU [S9] | emitters with the same particles are merged into one with several renderers |
| A GPU simulation with 1 particle can cost as much as one with 64 [S9] | CPU by default. 90% of the PoE2 emitters hold 64 particles or fewer [M] |
| Fixed bounds are generally faster than dynamic ones [S9] | the format requires bounds; our renderer measures them |
| No warm-up: it evaluates frames in sequence and can cause a hitch [S9] | refused by the validator; a loop starts already filled by its curve |
| Large bursts spread over several frames [S9] | a warning above 100 particles in one frame [P] |
| Meshes without collision, shadow only if needed, distance field scale 0 [S9] | set at import |
| Effect types with levels per platform; pooled systems [S9] | `importance` and `tiers` of the format |
| Cost is read in *Shader Complexity* and *Quad Overdraw*; Unreal Insights with `-StatNamedEvents` names the assets but adds cost, so capture again without it [S10] | method of task 12 |

## Sources

| | |
|---|---|
| S1 | [10 design tips from the League of Legends VFX style guide](https://www.vfxapprentice.com/blog/10-league-of-legends-vfx-design-tips), VFX Apprentice; second-hand summary |
| S2 | [Authoring VFX](https://vfxdoc.readthedocs.io/en/latest/vfx/authoringvfx/), vfxdoc |
| S3 | [How UX design can help with VFX](https://medium.com/mighty-bear-games/how-ux-design-can-help-with-vfx-a0925f80e0f0), Mighty Bear Games; read as a search excerpt |
| S4 | [Creating optimized, convincing explosions for Unreal Engine 5](https://loronsodev.github.io/posts/explosion-fx), 2023 |
| S5 | [Labs Flipbook Textures](https://sidefx.com/docs/houdini/nodes/out/labs--flipbook_textures-1.0.html), SideFX documentation |
| S6 | [Textures overview](https://vfxdoc.readthedocs.io/en/latest/textures/overview/), vfxdoc |
| S7 | [Flipbooks and texture sheets](https://vfxdoc.readthedocs.io/en/latest/textures/flipbooks/), vfxdoc |
| S8 | [6-way lightmap smoke in Unreal](https://realtimevfx.com/t/solved-6-way-lightmap-smoke-in-unreal/13844), Real Time VFX forum, 2020 |
| S9 | [Scalability and best practices for Niagara](https://dev.epicgames.com/documentation/en-us/unreal-engine/scalability-and-best-practices-for-niagara), Epic, 5.9 |
| S10 | [Measuring performance in Niagara](https://dev.epicgames.com/documentation/unreal-engine/measuring-performance-in-niagara), Epic, 5.9 |

No official material from Smilegate (Lost Ark) or GGG about how they build effects was found (F-012). Lost Ark is therefore a visual reference only.
