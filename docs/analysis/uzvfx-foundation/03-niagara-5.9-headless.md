# 03 — Building Niagara systems without opening the editor

This was the largest technical doubt of the project, so it was tested instead of assumed. Probe: `spikes/niagara-headless/`
(`probe.py`, `preview.py`, `run.sh`, `preview.sh`). Evidence: [evidence/niagara-probe.json](evidence/niagara-probe.json) and
[evidence/niagara-probe-sheet.png](evidence/niagara-probe-sheet.png). Engine: 5.9.0, CL 61469031, in `W:\UE_5.9`.

| Check | Result |
|---|---|
| Create a system with emitter, 8 modules, values, curve, HLSL expression, GPU simulation, fixed seed, user variable and ribbon renderer, then save | **Pass**, 24 calls, 17 s including compile and save |
| Read it back in another process | **Pass**, the values are equal to what was written |
| Build the same system twice and compare | **Pass** by content (identical read-back JSON); the files differ in size |
| Delete and recreate at the same path in one process | **Fail**, the editor crashes (twice out of two) |
| Render frames in the commandlet | **Fail**, black frames |
| Render frames in the full editor loop, off screen | **Pass**, 4 systems in 45 s |

*Commandlet: the editor started without window or frame loop, to run one script and exit.*

## F-013 — Unreal 5.9 can author complete Niagara systems headless

- **Evidence:** `evidence/niagara-probe.json`. API: `W:\UE_5.9\Engine\Plugins\FX\Niagara\Source\NiagaraEditor\Public\NiagaraExternalSystemEditorUtilities.h:1265-1430`
  (`UNiagaraExternalEditUtilities`). The `NiagaraToolsets` plugin offers it as 46 JSON tools, called from Python with
  `unreal.ToolsetRegistry.execute_tool("NiagaraToolsets.NiagaraToolset_System", tool, json)`.
- **Impact:** the export to Niagara is viable **without writing an Unreal plugin**. The result is a normal, editable system.
- **Confidence:** high for what the probe covered. Not tested: materials and textures coming from a UzVFX package, mesh
  import, simulation stages, events between emitters.

## F-014 — The API is experimental and can change

- **Evidence:** same header, lines 46-48: "EXPERIMENTAL! DO NOT USE EXCEPT FOR TESTING! EVERYTHING HERE IS SUBJECT TO CHANGE
  WITHOUT NOTICE!". The header does not exist in the local 5.7, exists in 5.8, and from 5.8 to 5.9 the differences seen were additions
  (enum entries, simulation stage reference). `ToolsetRegistry.uplugin` is marked experimental and `NoRedist`.
- **Impact:** the dependency is acceptable only behind a thin adapter, pinned to 5.9, with a conformance test that runs before
  an engine upgrade. The `.uasset` files that were already exported do not depend on the API.
- **Confidence:** high.

## F-015 — Recreating an asset in the same process crashes the editor

- **Evidence:** exit code 3, access violation during the save, twice out of two attempts. The same steps with a new name
  passed four times out of four. The cause inside the engine was not identified.
- **Impact:** re-export is the most common operation, so this needs a designed answer: build under a new staging name, read it back,
  and replace the old asset from a **new process**. The replacement step itself still has to be proven (task 4 of the plan),
  including that references from levels and animations survive.
- **Confidence:** high for the symptom; the way around it is a proposal.

## F-016 — Authoring and rendering need different ways of starting Unreal

- **Evidence:** in the commandlet even Epic's own systems render black and their bounds stay at 1 cm, so time does not advance.
  With `UnrealEditor.exe -ExecutePythonScript -RenderOffscreen` the same systems render. In the commandlet the compile state
  stayed incomplete before the save and read `UpToDate`, without errors, after it.
- **Impact:** two stages: **build** (`-run=pythonscript -NullRHI`) and **preview** (full editor, off screen). GPU script errors can only be
  trusted from the second one: under `-NullRHI` the GPU script status was `Unknown`.
- **Confidence:** high.

## F-017 — The same input gives the same content, not the same bytes

- **Evidence:** two builds gave the same read-back JSON (185,587 characters), while the `.uasset` files had 485,614 and 485,566 bytes.
- **Impact:** export tests compare the read-back JSON, never the file hash. UzVFX records the hash of its own package to know
  whether an asset is out of date.
- **Confidence:** high for one system built twice; more cases come with the conformance test.

## F-018 — Known gaps of this path

| Gap | Evidence | Consequence |
|---|---|---|
| Lightweight emitters and data channels | `fundamentals.py:91-92` in the toolset skills; `NiagaraExternalSystemEditorUtilities.cpp:1230` ("TODO: Stateless") | not in version 1 |
| Light, decal and component renderers run on CPU only | `renderers.py` in the same folder | the exporter puts them on a CPU emitter |
| A dynamic material parameter that the material does not declare is dropped silently | `renderers.py` | UzVFX checks the pair before the export |
| `smoothstep` does not exist in the CPU expression language | `custom_hlsl.py` | UzVFX owns the expressions it emits |
| No tool waits for the compile | `NiagaraSystem.h:453` is C++ only | read the state after the save, confirm it in the preview stage |

- **Confidence:** high for the statements of the sources; only the last row was seen in the probe.

## F-019 — Module paths and templates cannot be hard-coded

- **Evidence:** `ShapeLocation` is not at `/Niagara/Modules/Spawn/Location/ShapeLocation` but in the subfolder `V2`. The plugin has 283
  module assets. A system made from the template `DefaultSystem` brings an extra emitter, `Fountain`: it is the group of
  small dots in the probe sheet.
- **Impact:** a scan of the engine writes a **module catalogue** (path, inputs, types, version) that the adapter reads. A system starts
  from an empty template, and the read-back must list exactly the emitters that UzVFX asked for.
- **Confidence:** high. The header says a null template gives an empty system (line 1276); the probe did not use that.

## F-020 — The built-in preview is a functional check, not an art review

- **Evidence:** `W:\UE_5.9\Engine\Plugins\FX\Niagara\Source\NiagaraEditor\Private\NiagaraBakerFunctionLibrary.h:89` ("Exposure and background are deliberately absent"),
  lines 245-246 (at most 32 frames, at most 1024 px). It returns coverage, luminance and bounds per frame.
- **Impact:** useful to prove that an effect appears, moves and ends. Judging beauty needs a review level with floor, light, bloom and a
  character for scale.
- **Confidence:** high.
