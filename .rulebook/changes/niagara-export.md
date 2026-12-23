---
type: added
---
- `uzvfx export --target niagara` builds an effect as Niagara systems inside an Unreal 5.9 project, reads them back in another process and compares every value with the plan. If anything differs or does not compile, the systems that were there stay. Materials, textures and meshes do not come along yet.
- `uzvfx check --target niagara` tells which features of an effect Niagara gets as they are, which are approximated and which are missing, without opening Unreal.
