## 1. Implementation
- [ ] 1.1 Review level in Unreal equal to our review scene: floor, figure, camera, bloom; frames picked around the peak
- [ ] 1.2 Functional measurements through `PreviewNiagaraSystemWithOptions`
- [ ] 1.3 Coverage, brightness and bounds over time compared between our renderer and Unreal, with a measured tolerance
- [ ] 1.4 Gates 1 to 3 of 08-quality-gates.md as a report with an exit code, and `review --target niagara`
- [ ] 1.5 Effects broken on purpose: empty, never ending, outside its bounds, loop with a jump
- [ ] 1.6 Exit test: every broken effect is caught, and a good one passes

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [ ] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [ ] 2.2 Write tests covering the new behavior
- [ ] 2.3 Run tests and confirm they pass
