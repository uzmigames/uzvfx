# 01 — What we add

A feature is finished when four things are true: the format has it, our simulator or renderer shows it, the export builds it and the conformance or parity test passes, and **a sample uses it and is the
same in the review in Unreal**. A feature that no sample needs is not made.

## Order

```text
phase1g  samples with what is there ─┬─► phase2c  birth and collision ─┬─► phase2g  meshes and debris
                                     │                                 └─► phase2h  weather
                                     ├─► phase2d  beams and trails
                                     └─► phase2e  material layers ───────► phase2f  simulated smoke and fire ─► phase3c  volumes
                                                                           phase3d  scale and game control ───► phase3b  cost in the game
```

`phase2c` comes first: almost every attack and every explosion needs it. `phase2e` and `phase2f` give the largest gain in beauty.

## Features

| Feature | What it gives | Part of Niagara | Task |
|---|---|---|---|
| `collide` | things that hit the floor: bounce, slide, rest, die. The floor of the effect is there; the walls and stairs of the level are not | Collision, analytical plane and ray traces | `phase2c` |
| spawn from another emitter | splash of a drop, smoke behind a rock, second burst | attribute reader and events | `phase2c` |
| spawn by distance, `inherit`, moving root | trail of a projectile, dust of a dash | SpawnPerUnit, InheritVelocity | `phase2c` |
| repeated bursts | lightning again and again, bubbles, sparks of a cable | SpawnBurst in a loop of the emitter | `phase2c` |
| shapes: cylinder, cone, torus, grid, wedge | walls, rings, breath, sweeps | ShapeLocation | `phase2c` |
| orbit, attract to a line, spring | charge of a spell, energy along a blade | RotateAroundPoint, LineAttractionForce, SpringForce | `phase2c` |
| kill by region, look by speed | rain that ends under a roof, sparks that dim as they slow down | KillParticlesInVolume, Scale…BySpeed | `phase2c` |
| `beam` | lightning, channelled spells, chains | Beams and the ribbon renderer | `phase2d` |
| look along the band; one band for each particle; band that is twisted, flat or a tube; splines | sword trails, tails of sparks | ribbon id, ribbon width, ribbon facing, splines | `phase2d` |
| layers of coordinates: polar, twist, flow map, world | vortices, portals, water | material | `phase2e` |
| layers of shape: burning edge, glow at the contact, mask | paper that burns, shields, runes | material | `phase2e` |
| layers of light: normal map, six-way smoke | smoke that takes the light of the scene from the right side | material | `phase2e` |
| flipbook with motion vectors | smooth smoke with few pictures | material | `phase2e` |
| layers of fade: near camera, edge of view; least size on the screen | no hard plates in the face of the camera, rain that does not flicker | CameraOffset, MaintainInCameraParticleScale | `phase2e` |
| movement of the vertices | shock domes, waves, tentacles | material, world position offset | `phase2e` |
| simulated smoke and fire | flames, fireballs and smoke with a real shape | none: the result is a texture | `phase2f` |
| shape from a mesh or a character | burning sword, frozen body | StaticMeshLocation, SkeletalMeshLocation, SocketLocation | `phase2g` |
| `tumble`, several meshes, mesh animation | rocks that roll, leaves, broken walls | rotational forces, mesh lists, vertex animation | `phase2g` |
| `wrap`, `wind` | weather of a whole level at a fixed cost | ViewRecycler, WindForce, parameter collection | `phase2h` |
| `volume` | fog with depth and shafts of light | volume renderer | `phase3c` |
| effect types, tiers in the preview, less detail with distance, signals | thirty effects at once without losing the important ones | Scalability, SpawnByTrigger | `phase3d` |

## Change of the plan

The first plan put features after the accepted brazier: "the work is in the library and the materials, not in more features" ([execution plan](../uzvfx-foundation/11-execution-plan.md)). The owner changed
this on 2026-12-24. The brazier stays as the proof of quality in the game, and it no longer blocks the features and the samples.
