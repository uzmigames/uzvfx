# 02 — Samples

The samples live in [`library/`](../../../library/). Each one is drawn by us, exported, played in Unreal and compared (`uzvfx review --target niagara`).

## First wave: what the format has today (`phase1g`)

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `ground-fog` | Biomes | a volume that is looked into, with hills that drift and simulated wisps | shafts of light: `phase3c` |
| `rain` | Biomes | many thin fast sprites that scatter the light, each with a ring and a splash where it lands, over a low mist | a wet floor with puddles; around the camera: `phase2h` |
| `snow` | Biomes | slow particles with chance in the way, that rest on the floor | wind: `phase2h` |
| `falling-ash` | Biomes | flakes and glowing flakes in a turbulent air, that rest on the floor | flakes that turn on all axes: `phase2g` |
| `bonfire` | Biomes | simulated flames, embers, heat, lit smoke, light | none |
| `smoke-column` | Biomes | simulated smoke that rises for long, lit from its sides | none |
| `fireflies` | Biomes | few particles that blink, each with a light | none |
| `dust-devil` | Biomes | vortex, attraction and drag that hold dust in orbit around a turning mesh | none |
| `waterfall-mist` | Biomes | a mesh of falling water that tears, a pool that is seen into, foam, rings, simulated spray and a volume of mist | water that hits rocks: `phase2c` |
| `explosion` | Attacks | a short flash, earth thrown up before the fire, simulated ball of fire, hot rocks that bounce and pull smoke, sparks, smoke, mark | none |
| `sparks` | Attacks | hit of metal: stretched sparks with gravity, that bounce | sparks that break in two: `phase2c` |
| `portal` | Spells | a torn hole with light along its edge, distortion, dust and splinters that go in | polar coordinates: `phase2e` |
| `healing-aura` | Spells | quiet loop on the floor: candle light, dust, haze | none |
| `poison-cloud` | Spells | area with a readable edge: sludge, bubbles, gas as a volume, flies | none |
| `frost-burst` | Spells | crystals that shoot up and break, cold mist | light that goes through the ice: `phase2e` |

## Second wave: particles that come from other particles (`phase2c`)

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `fireworks` | Biomes | rockets that leave a trail and burst into stars of their own colour | stars that leave a trail too: a leader may not follow another |
| `arcane-bolt` | Spells | a black shard in a simulated flame that flies, with wake, motes and a burst where it ends | an effect whose root moves: `phase2c` |
| `fountain` | Biomes | a mesh of clear water that rises and falls back, drops that end in the pool and throw small drops | drops that meet the pool where it stands, not the floor |

## Third wave: meshes that start from a picture (`phase2i`)

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `meteor-strike` | Spells | a smouldering rim on the floor, a burning rock that falls, its impact, a crater with coals | none |
| `soul-skull` | Spells | a skull with light in its eyes under a simulated flame, and its burst | a skull that turns to look at its target |
| `sword-slash` | Attacks | two cuts of a blade as a mesh whose light runs with the blow, and sparks | a trail that follows a real sword: `phase2d` |
| `thorn-burst` | Spells | roots that break out of the floor, one after the other, and die | roots that grow along themselves: `phase2g` |
| `ground-slam` | Bosses | a crater with slabs that rise, thrown earth, dust | cracks that follow a real floor: `phase3d` |

## Fourth wave: spells of many phases, in the light of the game ([art direction](../../art-direction.md))

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `cinder-lance` | Spells | three flames that orbit a heart, a lance of simulated fire that flies, a ball of fire that tears into smoke, a crater with coals and small fires | a flight to a target that moves: `phase2c` |
| `storm-judgement` | Spells, lightning | lightning from a sheet of drawn bolts, dust that is drawn in, the great bolt, slabs, rubble, coals | a bolt that finds its way to a target: `phase2d` |
| `storm-lance` | Spells, lightning | a stroke that keeps its way (`strike` with rate 0), lights that fly, places on a grid one after the other | a lance that follows a target: `phase2d` |
| `chain-lightning` | Spells, lightning | strokes between given places, late starts within a phase, one figure as sprite, ember and decal of the same particle | targets that the game gives: `phase2d` |
| `ball-lightning` | Spells, lightning | a mesh whose bands carry a row of bolts, particles, lights and decals born along a path | |
| `thunder-ring` | Spells, lightning | a ring out of twelve bolts, strokes and decals born where runners die | |
| `storm-furrow` | Spells, lightning | seven emitters that walk along the same grid, slabs that stay and sink | a furrow that follows the ground: `phase2d` |
| `storm-grasp` | Spells, lightning | a channelled loop, short lights that flicker by chance | |
| `blood-hit` | Attacks | a spurt of simulated drops, drops that fall and leave spots, a wet patch | spots on what is not a floor: `phase3d` |
| `grave-chains` | Spells | six chains that tear out of the ground, a ring that gets hot, the pull downwards, coals in the holes | a ring that holds a moving target: `phase2d` |
| `tide-cleave` | Attacks | a sheet of clear water behind a blade, a white crown and a wave of simulated drops, a puddle with foam that dries | a trail that follows a real sword: `phase2d` |
| `void-collapse` | Spells | dust in a spiral, light that is bent towards the middle, a collapse and its wave of dust | none |

## Fifth wave: states on a creature, and spells that mix (`phase2j`)

The first five are what a creature carries. The game moves `amount` from 0 to 1 and back; the body in the preview stands in for it. On the card they cost 0.03 to 0.07 ms at 1080p, and the storm spark with all three elements 0.2 ms. The export writes what covers the body as one overlay material, and what is born on it as births on the skin of the character. In Unreal `burning`, `frozen`, `poisoned` and `electrocuted` give our pictures in all 16 frames, with the skin, the cover and the births on it. `bleeding` is exported, but not compared yet, and `storm-spark` is exported, but not read back: `phase2j` 1.3.

| Sample | Category | What it proves | What it cannot do yet |
|---|---|---|---|
| `burning` | Spells, fire | skin that chars behind a glowing front, flames born on the body, its light | limbs that move away from their flames: needs a character that moves |
| `frozen` | Spells, ice | rime that climbs and lies on what faces up, crystals out of the skin, and the event `shatter` | the body that breaks into its own pieces: `phase2g` |
| `poisoned` | Spells, poison | veins that branch and stand out, boils that swell and burst, drops that leave spots, fumes | |
| `bleeding` | Attacks | three wounds that soak the skin and run down along the body, spurts with the heart, a pool | wounds where the blow has landed: the game would have to give their places |
| `electrocuted` | Spells, lightning | lightning that runs over the skin, leaps to the floor and burns it | |
| `storm-spark` | Spells, lightning | one spark with the parameters `fire` and `ice`: four trails, four bursts and four marks on the creature out of one effect | a flight to a target that moves: `phase2c` |

## Later waves, with the task that makes them possible

| Task | Samples |
|---|---|
| `phase2d` | channelled beam, chain between targets, sword trail |
| `phase2e` | magic shield, lava pool, ice, water surface |
| `phase2g` | burning sword, breaking rock, falling leaves, body that turns to ash |
| `phase2h` | storm, blizzard, sandstorm, rain of embers |
| `phase3c` | fog of a crypt with shafts of light, thick smoke, magic cloud |
