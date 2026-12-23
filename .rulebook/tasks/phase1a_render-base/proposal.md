# Proposal: phase1a_render-base

## Why
The owner chose UzEngine's render core, as UzPainter vendors it, as the common base, and everything native is built on the same toolchain (D7; docs/analysis/uzvfx-foundation/12-render-base.md F-036, F-037, F-038). UzPainter's GPU layer is compute only, so the drawing layer does not exist yet.

## What Changes
Repository skeleton in Zig 0.15.2 and C++23, with the render core and UzPainter's GPU layer brought in with traceable origin, plus a drawing layer and `uzvfx selftest`. Workstream A (native). Depends on nothing. Exit test: the scene of spikes/render-core is drawn by the new code, byte-identical in two processes, with no message from the D3D12 debug layer.

## Impact
- Affected specs: none
- Affected code: new code only (build.zig, src/, shaders/, tests/, thirdparty/, tools/vendoring/); UzPainter and UzEngine are read, never written
- Breaking change: NO
- User benefit: one shared render base; every later task compiles and draws on it
