# Proposal: phase2a_pilot-creature-attack

## Why
Attacks need shapes that follow the animation, which the brazier does not test (F-002, F-026; docs/analysis/uzvfx-foundation/13-effect-playbook.md). Phase 2 starts only after the owner accepts the brazier.

## What Changes
A slash with trail, distortion, impact and ground mark, driven by the clip markers of one creature. Workstream C (content), with A and B for what is missing. Depends on phase1f_pilot-abyssal-brazier and on the creature chosen by the owner (D8). Exit test: accepted by the owner, in time with the animation.

## Impact
- Affected specs: none
- Affected code: library/, src/render/ (ribbons, decals), targets/niagara/ (attachments, events)
- Breaking change: NO
- User benefit: attack effects that follow the clip instead of a guessed delay
