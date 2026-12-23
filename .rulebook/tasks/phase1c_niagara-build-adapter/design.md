# Design: phase1c_niagara-build-adapter

Covers items 1.1 and 1.2. The other items will add their own sections.

## 1.1 Replacing an asset that is in use

**Answer:** move the old `.uasset` out of the project before Unreal starts, build at the final path in one process, read it back in
another, and put the old file back if anything fails. This is `replacing` in `targets/niagara/host.py`:

```python
with host.replacing(project, "/Game/VFX/NS_Fire"):
    build()      # one Unreal process, creates and saves at the final path
    read_back()  # another one; raise if the content is not the plan
```

The way proposed in F-015 (staging name, then replace from a new process) is **refuted**: it never put the new content in place.

### Why the editor crashed

F-015 blamed creating the asset again in the same process. The process does not matter; the old file does.

1. `EditorAssetLibrary.delete_asset` returned `True` and **left the file on disk**, also when it ran alone in its own process. The engine
   skips the file when something in memory still refers to the package (`ObjectTools.cpp`, `CleanupAfterSuccessfulDelete`), and does not say so.
   What holds the package was not looked for.
2. Saving a new object at a path that has a file which was not loaded makes the editor load that file first, over the new object
   (`FileHelpers.cpp:4181-4184` and `4595-4598`, `UPackage::IsFullyLoaded`). There it crashes.

Point 2 fits the source and every run, but the call stack has no function names, so it is a conclusion and not a direct observation. The deciding
test is `ControlWithoutFile`: same process, same steps, plus the removal of the file itself. Five exports, no crash.

### What was tested

`python -B targets/niagara/tests/replacement_proof.py`, evidence in `docs/analysis/uzvfx-foundation/evidence/niagara-replacement.json` (73 Unreal processes).
A level holds a `NiagaraActor` with its own value for `User.Intensity`, and a Blueprint holds the system in its defaults. Three versions with different
emitters, modules, curves, simulation target and user variables are exported in the order 2, 3, 1, 2, 3 over version 1. A method stops at its first failure.
After each export a new process compares the content with a fresh build, reads both references from disk and from the loaded objects, and lists what is left in the folder.

| Method | Result |
|---|---|
| Old file moved aside, then build at the final path (**chosen**) | **pass**, 5 of 5 |
| Edit the existing system in place: remove emitters and user variables, fill it again | **pass**, 5 of 5 |
| Delete, remove the file and create, all in one process | **pass**, 5 of 5; only a test of the cause |
| Delete and create in one process (F-015) | crash |
| Build at the final path over the old file, in a new process | crash |
| Delete in one process, build in the next | crash, because the delete left the file |
| Staging name; delete and rename in one process | no crash, but the rename is refused: the old content stays and the staging asset is left over |
| Staging name; delete and rename in two processes | the same |
| Staging name; consolidate the old asset into it | the content is new, but the users now point to the staging name and a redirector stays |

A crash never damaged the old asset. An export costs one process of about 10 s, plus the same again to read it back; the times in the evidence
go up to 25 s because the machine was busy.

**Failure is safe (tested):** when the export fails after its save, and when a former export was killed half-way, the old asset comes back and its users still find it.

### Why not in place

It passed the same tests and its file does not grow. It is still the second choice:

- what the exporter does not reset stays: system properties, effect type and scalability set by hand or by an older exporter. The test did not change these;
- it needs the old asset to load, so an asset broken by an engine upgrade cannot be repaired by an export;
- a build at an empty path is the same code for the first export and for all others.

It is the better way if one day the export must run inside an editor that a person has open, because it keeps the object that the open level uses.

### Rules for the exporter

- Never trust `delete_asset`; look at the file.
- Never create or save at a path where a file exists, except in place, with the old asset loaded.
- Compare the content without the emitter fields `Id` and `IdName`: they are new at each creation.
- `replacing` handles packages below `/Game/` only, and one asset at a time. An effect with materials and textures needs all of them moved aside together, or a stable
  set that is not rebuilt; this belongs to item 1.5.
- A file that `replacing` finds aside is the good one. What is then at the path of the asset was left by a killed export, and is thrown away
  (`targets/niagara/tests/test_host.py`; found in review, after the runs in the evidence).

## 1.2 Module catalogue

`python -B targets/niagara/make_catalogue.py PROJECT.uproject` asks the toolset of the engine for every Niagara script and writes
`targets/niagara/catalogue/ue-5.9.json`: 265 modules (157 exposed), 280 dynamic inputs (237 exposed), 8 renderers and 142 enums. Two scans gave
the same bytes; one takes about 14 minutes and up to 24 GB of memory. `--check` compares instead of writing and ends with 2 when the engine changed.
The fields are described at the top of `make_catalogue.py`.

What the exporter must respect:

- **Find a module with `resolve(catalogue, section, name)`**, never by a path. Names repeat: there are two `CurlNoiseForce`, and only the one in
  `Update/Forces/V2` is exposed. `resolve` fails when not exactly one exposed script has the name.
- **Never put a script with `exposed: false` in a stack.** Epic hides or deprecates them, and `ConeMask` takes the editor down.
- **Some inputs exist only after others are set.** `writable_after` lists what to set first, in order: 968 of the 2,288 inputs of exposed modules.
  For 156 the scan found no way to write them; the plan must not use them.
- 2,106 of those inputs have a default in the catalogue. An input without one must be written by the plan, or read back before it is trusted.

Limits: only `/Niagara` was scanned, not the plugins, and one option of `Noise/Waveform` was not read completely.

## Facts about the toolset found on the way

- `CreateNiagaraSystem` with `templateSystem: null` gives an empty system (F-019 left this open). The argument must be present.
- A commandlet starts with almost nothing in the asset registry: `scan_paths_synchronous(["/Niagara"], True)` first, or searches and `GetNiagaraScriptDigest` find nothing.
- Python inside Unreal ignores `PYTHONPATH`; it reads `UE_PYTHONPATH`.
- `NiagaraBool` is written as -1 for true and 0 for false.
- `GetSystemCompileState` waits for the end of the compile. For a system with a GPU emitter it returned nothing in the commandlet, so the state of such a system is
  known only in the preview stage (F-016). For CPU systems it read `UpToDate` without errors.

## Not tested

- Export while an editor has the same project open: the file may be locked, and that editor keeps the old asset in memory.
- Users other than a level and a Blueprint: animation notifies, sequences, World Partition levels with one file per actor. They also hold the asset by path.
- Assets under source control that locks files, plugin content, and effects with their own materials and textures.
- A system that was edited by hand in the editor between two exports.
