## 1. Implementation
- [x] 1.1 Review level in Unreal equal to our review scene: floor, figure, camera, bloom; frames picked around the peak
- [x] 1.2 Functional measurements through `PreviewNiagaraSystemWithOptions` (replaced by our own pictures of the same frames: `design.md`, 1.2)
- [x] 1.3 Coverage, brightness and bounds over time compared between our renderer and Unreal, with a measured tolerance (the bounds are fixed by the exporter and proved by the conformance: `design.md`, 1.3)
- [x] 1.4 Gates 1 to 3 of 08-quality-gates.md as a report with an exit code, and `review --target niagara`
- [x] 1.5 Effects broken on purpose: empty, never ending, outside its bounds, loop with a jump
- [x] 1.6 Exit test: every broken effect is caught, and a good one passes (half as many particles look like chance in the pictures, and the read-back of the export finds them: `design.md`, 1.3)

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass
