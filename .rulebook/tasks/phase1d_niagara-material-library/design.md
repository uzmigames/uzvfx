# Design: phase1d_niagara-material-library

How the materials, textures and meshes of an effect get into Unreal, and what was measured. Sections have the numbers of the items in `tasks.md`.

## 1.1 One text of a layer, two hosts

**Answer: it works, without a change in any layer file.** The Custom node of a master holds `shaders/layers/layer.hlsl` and the files of the layers, exactly as our
renderer compiles them. A Custom node is the body of a function, where a namespace cannot stand, so each file is inside a local structure and called through it:

```hlsl
struct Of_file_0 { <the file> } file_0;
file_0.Erosion(l, dynamic_0.x, Erosion_1_softness.x);
```

A texture input of the node comes as `name` and `nameSampler`, which are the two arguments that the contract of a layer has for it.

## 1.2 Textures and meshes

- Textures go through the old `TextureFactory`: Interchange asks the settings of the project what a picture is meant to be. Colour space and wrapping come from the
  package, compression is BC7 (BC6H for OpenEXR, tried with one file), mips are plain means as ours, and there are no virtual textures.
- Meshes go through Interchange. Its glTF axes are the ones that our reader uses (Y and Z change places, metres become centimetres), so nothing has to be turned. The
  parts of a file become one mesh, without Nanite, collision and the materials of the file.
- All is read back in the second process: settings of the textures, numbers and textures of the instances, triangles, materials and corners of the meshes.
  Unreal rounds positions, so corners may differ by 0.01 cm or a ten-thousandth of the size.

## 1.3 and 1.4 Masters: one for each structure, not five for all

The plan had five masters (`Glow`, `Distort`, `Surface`, `Decal`, `Smoke`) with a switch for each layer. Built instead: **one generated master for each different
structure**, which is the blend mode, lit or not, one or two sides, the kind of surface (mesh or sprite, ribbon, decal), the sequence of layers, and which of their numbers
belong to the particle.

- Unreal compiles the same number of shaders either way: a different set of switches is a different set of shaders. The count is that of the masters, and the reports of
  `check` (`masters`) and `export` (`new_masters`, `masters_in_project`) have it.
- A switch cannot change the order of the layers nor repeat one, and the format allows both.
- A layer that differs from the library needs no special case.

A master has its name from its content, such as `M_UZV_Glow_25d721f4b615`: the first word is the blend mode, the rest the start of a SHA-256. Effects with the same
structure share it, below `<folder>/Masters`. It is never replaced, because another content has another name; what an export replaces are the instances, textures, meshes and systems of
its own effect. An instance `MI_<Effect>_<Material>` has the numbers and the textures.

`masters.py` needs the whole editor, because the commandlet compiles for no GPU. It runs only for masters that the project lacks. One takes about ten seconds.

### Decals are boxes

Niagara's decal renderer takes from its particle a place, a size, a colour and one number for fading (`NiagaraRendererDecals.cpp`). Age, chance and the numbers of the layers do not
arrive, and all particles of an emitter share one material. So a decal is a mesh particle: a box that reads the depth of the scene and finds the surface behind each pixel,
as our renderer does. Its size is negative on one axis, which turns it inside out: its far walls are drawn, so the camera may stand in it, and every pixel is painted once.

The price: it also paints on characters, because the mark of what refuses decals is not available to a translucent material in 5.9. By the format a decal reaches only 1 cm above its
place, so what stands on it shows it at most on the soles of the feet.

### Distortion

`RM_2DOffset` adds the offset to the place where the picture is read, and we take it away. It also multiplies by the size of the picture and by 0.00023
(`DistortionCommon.ush`), which the master divides out, so centimetres stay centimetres at any distance and resolution.

### Quality levels

A cheaper material (`tiers`) becomes a second renderer that is on only at its levels. If it needs other numbers from the particles, it gets an emitter of its own, which rests at the
other levels.

## 1.5 Dynamic parameters

What a layer takes from the particle (a curve, chance, a parameter of the game, its age in seconds) goes through the four dynamic parameters of Niagara, number after number in the order of
the layers. The meaning of a slot belongs to the master and is written in the names of the node, so the fixed table of the plan is not needed. More than 16 numbers are an error of `check`.
`plan.py` compares both sides: a number that the material reads and no emitter sets is an error, and so is one that is set and not read.

## 1.6 Parity

`python -B -m targets.niagara.tests.parity PROJECT.uproject` draws `tests/fixtures/parity.py` with both renderers: a cell for each of the twelve layers, and for masked surfaces, decals and
ribbons, above a plate with a fine texture. Same camera, same moment, linear light, no bloom and no tone mapping. The random number of the particle is given to Unreal, because each engine
throws its own dice.

Differences are shares of the brightness of the cell, in linear light. Sheet and numbers: `docs/analysis/uzvfx-foundation/evidence/parity.png` and `parity.json`.

| Measure | Limit | Found in the fifteen cells |
|---|---|---|
| Mean difference | 0.015 | 0.0006 to 0.0097 |
| Difference that 99 of 100 pixels keep | 0.1 | 0.0024 to 0.0604 |
| What the cell changes on the plate (at least) | 0.02 | 0.0269 to 0.3239 |

The third line is there because two empty pictures would agree. The test found one real mistake: the refraction went the wrong way (mean 0.044).

The refraction is still the cell that differs most. By blocks of 20 pixels Unreal moves the picture 0.96 to 0.99 times as far as we do, with a correlation of 0.998, so direction and distance are
right. What is left is that Unreal reads the nearest pixel of the picture (`DistortionRendering.cpp`, `SceneColorTextureSampler`) where we blend four.

Not measured: lit materials. Their light belongs to the level, and our review scene has its own lamps.
