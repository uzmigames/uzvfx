## 1. Implementation
- [x] 1.1 JSON Schemas of `manifest.json` and `effect.json`: five value forms, three counting rules, six blend modes, material stages, named texture channels, shader layers with name, version and hash
- [x] 1.2 Strict JSON reader and canonical writer from UzPainter, adapted, with origin recorded
- [x] 1.3 `validate`: errors that name the field; missing files, wrong hashes, unknown fields and missing origin or licence are errors
- [x] 1.4 `pack`, `unpack`, `inspect`: ZIP with deflate at a fixed zlib version and level, sorted entries, fixed dates, PNG stored
- [x] 1.5 Safety limits: entry names, entry count, unpacked size, compression ratio, shader size and includes
- [x] 1.6 Operation registry behind the CLI: exit codes 0, 1 and 2, and a JSON report per operation
- [x] 1.7 Hand-written brazier effect as the first fixture, and one failing fixture per rule
- [x] 1.8 Exit test: two packs byte-identical, unpack and pack again gives the same bytes, Python zipfile opens the file, hostile archives refused

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [x] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [x] 2.2 Write tests covering the new behavior
- [x] 2.3 Run tests and confirm they pass

## Notes
- 1.1: a layer also declares its stage, function and inputs, so that `validate` can check the values that a material gives it. Version 1 has ten simulation modules and five renderers.
- 1.5: `include` is refused in any shader, instead of being allowed inside the package.
- 1.7: the ten layers of the brazier are the first versions for task `phase1c_effect-renderer`, item 1.3. They compile with their declared inputs; nobody has looked at their picture yet.
- Not done, because nothing needs it yet: migration of older versions (only version 1 exists), and a schema for `preview/report.json`, which task `phase1c_effect-renderer` writes.
