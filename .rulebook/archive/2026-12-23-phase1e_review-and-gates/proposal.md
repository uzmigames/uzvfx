# Proposal: phase1e_review-and-gates

## Why
The commandlet renders black and the built-in Niagara preview has no scene, light or bloom (F-016, F-020, F-034), so there is no picture on which the owner can judge an effect in the engine (docs/analysis/uzvfx-foundation/08-quality-gates.md).

## What Changes
The final review in the full Unreal editor off screen, and the measured gates over both renderers. Workstream B (Unreal). Depends on phase1d_niagara-material-library. Exit test: every effect broken on purpose is caught, and a good one passes.

## Impact
- Affected specs: quality gates
- Affected code: targets/niagara/, src/render/ (gates), tests/
- Breaking change: NO
- User benefit: one repeatable picture for the owner's verdict, and broken effects never reach it
