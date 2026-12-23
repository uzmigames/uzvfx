"""Inside Unreal, in the whole editor: takes the picture of a system in linear light (see parity.py)."""

from __future__ import annotations

from array import array
from collections.abc import Generator
from pathlib import Path
from typing import Any

import unreal
from job import Json, main_over_frames

LIBRARY = unreal.RenderingLibrary
MOST_WAITS = 3000  # frames of the editor
HIDDEN = (
    "Atmosphere",
    "Fog",
    "VolumetricFog",
    "Cloud",
    "SkyLighting",
    "EyeAdaptation",
    "Bloom",
    "MotionBlur",
    "AntiAliasing",
)


def wait(frames: int) -> Generator[None]:
    for _ in range(frames):
        yield


def run(job: Json) -> Generator[None, None, Json]:
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    unreal.SystemLibrary.execute_console_command(world, "r.TextureStreaming 0")
    actor = actors.spawn_actor_from_class(unreal.NiagaraActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    component = actor.get_component_by_class(unreal.NiagaraComponent)
    component.set_asset(unreal.EditorAssetLibrary.load_asset(job["system"]))
    component.set_force_solo(True)

    camera, (width, height) = job["camera"], job["pixels"]
    target = LIBRARY.create_render_target2d(world, width, height, unreal.TextureRenderTargetFormat.RTF_RGBA32F)
    place = unreal.Rotator(roll=0, pitch=camera["pitch"], yaw=camera["yaw"])
    eye = actors.spawn_actor_from_class(unreal.SceneCapture2D, unreal.Vector(*camera["eye"]), place)
    capture = eye.capture_component2d
    capture.set_editor_properties(
        {
            "texture_target": target,
            "fov_angle": camera["fov"],
            "capture_every_frame": False,
            "capture_on_movement": False,
            "capture_source": unreal.SceneCaptureSource.SCS_SCENE_COLOR_HDR,
            "primitive_render_mode": unreal.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST,
            "show_flag_settings": [unreal.EngineShowFlagsSetting(name, False) for name in HIDDEN],
        }
    )

    capture.show_only_actor_components(actor)

    def picture() -> Any:
        capture.capture_scene()
        return LIBRARY.read_render_target_raw(world, target, False)

    # Niagara compiles a system on its first use, between the frames of the editor.
    for _ in range(MOST_WAITS):
        component.reinitialize_system()
        component.advance_simulation(1, 1 / 60)
        if component.is_active():
            break
        yield
    yield from wait(120)
    component.reinitialize_system()
    component.advance_simulation(job["steps"], 1 / 60)
    component.set_paused(True)
    yield from wait(5)
    # Shaders and textures come when they come: the picture is ready when it does not change any more.
    before = array("f")
    for _ in range(MOST_WAITS // 30):
        texels = picture()
        now = array("f", (part for texel in texels for part in (texel.r, texel.g, texel.b)))
        if now == before and any(now):
            break
        before = now
        yield from wait(30)
    else:
        raise RuntimeError("the picture does not come to rest" if any(before) else "the picture stays black")
    Path(job["picture"]).write_bytes(before.tobytes())
    return {"particles": component.is_active()}


main_over_frames(run)
