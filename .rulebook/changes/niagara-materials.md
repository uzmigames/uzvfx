---
type: added
---
- `uzvfx export --target niagara` brings the materials, textures and meshes of an effect along. Each different stack of layers becomes one master material, made once and shared by all effects of the project; an effect gets instances of them with its own numbers and textures. The report names the masters used, those made new, and how many the project has.
- Decals are drawn in Unreal as boxes that read the depth of the scene, so that their layers, colours and dynamic parameters work as in the preview.
- A cheaper material of a lower quality tier becomes a renderer of its own, chosen by the quality level of Niagara.
- `python -B -m targets.niagara.tests.parity` draws fifteen materials in our renderer and in Unreal and compares the pictures.
