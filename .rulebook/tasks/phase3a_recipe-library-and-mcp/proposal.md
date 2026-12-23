# Proposal: phase3a_recipe-library-and-mcp

## Why
Many effects at a constant level come from templates and a shared library, as in PoE2, where 1,047 textures and 530 meshes serve 3,593 player effects (F-006; docs/analysis/uzvfx-foundation/01-reference-measurements.md).

## What Changes
Recipes extracted from the accepted pilots, and the MCP server over the same operation registry. Workstreams A (server) and C (recipes). Depends on phase2b_pilot-projectile-spell. Exit test: an agent makes a new spell from a recipe to the catalogue, without touching the engine by hand.

## Impact
- Affected specs: none
- Affected code: library/, src/registry/, src/mcp/
- Breaking change: NO
- User benefit: effects at a constant level, in quantity
