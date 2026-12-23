# Proposal: phase1b_uzvc-package-core

## Why
Everything else reads or writes the single file, so its format must exist and be strict before any exporter (F-021, F-028, F-029; docs/analysis/uzvfx-foundation/05-file-format.md). The owner chose `.uzvc`: a compressed ZIP with models, shaders, textures and everything else that makes up the effect (D1).

## What Changes
Schemas of manifest and effect, strict validation, deterministic pack and unpack, and the operation registry behind the CLI. Workstream A (native). Depends on phase1a_render-base, item 1 (build skeleton) only. Runs without a GPU. Exit test: the hand-written brazier effect packs, unpacks and validates; two packs are identical byte by byte; Python's zipfile opens the result.

## Impact
- Affected specs: package format
- Affected code: new code only (src/core/, src/registry/, schemas/, tests/)
- Breaking change: NO
- User benefit: one strict, self-contained file that every later task reads or writes
