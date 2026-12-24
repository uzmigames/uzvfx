# Art direction

The effects are for **Tales of Shadowland**: grounded, realistic dark fantasy. The first spells were too much fantasy,
close to a cartoon. This page says what replaced that, and why. It is the first thing to read before an effect is made.

The language comes from the game's own guides, in Assets3D: its environment guide, and the guide of the Skeletal Mage for attacks and effects. The numbers were measured on 2026-12-24.

## Rules

| Do | Do not |
|---|---|
| **Magic is matter**: smoke, dust, ash, soot, embers, water, ice, stone, light. Ask what it would look like on a film set | runes, magic circles, floating symbols, skulls of smoke |
| **One accent of colour**, the rest nearly grey. Cold magic is a pale blue-grey, void a grey-violet, fire a dark orange | saturated purple, cyan or green; two glowing colours that compete |
| **A small hot core.** Near white for a hand's width, then dark at once | a whole shape that glows; wide soft halos |
| **Bloom is low**, and light falls only on what is near | light that fills the screen |
| **A flash lasts 1 to 3 frames**, and then the scene is darker than before | an impact that stays bright |
| **The ground is wounded**: a crater with relief, soot, cracks, coals that go out for 2 s and more | a glowing decal that fades |
| **The warning is part of the world**: a thin, broken, smouldering rim, dust that is drawn in | a painted circle |
| **Edges tear.** Fire goes out where it is weakest, water breaks into strands | a mask that ends in a clean line |
| **The figure stays readable**: hands, face and feet are not covered | an effect that hides who is casting |

Readability of the preparation and of the blow counts more than spectacle.

## Rhythm of a large spell

Found by looking at realistic effects frame by frame, and used in the spells below.

| Phase | Seconds | What is seen |
|---|---|---|
| Gather | 0.6 to 1.2 | little and small: a heart of light, matter that is drawn in. The rim on the ground tells where |
| Hold | 0.1 to 0.2 | it closes, and gets darker. The silence makes the blow |
| Blow | 1 to 3 frames | the only moment near white |
| Body | 0.5 to 0.8 | the largest shape, which rises, turns and tears into dark smoke; stones, dust along the floor |
| Rest | 2 and more | coals, soot, thin smoke, small fires. It goes out from the outside to the middle |

| Sample | Matter | Accent |
|---|---|---|
| `cinder-lance` | fire that tears into smoke, stones, coals | orange |
| `storm-judgement` | thin strands of lightning, drawn dust, slabs, rubble | pale blue, then amber in the crater |
| `meteor-strike` | burning rock, crater, smoke | dark orange |
| `tide-cleave` | clear water, white crown, puddle | none: white and grey |
| `void-collapse` | dust that spirals in, bent light, a wave of dust | grey-violet |

## The set

The window draws the effects in the light of the game's dungeon, because an effect that is judged on a grey floor is made too bright.

| Brightness, 0 to 1 | Median | Darkest 5% | Brightest 5% |
|---|---|---|---|
| Pictures of the Abyssal Dungeon | 0.05 to 0.11 | 0.006 to 0.023 | 0.26 to 0.37 |
| Floor of the realistic effects we studied | 0.067 to 0.090 | about 0.015 | |
| Our night set before | 0.183, and blue | | |

So the night set is dark and warm, with one pool of light in the middle, and a damp floor that shows the light of the effect. The review scene of [gate 4](analysis/uzvfx-foundation/08-quality-gates.md)
stays neutral: it measures, and does not flatter.

## What was studied

Path of Exile 2, Lost Ark, and the public videos of the artist HK RealTime VFX: a fire spell, lightning, two water slashes, a circle of light. The sixth video, "Fallen Knight", could be downloaded only in part.
**Nothing of them is in this repository**: only what we saw and counted. Structure, rhythm and physics are studied; every texture, mesh, material and curve is ours.

What makes those effects real, beyond the rules above:

- **Two sheets from one simulation**, the smoke and its fire apart, so that the fire goes out by itself while the smoke stays lit by the scene.
- **The floor answers**: the light of the effect is mirrored by the damp stone, and dust runs along it.
- **Water has three states at once**: a clear sheet, a white crown of splashes, and foam that stays on the puddle.
- **Lightning is a bundle** of strands of different age, not one thick line.

## Still to do

The samples from before this page are too colourful: `arcane-bolt`, `portal`, `healing-aura`, `poison-cloud`, `soul-skull`, `frost-burst`, `fireflies`, `thorn-burst`, and the ring of `explosion`.
