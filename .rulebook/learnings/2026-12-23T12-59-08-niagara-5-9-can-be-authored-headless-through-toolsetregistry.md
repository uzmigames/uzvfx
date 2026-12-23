# Niagara 5.9 can be authored headless through ToolsetRegistry
**Source**: manual
**Date**: 2026-12-23
**Tags**: analysis:uzvfx-foundation, niagara, unreal
unreal.ToolsetRegistry.execute_tool('NiagaraToolsets.NiagaraToolset_System', tool, json) in a commandlet with -NullRHI creates, saves and reads back systems. The functions are not direct Python methods. The API is marked EXPERIMENTAL and is absent in 5.7. See 03-niagara-5.9-headless.md and spikes/niagara-headless.