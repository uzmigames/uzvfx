---
type: added
---

- States on a creature: burning, frozen (which can be shattered), poisoned and bleeding; electrocuted now runs over the body too. The game sets how far each has come, with `amount`.
- Storm spark: a spark that takes up the fire and the ice that it crosses, and flies, bursts and marks the creature in another way for each mix.
- Format: `share` lets the game thin out the particles of an emitter, or leave them out, so that one effect holds many mixes. `preview` of a parameter plays a curve in our previews. The shape `surface` gives birth on a mesh. A mesh marked `carrier` stands for the character, what is drawn on it is a cover, and an emitter with `stand_in` shows what the game has there. The exporter leaves out covers and births on a surface so far, and says so.
- Layers that need no coordinates of the mesh: `wrap`, `relief`, `spread`, `crawl`, `bleed`, `smoulder`, `rime` and `fester`.
- The window looks at a creature from its front, and as near as its true size allows: the size of a mesh was taken from its farthest point.
