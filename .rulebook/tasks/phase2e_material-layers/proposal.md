# Proposal: phase2e_material-layers

## Why
Most of the look of the reference is in its materials, and the library has twelve layers. Light from the sides of a smoke picture, burning edges, glow where a shield touches the floor and surfaces that move are not possible yet.

## What Changes
New HLSL layers, drawn by our renderer and by Unreal from the same file, each with a cell in the parity test. Workstreams A and B. Independent of phase2c and phase2d.

## Impact
- Affected specs: none
- Affected code: shaders/layers/, schemas/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: richer surfaces: shields, lava, ice, runes, water
