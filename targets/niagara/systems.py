"""Inside Unreal: builds the assets and systems of a recipe (see plan.py), or reads the same places of finished ones.

The job has "step" ("build" or "read"), "files" (the folder of the package's files) and the recipe. Building and reading
are two processes, so that what is read comes from the file. Each call of the toolset opens the whole system anew, so
an emitter is made and read on a bench: a system with nothing else in it, which is never saved.
"""

from __future__ import annotations

import json

import assets
import unreal
from job import Json, call, main, ref
from niagara import compile_state, create_system, save

EMITTER = "/Niagara/DefaultAssets/Templates/Emitters/Minimal"
TOPOLOGY = {
    "EmitterSpawnScript": "emitterSpawnScript",
    "EmitterUpdateScript": "emitterUpdateScript",
    "ParticleSpawnScript": "particleSpawnScript",
    "ParticleUpdateScript": "particleUpdateScript",
}


def put(tool: str, data: str, properties: Json, **place: Json) -> None:
    """Booleans first: a property that one of them brings into use is refused when both come in one call."""
    flags = {name: value for name, value in properties.items() if isinstance(value, bool)}
    others = {name: value for name, value in properties.items() if name not in flags}
    for part in (flags, others):
        if part:
            call(tool, **place, **{data: {"propertyValues": json.dumps(part)}})


def build_emitter(system: Json, recipe: Json) -> None:
    here = {"system": system, "emitterName": recipe["name"]}
    # The toolset adds no emitter without a template, so its modules go out again.
    topology = call("System.AddEmitter", **here, templateEmitter=ref(EMITTER))
    for stack, key in TOPOLOGY.items():
        for module in topology[key]["modules"]:
            call("System.RemoveModule", moduleRef={**here, "scriptName": stack, "moduleName": module["moduleName"]})
    for _ in topology["renderers"]:
        call("System.RemoveRenderer", rendererRef={**here, "rendererIndex": 0})
    # First, because some inputs exist only for one kind of simulation.
    put("System.SetEmitterData", "emitterData", recipe["properties"], emitterRef=here)
    for module in recipe["modules"]:
        place = {**here, "scriptName": module["stack"]}
        if module["asset"] is None:
            added = call("System.AddSetParametersModule", moduleLocationRef=place, parameters=module["parameters"])
        else:
            added = call("System.AddModule", moduleLocationRef=place, moduleAsset=ref(module["asset"]))
        for write in module["writes"]:
            if write["default"]:
                continue
            call(
                "System.SetStackInputData",
                stackInputRef={**place, "moduleName": added["moduleName"], "inputNameStack": write["names"]},
                inputData=write["data"],
            )
    for renderer in recipe["renderers"]:
        added = call("System.AddRenderer", newRendererLocation=here, rendererClass=ref(renderer["class"]))
        place = {**here, "rendererIndex": added["rendererIndex"]}
        put("System.SetRendererData", "rendererData", renderer["properties"], rendererRef=place)


def finished(bench: str, name: str) -> Json:
    """The emitter on the bench, as a template. It keeps nothing of the bench: Unreal copies one without heirs."""
    found = [f"{bench}.{bench.rsplit('/', 1)[-1]}:{name}{end}" for end in ("", "_0", "_1")]
    for path in found:
        if unreal.find_object(None, path):
            return {"refPath": path}
    raise RuntimeError(f"{name} is none of {found}")


def empty(path: str, recipe: Json) -> Json:
    """A new system with what the game sets, and no emitter."""
    create_system(path)
    if recipe["users"]:
        call("System.AddUserVariables", system=ref(path), variablesToAdd=recipe["users"])
    return ref(path)


def build(path: str, recipe: Json, mark: tuple[str, str]) -> Json:
    bench = f"{path}_Bench"
    system, small = empty(path, recipe), empty(bench, recipe)
    for emitter in recipe["emitters"]:
        name = emitter["name"]
        build_emitter(small, emitter)
        call("System.AddEmitter", system=system, emitterName=name, templateEmitter=finished(bench, name))
        call("System.RemoveEmitter", emitterRef={"system": small, "emitterName": name})
    put("System.SetSystemData", "systemData", recipe["properties"], system=system)
    unreal.EditorAssetLibrary.set_metadata_tag(unreal.load_asset(path), *mark)
    save(path)
    return {"compile": compile_state(path)}


def leaves(chain: Json, names: list[str]) -> list[Json]:
    """The inputs below a dynamic input."""
    out: list[Json] = []
    for entry in chain["value"]["inputs"]:
        here = [*names, entry["value"]["name"]]
        out += [{"names": here, "data": entry["value"]["value"]}, *leaves(entry, here)]
    return out


def read_module(place: Json, module: Json, values: list[Json], wanted: list[list[str]]) -> Json:
    """`wanted`: the inputs that the recipe writes, by their names. Of the others nothing is said."""
    found: list[Json] = []
    dynamic = {names[0] for names in wanted if len(names) > 1}
    for entry in values:
        found.append({"names": [entry["name"]], "data": entry["value"]})
        if entry["name"] in dynamic:
            chain = call("System.GetDynamicInputChain", stackInputRef={**place, "inputNameStack": [entry["name"]]})
            found += leaves(chain, [entry["name"]])
    own = module["bIsSetParametersModule"]
    return {
        "stack": place["scriptName"],
        "asset": None if own else (module["moduleScript"] or {}).get("refPath"),
        "sets": sorted(entry["name"] for entry in module["inputs"]) if own else [],
        "writes": [entry for names in wanted for entry in found if entry["names"] == names],
    }


def read_emitter(system: Json, name: str, recipe: Json | None) -> Json:
    here = {"system": system, "emitterName": name}
    topology = call("System.GetEmitterTopology", emitterRef=here)
    modules: list[Json] = []
    for stack, key in TOPOLOGY.items():
        planned = [module for module in (recipe or {"modules": []})["modules"] if module["stack"] == stack]
        there = topology[key]["modules"]
        # One call for a whole stack: each call of the toolset opens the whole system anew.
        values = call("System.GetScriptStackInputValues", scriptRef={**here, "scriptName": stack}) if there else []
        inputs = {entry["moduleName"]: entry["inputs"] for entry in values}
        for i, module in enumerate(there):
            wanted = [write["names"] for write in planned[i]["writes"]] if i < len(planned) else []
            place = {**here, "scriptName": stack, "moduleName": module["moduleName"]}
            modules.append(read_module(place, module, inputs.get(module["moduleName"], []), wanted))
    renderers = [
        {
            "class": renderer["rendererClass"]["refPath"],
            "properties": json.loads(
                call("System.GetRendererData", rendererRef={**here, "rendererIndex": renderer["rendererIndex"]})[
                    "propertyValues"
                ]
            ),
        }
        for renderer in topology["renderers"]
    ]
    properties = json.loads(call("System.GetEmitterData", emitterRef=here)["propertyValues"])
    return {"name": name, "properties": properties, "modules": modules, "renderers": renderers}


def read_alone(path: str, bench: Json, name: str, recipe: Json | None) -> Json:
    """A copy of the emitter on the bench is read: of a large system each call would take a second and much memory."""
    call("System.AddEmitter", system=bench, emitterName=name, templateEmitter=finished(path, name))
    found = read_emitter(bench, name, recipe)
    call("System.RemoveEmitter", emitterRef={"system": bench, "emitterName": name})
    return found


def read(path: str, recipe: Json) -> Json:
    if not unreal.EditorAssetLibrary.does_asset_exist(path):
        raise RuntimeError(f"no such asset: {path}")
    system, bench = ref(path), empty(f"{path}_Bench", recipe)
    names = [entry["emitterName"] for entry in call("System.GetSystemSummary", system=system)["emitters"]]
    planned = {emitter["name"]: emitter for emitter in recipe["emitters"]}
    users = call("System.GetUserVariables", system=system)["userVariables"]
    return {
        "name": path.rsplit("/", 1)[-1],
        "properties": json.loads(call("System.GetSystemData", system=system)["propertyValues"]),
        "users": sorted(users, key=lambda user: str(user["name"])),
        "emitters": [read_alone(path, bench, name, planned.get(name)) for name in names],
    }


def run(job: Json) -> Json:
    folder = job["folder"]
    if job["step"] == "build":
        assets.build(folder, job)
        mark = (job["tag"], job["mark"])
        return {"systems": [build(f"{folder}/{recipe['name']}", recipe, mark) for recipe in job["systems"]]}
    systems = [read(f"{folder}/{recipe['name']}", recipe) for recipe in job["systems"]]
    return {**assets.read(folder, job), "systems": systems}


main(run)
