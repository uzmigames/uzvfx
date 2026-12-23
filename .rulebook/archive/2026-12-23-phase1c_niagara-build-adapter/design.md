# Design: phase1c_niagara-build-adapter

How the exporter to Niagara works, and what was measured to get there. Sections have the numbers of the items in `tasks.md`.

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
- `replacing` handles packages below `/Game/` only, and one asset at a time. The systems of an effect go aside together (`export.py`). Materials and textures will need the
  same, or a stable set that is not rebuilt.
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

## 1.3 The plan, and who does what

```text
effect ──(C++)──► plan ──(Python, outside Unreal)──► recipe ──(Python, inside)──► systems ──(another process)──► what is there
        MakePlan          recipe, with the catalogue          systems.py: build           systems.py: read
                                    └───────────────────────── differences ─────────────────────────┘
```

- **`src/niagara/plan.cpp`** knows the format and how its features become Niagara. It writes names as a person reads them in Unreal ("Direct Set"),
  and no path of an asset.
- **`targets/niagara/plan.py`** knows the engine. `recipe` finds each name in the catalogue and refuses what is not there: a module, an input, an option,
  a type that does not fit, an input that is not in use yet, a property of a renderer. All of it before Unreal starts, and in the tests of the gate.
- **`targets/niagara/systems.py`** knows nothing: it calls the toolset in the order of the recipe.

**The rule of the mapping:** Unreal does what the preview shows. Epic's modules do life cycle, spawn, first values, velocity at birth, noise and the last step
from velocity to position. Everything between is in "Set Parameters" modules with the formulas of `render::Simulation`. Epic's `Drag`, `PointAttraction`,
`VortexForce` or `ScaleColor` have other formulas, masses and defaults; using them would mean to tune each effect twice.

Decisions that are not visible in the plan itself:

- **Order:** clock, `EmitterState`, phase, spawn → random numbers and curves, place in the shape, `InitializeParticle`, `AddVelocity`, first values → `ParticleState`,
  curves, one module per `simulate` entry in its order, `SolveForcesAndVelocity`, what the renderers read.
- **A copy of the emitter for each renderer that needs other attributes** (each light, each decal, sprites with another stretch, meshes that point along the
  movement). The toolset cannot write the bindings of a renderer, so each reads the usual attributes. The copy has the same seed and the same modules at birth,
  so its particles are the same.
- **Order of drawing:** `sortOrderHint` counts over all renderers of the effect.
- **Tiers:** `disable` becomes the quality levels of the emitter, `spawn_scale` its scalability override. Low, medium and high are Unreal's levels 0 to 2.
- **CPU or GPU:** more than about 100 particles alive and only sprites or meshes: GPU, with the bounds of the effect as fixed bounds.
- **Events:** the emitters of one event are a system of their own, `NS_<Name>_<Event>`, which the game starts.

## 1.4 Capability table

`Capabilities()` in `src/niagara/plan.cpp`: full, approximate or missing, the last two with a note. `check` reports only what the effect uses. A test takes every
module, shape, velocity and renderer from the schema and fails when one has no line, so the format cannot grow without a decision for the target.
"Missing" stands for "refused" in the architecture: the export goes on without that feature and says so. Today these are the materials, textures and meshes of
`phase1d_niagara-material-library`, `start_frame`, materials per tier, and `importance`.

## 1.5 Export

`uzvfx export <effect> --target niagara --project <uproject>` writes the plan to `<project>/Saved/uzvfx/plan.json` and starts `export.py` with the Python that Unreal
brings, so nothing has to be installed. The old systems of the effect are moved aside together; they come back if the build fails, if Niagara's compiler reports
an error, or if one value differs on reading.

- **Time:** 60 to 70 s to build the brazier (7 emitters) and about 28 s to read it, on a busy machine. Each call of the toolset opens the whole system anew, 0.03 s in a small
  system and 0.2 s in a large one, so only the number of calls counts. The export skips what is Unreal's default already (it is still compared) and reads whole stacks.
- **What "equal" means:** every value of the plan is there, as the same float32, in the same order, and there is no emitter, module or renderer more. Other
  properties keep Unreal's defaults and are not looked at.

## 1.6 Does it do the same?

`python -B -m targets.niagara.tests.conformance PROJECT.uproject` exports two effects (`tests/fixtures/conformance.py`), plays them in Unreal step by step, and compares
the particles with those of our simulator. The system stands away from the origin and turned by 90 degrees. Each plays twice: with our steps of 1/60 s, and with
steps from 1/60 to 4/60 s in turn, as a game has them. Exit status 2 when a limit is passed. Evidence:
`docs/analysis/uzvfx-foundation/evidence/niagara-conformance.json`.

| What | Difference | Limit |
|---|---|---|
| Particles without chance: number, place, speed, size, colour, turn | at most 0.5% | 1% |
| Age, also with uneven steps | at most 0.00005 s | 0.01 |
| A loop of particles that live one period | always exactly one, in every step | none |
| Particles with chance (400 at once): the spread of place, speed, size, colour, life | 0.36 to 0.83 of what chance alone passes once in a thousand times | 1 |
| Curl noise: mean speed, size of the swirls | 5%, 14% | 15%, 30% |
| Uneven steps, emission that ends: number alive | at most one | one |

The brazier was played over two loops of 4 s as well: always one light, with even and with uneven steps.

What the comparison found, which no reading of the values could:

- `Particles.Initial.*` cannot be read in an expression, so first values are kept in `Particles.UZV.First*`.
- **The clock of an emitter leaves out the first step.** When a system starts, Niagara updates its emitters with a step of 0.0001 s and its particles with the real one
  (`NiagaraSystemSimulation.cpp`, `UpdateOnSpawnParameters`). From then on `Emitter.LoopedAge` is late by the length of the first step: rates lose what they emit in it, bursts
  with a delay come late, and in a loop of particles that live one period nothing is there for one step, such as a light that goes out. The plan starts the clock with that
  step. A clock measured with even steps only looks like "`LoopedAge` is the start of the step", which is wrong as soon as the steps are uneven.
- At a birth, `LoopedAge` is a mix of the two ends of the step, and in the step that closes a loop that is nonsense. The phase at birth comes from `Emitter.Age`.
- A window of emission lost its last particle by rounding, in Niagara and in our simulator. Both are corrected.
- An emitter that runs once stops emitting in the step that reaches its end, and Epic's burst passes over what belongs into the step that closes a loop. The plan lets the
  emitter last 0.25 s longer, and gives such a burst its time before 0.
- `asin` gave wrong angles on the CPU of Niagara; `atan2` is right.
- The noise of Epic is another one. With strength × 1.26 and frequency × 830 it has our mean push and our size of swirls (six and eight frequencies, 800 particles each).
- With uneven steps Epic's `SpawnRate` spreads what is born in the first and the last step of a window over that whole step, so those births are off by less than a step.
  Left as it is.

## 1.7 Three exports in a row

`uzvfx export` three times over the same effect, each time with another lifetime in it, in Unreal 5.9: status 0, read back equal, one file in the folder, nothing left aside,
no crash. 49 to 76 s each with other work on the machine; the brazier took 199 s then, and 101 s on a quieter one.

## Facts about the toolset found on the way

- `CreateNiagaraSystem` with `templateSystem: null` gives an empty system (F-019 left this open). The argument must be present.
- A commandlet starts with almost nothing in the asset registry: `scan_paths_synchronous(["/Niagara"], True)` first, or searches and `GetNiagaraScriptDigest` find nothing.
- Python inside Unreal ignores `PYTHONPATH`; it reads `UE_PYTHONPATH`.
- `NiagaraBool` is written as -1 for true and 0 for false.
- `GetSystemCompileState` waits for the end of the compile. For a system with a GPU emitter it returned nothing in the commandlet, so the state of such a system is
  known only in the preview stage (F-016). For CPU systems it read `UpToDate` without errors.

- A property that another one brings into use is refused when both come in one call. The booleans go first, in a call of their own.
- A system that was loaded compiles at its first use, and that goes on only between the frames of the editor: `main_over_frames` in `job.py`.
- `NiagaraComponent` does not simulate in the commandlet; the whole editor off screen does.

## Not tested

- Export while an editor has the same project open: the file may be locked, and that editor keeps the old asset in memory.
- Users other than a level and a Blueprint: animation notifies, sequences, World Partition levels with one file per actor. They also hold the asset by path.
- Assets under source control that locks files, plugin content, and effects with their own materials and textures.
- A system that was edited by hand in the editor between two exports.
