## 1. Implementation
- [x] 1.1 Prove the shared layer first: one erosion layer, same HLSL text in our renderer and in a Custom node, same picture
- [x] 1.2 Import textures and meshes from the package with the right colour space, compression and scale
- [x] 1.3 `M_UZV_Glow`, then `M_UZV_Distort`, then `M_UZV_Surface`, `M_UZV_Decal` and `M_UZV_Smoke` (built as one generated master for each structure, see design.md 1.3)
- [x] 1.4 Mapping of layers to instances, generated master for a layer that differs from the library, count of shader combinations
- [x] 1.5 Check that every dynamic parameter used by an emitter is declared by its material
- [x] 1.6 Exit test: parity sheet of each layer, our renderer beside Unreal, with the difference measured and the tolerance recorded

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass
