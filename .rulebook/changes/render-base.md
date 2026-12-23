---
type: added
---
- `uzvfx selftest` checks the GPU device, shader compilation, the six blend modes, a complete particle scene and the read-back, and prints a JSON report. `--validate` also fails on any message of the D3D12 debug layer. `zig build gate` runs the full quality gate.
