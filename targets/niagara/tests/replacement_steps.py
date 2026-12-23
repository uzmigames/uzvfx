"""Inside Unreal: the steps of the replacement proof (see replacement_proof.py).

One job is a list of steps, run in order in one process.
"""

from __future__ import annotations

import json
import os
from typing import Any

import unreal
from job import Json, call, main, ref
from niagara import clear_system, compile_state, create_system, read_system, save

assets = unreal.EditorAssetLibrary
FLOAT, INT, VECTOR = "/Script/Niagara.NiagaraFloat", "/Script/Niagara.NiagaraInt32", "/Script/CoreUObject.Vector3f"
CURVE = "/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve"
SPAWN, UPDATE, EMITTER = "ParticleSpawnScript", "ParticleUpdateScript", "EmitterUpdateScript"


def typed(struct: str, value: Any) -> Json:
    return {"struct": ref(struct), "value": value}


def author(path: str, version: int) -> None:
    """Three clearly different contents for the same effect.

    They differ in emitters, modules, values, simulation target and user variables.
    """
    system = ref(path)

    def emitter(
        name: str,
        modules: list[tuple[str, str]],
        values: list[tuple[str, str, list[str], Json]],
        gpu: bool,
        ribbon: bool,
    ) -> None:
        em = {"system": system, "emitterName": name}
        call(
            "System.AddEmitter",
            system=system,
            emitterName=name,
            templateEmitter=ref("/Niagara/DefaultAssets/Templates/Emitters/Minimal"),
        )
        for script, module in modules:
            call("System.AddModule", moduleLocationRef={**em, "scriptName": script}, moduleAsset=ref(module))
        for script, module, names, data in values:
            call(
                "System.SetStackInputData",
                stackInputRef={**em, "scriptName": script, "moduleName": module, "inputNameStack": names},
                inputData=data,
            )
        call(
            "System.SetEmitterData",
            emitterRef=em,
            emitterData={
                "propertyValues": json.dumps(
                    {
                        "bDeterminism": True,
                        "randomSeed": 7,
                        "calculateBoundsMode": "Fixed",
                        "simTarget": "GPUComputeSim" if gpu else "CPUSim",
                    }
                )
            },
        )
        if ribbon:
            call(
                "System.AddRenderer",
                newRendererLocation=em,
                rendererClass=ref("/Script/Niagara.NiagaraRibbonRendererProperties"),
            )

    burst, rate = "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous", "/Niagara/Modules/Emitter/SpawnRate"
    solve, drag = "/Niagara/Modules/Solvers/SolveForcesAndVelocity", "/Niagara/Modules/Update/Forces/Drag"
    gravity, scale = "/Niagara/Modules/Update/Forces/GravityForce", "/Niagara/Modules/Update/Color/ScaleColor"
    lifetime = (SPAWN, "InitializeParticle", ["Lifetime"])
    if version == 1:
        emitter(
            "Sparks",
            [(EMITTER, burst), (UPDATE, drag), (UPDATE, solve)],
            [
                (EMITTER, "SpawnBurst_Instantaneous", ["Spawn Count"], typed(INT, {"value": 10})),
                (*lifetime, typed(FLOAT, {"value": 0.5})),
            ],
            False,
            False,
        )
    elif version == 2:
        keys = [{"time": t, "value": v, "interpMode": "RCIM_Linear"} for t, v in ((0, 0), (0.1, 1), (1, 0))]
        emitter(
            "Sparks",
            [(EMITTER, burst), (UPDATE, gravity), (UPDATE, scale), (UPDATE, solve)],
            [
                (EMITTER, "SpawnBurst_Instantaneous", ["Spawn Count"], typed(INT, {"value": 48})),
                (*lifetime, typed(FLOAT, {"value": 0.35})),
                (UPDATE, "GravityForce", ["Gravity"], typed(VECTOR, {"x": 0, "y": 0, "z": -980})),
                (
                    UPDATE,
                    "ScaleColor",
                    ["Scale Alpha"],
                    typed(
                        "/Script/NiagaraEditor.NiagaraExt_StackInputData_DynamicInput",
                        {"dynamicInputAsset": ref(CURVE)},
                    ),
                ),
                (
                    UPDATE,
                    "ScaleColor",
                    ["Scale Alpha", "FloatCurve"],
                    typed(
                        "/Script/NiagaraEditor.NiagaraExt_StackInputData_DataInterface",
                        {"propertyValues": json.dumps({"curve": {"keys": keys}})},
                    ),
                ),
            ],
            True,
            True,
        )
        emitter(
            "Smoke",
            [(EMITTER, rate), (UPDATE, solve)],
            [(EMITTER, "SpawnRate", ["SpawnRate"], typed(FLOAT, {"value": 20}))],
            False,
            False,
        )
    else:
        emitter(
            "Embers",
            [(EMITTER, rate), (UPDATE, drag), (UPDATE, solve)],
            [
                (EMITTER, "SpawnRate", ["SpawnRate"], typed(FLOAT, {"value": 33})),
                (UPDATE, "Drag", ["Drag"], typed(FLOAT, {"value": 2.5})),
            ],
            False,
            False,
        )
    users = [("User.Intensity", FLOAT, {"value": 1.0 + 0.5 * version})]
    if version == 2:
        users.append(("User.Tint", "/Script/CoreUObject.LinearColor", {"r": 1, "g": 0.5, "b": 0.25, "a": 1}))
    call(
        "System.AddUserVariables",
        system=system,
        variablesToAdd=[
            {"name": name, "type": {"classStructOrEnum": ref(struct)}, "defaultValue": typed(struct, value)}
            for name, struct, value in users
        ],
    )


def build(path: str, version: int) -> Json:
    create_system(path)
    author(path, version)
    save(path)
    return {"compile": compile_state(path)}


def edit_in_place(path: str, version: int) -> Json:
    clear_system(path)
    author(path, version)
    save(path)
    return {"compile": compile_state(path)}


def delete(path: str) -> Json:
    return {"deleted": assets.delete_asset(path)}


def remove_file(path: str) -> Json:
    file = (
        unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
        + path.removeprefix("/Game/")
        + ".uasset"
    )
    existed = os.path.exists(file)
    if existed:
        os.remove(file)
    return {"file_was_still_there": existed}


def fail() -> Json:
    raise RuntimeError("a failure on purpose, after the save")


def rename(path: str, to: str) -> Json:
    renamed = assets.rename_asset(path, to)
    if renamed:
        save(to)
    return {"renamed": renamed}


def consolidate(path: str, to: str) -> Json:
    """Epic's "Replace references": everything that uses `path` is pointed to `to`, and `path` becomes a redirector."""
    return {"consolidated": assets.consolidate_assets(assets.load_asset(to), [assets.load_asset(path)])}


def referencers(system: str, level: str, blueprint: str) -> Json:
    """A level with a NiagaraActor whose user variable is overridden, and a Blueprint that has the system as default."""
    asset = assets.load_asset(system)
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not levels.new_level(level, False):
        raise RuntimeError("new_level failed")
    actor = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).spawn_actor_from_class(
        unreal.NiagaraActor, unreal.Vector(0, 0, 100)
    )
    actor.set_actor_label("FX")
    component = actor.get_component_by_class(unreal.NiagaraComponent)
    component.set_asset(asset)
    component.set_variable_float("User.Intensity", 9.0)
    saved = levels.save_current_level()
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", unreal.NiagaraActor)
    folder, name = blueprint.rsplit("/", 1)
    made = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, None, factory)
    defaults = unreal.get_default_object(made.generated_class())
    defaults.get_editor_property("niagara_component").set_asset(asset)
    save(blueprint)
    return {"level_saved": saved}


def verify(folder: str, system: str, level: str, blueprint: str) -> Json:
    """Read-back: the references first from the disk (asset registry), then from the loaded level and Blueprint."""
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.scan_paths_synchronous([folder], True)
    options = unreal.AssetRegistryDependencyOptions()
    found = {str(a.package_name): str(a.asset_class_path.asset_name) for a in registry.get_assets_by_path(folder, True)}
    on_disk = {
        p: sorted(str(d) for d in registry.get_dependencies(p, options) or [] if str(d).startswith("/Game"))
        for p in (level, blueprint)
    }
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(level)
    actors = [
        a
        for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
        if isinstance(a, unreal.NiagaraActor)
    ]
    placed = [a.get_component_by_class(unreal.NiagaraComponent) for a in actors]
    defaults = unreal.get_default_object(assets.load_asset(blueprint).generated_class()).get_editor_property(
        "niagara_component"
    )
    return {
        "assets": found,
        "references_on_disk": on_disk,
        "level_components": [
            {
                "system": c.get_asset().get_path_name() if c.get_asset() else None,
                "variables": call("Component.GetUserVariables", component={"refPath": c.get_path_name()}),
            }
            for c in placed
        ],
        "blueprint_system": defaults.get_asset().get_path_name() if defaults.get_asset() else None,
        "content": read_system(system),
        "compile": compile_state(system),
    }


def read(path: str) -> Json:
    return {"content": read_system(path)}


ALL: tuple[Any, ...] = (build, edit_in_place, delete, remove_file, fail, rename, consolidate, referencers, verify, read)
STEPS = {step.__name__: step for step in ALL}


def run(job: Json) -> Json:
    return {"steps": [{"step": name, **STEPS[name](**arguments)} for name, arguments in job["steps"]]}


main(run)
