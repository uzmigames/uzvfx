# 04 — What already exists in UzmiGames

## F-021 — `.uzvfx` and `.uzfx` already belong to UzEngine

- **Evidence:** `E:\UzmiGames\UzEngine\runtime\engine\vfx\asset\vfx_graph.h:9-12` (`"format": "uzvfx"`), and
  `engine\ecs\environment\vfx_emitter_component.h:9` (`.uzfx` emitter files); both are watched by the hot reload in
  `engine\renderer\scene\scene_renderer_init.cpp:891`. The engine also uses `.uzvfxsys`, `.uzvfxmat`, `.uzvfxgraph`, `.uzvfxtype`, `.uzvfxsnap` and `.uzvfxbake`.
- **Impact:** using one of them for the UzVFX file would make two different formats share a name, exactly where UzVFX will
  later export to. **The owner chose `.uzvc`** ("c" for compressed; D1). No file with this extension was found in UzEngine, UzPainter or the Toolbox. UzEngine has a
  note of `UZVC` as the first bytes of its `.uzvfxcache`; there is no conflict, because a `.uzvc` is a ZIP and starts with `PK`.
- **Confidence:** high.

## F-022 — UzEngine will be a real target later, not a rewrite

- **Evidence:** `runtime\engine\vfx` has about 30 modules (attractor, collision, spline, sub-emitter, turbulence, vector field and
  others). Its own assessment: "~60% feature-complete vs UE5 Niagara"
  (`E:\UzmiGames\UzEngine\docs\analysis\vfx-particles\niagara\vfx-gaps-executive-summary.md:20`, March 2026).
- **Owner's note, 2026-12-23:** this part of the engine was still very experimental and is not a model for UzVFX. The export to UzEngine waits until the engine's VFX is decided.
- **Impact:** the effect model carries neither Niagara nor UzEngine names. Each target declares what it supports, and UzVFX reports what is missing.
- **Confidence:** high that the modules exist; the 60% is the engine's own figure and was not checked.

## F-023 — Two proven patterns to follow

| Topic | UzPainter | Toolbox | UzVFX |
|---|---|---|---|
| Language and build | C++23, Zig 0.15.2 (`README.md:4-5`) | C++20, CMake and MSVC | C++23, Zig 0.15.2 (D7, owner) |
| Render base | UzEngine's core, vendored, compute only | none | the same core, plus a drawing layer (`12-render-base.md`) |
| Operations | typed MCP tools, capability list (`docs/architecture/11-mcp-server.md`) | one registry feeds CLI, HTTP jobs and MCP (`docs/jobs-and-mcp.md`) | one registry feeds CLI and MCP |
| File | `.uzp`, SQLite and zstd, revision history (`docs/architecture/09-project-file-format.md`) | not applicable | `.uzvc`, ZIP (`05-file-format.md`) |
| Results | operation receipts | JSON report per operation, non-zero exit on failure (`README.md:37`) | same as Toolbox |

- **Impact:** UzVFX shares the toolchain and the render base with UzPainter, and the way of reporting operations with the Toolbox. The JSON, hash and mesh code comes from UzPainter (F-038).
- **Confidence:** high.

## F-024 — The catalogue already has a VFX tab, waiting for data

- **Evidence:** `E:\UzmiGames\Assets3D\Toolbox\catalog\src\library.hpp:10` lists the tabs `Creatures`, `Players`, `Maps`, `VFX`;
  `app_ui.cpp:166` describes it: "The visual effects of biomes, spells, bosses and attacks."; `E:\UzmiGames\Assets3D\Pipeline\panel\README.md:71-72`: "VFX is still empty".
- **Impact:** listing effects by category needs a new function in `portal.py` and no change in the viewer (`09-catalog-integration.md`).
- **Confidence:** high.

## F-025 — The catalogue shows still pictures only

- **Evidence:** `Toolbox\catalog\src\picture.cpp:80-81` decodes PNG and JPEG. No video or animated playback was found in its sources.
- **Impact:** an effect is movement. A sheet of frames works for the first version; playback is a separate request, and the
  README of the panel says that the look of the viewer changes only on the owner's order.
- **Confidence:** high.

## F-026 — Attack effects have a natural trigger already

- **Evidence:** `Assets3D\Pipeline\engine\engine_clips_editor.py:21-26` creates one `AnimNotify_<marker>` event per marker of a creature's clip.
- **Impact:** an attack effect can bind its phases to those markers (wind-up, hit), so its timing follows the animation instead
  of a guessed delay.
- **Confidence:** high that the events are created; no effect has been attached to one yet.

## F-027 — The game already asks for effects: the Abyssal Dungeon

- **Evidence:** `Assets3D\Environments\Abyssal Dungeon\Docs\Abyssal-Arena-Guide.md:46`: embers and ash flakes are "particle clouds moved by their
  material" (static meshes, not Niagara), and line 49: `MPC_Arena` holds the shock wave of the roar that they react to.
  `Pipeline\panel\README.md:160`: flames, embers and falling ash are not shown because they are "effects, for the VFX tab". No `NS_*` or `NE_*` asset was
  found in the Unreal project.
- **Impact:** the first pilot has a real place, a real light and an owner who already judged that scene: flame, embers and ash for the
  standing fire basket. It must follow the owner's note on that level, that the lava light was exaggerated away from the lava.
- **Confidence:** high.
