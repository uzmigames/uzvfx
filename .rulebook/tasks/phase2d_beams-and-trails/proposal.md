# Proposal: phase2d_beams-and-trails

## Why
A ribbon of the format joins all particles of one emitter in one band. Lightning, channelled spells, chains and one trail for each spark need a beam between two points and many bands at once.

## What Changes
render: beam, and more control of the ribbon, in schema, validator, renderer, export and parity test. Workstreams A and B. Can go on beside phase2c, except for the trail of each particle, which needs its 1.2.

## Impact
- Affected specs: none
- Affected code: schemas/, src/package/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: lightning, beams, chains and trails
