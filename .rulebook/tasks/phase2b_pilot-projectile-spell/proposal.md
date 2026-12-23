# Proposal: phase2b_pilot-projectile-spell

## Why
A spell is a set of effects in sequence, the central case of the project (F-005; docs/analysis/uzvfx-foundation/01-reference-measurements.md), and it is what freezes version 1 of the format.

## What Changes
Cast, travel and impact as three systems from one `.uzvc`, in two elements. Workstream C (content), with A and B for what is missing. Depends on phase2a_pilot-creature-attack. Exit test: both elements accepted by the owner, the second without a new template.

## Impact
- Affected specs: package format version 1
- Affected code: library/, schemas/ (version 1), targets/niagara/
- Breaking change: NO
- User benefit: complete spells from one file, and a stable format
