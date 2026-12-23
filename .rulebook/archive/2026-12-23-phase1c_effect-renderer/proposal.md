# Proposal: phase1c_effect-renderer

## Why
Quality comes from many review rounds, and a round must take a second, not a minute (F-036, F-040; docs/analysis/uzvfx-foundation/12-render-base.md). UzPainter only computes with the core, so nothing draws an effect today (F-037).

## What Changes
Our renderer reads a `.uzvc` and writes poster, sheet and measurements. Workstream A (native). Depends on phase1a_render-base and phase1b_uzvc-package-core; runs in parallel with phase1c_niagara-build-adapter. Limits: one effect, one review scene, no editor. Exit test: the brazier effect appears with its layers on and off, in about one second per run, and a change in one curve is visible in the sheet.

## Impact
- Affected specs: none
- Affected code: src/render/, shaders/layers/, tests/
- Breaking change: NO
- User benefit: an agent sees the movement of an effect about one second after changing it
