---
type: added
---
- `spawn` can take its particles from those of another emitter: `count` of each at its `hit` or `death`, or `rate` a second along its `path`, with a share of its velocity (`inherit_velocity`) and its colour (`inherit_color`). Niagara gets the same particles.
- Three samples that use it: fireworks, arcane bolt and fountain. The rain splashes where its drops land, and the rocks of the explosion pull smoke.
