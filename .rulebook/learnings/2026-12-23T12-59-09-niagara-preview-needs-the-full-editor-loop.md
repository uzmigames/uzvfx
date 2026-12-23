# Niagara preview needs the full editor loop
**Source**: manual
**Date**: 2026-12-23
**Tags**: analysis:uzvfx-foundation, niagara, preview
The commandlet renders black frames because the simulation does not advance, also for Epic systems. Use UnrealEditor.exe -ExecutePythonScript -RenderOffscreen for preview and for GPU compile checks.