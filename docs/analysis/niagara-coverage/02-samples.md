# 02 — Samples

The samples live in [`library/`](../../../library/). Each one is drawn by us, exported, played in Unreal and compared (`uzvfx review --target niagara`).

## First wave: what the format has today (`phase1g`)

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `ground-fog` | Biomes | large lit sprites, soft against the floor | shafts of light, real depth: `phase3c` |
| `rain` | Biomes | many thin fast sprites, each with a ring and a splash where it lands | around the camera: `phase2h` |
| `snow` | Biomes | slow particles with chance in the way, that rest on the floor | wind: `phase2h` |
| `falling-ash` | Biomes | flakes and glowing flakes in a turbulent air, that rest on the floor | flakes that turn on all axes: `phase2g` |
| `bonfire` | Biomes | fire recipe: body, core, tongues, embers, heat, smoke, light | flames from a simulation: `phase2f` |
| `smoke-column` | Biomes | lit smoke that rises for long | six-way light and simulated shape: `phase2e`, `phase2f` |
| `fireflies` | Biomes | few particles that blink, each with a light | none |
| `dust-devil` | Biomes | vortex, attraction and drag that hold dust in orbit around a turning mesh | none |
| `waterfall-mist` | Biomes | wide spray and falling water | water that hits rocks: `phase2c` |
| `explosion` | Attacks | phases, flash, ball of fire, shock ring, rocks that bounce and pull smoke, sparks, smoke, mark | none |
| `sparks` | Attacks | hit of metal: stretched sparks with gravity, that bounce | sparks that break in two: `phase2c` |
| `portal` | Spells | meshes with scrolling masks, distortion, particles that go in | polar coordinates: `phase2e` |
| `healing-aura` | Spells | quiet loop on the floor, ribbon | none |
| `poison-cloud` | Spells | area with a readable edge | none |
| `frost-burst` | Spells | meshes that grow, ring, cold mist | ice material: `phase2e` |

## Second wave: particles that come from other particles (`phase2c`)

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `fireworks` | Biomes | rockets that leave a trail and burst into stars of their own colour | stars that leave a trail too: a leader may not follow another |
| `arcane-bolt` | Spells | projectile with wake, motes and a burst where it ends | an effect whose root moves: `phase2c` |
| `fountain` | Biomes | drops that end on the floor, each with a ring and small drops | a surface of water: `phase2e` |

## Later waves, with the task that makes them possible

| Task | Samples |
|---|---|
| `phase2d` | lightning strike, channelled beam, chain between targets, sword trail |
| `phase2e` | magic shield, lava pool, ice, burning rune, water surface |
| `phase2f` | bonfire, explosion and smoke column made again with simulated pictures |
| `phase2g` | burning sword, frozen body, breaking rock, falling leaves, body that turns to ash |
| `phase2h` | storm, blizzard, sandstorm, rain of embers |
| `phase3c` | fog of a crypt with shafts of light, thick smoke, magic cloud |
