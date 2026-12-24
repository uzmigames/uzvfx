---
type: added
---
- `library/`: fifteen effects of our own, each from a short source: bonfire, explosion, smoke column, sparks, rain, snow, ground fog, falling ash, fireflies, dust devil, waterfall mist, portal, healing aura, poison cloud and frost burst. `python -B -m library.build` makes their `.uzvc` files.
- Simulation module `collide`: the floor of the effect. Particles bounce, slide, rest or end there, with `radius`, `bounce` and `friction`; a spin slows down with each hit.
- Material layer `mask`: a shape from a picture, bent by the noise of the layer before it.
