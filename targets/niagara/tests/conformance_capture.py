"""Inside Unreal, in the whole editor: plays systems step by step and reads their particles (see conformance.py)."""

from __future__ import annotations

from collections.abc import Callable, Generator
from itertools import cycle
from typing import Any

import unreal
from job import Json, call, main_over_frames, ref

READERS: dict[str, Callable[[Any, str, str], list[Any]]] = {
    "float": lambda cache, name, emitter: list(cache.read_float_attribute(name, emitter)),
    "int": lambda cache, name, emitter: list(cache.read_int_attribute(name, emitter)),
    "vector2": lambda cache, name, emitter: [[v.x, v.y] for v in cache.read_vector2_attribute(name, emitter)],
    "vector": lambda cache, name, emitter: [[v.x, v.y, v.z] for v in cache.read_vector_attribute(name, emitter)],
    "position": lambda cache, name, emitter: [
        [v.x, v.y, v.z] for v in cache.read_position_attribute(name, emitter, False)
    ],
    "color": lambda cache, name, emitter: [[v.r, v.g, v.b, v.a] for v in cache.read_color_attribute(name, emitter)],
    "quaternion": lambda cache, name, emitter: [
        [v.x, v.y, v.z, v.w] for v in cache.read_quat_attribute(name, emitter, False)
    ],
}


MOST_WAITS = 3000  # frames of the editor


def play(
    path: str, emitters: dict[str, dict[str, str]], frames: list[int], steps: list[int], place: Json
) -> Generator[None, None, dict[str, Any]]:
    """The particles at each of `frames`. These, and the lengths in `steps`, which go around, are in 1/60 s."""
    library = unreal.NiagaraSimCacheFunctionLibrary
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = actors.spawn_actor_from_class(
        unreal.NiagaraActor, unreal.Vector(*place["location"]), unreal.Rotator(0, 0, place["yaw"])
    )
    component = actor.get_component_by_class(unreal.NiagaraComponent)
    component.set_asset(unreal.EditorAssetLibrary.load_asset(path))
    component.set_force_solo(True)

    def advance(length: int) -> Any:
        """The state after one more step; None when there is none."""
        cache = library.create_niagara_sim_cache(world)
        parameters = unreal.NiagaraSimCacheCreateParameters()
        return library.capture_niagara_sim_cache_immediate(cache, parameters, component, True, length / 60)

    # The first use of a system compiles it, and that goes on while the editor draws its frames.
    for _ in range(MOST_WAITS):
        component.reinitialize_system()
        if advance(1):
            break
        yield
    else:
        raise RuntimeError(f"{path} does not start")
    for _ in range(60):  # shaders for the GPU
        yield
    component.reinitialize_system()
    out: dict[str, Any] = {}
    frame = 0
    for length in cycle(steps):
        if frame >= max(frames):
            break
        frame += length
        cache = advance(length)
        if not cache and component.is_active():
            raise RuntimeError(f"{path}: frame {frame} was not captured")
        if frame in frames:
            out[str(frame)] = {
                emitter: {
                    name: READERS[kind](cache, name, emitter) if cache else [] for name, kind in attributes.items()
                }
                for emitter, attributes in emitters.items()
            }
    actors.destroy_actor(actor)
    return out


def run(job: Json) -> Generator[None, None, Json]:
    systems = []
    for system in job["systems"]:
        frames = yield from play(system["path"], system["emitters"], system["frames"], system["steps"], job["place"])
        state = call("System.GetSystemCompileState", system=ref(system["path"]))
        systems.append({"path": system["path"], "steps": system["steps"], "frames": frames, "compile": state})
    return {"systems": systems}


main_over_frames(run)
