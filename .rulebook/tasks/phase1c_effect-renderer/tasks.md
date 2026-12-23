## 1. Implementation
- [x] 1.1 Simulation of the modules the brazier needs, with a fixed seed and step
- [x] 1.2 Renderers: sprites and meshes first, then ribbons, distortion and decals, with sorting
- [x] 1.3 Material layers as HLSL functions without global names (F-039): ramp, erosion, scroll, distortion, fresnel, soft fade, flipbook
- [x] 1.4 Review scene: floor half dark and half light, figure for scale, game camera, bloom and tone mapping
- [x] 1.5 Measurements per frame: coverage, brightness, bounds, particles alive, overdraw
- [x] 1.6 `generate`: tiling noise, masks, ramps and flow maps, repeatable byte for byte
- [x] 1.7 `preview`: poster, sheet and report from a `.uzvc`
- [x] 1.8 Exit test: brazier with each layer on and off, about one second per run, a curve change visible in the sheet

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass
