"""The build plan of the core in the terms of Epic's toolset. Used inside Unreal and outside: no `unreal` here.

`uzvfx check --plan` and `uzvfx export` write the plan (src/niagara/plan.cpp). It names modules, options and types as a
person reads them in Unreal; `recipe` finds what they are in one engine, with the catalogue, and refuses what that
engine does not have. `differences` compares a recipe with what Unreal gives back.
"""

from __future__ import annotations

import json
import math
import struct
from typing import Any

Json = dict[str, Any]

FORMAT = 1
STACKS = ("EmitterSpawnScript", "EmitterUpdateScript", "ParticleSpawnScript", "ParticleUpdateScript")
DATA = "/Script/NiagaraEditor.NiagaraExt_StackInputData_"
TYPES = {
    "float": "/Script/Niagara.NiagaraFloat",
    "int": "/Script/Niagara.NiagaraInt32",
    "bool": "/Script/Niagara.NiagaraBool",
    "vector2": "/Script/CoreUObject.Vector2f",
    "vector": "/Script/CoreUObject.Vector3f",
    "position": "/Script/Niagara.NiagaraPosition",
    "color": "/Script/CoreUObject.LinearColor",
    "vector4": "/Script/CoreUObject.Vector4f",
    "quaternion": "/Script/CoreUObject.Quat4f",
}
PARTS = {"vector2": "xy", "vector": "xyz", "position": "xyz", "color": "rgba", "vector4": "xyzw", "quaternion": "xyzw"}
DYNAMIC = "Particles.DynamicMaterialParameter"  # and the same with 1, 2 and 3 behind it
CURVES = {
    "/Script/Niagara.NiagaraDataInterfaceCurve": ("curve",),
    "/Script/Niagara.NiagaraDataInterfaceVectorCurve": ("xCurve", "yCurve", "zCurve"),
}
MESHES = "/Script/Niagara.NiagaraDataInterfaceStaticMesh"
INTERPOLATIONS = {"smooth": "RCIM_Cubic", "linear": "RCIM_Linear", "step": "RCIM_Constant"}


class PlanError(ValueError):
    """The plan asks for something that this engine does not have."""


def resolve(catalogue: Json, section: str, name: str) -> str:
    """The path of the one exposed script with this name.

    Names are not unique: Epic keeps old versions beside the new ones.
    """
    found: list[str] = [
        path for path, script in catalogue[section].items() if script["name"] == name and script["exposed"]
    ]
    if len(found) != 1:
        raise LookupError(f"{section}: {len(found)} exposed scripts are named {name!r}: {found}")
    return found[0]


def ref(path: str) -> Json:
    """An asset or class as the tools want it. "/Folder/Name" is completed to "/Folder/Name.Name"."""
    last = path.rsplit("/", 1)[-1]
    return {"refPath": path if "." in last else f"{path}.{last}"}


def typed(path: str, value: Any) -> Json:
    return {"struct": ref(path), "value": value}


def literal(kind: str, value: Any) -> Json:
    if kind == "bool":
        return typed(TYPES[kind], {"value": -1 if value else 0})  # as Niagara keeps it: all bits set
    if kind in PARTS:
        return typed(TYPES[kind], dict(zip(PARTS[kind], value, strict=True)))
    return typed(TYPES[kind], {"value": value})


def zero(kind: str) -> Json:
    return literal(kind, [0] * len(PARTS[kind]) if kind in PARTS else 0)


def is_default(entry: Json, data: Json) -> bool:
    """`data` is what Unreal gives this input by itself, as the scan found it."""
    if "default" not in entry:
        return False
    default, value = entry["default"], data["value"]
    if isinstance(default, bool):
        return bool(data == literal("bool", default))
    if isinstance(default, dict) and "enum" in default:
        return bool(default["enum"].rsplit("::", 1)[-1] == value.get("enumName", "").rsplit("::", 1)[-1])
    if isinstance(default, dict) and "linked" in default:
        return "linkedVariable" in value and bool(value["linkedVariable"]["name"] == default["linked"])
    if isinstance(default, dict):
        return bool(value == default)
    return default is not None and bool(value == {"value": default})


def curve(channels: tuple[str, ...], value: Json) -> Json:
    if len(channels) != len(value["channels"]):
        raise PlanError(f"a curve of {len(value['channels'])} channels where Unreal has {len(channels)}")
    mode = {"interpMode": INTERPOLATIONS[value["interpolation"]], "tangentMode": "RCTM_User"}
    flat = {**mode, "arriveTangent": 0, "leaveTangent": 0}
    keys = [
        {"keys": [{**flat, "time": time, "value": height} for time, height in points]} for points in value["channels"]
    ]
    return typed(DATA + "DataInterface", {"propertyValues": json.dumps(dict(zip(channels, keys, strict=True)))})


def write(names: list[str], data: Json) -> Json:
    """One value for one input. `default`: it is there already, so it is only read back."""
    return {"names": names, "data": data, "default": False}


class Translator:
    """`folder`: where the assets of the effect go. `dynamic`: by instance the dynamic parameters that it reads."""

    def __init__(self, catalogue: Json, folder: str, dynamic: dict[str, set[str]]) -> None:
        self.catalogue = catalogue
        self.folder = folder
        self.dynamic = dynamic

    def script(self, section: str, name: str) -> tuple[str, Json]:
        try:
            path = resolve(self.catalogue, section, name)
        except LookupError as error:
            raise PlanError(str(error)) from None
        return path, self.catalogue[section][path]

    def option(self, enum: str, label: str) -> Json:
        for choice in self.catalogue["enums"].get(enum, []):
            if label in (choice["label"], choice["name"]):
                return typed(DATA + "Enum", {"enum": ref(enum), "enumName": choice["name"]})
        raise PlanError(f"{enum} has no option {label!r}")

    def writes(self, names: list[str], value: Json, wanted: str) -> list[Json]:
        """What to write for one input, in order. `wanted`: the type that Unreal gives the input."""
        kind = value["type"]
        if kind == "option":
            return [write(names, self.option(wanted, value["value"]))]
        if kind == "curve":
            if wanted not in CURVES:
                raise PlanError(f"{names[-1]} is a {wanted} and not a curve")
            return [write(names, curve(CURVES[wanted], value["value"]))]
        if kind == "mesh":
            if wanted != MESHES:
                raise PlanError(f"{names[-1]} is a {wanted} and not a mesh")
            chosen = {"sourceMode": "DefaultMeshOnly", "defaultMesh": self.asset(value["value"])}
            return [write(names, typed(DATA + "DataInterface", {"propertyValues": json.dumps(chosen)}))]
        if TYPES[kind] != wanted:
            raise PlanError(f"{names[-1]} is a {wanted} and not a {kind}")
        if "value" in value:
            return [write(names, literal(kind, value["value"]))]
        if "expression" in value:
            return [write(names, typed(DATA + "HlslExpression", {"hlslExpression": value["expression"]}))]
        if "link" in value:
            variable = {"name": value["link"], "type": {"classStructOrEnum": ref(wanted)}}
            return [write(names, typed(DATA + "Linked", {"linkedVariable": variable}))]
        path, script = self.script("dynamic_inputs", value["dynamic"])
        if wanted not in script["fits"]:
            raise PlanError(f"{value['dynamic']} gives no {wanted}")
        first = write(names, typed(DATA + "DynamicInput", {"dynamicInputAsset": ref(path)}))
        return [first, *self.inputs(names, value["dynamic"], script, value["inputs"])]

    def inputs(self, names: list[str], owner: str, script: Json, given: list[Any]) -> list[Json]:
        known = {entry["name"]: entry for entry in script["inputs"]}
        set_before: dict[str, Json] = {}
        writes: list[Json] = []
        for name, value in given:
            if name not in known:
                raise PlanError(f"{owner} has no input {name!r}")
            entry = known[name]
            if entry.get("writable") is False:
                self.enabled(owner, entry, set_before)
            added = self.writes([*names, name], value, entry["type"])
            added[0]["default"] = is_default(entry, added[0]["data"])
            set_before[name] = added[0]["data"]
            writes += added
        return writes

    @staticmethod
    def enabled(owner: str, entry: Json, set_before: dict[str, Json]) -> None:
        """Unreal refuses a value for an input that is not in use."""
        if "writable_after" not in entry:
            raise PlanError(f"{owner}: Unreal takes no value for {entry['name']!r}")
        for step in entry["writable_after"]:
            given = set_before.get(step["input"])
            # Another choice of an option than the one that the scan took may enable it too: Unreal has the last word.
            if given is None or (isinstance(step["value"], bool) and given != literal("bool", step["value"])):
                raise PlanError(f"{owner}: {entry['name']!r} needs {step['input']!r} first")

    def module(self, module: Json) -> Json:
        stack = module["stack"]
        if stack not in STACKS:
            raise PlanError(f"no stack is named {stack!r}")
        if "set" in module:
            parameters, writes = [], []
            for name, value in module["set"]:
                kind = value["type"]
                start = literal(kind, value["value"]) if "value" in value else zero(kind)
                parameters.append(
                    {"variable": {"name": name, "type": {"classStructOrEnum": ref(TYPES[kind])}}, "defaultValue": start}
                )
                writes += self.writes([name], value, TYPES[kind])
                if "value" in value:
                    writes[-1]["default"] = True  # the module starts with it
            sets = sorted(name for name, _ in module["set"])
            return {"stack": stack, "asset": None, "sets": sets, "parameters": parameters, "writes": writes}
        path, script = self.script("modules", module["module"])
        if stack not in script["stacks"]:
            raise PlanError(f"{module['module']} cannot stand in {stack}")
        writes = self.inputs([], module["module"], script, module["inputs"])
        return {"stack": stack, "asset": ref(path)["refPath"], "sets": [], "parameters": [], "writes": writes}

    def asset(self, name: str) -> Json:
        """One of the effect by its name, or one of the engine by its path."""
        return ref(name if name.startswith("/") else f"{self.folder}/{name}")

    def renderer(self, renderer: Json) -> Json:
        path = f"/Script/Niagara.Niagara{renderer['kind']}RendererProperties"
        if path not in self.catalogue["renderers"]:
            raise PlanError(f"no renderer is named {renderer['kind']!r}")
        known = self.catalogue["renderers"][path]
        for name, value in renderer["properties"].items():
            if name not in known:
                raise PlanError(f"{renderer['kind']} renderer: no property {name!r}")
            if "enum" in known[name] and value not in known[name]["enum"]:
                raise PlanError(f"{renderer['kind']} renderer: {name} has no choice {value!r}")
        looks: Json = {}
        if "material" in renderer:
            material = self.asset(renderer["material"])
            looks = {"material": material}
        if "mesh" in renderer:
            every = [{"explicitMat": material} for _ in range(renderer["materials"])]
            meshes = [{"mesh": self.asset(renderer["mesh"])}]
            looks = {"meshes": meshes, "bOverrideMaterials": True, "overrideMaterials": every}
        return {"class": path, "properties": {**renderer["properties"], **looks}}

    def emitter(self, emitter: Json) -> Json:
        given = {name for m in emitter["modules"] for name, _ in m.get("set", []) if name.startswith(DYNAMIC)}
        materials = [renderer["material"] for renderer in emitter["renderers"] if "material" in renderer]
        for name in materials:
            if missing := self.dynamic[name] - given:
                raise PlanError(f"{name} reads {sorted(missing)}, and {emitter['name']} does not set it")
        if unread := given - {parameter for name in materials for parameter in self.dynamic[name]}:
            raise PlanError(f"{emitter['name']} sets {sorted(unread)}, and none of its materials reads it")
        return {
            "name": emitter["name"],
            "properties": emitter["properties"],
            "modules": [self.module(module) for module in emitter["modules"]],
            "renderers": [self.renderer(renderer) for renderer in emitter["renderers"]],
        }

    def system(self, system: Json) -> Json:
        users = [
            {
                "name": name,
                "type": {"classStructOrEnum": ref(TYPES[value["type"]])},
                "defaultValue": literal(value["type"], value["value"]),
            }
            for name, value in sorted(system["users"])  # as Unreal gives them back
        ]
        emitters = [self.emitter(emitter) for emitter in system["emitters"]]
        return {"name": system["name"], "properties": system["properties"], "users": users, "emitters": emitters}


def recipe(plan: Json, catalogue: Json, folder: str) -> Json:
    """The systems of the plan, with every name found in the catalogue and every value as the tools take it, and the
    assets that they need. `folder`: of all effects; the masters, which effects share, have one of their own in it."""
    if plan["format"] != FORMAT:
        raise PlanError(f"format {plan['format']} of the plan, and this exporter knows {FORMAT}")
    if not catalogue["engine"]["version"].startswith(plan["engine"] + "."):
        raise PlanError(f"the plan is for {plan['engine']} and the catalogue for {catalogue['engine']['version']}")
    place, masters = f"{folder}/{plan['folder']}", f"{folder}/Masters"

    def path(name: str, where: str) -> str:
        return str(ref(f"{where}/{name}")["refPath"])

    dynamic = {
        master["name"]: {f"{DYNAMIC}{e['index'] or ''}" for e in master["inputs"] if e["is"] == "dynamic"}
        for master in plan["masters"]
    }
    translator = Translator(catalogue, place, {m["name"]: dynamic[m["master"]] for m in plan["materials"]})
    return {
        "folder": place,
        "masters": {"folder": masters, "masters": plan["masters"]},
        "textures": [{**t, "compression": "HDR" if t["file"].endswith(".exr") else "BC7"} for t in plan["textures"]],
        "meshes": plan["meshes"],
        "materials": [
            {
                **material,
                "master": path(material["master"], masters),
                "textures": {slot: path(name, place) for slot, name in material["textures"].items()},
            }
            for material in plan["materials"]
        ],
        "systems": [translator.system(system) for system in plan["systems"]],
        "over": {f"{place}/{s['name']}": f"{place}/{s['over']}" for s in plan["systems"] if "over" in s},
    }


# Comparison -----------------------------------------------------------------------------------------------------------


def lower(name: str) -> str:
    """Unreal writes the same property as "Curve" and as "curve"."""
    return name[:1].lower() + name[1:]


def same_number(wanted: float, found: float) -> bool:
    """Unreal keeps a float32 for most numbers and a double for some."""
    try:
        return wanted == found or struct.pack("f", wanted) == struct.pack("f", found)
    except OverflowError:
        return False


def differences(wanted: Any, found: Any, where: str = "") -> list[str]:
    """What is asked for and not there, in a recipe and in what was read of its system.

    A property or an input that nobody asked for keeps the default of Unreal and is no difference; an emitter, a module
    or a renderer that nobody asked for is one, because the lists have other lengths.
    """
    if isinstance(wanted, dict) and isinstance(found, dict):
        there = {lower(name): value for name, value in found.items()}
        out: list[str] = []
        for name, value in wanted.items():
            # Only how a module is made, whose values are in the writes; and where an asset comes from.
            if name in ("parameters", "default", "file"):
                continue
            place = f"{where}.{name}" if where else name
            if lower(name) not in there:
                out.append(f"{place}: missing")
            elif name == "propertyValues" and isinstance(value, str):
                out += differences(json.loads(value), json.loads(there[lower(name)]), place)
            else:
                out += differences(value, there[lower(name)], place)
        return out
    if isinstance(wanted, list) and isinstance(found, list):
        if len(wanted) != len(found):
            return [f"{where}: {len(wanted)} asked for, {len(found)} found"]
        pairs = enumerate(zip(wanted, found, strict=True))
        return [text for i, (a, b) in pairs for text in differences(a, b, f"{where}[{i}]")]
    numbers = (int, float)
    if (
        isinstance(wanted, numbers)
        and isinstance(found, numbers)
        and isinstance(wanted, bool) == isinstance(found, bool)
        and math.isfinite(wanted)
        and same_number(wanted, found)
    ):
        return []
    if isinstance(wanted, str) and isinstance(found, str) and wanted.rsplit("::", 1)[-1] == found.rsplit("::", 1)[-1]:
        return []  # an option with and without the name of its enum
    return [] if wanted == found else [f"{where}: {wanted!r} asked for, {found!r} found"]
