# Proposal: phase1d_catalog-vfx-entries

## Why
The VFX tab of the Toolbox catalogue exists and is empty (F-024, F-035; docs/analysis/uzvfx-foundation/09-catalog-integration.md). The owner accepted the folder and the categories (D2).

## What Changes
`uzvfx publish` and `vfx_entries()` in the panel of Assets3D. Workstream C (content and catalogue). Depends on phase1c_effect-renderer for the pictures, not on Unreal. Changes another repository, so it is agreed first with the session that works on portal.py. Exit test: the brazier appears in the VFX tab, in its category, with its sheet.

## Impact
- Affected specs: none
- Affected code: src/registry/ here; Pipeline/panel/portal.py in the Assets3D repository; no change in the viewer
- Breaking change: NO
- User benefit: effects are listed by category beside the other assets
