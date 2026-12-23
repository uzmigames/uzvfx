# Proposal: phase1c_niagara-build-adapter

## Why
The probe proved that a Niagara system can be created without the editor, but recreating an asset in the same process crashes, and module paths cannot be hard-coded (F-013, F-015, F-019; docs/analysis/uzvfx-foundation/03-niagara-5.9-headless.md).

## What Changes
The Unreal 5.9 adapter in Python: build, verify by read-back and replace, driven by a build plan that the core writes. Workstream B (Unreal). Depends on phase1b_uzvc-package-core; items 1 and 2 depend on nothing and can start at once. Uses an experimental Epic API (D3, default: yes, behind an adapter). Exit test: the same `.uzvc` exported three times in a row leaves one correct asset, without a crash.

## Impact
- Affected specs: none
- Affected code: targets/niagara/, src/core/ (build plan), grows out of spikes/niagara-headless/
- Breaking change: NO
- User benefit: effects reach Unreal without opening the editor
