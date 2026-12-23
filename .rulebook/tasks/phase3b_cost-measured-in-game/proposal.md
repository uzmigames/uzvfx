# Proposal: phase3b_cost-measured-in-game

## Why
No budget was measured, and a crowded fight is the worst case (F-008, F-010; docs/analysis/uzvfx-foundation/08-quality-gates.md, gate 5). The limits in use are starting values taken from the shape of PoE2 effects.

## What Changes
Measured limits per importance and quality tier, replacing the starting values. Workstream B (Unreal). Depends on phase2b_pilot-projectile-spell. Exit test: the stress scene holds the frame rate that the owner defines.

## Impact
- Affected specs: quality gates
- Affected code: targets/niagara/, src/render/ (gate 5)
- Breaking change: NO
- User benefit: effects that hold the frame rate in a real fight
