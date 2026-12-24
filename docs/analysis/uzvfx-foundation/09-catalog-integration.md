# 09 — The effects in the Toolbox catalogue

## F-035 — Version 1 needs one new function and no change in the viewer

- **Evidence:** the viewer reads `area`, `group` and `pictures` from each entry (`Toolbox\catalog\src\library.cpp:88-95`), and the playable races already
  appear with pictures only: `race_entries()` and `concept_model()` in `E:\UzmiGames\Assets3D\Pipeline\panel\portal.py`.
- **Impact:** a `vfx_entries()` that follows `race_entries()` is enough to fill the tab.
- **Confidence:** medium: read in the code, not run. `portal.py` was being changed by **another session** during this analysis, so this file cites
  function names instead of lines, and the change must be agreed with that session.

## Where the files live (accepted by the owner, D2)

```text
E:\UzmiGames\Assets3D\VFX\<Category>\<Name>\
E:\UzmiGames\Assets3D\VFX\Spells\<Element>\<Name>\      Lightning, Fire, Ice, Chaos, Light, Poison (owner, 2026-12-24)
├─ <name>.uzvc       the single file
├─ preview.png       the poster, for the list
└─ sheet.png         frames of the movement
```

`uzvfx publish <effect> --to <folder VFX>` writes the three files. The pictures are also inside the `.uzvc`; the copies exist because the viewer opens image files.

- The names come from the `id` of the effect: `biomes/abyssal-brazier-flame` goes to `Biomes\Abyssal Brazier Flame\abyssal-brazier-flame.uzvc`.
- The pictures are always drawn anew, so they cannot belong to an earlier state of the effect.
- An effect that is broken or cannot be drawn changes nothing in the catalogue. The `.uzvc` is written last, because it is what makes the entry.
- The folder must exist: a wrong path is an error and does not become a new catalogue.

## Categories

The tab describes itself as "the visual effects of biomes, spells, bosses and attacks" (`app_ui.cpp:166`), so the first categories are
**Biomes, Spells, Bosses, Attacks**. Level design belongs to Biomes. Finer search uses tags: element, biome, creature, loop or burst.

## What `vfx_entries()` does

1. Opens each `VFX/*/*/*.uzvc` with `zipfile` and reads only `manifest.json`.
2. Returns entries with `area: "VFX"`, `group` equal to the category, and the pictures of the folder.
3. Reports a broken file in `problems`, as the others do, without hiding the rest.
4. Adds the categories to the list `shown` in `index()`: a group that is not there is left out of `groups`.

`concept_model()` labels its steps for creatures ("Concept", then the stages of a model). Effects need their own steps: **Recipe, Export, Preview,
Accepted**. How the viewer draws steps with other names has to be checked in task 7. The pictures come from our renderer, so an effect can be listed before it is exported to Unreal.

## Version 2: movement

The viewer decodes PNG and JPEG only (F-025). Options, in order of cost: (1) play the frames of the sheet as an animation inside the
viewer; (2) decode a video. The first needs no new library and fits effects of a few seconds. Both change the viewer, so they wait
for the owner's order (D6).
