"""Inside Unreal, in the whole editor: plays an exported effect in the review scene and photographs it (see review.py).

The scene is that of shaders/review/scene.hlsl: a floor half dark and half light with a line every metre, a figure of
1.8 m, one sun without shadow, and a sky with two halves. It exists only while this runs; nothing is saved.

A frame is a number of steps of 1/60 s since the effect began. For each one the light goes to frame_<n>.bin, three
floats a pixel before any exposure, and what a player sees, with Unreal's bloom and tone mapping, to frame_<n>.png. Both
have four pixels for each one of the picture that the job asks for, because nothing else smooths the edges, and because
our own renderer has as many: something smaller than a pixel would be seen less often in one of them.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Generator
from itertools import pairwise
from pathlib import Path
from typing import Any

import unreal
from job import Json, call, main_over_frames, ref

EDIT = unreal.MaterialEditingLibrary
ASSETS = unreal.EditorAssetLibrary
DRAW = unreal.RenderingLibrary
FIGURE = [
    *((0, 0), (15, 0), (13, 45), (19, 92), (16, 110), (23, 138)),  # radius and height
    *((18, 149), (7, 153), (7, 157), (11, 166), (9, 176), (0, 181)),
]
SIDES = 24
FLOOR = """float albedo = at.x < 0 ? 0.035 : 0.42;
float2 metre = abs(frac(at.xy / 100 + 0.5) - 0.5) * 100;
float2 width = max(fwidth(at.xy), 0.5);
float2 on = saturate(1.5 - metre / width) * min(1, 1.5 / width);
albedo *= 1 + (at.x < 0 ? 0.35 : -0.18) * max(on.x, on.y);
return albedo * lerp(0.45, 1, smoothstep(8, 45, length(at.xy - figure.xy)));"""
# Of `SceneLight` in shaders/review/common.hlsl: what a white surface gives back.
SUN, TOWARDS_SUN = 0.22, (-0.45, 0.5, 0.75)
SKY_UP, SKY_DOWN = (0.10, 0.12, 0.16), (0.05, 0.052, 0.06)
CUBE, CUBE_LIGHT = "/Engine/EngineResources/GrayLightTextureCube", 0.7713  # measured on the floor
OFF = ("Atmosphere", "Fog", "VolumetricFog", "Cloud", "EyeAdaptation", "MotionBlur", "AntiAliasing", "Vignette")
SETTINGS = (
    "r.TextureStreaming 0",
    "r.DynamicGlobalIlluminationMethod 0",
    "r.ReflectionMethod 0",
    "r.AmbientOcclusionLevels 0",
)
MOST_WAITS = 3000  # frames of the editor
MOST_TAKES = 8
TAKES_ON_GPU = 4  # every material was there in the second one
LAST_STEPS = 10  # one in each frame, because Unreal learns some frames later how many particles the GPU has
COPIES = 5
GAMMA, BRIGHTER = 2.2, 1.5  # with it Unreal's film curve gives the light floor the grey that it has in our picture


def vector(v: Any) -> Any:
    return unreal.Vector(*v)


def wait(frames: int) -> Generator[None]:
    for _ in range(frames):
        yield


def world() -> Any:
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def spawn(kind: Any, place: Any = (0, 0, 0), turn: Any = None) -> Any:
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    return actors.spawn_actor_from_class(kind, vector(place), turn or unreal.Rotator(0, 0, 0))


def matte(name: str, code: str, figure: list[float]) -> Any:
    """A material with only a colour, made by `code` from the place in the world."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    material = tools.create_asset(name, "/Game/UzvfxReview", unreal.Material, unreal.MaterialFactoryNew())
    custom = EDIT.create_material_expression(material, unreal.MaterialExpressionCustom, -300, 0)
    inputs = []
    for given in ("at", "figure"):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", given)
        inputs.append(entry)
    output = unreal.CustomMaterialOutputType.CMOT_FLOAT1
    custom.set_editor_properties({"code": code, "output_type": output, "inputs": inputs})
    at = EDIT.create_material_expression(material, unreal.MaterialExpressionWorldPosition, -600, 0)
    place = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -600, 100)
    place.set_editor_property("constant", unreal.LinearColor(*figure, 0))
    EDIT.connect_material_expressions(at, "", custom, "at")
    EDIT.connect_material_expressions(place, "", custom, "figure")
    EDIT.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for value, target in ((0, unreal.MaterialProperty.MP_SPECULAR), (1, unreal.MaterialProperty.MP_ROUGHNESS)):
        node = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant, -300, 200)
        node.set_editor_property("r", value)
        EDIT.connect_material_property(node, "", target)
    if errors := EDIT.recompile_material(material):
        raise RuntimeError(f"{name}: {errors[0]}")
    return material


def stand(figure: list[float]) -> None:
    """The figure, turned from its outline."""
    actor = spawn(unreal.StaticMeshActor, figure)
    objects = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    root = objects.k2_gather_subobject_data_for_instance(actor)[0]
    wanted = unreal.AddNewSubobjectParams(parent_handle=root, new_class=unreal.ProceduralMeshComponent)
    objects.add_new_subobject(wanted)
    points: list[Any] = []
    normals: list[Any] = []
    triangles: list[int] = []
    for (r0, z0), (r1, z1) in pairwise(FIGURE):
        for side in range(SIDES):
            first = len(points)
            for angle in (2 * math.pi * side / SIDES, 2 * math.pi * (side + 1) / SIDES):
                x, y = math.cos(angle), math.sin(angle)
                points += [vector((x * r, y * r, z)) for r, z in ((r0, z0), (r1, z1))]
                normals += [vector((x * (z1 - z0), y * (z1 - z0), r0 - r1)).normal()] * 2
            triangles += [first, first + 1, first + 2, first + 2, first + 1, first + 3]
    mesh = actor.get_component_by_class(unreal.ProceduralMeshComponent)
    mesh.create_mesh_section(0, points, triangles, normals, [], [], [], False)
    mesh.set_material(0, matte("Figure", "return 0.18;", figure))


def light() -> None:
    x, y, z = TOWARDS_SUN
    sun = spawn(unreal.DirectionalLight, (0, 0, 500), unreal.MathLibrary.make_rot_from_x(vector((-x, -y, -z))))
    white = unreal.Color(255, 255, 255, 255)
    plain = {"cast_shadows": False, "mobility": unreal.ComponentMobility.MOVABLE}
    sun.light_component.set_editor_properties(
        {**plain, "intensity": SUN * math.pi, "light_color": white, "atmosphere_sun_light": False}
    )
    most = max(SKY_UP)
    screen = [round(255 * (1.055 * (v / most) ** (1 / 2.4) - 0.055)) for v in SKY_UP]
    sky = spawn(unreal.SkyLight, (0, 0, 500)).light_component
    sky.set_editor_properties(
        {
            **plain,
            "source_type": unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP,
            "cubemap": ASSETS.load_asset(CUBE),
            "intensity": most / CUBE_LIGHT,
            "light_color": unreal.Color(r=screen[0], g=screen[1], b=screen[2], a=255),
            "lower_hemisphere_is_black": True,
            "lower_hemisphere_color": unreal.LinearColor(
                *(CUBE_LIGHT * down / up for up, down in zip(SKY_UP, SKY_DOWN, strict=True)), 1
            ),
        }
    )
    sky.recapture_sky()


class Eye:
    """A camera that takes what is there now."""

    def __init__(self, camera: Json, pixels: list[int]) -> None:
        turn = unreal.Rotator(roll=0, pitch=camera["pitch"], yaw=camera["yaw"])
        self.capture = spawn(unreal.SceneCapture2D, camera["eye"], turn).capture_component2d
        formats = unreal.TextureRenderTargetFormat
        size = [2 * side for side in pixels]
        self.light = DRAW.create_render_target2d(world(), *size, formats.RTF_RGBA32F)
        # The editor cuts a target to 2048 pixels whenever one of its properties is set, so the size comes last.
        self.screen = DRAW.create_render_target2d(world(), 1, 1, formats.RTF_RGBA8)
        self.screen.set_editor_property("target_gamma", GAMMA)
        DRAW.resize_render_target2d(self.screen, *size)
        exposure = unreal.PostProcessSettings()
        tint = unreal.LinearColor(BRIGHTER, BRIGHTER, BRIGHTER, 1)
        exposure.set_editor_properties({"override_scene_color_tint": True, "scene_color_tint": tint})
        self.capture.set_editor_properties(
            {
                "fov_angle": camera["fov"],
                "capture_every_frame": False,
                "capture_on_movement": False,
                "post_process_settings": exposure,
                "post_process_blend_weight": 1.0,
                "show_flag_settings": [unreal.EngineShowFlagsSetting(name, False) for name in OFF],
            }
        )

    def take(self, target: Any, source: Any) -> None:
        self.capture.set_editor_properties({"texture_target": target, "capture_source": source})
        self.capture.capture_scene()

    def linear(self) -> bytes:
        self.take(self.light, unreal.SceneCaptureSource.SCS_SCENE_COLOR_HDR)
        texels = DRAW.read_render_target_raw(world(), self.light, False)
        return array("f", (part for texel in texels for part in (texel.r, texel.g, texel.b))).tobytes()

    def show(self, file: Path) -> None:
        self.take(self.screen, unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        DRAW.export_render_target(world(), self.screen, str(file.parent), file.name)


class Body:
    """What stands for the character that carries the effect, and what lies over it. A game does the same, for no system
    can. It is there while the first system runs."""

    def __init__(self, body: Json, systems: list[Json], place: Any) -> None:
        self.systems = systems
        self.component = spawn(unreal.SkeletalMeshActor, place).skeletal_mesh_component
        self.component.set_skinned_asset_and_update(ASSETS.load_asset(body["mesh"]))
        for slot in range(self.component.get_num_materials()):
            self.component.set_material(slot, ASSETS.load_asset(body["material"]))
        make = unreal.MaterialLibrary.create_dynamic_material_instance
        self.over = [make(world(), ASSETS.load_asset(s["over"])) if s["over"] else None for s in systems]

    def go(self, step: int, given: dict[str, float]) -> None:
        """The last system that has begun and covers the body does so."""
        on = None
        for system, over in zip(self.systems, self.over, strict=True):
            if over and system["starts"] <= step and (system["stops"] is None or step < system["stops"]):
                on = over
                on.set_scalar_parameter_value("Seconds", (step - system["starts"]) / 60)
                for name, value in given.items():
                    on.set_scalar_parameter_value(name, value)
        self.component.set_overlay_material(on)
        stops = self.systems[0]["stops"]
        self.component.set_visibility(stops is None or step < stops)


class Player:
    """The systems of an effect, each from the step at which it starts, and the body that carries them if it has one."""

    def __init__(self, job: Json, place: Any = (0, 0, 0)) -> None:
        self.systems, self.given = job["systems"], job["given"]
        self.body = Body(job["body"], self.systems, place) if job["body"] else None
        self.components = []
        for system in self.systems:
            actor = spawn(unreal.NiagaraActor, place)
            if self.body:
                keep = unreal.AttachmentRule.KEEP_WORLD
                actor.attach_to_component(self.body.component, "", keep, keep, keep, False)
            component = actor.get_component_by_class(unreal.NiagaraComponent)
            component.set_asset(ASSETS.load_asset(system["path"]))
            component.set_force_solo(True)
            self.components.append(component)
        self.restart()

    def restart(self) -> None:
        for component in self.components:
            component.set_visibility(False)
        if self.body:
            self.body.component.set_visibility(False)
        self.done = [0] * len(self.systems)

    def at(self, step: int) -> dict[str, float]:
        """What the preview has set at a step."""
        return {name: values[min(step, len(values) - 1)] for name, values in self.given.items()}

    def advance(self, i: int, steps: int) -> None:
        component = self.components[i]
        if not self.given:
            component.advance_simulation(steps, 1 / 60)
            return
        for step in range(steps):
            for name, value in self.at(self.systems[i]["starts"] + self.done[i] + step + 1).items():
                component.set_variable_float(name, value)
            component.advance_simulation(1, 1 / 60)

    def wakes(self) -> bool:
        """Starts every system. One that is not compiled yet does not."""
        for component in self.components:
            component.set_paused(False)
            component.reinitialize_system()
            component.advance_simulation(1, 1 / 60)
        return all(component.is_active() for component in self.components)

    def go(self, step: int) -> None:
        """Forward to a step, and hold there."""
        if self.body:
            self.body.go(step, self.at(step))
        for i, (system, component) in enumerate(zip(self.systems, self.components, strict=True)):
            # A game ends a loop before the step in which its event comes, so nothing is born in that one any more.
            stop = None if system["stops"] is None else system["stops"] - 1
            due = (step if stop is None else min(step, stop)) - system["starts"]
            # A system shows nothing before its first step, which the game does in the frame in which it starts one.
            missing = (1 if due == 0 else due) - self.done[i]
            component.set_paused(False)
            if self.done[i] == 0 and missing > 0:
                component.set_visibility(True)
                component.reinitialize_system()
            if missing > 0:
                self.advance(i, missing)
                self.done[i] += missing
            if stop is not None and step > stop:
                component.deactivate()
                component.advance_simulation(step - max(stop, system["starts"] + self.done[i]), 1 / 60)
                self.done[i] = step - system["starts"]
            component.set_paused(True)


def apart(steps: list[int], one: list[bytes], other: list[bytes]) -> Generator[str]:
    """By how much two takes of the same frames differ, and where."""
    for step, a, b in zip(steps, one, other, strict=True):
        if a != b:
            gaps = [abs(x - y) for x, y in zip(array("f", a), array("f", b), strict=True)]
            where = gaps.index(max(gaps)) // 3
            yield f"step {step}: {sum(gap > 0 for gap in gaps)} values, {max(gaps):.3g} at most, in pixel {where}"


def film(eye: Eye, player: Player, steps: list[int], out: Path, on_gpu: bool) -> Generator[None]:
    """All the frames, again and again until they are those of the time before: a material is compiled when it is seen
    for the first time, and is missing until then. The GPU keeps its particles in another order each time, so with them
    no two takes are the same."""
    for _ in range(MOST_WAITS):
        if player.wakes():
            break
        yield
    before: list[bytes] = []
    last: list[bytes] = []
    for take in range(1, MOST_TAKES + 1):
        player.restart()
        taken = []
        for index, step in enumerate(steps):
            player.go(step)
            yield from wait(3)
            taken.append(eye.linear())
            (out / f"frame_{index}.bin").write_bytes(taken[-1])
            eye.show(out / f"frame_{index}.png")
        if taken == before or (on_gpu and take == TAKES_ON_GPU):
            return
        last, before = before, taken
        unreal.AutomationLibrary.finish_loading_before_screenshot()
        yield from wait(30)
    raise RuntimeError(f"the pictures do not come to rest: {'; '.join(apart(steps, last, before))}")


def run(job: Json) -> Generator[None, None, Json]:
    for system in job["systems"]:
        if not ASSETS.does_asset_exist(system["path"]):
            return {"problems": [f"{system['path']} is not in the project; export the effect first"]}
        made = ASSETS.get_metadata_tag(ASSETS.load_asset(system["path"]), job["tag"])
        if str(made) != job["mark"]:
            return {
                "problems": [
                    f"{system['path']} was made from another state of the effect, or without its stand-ins; export it"
                    " again with --stand-ins"
                ]
            }
    for setting in SETTINGS:
        unreal.SystemLibrary.execute_console_command(world(), setting)
    out = Path(job["pictures"])
    ground = spawn(unreal.StaticMeshActor)
    ground.static_mesh_component.set_static_mesh(ASSETS.load_asset("/Engine/BasicShapes/Plane"))
    ground.set_actor_scale3d(vector((200, 200, 1)))
    ground.static_mesh_component.set_material(0, matte("Floor", FLOOR, job["figure"]))
    stand(job["figure"])
    light()
    close, game = Eye(job["close"], job["cell"]), Eye(job["game"], job["screen"])
    yield from wait(60)
    (out / "alone.bin").write_bytes(close.linear())

    player = Player(job)
    yield from film(close, player, job["frames"], out, job["on_gpu"])
    active: list[str] = []
    if job["ends"] is not None:
        for step in range(job["ends"] - LAST_STEPS, job["ends"] + 1):
            player.go(step)
            yield
        systems = zip(job["systems"], player.components, strict=True)
        active = [system["path"] for system, component in systems if component.is_active()]
    player.restart()
    player.go(job["peak"])
    yield from wait(3)
    game.show(out / "game.png")
    others = [Player(job, (job["apart"] * i, 0, 0)) for i in range(-(COPIES // 2), COPIES // 2 + 1) if i]
    for other in others:
        other.go(job["peak"])
    yield from wait(10)
    game.show(out / "row.png")
    states = {s["path"]: call("System.GetSystemCompileState", system=ref(s["path"])) for s in job["systems"]}
    return {"problems": [], "active": active, "compile": states}


main_over_frames(run)
