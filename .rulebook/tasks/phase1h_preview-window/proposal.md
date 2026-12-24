# Proposal: phase1h_preview-window

## Why
The owner wants to see the effects move, in a window, with the render quality of UzCatalog. Until now there are only pictures.

## What Changes
uzvfx-view.exe: a window of its own, so uzvfx.exe stays without one. It draws with our own renderer (same particles, same materials) through the swapchain of the vendored core, with Dear ImGui for the controls: list of effects, orbit camera, timeline, emitters on and off, parameters, sets to see it in, numbers, and reload when a file changes.

## Impact
- Affected specs: none
- Affected code: src/view, src/gpu, src/render/renderer, shaders/review, shaders/view, thirdparty/imgui, build.zig, tests
- Breaking change: NO
- User benefit: Effects can be judged while they move, from any side, before Unreal
