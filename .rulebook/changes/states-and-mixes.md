---
type: added
---

- States on a creature: burning, frozen (which can be shattered), poisoned and bleeding; electrocuted now runs over the body too. A cold light from behind, only in the preview, sets the creature off from the dark. The game sets how far each has come, with `amount`.
- Storm spark: a spark that takes up the fire and the ice that it crosses, and flies, bursts and marks the creature in another way for each mix.
- Format: `share` lets the game thin out the particles of an emitter, or leave them out, so that one effect holds many mixes. `preview` of a parameter plays a curve in our previews. The shape `surface` gives birth on a mesh. A mesh marked `carrier` stands for the character, what is drawn on it is a cover, and an emitter with `stand_in` shows what the game has there.
- Layers that need no coordinates of the mesh: `wrap`, `relief`, `spread`, `crawl`, `bleed`, `smoulder`, `rime` and `fester`.
- The window looks at a creature from its front, and as near as its true size allows: the size of a mesh was taken from its farthest point.
- Niagara: what is born on a `surface` is born on the skin of the character that the system is attached to, or on a mesh of the package. All covers of a system become one overlay material, which the game puts over the character; `uzvfx export` names it in `over`. `--stand-ins` exports also what only the preview shows, and `uzvfx review --target niagara` photographs the effect on that body.
- Niagara: what lives for whole turns of a loop goes by their count. In a loop of 8 seconds the rounding of the steps had left one empty frame at the seam.
- Meshes: triangles without an area are left out, as Unreal does; the export no longer fails on them.
- Export: each emitter is built and read back in a system of its own before it joins the others, so the time no longer grows with the square of their number.
