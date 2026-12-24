# Proposal: phase2c_emission-and-collision

## Why
46 modules of Niagara that attacks, spells and debris need have no equivalent in the format (docs/analysis/niagara-coverage/evidence/modules.json). Without collision and without particles born from other particles, rocks pass through the floor and rain has no splash.

## What Changes
New ways to be born, to move and to end, each in schema, validator, our simulator, the Niagara export and the conformance test, in this order. A feature is finished when a sample uses it and the review in Unreal passes. Workstreams A and B.

## Impact
- Affected specs: none
- Affected code: schemas/, src/package/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: debris, splashes, trails and bursts that start other bursts
