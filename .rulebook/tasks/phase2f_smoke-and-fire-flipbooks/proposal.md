# Proposal: phase2f_smoke-and-fire-flipbooks

## Why
Noise with erosion gives acceptable flames and poor smoke. AAA fire, smoke and explosions are pictures of a real simulation. Houdini has no licence here (F-032), and the simulations on a grid of Niagara Fluids stay in Unreal only and are too expensive for a game with many effects.

## What Changes
A source of simulated smoke and fire that runs without a window and writes flipbooks with density, temperature, motion vectors and light from six sides. Takes the place of the optional task 13 of the plan. Workstream A. Its layers come from phase2e 1.2 and 1.4.

## Impact
- Affected specs: none
- Affected code: src/generate/, schemas/texture.schema.json, library/
- Breaking change: NO
- User benefit: fire, smoke and explosions with the shape of a real simulation
