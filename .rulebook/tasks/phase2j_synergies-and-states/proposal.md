# Proposal: phase2j_synergies-and-states

## Why
The owner wants what makes Path of Exile 2 feel alive: a spark of lightning that crosses fire and becomes lightning with fire, crosses ice and carries all three, bursts differently for each mix and leaves another mark on the creature; and creatures that visibly burn, freeze, bleed or are poisoned. Today every mix would need an effect of its own, and nothing can hold on to a body.

## What Changes
One effect receives elements through its parameters, and states live on the surface of the character that carries them. Format: `share` of an emitter (how many of its particles are born, by a parameter), `preview` of a parameter (a curve that only the preview plays, as the game would set it), `stand_in` of an emitter (shows what the game has there, never exported), the shape `surface` of a mesh, and `carrier` of a mesh asset (it stands for the character: what is drawn on it is a cover, what is born on it is born on the character). In schema, validator, renderer, window, library kit and Niagara plan.

## Impact
- Affected specs: none
- Affected code: schemas/, src/package/, src/render/, src/view/, src/niagara/, shaders/, library/, tests/
- Breaking change: NO
- User benefit: spells that react to each other, and creatures that show what was done to them
