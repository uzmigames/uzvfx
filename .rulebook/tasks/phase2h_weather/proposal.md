# Proposal: phase2h_weather

## Why
Rain, snow and ash of a whole level cannot be a box of particles in the world: they have to stay around the camera and be the same everywhere, and all effects of the level have to feel the same wind.

## What Changes
Effects that fill the view at a fixed cost, and a wind shared by all effects. Workstreams A and B. Needs the moving root of phase2c 1.3.

## Impact
- Affected specs: none
- Affected code: schemas/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: weather for whole levels
