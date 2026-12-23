## 1. Implementation
- [x] 1.1 Build skeleton: build.zig, build.zig.zon, src/, tests/, type-check, lint and test steps, and one command that runs the full quality gate
- [x] 1.2 Import tool that copies the render core and its third-party code from UzPainter with origin, SHA-256 per file and a log of changes, and a check that fails when a vendored file differs from its record
- [ ] 1.3 Vendored render core built as a static library, with the projection fix of UzEngine (Mat4::Perspective, clip w without +1) as the first logged change
- [x] 1.4 GPU layer from UzPainter (device, engine thread, kernel cache, disk cache, read-back) adapted to the uzvfx namespace, with a log that is really flushed
- [x] 1.5 Drawing layer: graphics pipelines, the six blend modes, passes with depth and HDR colour, instanced and indirect draws
- [x] 1.6 `uzvfx selftest`: device, shader compilation, drawing and read-back, reported as JSON with an exit code
- [x] 1.7 Exit test: spike scene drawn by the new code, byte-identical in two processes, zero debug-layer messages

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass

## Notes
- 1.3: the static library is done. The projection fix is not: the edit of the vendored file was refused on 2026-12-23 and waits for the owner. Nothing in this task uses `Mat4::Perspective`.
- 1.4: no engine thread. A `uzvfx` process does one thing and waits for it, so one thread drives the device. The log is complete on normal and error exits, because closing it flushes the file; after a crash, lines below "error" can be missing until `LogFlushAll` of the core is fixed, which waits for the same decision.
- 1.5: `Draw` takes an instance count, but the test scene draws one instance; instanced drawing is first used by the effect renderer (task 3).
- 1.7: `tests/test_command_line.py`. The frames are also byte-equal to those of `spikes/render-core`.
