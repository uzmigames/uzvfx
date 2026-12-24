# Proposal: phase3d_scale-and-game-control

## Why
The importance of an emitter is the only part of the format that Niagara does not receive. Without effect types, a fight with thirty effects has no way to drop the less important ones, and the preview only shows the default values and the highest quality.

## What Changes
What the game uses to limit and drive an effect, exported and also visible in our preview. Workstreams A and B. Before phase3b_cost-measured-in-game, whose limits it applies.

## Impact
- Affected specs: none
- Affected code: schemas/, src/render/, src/niagara/, targets/niagara/
- Breaking change: NO
- User benefit: effects that keep the frame rate and keep the important ones on the screen
