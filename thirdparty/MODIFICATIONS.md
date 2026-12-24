# Changes made in UzVFX to vendored files

One entry per change, after the 13 of UzPainter, which are in `uzengine-render-core/MODIFICATIONS.md`. A changed file begins with a notice that
names its entry, and `python tools/vendoring/vendor.py record <package>/<file> <id>` writes its new hash to `MANIFEST.json`. When a newer copy
is imported, look here for what it must still have.

## UZV-MOD-001 — Perspective without 1 added to clip w

| Field | Value |
|---|---|
| File | `uzengine-render-core/engine/math/mat4.cpp` |
| Reason | defect; UzEngine has the same correction in its `main` |
| Description | `Mat4::Perspective` sets `_44` to 0. A new `Mat4` is the identity, so clip w was the depth plus 1: the picture was a little too small near the camera, and the near plane was not at depth 1. |
| Date | 2026-12-23 |
| Test | `TestCore` in `tests/native_tests.cpp` |

## UZV-MOD-002 — LogFlushAll flushes the loggers of the core

| Field | Value |
|---|---|
| File | `uzengine-render-core/engine/logging/log.cpp` |
| Reason | defect, still in UzEngine and in UzPainter |
| Description | `LogFlushAll` flushes the loggers of the categories, under their lock. It walked the registry of spdlog, where the core never puts them, so it flushed nothing and the log of a program that crashed lost its last lines. |
| Date | 2026-12-23 |
| Test | `TestCore` in `tests/native_tests.cpp` |

## UZV-MOD-003 — A graphics pipeline is not a compute pipeline

| Field | Value |
|---|---|
| File | `uzengine-render-core/engine/rhi/dx12/dx12_pso_creation.cpp` |
| Reason | defect, still in UzEngine and in UzPainter |
| Description | `CreateDX12GraphicsPipeline` sets `isCompute` to false. The pool keeps what a slot held, so a graphics pipeline in the slot of a released compute pipeline was still marked as compute: its root constants went to the compute root signature, and the draw read the constants, and so the textures, of the draw before it. |
| Date | 2026-12-24 |
| Test | `TestDevice` in `tests/native_tests.cpp` |
