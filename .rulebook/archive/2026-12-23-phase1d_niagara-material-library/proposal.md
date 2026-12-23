# Proposal: phase1d_niagara-material-library

## Why
A PoE2 pass holds a median of 14 material layers, and this half of the exporter was never tested: it is the largest open risk of the project (F-003, F-030, F-039; docs/analysis/uzvfx-foundation/06-architecture.md).

## What Changes
The five master materials in Unreal, built from the same HLSL layers as our renderer; instances; import of textures and meshes. Workstream B (Unreal). Depends on phase1c_effect-renderer (layers) and phase1c_niagara-build-adapter. Exit test: the parity sheet is accepted by eye, its tolerance is recorded, and the materials compile without warnings on the GPU.

## Impact
- Affected specs: none
- Affected code: targets/niagara/, shaders/layers/; new assets under one folder of the Unreal project
- Breaking change: NO
- User benefit: the preview and the final look stay close, and the material risk is closed early
