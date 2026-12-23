# PoE2 effects: few elements, deep materials
**Source**: manual
**Date**: 2026-12-23
**Tags**: analysis:uzvfx-foundation, vfx, poe2
Survey of 38,286 PoE2 effects (docs/analysis/uzvfx-foundation/01-reference-measurements.md): p50 2 and p90 64 particles per GPU emitter of player spells (evidence/poe2-anatomy.json; the first survey said 1 because it read random-range and rate counts as 0), 60% mesh emitters, 36% of the effects use distortion and only 15% of the passes are purely additive, p50 14 material layers and 1 texture per pass, 1,047 textures and 530 meshes shared by 3,593 player effects. Invest in materials, meshes, curves and a library, not in particle count.