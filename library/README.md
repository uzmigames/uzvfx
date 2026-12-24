# Library

Effects of our own, each from a short source in [`samples/`](samples/). The sources are written with the words of [`kit.py`](kit.py); textures come from [`textures/`](textures/) through
`uzvfx generate`, meshes from [`meshes.py`](meshes.py), and those that are grown or broken from [`models/`](models/). Nothing here comes from another game or another library.

```powershell
zig build -j4                                        # uzvfx.exe
python -B -m library.build                           # all samples, to zig-out/library/<name>.uzvc
python -B -m library.build bonfire explosion         # only these
zig-out/bin/uzvfx.exe preview zig-out/library/bonfire.uzvc --out zig-out/library/bonfire.pictures
```

`zig-out/library/<name>/` is the folder form of the same effect. Which sample proves what, and what it cannot do yet: [the list of samples](../docs/analysis/niagara-coverage/02-samples.md).

## A new sample

1. Copy the file whose effect is nearest and change it. The name of the file is the name of the effect.
2. `uzvfx review` must pass without an error: seen, ends or closes its loop, stays inside its bounds. [`tests/test_library.py`](../tests/test_library.py) checks it for every file here.
3. `uzvfx export` and `uzvfx review --target niagara` must pass before the sample counts as done.

What we learned while making them:

- In a loop, something that is always there is two particles that take turns (`STAY`), not one that lives as long as the loop: the chance of the next one is another, and it jumps.
- The game camera decides, not the poster: sparks under 1.5 cm and halos under 5 cm are lost at 15 m.
- Several additive layers on the same place turn white. Take the brightness from one of them.

## A new spell of lightning

Its words are in [`lightning.py`](lightning.py): `jump` from one place to another, `burst`, `crawl`, `burn` for the figure in the floor, `sparks`, `puffs`, `chips`, and `spell`, which adds the curves and materials that are used. Every
element is to get such a file, so that its spells belong together: [what lightning looks like](../docs/art-direction.md#lightning).

## A new state of a creature

Its words are in [`creature.py`](creature.py): `cover` for what lies on the skin, `given_off` for what is born on it, `breath` for smoke and vapour, and `state`, which adds the body, a lamp and the parameter `amount`. The covers
that spells use too are `charred`, `iced` and `electric`. The layers `wrap`, `relief` and `spread` need no coordinates of the mesh, so the same cover fits any creature. [What each state looks like](../docs/art-direction.md#on-a-creature).

## A spell that takes up another element

Give it a parameter for each element, and its emitters a `share` of them: [`storm_spark.py`](samples/storm_spark.py) is the example. The game sets the parameters while it flies; `preview` plays them in the window, where the
sliders take over as soon as they are moved.

## A new mesh

A form that a line of code can say goes into [`meshes.py`](meshes.py). Rock, ice, roots and bones start from a picture:

1. Write the piece into [`models/pieces.py`](models/pieces.py): size, triangles, and the words for its picture.
2. Make the picture and **look at it**: one whole object, clear of every border, that a viewer would take for a photograph.
3. Make the high. It takes the graphics card for one to four minutes per piece, and only one generator may run on this computer: ask the other sessions first.
4. Make the light mesh, and look at it from several sides.

```powershell
$env:UZVFX_ASSETS3D = "E:/UzmiGames/Assets3D"        # the project with TRELLIS.2; nothing is changed there
python -B -m library.models.picture boulder          # library/models/boulder.jpg
python -B -m library.models.high boulder             # zig-out/models/boulder-trellis.glb
zig-out/models/venv/Scripts/python.exe -B -m library.models.low boulder    # boulder.glb and boulder.png
```

5. Give it a colour: a line in [`models/skin.py`](models/skin.py) says of which surface it is, how much earth lies in its hollows and how worn its edges are. Without it the piece looks like plaster.

```powershell
python -B -m library.models.surfaces iron            # a photograph of a surface, only when none of the ten fits
zig-out/models/venv/Scripts/python.exe -B -m library.models.skin boulder   # boulder_skin.png: colour, and shine in alpha
```

The surfaces in [`models/surfaces/`](models/surfaces/) were drawn by Codex from the words in [`models/surfaces.py`](models/surfaces.py). They are laid on the piece from three sides, so grain has the same size on every stone.

The last two steps have a Python of their own:

```powershell
python -m venv zig-out/models/venv
zig-out/models/venv/Scripts/python.exe -m pip install -r library/models/requirements.txt
```

In an effect the piece is `{"kind": "mesh", "mesh": "boulder", ...}` with the material `carved_material("boulder")` of [`kit.py`](kit.py).
