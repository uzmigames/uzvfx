"""Inside Unreal: lists the engine's Niagara modules, dynamic inputs and renderers, with inputs, types and defaults.

An asset alone tells the types of most inputs, but not the defaults nor the static switches (options that decide which
other inputs are in use). So each exposed script is also put for a moment into a system that lives in memory only and is
never saved, and read there. Hidden and deprecated scripts are not: adding the hidden module ConeMask kills the editor
(stack overflow). Unreal refuses to write an input that is not in use, so the options are turned one by one to find what
brings each input into use, on a CPU emitter and, for what stays closed there, on a GPU emitter.
Started by make_catalogue.py, which describes the format.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import unreal
from job import Json, ToolError, call, main, ref
from niagara import create_system

SCRATCH, EMITTER, VARIABLE = "/Game/UzVFX_Scan/NS_Scan", "Scan", "Particles.UzVFX_Scan"
# A module is read in the first stack of this list that it accepts.
STACKS = (
    "ParticleUpdateScript",
    "ParticleSpawnScript",
    "EmitterUpdateScript",
    "EmitterSpawnScript",
    "SystemUpdateScript",
    "SystemSpawnScript",
)
VALUE = "/Script/NiagaraEditor.NiagaraExt_StackInputData_"
BOOL, INT = "/Script/Niagara.NiagaraBool", "/Script/Niagara.NiagaraInt32"


def place(stack: str) -> Json:
    here: Json = {"system": ref(SCRATCH), "scriptName": stack}
    return here if stack.startswith("System") else {**here, "emitterName": EMITTER}


def type_of(variable: Json) -> str:
    return str((variable["type"]["classStructOrEnum"] or {}).get("refPath", ""))


def short(value: Json) -> Any:
    """A short form of an input value; None when the toolset cannot express it."""
    struct, data = (value.get("struct") or {}).get("refPath", ""), value.get("value") or {}
    kind = struct.removeprefix(VALUE) if struct.startswith(VALUE) else ""
    if kind == "Enum":
        return {"enum": data["enumName"]}
    if kind == "Linked":
        return {"linked": data["linkedVariable"]["name"]}
    if kind == "HlslExpression":
        return {"hlsl": data["hlslExpression"]}
    if kind == "DynamicInput":
        return {"dynamic_input": (data["dynamicInputAsset"] or {}).get("refPath", "").split(".")[0]}
    if kind or not struct:
        return None
    if set(data) != {"value"}:
        return data
    return bool(data["value"]) if struct == BOOL else data["value"]


def closed(row: Json) -> bool:
    return row.get("writable") is False and "writable_after" not in row


class Scan:
    def __init__(self) -> None:
        self.enums: dict[str, list[Json]] = {}
        self.notes: list[str] = []

    def note(self, path: str, error: Exception) -> None:
        self.notes.append(f"{path}: {str(error).splitlines()[0]}")

    def declared(self, path: str) -> dict[str, Json]:
        """What the asset itself says about its inputs, by name."""
        try:
            inputs = call("System.GetModuleSchemaFromAsset", moduleAsset=ref(path))["inputs"]
        except ToolError as error:
            self.note(path, error)
            return {}
        rows = {}
        for entry in inputs:
            meta, widget = entry["metaData"], entry["metaData"]["widgetCustomization"]
            more: Json = {
                "description": " ".join(meta["description"].split()),
                "unit": meta["displayUnit"].replace("Unspecified", ""),
                "min": widget["minValue"] if widget["bHasMinValue"] else None,
                "max": widget["maxValue"] if widget["bHasMaxValue"] else None,
            }
            gates = [
                meta[key]["inputName"]
                for key in ("editCondition", "visibleCondition")
                if meta[key]["inputName"] != "None"
            ]
            if gates:
                more["gated_by"] = gates
            rows[entry["name"]] = {
                "name": entry["name"],
                "type": type_of(entry),
                **{k: v for k, v in more.items() if v not in ("", None)},
            }
        return rows

    def options(self, path: str) -> list[str]:
        """The names of an enum, read once and kept for the catalogue.

        The engine adds a last entry named <enum>_MAX; it is not a value.
        """
        if path not in self.enums:
            info = json.loads(call("Info.UEnum_Info", enum=ref(path)))
            self.enums[path] = [
                {"name": v["Name"], "label": v["DisplayName"]} for v in info["Values"] if not v["Name"].endswith("_MAX")
            ]
        return [v["name"] for v in self.enums[path]]

    def choices(self, option: Json, current: Any) -> list[tuple[Any, Json]]:
        """The other values of an option, each in the short form and in the form that the tools want."""
        kind = option["type"]
        if kind == BOOL and isinstance(current, bool):
            return [(not current, {"struct": ref(BOOL), "value": {"value": 0 if current else -1}})]
        if kind == INT and isinstance(current, int):  # nothing tells how many values such a switch has
            return [(value, {"struct": ref(INT), "value": {"value": value}}) for value in range(5) if value != current]
        if not isinstance(current, dict) or "enum" not in current:
            return []
        prefix = current["enum"].rsplit("::", 1)[0]
        names = [f"{prefix}::{name.rsplit('::', 1)[-1]}" for name in self.options(kind)]
        return [
            ({"enum": name}, {"struct": ref(VALUE + "Enum"), "value": {"enum": ref(kind), "enumName": name}})
            for name in names
            if name != current["enum"]
        ]

    def explore(
        self, path: str, declared: dict[str, Json], read: Callable[[], list[Json]], write: Callable[[str, Json], None]
    ) -> list[Json]:
        """Every input, with its default where one is known.

        An option is a static switch, a yes/no input or a choice from a list. Each is turned once, from the state where
        it first came into use: `writable_after` is one way to reach an input, not all.
        """
        rows: dict[str, Json] = {}
        turned: set[str] = set()

        def visit(
            state: list[Json], offered: frozenset[str]
        ) -> None:  # offered: options that were already in use before this state
            now = read()
            for entry in now:
                name, writable, default = entry["name"], entry["bIsEditable"], short(entry["value"])
                row = rows.setdefault(
                    name, {**declared.get(name, {}), "name": name, "type": type_of(entry), "writable": writable}
                )
                if entry["bIsStaticSwitch"]:
                    row["static_switch"] = True
                if writable and not row["writable"] and "writable_after" not in row:
                    row["writable_after"] = state
                if default is not None and "default" not in row:
                    row["default"] = default
            options = [
                entry
                for entry in now
                if entry["bIsEditable"]
                and (
                    entry["bIsStaticSwitch"]
                    or type_of(entry) == BOOL
                    or (entry["value"].get("struct") or {}).get("refPath") == VALUE + "Enum"
                )
            ]
            for entry in options:
                name = entry["name"]
                if name in turned or name in offered:
                    continue
                turned.add(name)
                try:
                    for value, data in self.choices(rows[name], short(entry["value"])):
                        write(name, data)
                        visit([*state, {"input": name, "value": value}], offered | {e["name"] for e in options})
                    write(name, entry["value"])
                except ToolError as error:
                    self.note(f"{path}, option {name}", error)

        visit([], frozenset())
        for name, row in declared.items():
            rows.setdefault(name, row)
        for row in rows.values():
            if isinstance(row.get("default"), dict) and "enum" in row["default"]:
                self.options(row["type"])
        return list(rows.values())

    def module(self, path: str, stacks: list[str]) -> Json:
        """Read in the first stack that it accepts.

        One that fits only events or simulation stages is read from the asset alone.
        """
        declared = self.declared(path)
        stack = next((s for s in STACKS if s in stacks), None)
        if stack is None:
            return {"inputs": list(declared.values())}
        try:
            here = {
                **place(stack),
                "moduleName": call("System.AddModule", moduleLocationRef=place(stack), moduleAsset=ref(path))[
                    "moduleName"
                ],
            }
        except ToolError as error:
            self.note(path, error)
            return {"inputs": list(declared.values())}

        def read() -> list[Json]:
            values = {v["name"]: v["value"] for v in call("System.GetModuleInputValues", moduleRef=here)["inputs"]}
            return [
                {**i, "value": values[i["name"]]} for i in call("System.GetModuleTopology", moduleRef=here)["inputs"]
            ]

        def write(name: str, data: Json) -> None:
            call("System.SetStackInputData", stackInputRef={**here, "inputNameStack": [name]}, inputData=data)

        try:
            rows = self.explore(path, declared, read, write)
            if stack.startswith("Particle") and any(closed(row) for row in rows):
                simulate("GPUComputeSim")
                on_gpu = {row["name"]: row for row in self.explore(path, declared, read, write)}
                for row in rows:
                    other = on_gpu.get(row["name"], row)
                    if closed(row) and not closed(other):
                        row.update(
                            {k: v for k, v in other.items() if k == "default"},
                            gpu_only=True,
                            writable_after=other.get("writable_after", []),
                        )
            return {"read_in": stack, "inputs": rows}
        finally:
            simulate("CPUSim")
            call("System.RemoveModule", moduleRef=here)

    def dynamic_input(self, path: str, fits: list[str]) -> Json:
        """Read as the value of a variable of a type that it can feed."""
        declared = self.declared(path)
        if not fits:
            return {"inputs": list(declared.values())}
        where = place("ParticleUpdateScript")
        added = call(
            "System.AddSetParametersModule",
            moduleLocationRef=where,
            parameters=[{"variable": {"name": VARIABLE, "type": {"classStructOrEnum": {"refPath": fits[0]}}}}],
        )
        here = {**where, "moduleName": added["moduleName"]}
        target = [added["inputs"][0]["name"]]
        try:
            call(
                "System.SetStackInputData",
                stackInputRef={**here, "inputNameStack": target},
                inputData={"struct": ref(VALUE + "DynamicInput"), "value": {"dynamicInputAsset": ref(path)}},
            )
            return {
                "inputs": self.explore(
                    path,
                    declared,
                    lambda: [
                        c["value"]
                        for c in call("System.GetDynamicInputChain", stackInputRef={**here, "inputNameStack": target})[
                            "value"
                        ]["inputs"]
                    ],
                    lambda name, data: call(
                        "System.SetStackInputData",
                        stackInputRef={**here, "inputNameStack": [*target, name]},
                        inputData=data,
                    ),
                )
            }
        except ToolError as error:
            self.note(path, error)
            return {"inputs": list(declared.values())}
        finally:
            call("System.RemoveModule", moduleRef=here)


def simulate(target: str) -> None:
    call(
        "System.SetEmitterData",
        emitterRef={"system": ref(SCRATCH), "emitterName": EMITTER},
        emitterData={"propertyValues": json.dumps({"simTarget": target})},
    )


def scripts(root: str) -> dict[str, Json]:
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.scan_paths_synchronous([root], True)  # a commandlet starts with almost nothing in the registry
    wanted = unreal.ARFilter(
        class_paths=[unreal.TopLevelAssetPath("/Script/Niagara", "NiagaraScript")],
        package_paths=[root],
        recursive_paths=True,
    )
    paths = sorted(f"{a.package_name}.{a.asset_name}" for a in registry.get_assets(wanted))
    return {path.split(".")[0]: call("Assets.GetNiagaraScriptDigest", objectPath=path) for path in paths}


def renderers() -> dict[str, Any]:
    base = unreal.NiagaraRendererProperties
    kinds: list[Any] = [kind for kind in vars(unreal).values() if isinstance(kind, type) and issubclass(kind, base)]
    classes = {kind.static_class().get_path_name() for kind in kinds}
    classes.discard(base.static_class().get_path_name())
    return {
        path: json.loads(call("System.GetRendererSchema", rendererClass=ref(path))["propertySchema"])
        for path in sorted(classes)
    }


def scan(job: Json) -> Json:
    this, modules, dynamic = Scan(), {}, {}
    create_system(SCRATCH)
    call(
        "System.AddEmitter",
        system=ref(SCRATCH),
        emitterName=EMITTER,
        templateEmitter=ref("/Niagara/DefaultAssets/Templates/Emitters/Minimal"),
    )
    for path, digest in scripts(job["root"]).items():
        exposed = digest["libraryVisibility"] == "Library" and not digest["bDeprecated"]
        about = {
            "name": digest["assetName"],
            "exposed": exposed,
            "category": digest["category"],
            "description": " ".join(digest["description"].split()),
        }
        if digest["usage"] == "Module":
            unreal.log(f"UZVFX {path}")
            modules[path] = {
                **about,
                "stacks": digest["supportedUsages"],
                **(
                    this.module(path, digest["supportedUsages"])
                    if exposed
                    else {"inputs": list(this.declared(path).values())}
                ),
            }
        elif digest["usage"] == "DynamicInput":
            dynamic[path] = about
    offers: dict[str, set[str]] = {}
    for kind in sorted({i["type"] for m in modules.values() for i in m["inputs"]}):
        if kind and "NiagaraDataInterface" not in kind:
            offers[kind] = {
                a["refPath"].split(".")[0]
                for a in call("System.GetAvailableDynamicInputs", type={"classStructOrEnum": {"refPath": kind}})
            }
    for path, about in dynamic.items():
        about["fits"] = [kind for kind, offered in offers.items() if path in offered]
        unreal.log(f"UZVFX {path}")
        about.update(this.dynamic_input(path, about["fits"]))
    return {
        "modules": modules,
        "dynamic_inputs": dynamic,
        "renderers": renderers(),
        "enums": dict(sorted(this.enums.items())),
        "notes": this.notes,
    }


main(scan)
