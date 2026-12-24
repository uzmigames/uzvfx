# Proposal: phase1g_sample-library

## Why
The owner asked on 2026-12-24 to start making samples of everything possible (fog, explosion, fire, rain, ashes) and to compare each with its result in Niagara. Samples made only with what the format already has show what is missing better than any list, and they are the first content of library/.

## What Changes
library/: short sources of effects, shared texture sources and generated meshes, and one builder that makes the folder form and the .uzvc of each. First wave with the present format only. Each sample is previewed, exported to Niagara and reviewed there, and the pictures of both sides are put on one sheet. What a sample could not do is written down and goes to the feature task that solves it. Workstream C (content). Depends on phase1e_review-and-gates only.

## Impact
- Affected specs: none
- Affected code: library/, tests/
- Breaking change: NO
- User benefit: a first set of effects to use and to judge, and a proof of the export on many kinds of effect
