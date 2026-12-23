"""The plan of the core against the catalogue of the engine, and the comparison of what comes back. No Unreal."""

from __future__ import annotations

import copy
import json
import re
import struct
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from plan import TYPES, PlanError, differences, recipe  # noqa: E402

from tests.fixtures import conformance, variety  # noqa: E402
from tests.program import BRAZIER, report, run  # noqa: E402

Json = dict[str, Any]
SCHEMA = json.loads((HERE.parents[1] / "schemas/effect.schema.json").read_text("utf8"))
CATALOGUE = json.loads((HERE / "catalogue/ue-5.9.json").read_text("utf8"))


@pytest.fixture(scope="module")
def checks(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[Json, Json]]:
    """For each effect the report of `check` and the plan."""
    folder = tmp_path_factory.mktemp("plans")
    effects = {
        "brazier": BRAZIER,
        "variety": variety.write(folder / "variety"),
        "conformance": conformance.write(folder / "conformance"),
        "conformance-loop": conformance.write(folder / "conformance-loop", "conformance-loop"),
    }
    out = {}
    for name, effect in effects.items():
        file = folder / f"{name}.json"
        out[name] = (report("check", effect, "--target", "niagara", "--plan", file), json.loads(file.read_text("utf8")))
    return out


@pytest.fixture
def plan(checks: dict[str, tuple[Json, Json]]) -> Json:
    return copy.deepcopy(checks["brazier"][1])


def module_of(plan: Json, name: str) -> Json:
    return next(m for e in plan["systems"][0]["emitters"] for m in e["modules"] if m.get("module") == name)


@pytest.mark.parametrize("name", ["brazier", "variety", "conformance", "conformance-loop"])
def test_the_engine_has_everything_that_a_plan_asks_for(name: str, checks: dict[str, tuple[Json, Json]]) -> None:
    systems = recipe(checks[name][1], CATALOGUE)
    assert systems and all(system["emitters"] for system in systems)


def test_every_feature_of_the_format_is_judged(checks: dict[str, tuple[Json, Json]]) -> None:
    """A module, shape or renderer that the format gains has to get its line in the table of the target."""
    parts = SCHEMA["$defs"]
    choices = {name: parts[name]["oneOf"] for name in ("module", "shape", "renderer")}
    choices["velocity"] = parts["init"]["properties"]["velocity"]["items"]["oneOf"]
    kinds = {f"{section}.{choice['title']}" for section, known in choices.items() for choice in known}
    judged = set()
    for answer, _ in checks.values():
        judged |= {*answer["supported"], *(entry["feature"] for entry in answer["approximated"] + answer["missing"])}
        assert all(entry["note"] for entry in answer["approximated"] + answer["missing"])
    assert len(kinds) > 20 and kinds <= judged


def test_the_systems_of_an_effect(checks: dict[str, tuple[Json, Json]]) -> None:
    assert [s["name"] for s in checks["variety"][1]["systems"]] == ["NS_Variety", "NS_Variety_Hit"]
    assert checks["brazier"][1]["folder"] == "Biomes/AbyssalBrazierFlame"
    emitters = [emitter for system in checks["variety"][1]["systems"] for emitter in system["emitters"]]
    order = [renderer["properties"]["sortOrderHint"] for emitter in emitters for renderer in emitter["renderers"]]
    assert len(set(order)) == len(order), "every renderer has a place of its own in the order of drawing"


def test_the_clock_of_every_emitter_counts_the_first_step(checks: dict[str, tuple[Json, Json]]) -> None:
    """Niagara leaves it out; bursts and rates would come late, and a loop would have a gap (see conformance.py)."""
    for _, made in checks.values():
        for emitter in (e for system in made["systems"] for e in system["emitters"]):
            clock, state = emitter["modules"][:2]
            assert clock["stack"] == "EmitterSpawnScript" and "Emitter.LoopedAge" in dict(clock["set"])
            assert state["module"] == "EmitterState"


def test_another_target_is_refused() -> None:
    result = run("check", BRAZIER, "--target", "godot")
    assert result.returncode == 1 and "'niagara' is the only one" in result.stderr


def change_name(plan: Json) -> None:
    module_of(plan, "SpawnRate")["module"] = "SpawnRates"


def change_input(plan: Json) -> None:
    module_of(plan, "SpawnRate")["inputs"][0][0] = "Spawnrate"


def change_type(plan: Json) -> None:
    module_of(plan, "SpawnRate")["inputs"][0][1] = {"type": "vector", "value": [1, 2, 3]}


def change_option(plan: Json) -> None:
    module_of(plan, "EmitterState")["inputs"][0][1]["value"] = "Someone else"


def change_order(plan: Json) -> None:
    module_of(plan, "EmitterState")["inputs"].reverse()


def change_stack(plan: Json) -> None:
    module_of(plan, "SpawnRate")["stack"] = "ParticleUpdateScript"


def change_property(plan: Json) -> None:
    plan["systems"][0]["emitters"][0]["renderers"][0]["properties"]["facing"] = "Velocity"


def change_choice(plan: Json) -> None:
    plan["systems"][0]["emitters"][0]["renderers"][0]["properties"]["sortMode"] = "ByName"


def change_engine(plan: Json) -> None:
    plan["engine"] = "6.0"


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (change_name, "0 exposed scripts are named 'SpawnRates'"),
        (change_input, "SpawnRate has no input 'Spawnrate'"),
        (change_type, "is a /Script/Niagara.NiagaraFloat and not a vector"),
        (change_option, "has no option 'Someone else'"),
        (change_order, "needs 'Life Cycle Mode' first"),
        (change_stack, "SpawnRate cannot stand in ParticleUpdateScript"),
        (change_property, "no property 'facing'"),
        (change_choice, "sortMode has no choice 'ByName'"),
        (change_engine, "the plan is for 6.0"),
    ],
)
def test_a_plan_that_the_engine_cannot_follow_is_refused(
    plan: Json, edit: Callable[[Json], None], message: str
) -> None:
    edit(plan)
    with pytest.raises(PlanError, match=re.escape(message)):
        recipe(plan, CATALOGUE)


def as_read(wanted: Json) -> Json:
    """The recipe as Unreal gives it back: numbers as float32, more properties, other capitals."""
    found = copy.deepcopy(wanted)
    found["properties"] = {k[0].upper() + k[1:]: v for k, v in found["properties"].items()} | {"WarmupTime": 0}
    for emitter in found["emitters"]:
        emitter["properties"]["Name"] = emitter["name"]
        for module in emitter["modules"]:
            for write in module["writes"]:
                if write["data"]["struct"]["refPath"] == TYPES["float"]:
                    number = write["data"]["value"]["value"]
                    write["data"]["value"]["value"] = struct.unpack("f", struct.pack("f", number))[0]
    return found


def test_what_comes_back_equals_the_plan_or_the_place_is_named(plan: Json) -> None:
    wanted = recipe(plan, CATALOGUE)[0]
    found = as_read(wanted)
    assert differences(wanted, found) == []

    modules = found["emitters"][0]["modules"]
    write = next(w for m in modules for w in m["writes"] if w["data"]["struct"]["refPath"] == TYPES["float"])
    write["data"]["value"]["value"] += 1
    assert len(differences(wanted, found)) == 1 and "emitters[0].modules" in differences(wanted, found)[0]
    write["data"]["value"]["value"] -= 1

    found["emitters"][0]["renderers"].append({"class": "another", "properties": {}})
    assert differences(wanted, found) == ["emitters[0].renderers: 1 asked for, 2 found"]
    found["emitters"][0]["renderers"].pop()
    del found["properties"]["RandomSeed"]
    assert differences(wanted, found) == ["properties.randomSeed: missing"]
