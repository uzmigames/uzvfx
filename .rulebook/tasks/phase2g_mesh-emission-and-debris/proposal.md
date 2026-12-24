# Proposal: phase2g_mesh-emission-and-debris

## Why
59% of the emitters of the reference draw a mesh, and enchanted weapons and burning creatures need particles born on their surface. The format spins a mesh around one axis and knows no surface.

## What Changes
Particles from meshes and characters, and meshes that behave like debris. Workstreams A and B. Needs collide of phase2c for the debris.

## Impact
- Affected specs: none
- Affected code: schemas/, src/package/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: enchanted weapons, effects on characters and believable debris
