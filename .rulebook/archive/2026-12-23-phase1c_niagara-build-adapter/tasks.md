## 1. Implementation
- [x] 1.1 Prove the replacement first: export twice over an asset used by a level, in new processes; the reference must survive
- [x] 1.2 Scan of the engine into a module catalogue: path, inputs and types
- [x] 1.3 Build plan written by the core, and the mapping of 06-architecture.md, starting from an empty system
- [x] 1.4 Capability table and `check --target niagara`: supported, approximated or missing
- [x] 1.5 `export --target niagara`: build, verify by read-back, replace, report
- [x] 1.6 Conformance test: read-back equals the plan for each supported module, value form and renderer
- [x] 1.7 Exit test: three exports in a row leave one correct asset, without a crash

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass
