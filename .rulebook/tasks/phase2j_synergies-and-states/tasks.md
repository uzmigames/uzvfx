## 1. Implementation
- [x] 1.1 Format and validator: share, preview, stand_in, shape surface, carrier; a parameter is read at the moment of the effect, and that of a child when its leader was born
- [x] 1.2 Our renderer and window: births by share, surface of a mesh, a cover over a solid body without flicker, sliders that take over from the preview curve
- [ ] 1.3 Niagara: share for count, rate, hit, death and path; stand-ins left out; surface by SkeletalMeshSurfaceLocation or StaticMeshLocation; the cover as an overlay material of the character. Proved in Unreal
  - Proved: shares, births on a mesh, long loops (`conformance-share`, `-surface`, `-seam`); `burning`, `frozen`, `poisoned` and `electrocuted` in all 16 frames
  - Left: `bleeding` does not come to rest in `targets/niagara/scene.py`, because two takes differ by up to 0.00035 in light and have to be equal; let `film` allow 0.001
  - Left: `storm-spark` (37 emitters) is built, but its reading took over 16 GB. It now reads each emitter alone (`read_alone`), which has not run on it yet; then its review
  - Left: `conformance-born` with the bench, and new numbers in `docs/analysis/uzvfx-foundation/evidence/niagara-conformance.json`
- [x] 1.4 The creature of the previews: ghoul, from its picture through TRELLIS.2, with relief and skin
- [x] 1.5 Layers that lie on any body without its coordinates: a picture laid from three sides, growth from below or from a wound, runs that flow down
- [x] 1.6 Sample: one spark with the parameters fire and ice, its trail, its burst for each mix, and what it leaves on the creature
- [x] 1.7 Samples: burning, frozen, poisoned, bleeding, each with onset, loop and end; electrocuted moved onto the body
- [x] 1.8 Art direction: how each element looks on a body, and what happens where two meet

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [ ] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [ ] 2.2 Write tests covering the new behavior
- [ ] 2.3 Run tests and confirm they pass
