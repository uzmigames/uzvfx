# Proposal: phase3c_volumes

## Why
Fog made of sprites does not hold shafts of light or a character that walks through it. Niagara has a renderer for volumes, and it is the only useful renderer that the format lacks once beams exist.

## What Changes
render: volume, for fog and thick smoke with light inside, with a cost limit from the start. Workstreams A and B. After phase2f, which can also give the picture of a volume.

## Impact
- Affected specs: none
- Affected code: schemas/, src/render/, src/niagara/, targets/niagara/, library/
- Breaking change: NO
- User benefit: fog and smoke with real depth, where the cost allows
