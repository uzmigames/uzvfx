"""Inside Unreal: reading and emptying a Niagara system through Epic's toolset."""

from __future__ import annotations

import json
from typing import Any

import unreal
from job import Json, call, ref

STACKS = ("emitterSpawnScript", "emitterUpdateScript", "particleSpawnScript", "particleUpdateScript")


def read_system(path: str) -> Json:
    """Everything the toolset can read of a system, with the system's own path replaced: two systems with the same
    content and different names read the same."""
    system = ref(path)
    summary = call("System.GetSystemSummary", system=system)
    emitters: list[Json] = []
    for entry in summary["emitters"]:
        emitter = {"system": system, "emitterName": entry["emitterName"]}
        topology = call("System.GetEmitterTopology", emitterRef=emitter)
        chains = [
            call(
                "System.GetDynamicInputChain",
                stackInputRef={
                    **emitter,
                    "scriptName": topology[stack]["scriptName"],
                    "moduleName": module["moduleName"],
                    "inputNameStack": [value["name"]],
                },
            )
            for stack in STACKS
            for module in topology[stack]["modules"]
            for value in module["inputs"]
            if value["bIsDynamic"]
        ]
        emitters.append(
            {
                "topology": topology,
                "chains": chains,
                "data": json.loads(call("System.GetEmitterData", emitterRef=emitter)["propertyValues"]),
                "values": call("System.GetEmitterInputValues", emitterRef=emitter),
                "renderers": [
                    json.loads(
                        call("System.GetRendererData", rendererRef={**emitter, "rendererIndex": i})["propertyValues"]
                    )
                    for i in range(len(topology.get("renderers", [])))
                ],
            }
        )
    for emitter in emitters:  # a new random identity at each creation, not content
        del emitter["data"]["Id"], emitter["data"]["IdName"]
    content = {
        "emitters": emitters,
        "summary": {**summary, "systemName": "<self>"},
        "users": call("System.GetUserVariables", system=system)["userVariables"],
        "system": json.loads(call("System.GetSystemData", system=system)["propertyValues"]),
    }
    package = path.split(".")[0]
    name = package.rsplit("/", 1)[-1]
    text = json.dumps(content, sort_keys=True).replace(f"{package}.{name}", "<self>").replace(package, "<self>")
    answer: Json = json.loads(text)
    return answer


def clear_system(path: str) -> None:
    """Removes every emitter and user variable, keeps the asset."""
    system = ref(path)
    for entry in call("System.GetSystemSummary", system=system)["emitters"]:
        call("System.RemoveEmitter", emitterRef={"system": system, "emitterName": entry["emitterName"]})
    users = call("System.GetUserVariables", system=system)["userVariables"]
    if users:
        call(
            "System.RemoveUserVariables",
            system=system,
            variablesToRemove=[{"name": u["name"], "type": u["type"]} for u in users],
        )


def create_system(path: str) -> None:
    """A null template gives a system without emitters."""
    folder, name = path.rsplit("/", 1)
    call("System.CreateNiagaraSystem", assetName=name, assetPath=folder, templateSystem=None)


def save(path: str) -> None:
    if not unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False):
        raise RuntimeError(f"not saved: {path}")


def compile_state(path: str) -> Any:
    return call("System.GetSystemCompileState", system=ref(path))
