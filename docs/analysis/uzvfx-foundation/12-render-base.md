# 12 — The render base: UzEngine's core, as in UzPainter

**Owner's direction, 2026-12-23:** use UzEngine's render code as the base, as UzPainter does, so that the tools share one foundation; take only
what is useful; do **not** follow the engine's VFX part, which was still very experimental. This settles decision D7 and replaces the first
version of `06-architecture.md`, which had no renderer of its own.

## F-036 — The core can draw effects off screen

UzPainter never tested this: it uses the core for compute only (F-037). So it was tested in `spikes/render-core/`.
Evidence: [evidence/render-core-spike.json](evidence/render-core-spike.json) and [evidence/render-core-spike-sheet.png](evidence/render-core-spike-sheet.png).

| Check | Result |
|---|---|
| Build UzPainter's copy of the core with Zig 0.15.2, in place | **Pass**, about 20 s from zero, 5 s after a change |
| GPU simulation, with draw arguments written by the GPU | **Pass**, 900 particles, 0.13 ms per step |
| Premultiplied alpha in HDR: one material glows and darkens | **Pass**, visible on the dark and on the light floor |
| Soft particles that read the scene depth | **Pass** |
| Mesh emitter with scrolling noise | **Pass** |
| Same pictures in three processes | **Pass**, byte for byte |
| D3D12 debug layer | **Pass**, 0 messages |
| Ten UzEngine shaders (bloom, exposure, tone mapping, ambient occlusion, image lighting) compiled alone | **Pass**; compiled only, not run |
| Whole run: device, shaders, 162 simulation steps, 6 pictures | **0.72 s** (the Unreal preview took 45 s for 4 systems) |

- **Impact:** an agent can change an effect and see the movement in about one second. Quality comes from many review rounds, so this changes what
  the project can reach. The sheet is also free of the 32-frame limit and the missing exposure of Unreal's built-in preview (F-020).
- **Confidence:** high for DX12 on the RTX 4090. The effect in the sheet proves the path, not the art: the flame is overexposed and shapeless.
  Not tested: Vulkan, ribbons, sorting, refraction, textures with mips.

## F-037 — UzPainter's GPU layer is compute only; the drawing layer is ours to write

- **Evidence:** a search for `CreateGraphicsPipeline`, `DrawIndexed` and `BeginRenderPass` in `UzPainter\src` and `tests` finds nothing. The core itself has
  eight blended targets, instancing, indirect draws, depth and HDR formats
  (`UzPainter\thirdparty\uzengine-render-core\engine\rhi\rhi_types.h`, `RHIGraphicsPipelineDesc` and `RHIBlendDesc`; `rhi_command_list.h:230-284`).
- **Impact:** UzPainter gives the foundation (device, queue, shader compilation and cache, read-back). Pipelines, blending, sorting and passes are new
  code in UzVFX.
- **Confidence:** high.

## F-038 — What to take and what to leave

| Take | From | Why |
|---|---|---|
| Render core: device, commands, shader compiler, math, log (97 files, about 29 thousand lines) | **UzPainter's copy**, not UzEngine | 13 documented changes; several fix real defects, such as endless GPU waits and the Agility SDK folder (`MODIFICATIONS.md`) |
| GPU layer: `backend`, `device`, `engine_thread`, `kernel_cache`, `disk_cache`, `texture_readback`, `image_pass`, `mips` | `UzPainter\src\render` | they include only the core and each other; `image_pass` can serve the texture generators |
| Strict JSON with one canonical form, SHA-256, PNG and EXR; the vendored zlib for the package | `UzPainter\src\uzp_core\manifest`, `src\store\bundle_codec.h` | matches rules 1 and 2 of `05-file-format.md` |
| FBX and GLB import | `UzPainter\src\mesh` | about 60% of the emitters are meshes (F-002) |
| Import tooling: origin, hash list, log of changes | `UzPainter\tools\vendoring` | keeps the copy traceable |
| Bloom, exposure and tone mapping shaders | `UzEngine\runtime\shaders\runtime\postprocess` | an effect cannot be judged without bloom |

| Leave | Why |
|---|---|
| `UzEngine\runtime\engine\vfx` and its shaders | owner's direction |
| Scene renderer, render graph, entity system, global illumination, atmosphere | UzVFX draws one effect in one fixed scene |
| UzPainter's compositor, document, parity tooling, embedded Python | another problem |
| Vulkan at first | not needed for Niagara on Windows; the core keeps it available |

- **Known differences between the copies:** UzEngine's `main` changed 16 files of the same folders after UzPainter's copy was taken. One matters here: a projection
  fix in `engine\math\mat4.cpp` ("clip w must not include +1"), which UzPainter's copy lacks. UzVFX has it as its first logged change (`UZV-MOD-001`).
- **Log defect in the core:** `LogFlushAll` flushes the loggers registered in spdlog, but the core never registers its own (`engine\logging\log.cpp`), so it writes
  nothing. In the spike the log stayed empty before a crash. UzPainter calls the same function. Corrected here (`UZV-MOD-002`), and called before every piece of GPU work.
- **Pipeline defect in the core:** the pool keeps what a slot held, and only a compute pipeline sets `isCompute`. A graphics pipeline in the slot of a released compute pipeline stayed marked as compute, so its
  root constants were lost and it drew with the textures of the draw before it. It shows only in a program that releases pipelines and makes others: the window did from the second effect on. Corrected here (`UZV-MOD-003`);
  UzEngine and UzPainter still have it.
- **Link trap:** the core must be linked as a static library, as UzPainter does. With its sources compiled straight into the executable, the process aborts while the device
  is created. The cause was not identified.
- **Confidence:** high.

## F-039 — One implementation of each material layer, in two places

- **Evidence:** both sides accept HLSL. The core compiles it with DXC (F-036). Unreal accepts it in `Custom` nodes, and Assets3D already creates them by script
  (`Environments\Abyssal Dungeon\Project\arena\unreal\ue_materials.py:50-55`).
- **Impact:** the greatest danger of a second renderer is that it shows one picture and Unreal another. The answer is to write each layer (erosion, ramp, distortion,
  flipbook) **once**, as an HLSL function, and use the same text in our renderer and in the Unreal master material. Rules that make it possible:
  1. a layer function receives everything as a parameter: textures, sampler, depth, time; no global names;
  2. texture reads that need derivatives stay outside loops and conditions;
  3. a parity sheet draws every layer in both and compares them (task 5 of the plan).
- **What stays different on purpose:** bloom, exposure, shadows and scene light belong to each engine. Our preview is for **working**; the owner's verdict is still given in
  Unreal (gate 4).
- **Confidence:** high. All thirteen layers were compared: `evidence/parity.json`. Not measured: whether `Custom` nodes cost Unreal some shader optimisation.

## F-040 — Our renderer keeps the format honest and opens the GPU generators

- **Impact 1:** the `.uzvc` has two readers from the first day, our renderer and Niagara. A feature that only makes sense in Niagara shows up at once.
- **Impact 2:** noise, masks, ramps and flow maps can be generated with the same base. *Built on the CPU instead: 1024 × 1024 with four channels takes 1.3 s, and the bytes do not depend on the driver.*
- **Impact 3:** a small smoke and fire simulation that writes flipbooks with motion vectors becomes possible. It is the way out if Houdini stays without a licence (F-032) and
  Blender is not good enough. It is an **optional** task, decided after the first pilot, not part of the base.
- **Confidence:** high for 1 and 2 (compute works); 3 was not tested.

## F-043 — What was built, and why it is so

| Choice | Why |
|---|---|
| **The simulation runs on the CPU**, in fixed steps of 1/60 s | an effect has tens to hundreds of particles (F-001), and this way the result does not depend on the GPU. The limits are 100,000 particles alive, about ten seconds of simulation, 2 GiB of textures and 1 GiB of particles; above them there is a clear error |
| **Chance comes from the place of a value in the file**, the seed and the number of the particle | two runs are equal, and an edit in one emitter does not move the particles of another |
| **A material becomes one shader**, made of the layer files that the package carries; the numbers travel in a buffer | a changed curve compiles nothing. Six shaders take 0.5 s the first time, and then come from the cache |
| **Every layer can be turned off** by a mask in the shader | `--breakdown` draws the effect without each layer, which shows what a layer is good for |
| **Drawn at twice the size**, with bloom and tone mapping | thin sparks and ribbons do not flicker between frames |
| **A loop is shown after all its particles were replaced once** | the first second of a loop is not what the player sees |

- **Evidence:** `tests/test_preview.py`, `tests/test_preview_parts.py`, `tests/native_tests.cpp`. The brazier takes 0.6 to 0.8 s per run, 1.1 s when its shaders are new; pictures and report are byte for byte equal in every run and between
  the folder and the file; the debug layer is silent. Measured on one machine, with an RTX 4090.
- **Scene:** floor half dark and half light with lines every metre, a figure of 1.80 m, a camera at 45° looking along −Y with 40° of field of view. `poster.png` and `sheet.png` frame the declared box;
  `game.png` is seen from 15 m, as in the game.
- **Measured per frame:** particles, box, share of the picture that the effect changes, light that it adds, brightest pixel, mean and largest overdraw.
- **Not there:** tiers, parameters other than their default, a root that moves, collision with the floor, shadows, textures in OpenEXR (refused with an error).
- **Confidence:** high for what the tests check. The layers and the kinds of renderer were compared with Unreal (`evidence/parity.json`); whole effects were judged by eye, on two only.

## Limits, so that the renderer does not become the project

1. One effect, one review scene, one camera set. No level, no editor, no game loop.
2. It implements what the format describes and what the exporter supports; nothing else.
3. It never delays Niagara: tasks 3 and 4 of the plan are independent.

## F-044 — The preview window is a second program over the same renderer

| Choice | Why |
|---|---|
| **`uzvfx-view.exe`, and not an option of `uzvfx`** | what runs without a window never links the code of one |
| **`SceneRenderer::Show`** beside `Draw` | the same shaders, particles and order; only the set, the bloom, the exposure and the finish are of the window. `Draw`, which the review measures, did not change |
| **The camera frames what the effect paints most** (`Course::body`) | the declared bounds hold the last spark, and an effect framed by them is small. The box leaves out a thirtieth of what is painted at each side |
| **Dear ImGui, drawn by our own layer** | one device and one way to make a pipeline. Its Windows backend gives keys and mouse |
| **Files are read in the background, and again when they change** | an effect that no longer passes the validation leaves the last picture on screen, with the error over it |
| **At rest nothing is drawn** | the window waits for a touch or a changed file, so it can stay open beside other work |

- **Evidence:** `tests/test_view.py`; `TestPlayer`, `TestOrbit`, `TestBody` and `TestDevice` in `tests/native_tests.cpp`.
- **Not there:** a root that moves, several copies at once, sound, saving a changed parameter.
- **Confidence:** high for what the tests check; the look of the set was judged by eye.

## F-047 — A changed header did not rebuild every file that includes it

- **What happened:** the window crashed with a damaged heap, in the release build only. It held objects built before and after a change of `Renderer` in `effect.h`.
- **Cause:** Zig 0.15.2 writes into the record of a library only the headers of the sources that it really compiled in that run. A source taken from the cache leaves its headers out, and a later change of
  them goes unseen. Files taken in by `#embed` are never recorded.
- **Cure:** `build.zig` gives every library a mark with the hash of all headers, and every source the hash of the files that it embeds.
- **Evidence:** the crash went away in a build from an empty cache; since then a touched header rebuilds what it should.
- **Confidence:** high for the symptom and the cure; the cause was read from the records that Zig left.
