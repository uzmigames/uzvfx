"""Probe: a Niagara system authored from data in a commandlet (-NullRHI): created, edited, compiled, saved and read back.

Every step goes through ToolsetRegistry.execute_tool, the JSON entry of UNiagaraExternalEditUtilities (UE 5.9, experimental).
The result of each step is written to Saved/probe.json.
"""
import json
import os
import time
import unreal

SET = "NiagaraToolsets.NiagaraToolset_System"
STEPS, T0 = [], time.time()
SAVED = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())


def call(tool, _note="", **args):
    t = time.time()
    r = unreal.ToolsetRegistry.execute_tool(SET, tool, json.dumps(args))
    error, value = str(r.get_editor_property("error")), r.get_editor_property("value")
    row = {"tool": tool, "note": _note, "ms": round(1000 * (time.time() - t)), "error": error, "complete": bool(r.is_complete)}
    try:
        row["value"] = json.loads(value) if value else None
    except ValueError:
        row["value"] = str(value)
    STEPS.append(row)
    unreal.log(f"UZVFX {tool} {_note} {row['ms']} ms complete={row['complete']} error={error[:300]!r}")
    return (row["value"] or {}).get("returnValue") if isinstance(row["value"], dict) else row["value"]


def ref(path):
    return {"refPath": path}


def typed(struct, value):
    return {"struct": ref(struct), "value": value}


def number(v):
    return typed("/Script/Niagara.NiagaraFloat", {"value": v})


def read_back(sys_ref, em):
    topology = call("GetEmitterTopology", "read back", emitterRef=em)
    values = call("GetEmitterInputValues", "read back", emitterRef=em)
    chain = call("GetDynamicInputChain", "the curve", stackInputRef={**em, "scriptName": "ParticleUpdateScript", "moduleName": "ScaleColor", "inputNameStack": ["Scale Alpha"]})
    users = call("GetUserVariables", system=sys_ref)
    issues = call("GetSystemCompileState", "after the save", system=sys_ref)
    return {"topology": topology, "values": values, "chain": chain, "users": users, "compile": issues}


def main():
    skip = set(os.environ.get("UZVFX_SKIP", "").split(","))   # steps left out, to isolate the crash of the save
    name, folder = os.environ.get("UZVFX_NAME", "NS_UzVFX_Probe"), "/Game/Probe"
    path = f"{folder}/{name}.{name}"
    sys_ref = ref(path)
    em = {"system": sys_ref, "emitterName": "Sparks"}
    if os.environ.get("UZVFX_READ") == "1":
        with open(os.path.join(SAVED, os.environ["UZVFX_OUT"]), "w", encoding="utf8") as f:
            json.dump(read_back(sys_ref, em), f, indent=1, sort_keys=True)
        return
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    call("CreateNiagaraSystem", assetName=name, assetPath=folder, templateSystem=ref("/Niagara/DefaultAssets/DefaultSystem.DefaultSystem"))
    call("AddEmitter", "from the Minimal template", system=sys_ref, emitterName="Sparks",
         templateEmitter=ref("/Niagara/DefaultAssets/Templates/Emitters/Minimal.Minimal"))
    for script, module in (("EmitterUpdateScript", "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous"),
                           ("ParticleSpawnScript", "/Niagara/Modules/Spawn/Location/V2/ShapeLocation"),
                           ("ParticleSpawnScript", "/Niagara/Modules/Spawn/Velocity/AddVelocity"),
                           ("ParticleUpdateScript", "/Niagara/Modules/Update/Forces/GravityForce"),
                           ("ParticleUpdateScript", "/Niagara/Modules/Update/Forces/Drag"),
                           ("ParticleUpdateScript", "/Niagara/Modules/Update/Color/ScaleColor"),
                           ("ParticleUpdateScript", "/Niagara/Modules/Update/Material/DynamicMaterialParameters"),
                           ("ParticleUpdateScript", "/Niagara/Modules/Solvers/SolveForcesAndVelocity")):
        asset = module.rsplit("/", 1)[-1]
        call("AddModule", asset, moduleLocationRef={**em, "scriptName": script}, moduleAsset=ref(f"{module}.{asset}"))

    def put(script, module, names, data, note=""):
        call("SetStackInputData", note or f"{module}.{names[-1]}",
             stackInputRef={**em, "scriptName": script, "moduleName": module, "inputNameStack": names}, inputData=data)

    put("EmitterUpdateScript", "SpawnBurst_Instantaneous", ["Spawn Count"], typed("/Script/Niagara.NiagaraInt32", {"value": 48}))
    put("ParticleSpawnScript", "InitializeParticle", ["Lifetime"], number(0.35))
    put("ParticleUpdateScript", "Drag", ["Drag"], number(2.5))
    put("ParticleUpdateScript", "GravityForce", ["Gravity"], typed("/Script/CoreUObject.Vector3f", {"x": 0, "y": 0, "z": -980}))
    put("ParticleUpdateScript", "ScaleColor", ["Scale Alpha"], typed("/Script/NiagaraEditor.NiagaraExt_StackInputData_DynamicInput",
        {"dynamicInputAsset": ref("/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve")}), "a curve as dynamic input")
    call("GetDynamicInputSchemaFromAsset", dynamicInputAsset=ref("/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve"))
    keys = [{"time": t, "value": v, "interpMode": "RCIM_Linear"} for t, v in ((0, 0), (0.1, 1), (0.6, 0.8), (1, 0))]
    if "keys" not in skip:
        put("ParticleUpdateScript", "ScaleColor", ["Scale Alpha", "FloatCurve"], typed("/Script/NiagaraEditor.NiagaraExt_StackInputData_DataInterface",
        {"propertyValues": json.dumps({"curve": {"keys": keys}})}), "the keys of the curve")
    put("ParticleSpawnScript", "AddVelocity", ["Velocity"], typed("/Script/NiagaraEditor.NiagaraExt_StackInputData_HlslExpression",
        {"hlslExpression": "float3(0.0, 0.0, 300.0) * (0.5 + 0.5 * Particles.NormalizedAge)"}), "an HLSL expression")
    if "seed" not in skip:
        call("SetEmitterData", "fixed seed and bounds", emitterRef=em, emitterData={"propertyValues": json.dumps({"bDeterminism": True, "randomSeed": 7, "calculateBoundsMode": "Fixed"})})
    if "gpu" not in skip:
        call("SetEmitterData", "GPU", emitterRef=em, emitterData={"propertyValues": json.dumps({"simTarget": "GPUComputeSim"})})
    call("GetEmitterData", emitterRef=em)
    if "user" not in skip:
        call("AddUserVariables", system=sys_ref, variablesToAdd=[{"name": "User.Intensity", "type": {"classStructOrEnum": ref("/Script/Niagara.NiagaraFloat")}, "defaultValue": number(1.5)}])
    if "ribbon" not in skip:
        call("AddRenderer", "ribbon", newRendererLocation=em, rendererClass=ref("/Script/Niagara.NiagaraRibbonRendererProperties"))
    saved = unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    STEPS.append({"tool": "save", "value": saved, "seconds_total": round(time.time() - T0, 2)})
    call("GetSystemCompileState", "after the save", system=sys_ref)


try:
    main()
finally:
    with open(os.path.join(SAVED, "probe-read.json" if os.environ.get("UZVFX_READ") else "probe.json"), "w", encoding="utf8") as f:
        json.dump(STEPS, f, indent=1)
