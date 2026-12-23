## 1. Implementation
- [ ] 1.1 JSON Schemas of `manifest.json` and `effect.json`: five value forms, three counting rules, six blend modes, material stages, named texture channels, shader layers with name, version and hash
- [ ] 1.2 Strict JSON reader and canonical writer from UzPainter, adapted, with origin recorded
- [ ] 1.3 `validate`: errors that name the field; missing files, wrong hashes, unknown fields and missing origin or licence are errors
- [ ] 1.4 `pack`, `unpack`, `inspect`: ZIP with deflate at a fixed zlib version and level, sorted entries, fixed dates, PNG stored
- [ ] 1.5 Safety limits: entry names, entry count, unpacked size, compression ratio, shader size and includes
- [ ] 1.6 Operation registry behind the CLI: exit codes 0, 1 and 2, and a JSON report per operation
- [ ] 1.7 Hand-written brazier effect as the first fixture, and one failing fixture per rule
- [ ] 1.8 Exit test: two packs byte-identical, unpack and pack again gives the same bytes, Python zipfile opens the file, hostile archives refused

## 2. Tail (docs + tests — check or waive with tailWaiver)
- [ ] 2.1 Update or create documentation covering the implementation (user-visible change: a `rulebook changelog add` fragment, never CHANGELOG.md edits)
- [ ] 2.2 Write tests covering the new behavior
- [ ] 2.3 Run tests and confirm they pass
