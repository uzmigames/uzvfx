## 1. Implementation
- [ ] 1.1 Simulation of the modules the brazier needs, with a fixed seed and step
- [ ] 1.2 Renderers: sprites and meshes first, then ribbons, distortion and decals, with sorting
- [ ] 1.3 Material layers as HLSL functions without global names (F-039): ramp, erosion, scroll, distortion, fresnel, soft fade, flipbook
- [ ] 1.4 Review scene: floor half dark and half light, figure for scale, game camera, bloom and tone mapping
- [ ] 1.5 Measurements per frame: coverage, brightness, bounds, particles alive, overdraw
- [ ] 1.6 `generate`: tiling noise, masks, ramps and flow maps, repeatable byte for byte
- [ ] 1.7 `preview`: poster, sheet and report from a `.uzvc`
- [ ] 1.8 Exit test: brazier with each layer on and off, about one second per run, a curve change visible in the sheet

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [ ] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [ ] 2.2 Write tests covering the new behavior
- [ ] 2.3 Run tests and confirm they pass
