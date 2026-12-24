"""The plan of the core against the catalogue of the engine, and the comparison of what comes back. No Unreal."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from plan import DYNAMIC, TYPES, PlanError, differences, recipe  # noqa: E402

from library.meshes import MESHES  # noqa: E402
from tests.fixtures import conformance, lit, variety  # noqa: E402
from tests.program import BRAZIER, PROGRAM, change, report, run  # noqa: E402

Json = dict[str, Any]
SCHEMA = json.loads((HERE.parents[1] / "schemas/effect.schema.json").read_text("utf8"))
CATALOGUE = json.loads((HERE / "catalogue/ue-5.9.json").read_text("utf8"))


def on_a_creature(folder: Path) -> Path:
    """The brazier, of which the game sets how much burns, on a character that the bed of coals stands for."""
    shutil.copytree(BRAZIER, folder)

    def carry(manifest: Json) -> None:
        next(asset for asset in manifest["assets"] if asset["id"] == "coal_bed")["carrier"] = True

    def burn(effect: Json) -> None:
        emitters = {emitter["id"]: emitter for emitter in effect["emitters"]}
        body = {**copy.deepcopy(emitters["coals"]), "id": "body", "stand_in": True}
        effect["materials"]["skin"] = effect["materials"]["coals"] | {"blend": "additive"}
        emitters["coals"].update(init={}, simulate=[])
        emitters["coals"].update(share=[{"parameter": "intensity"}])
        emitters["coals"]["render"][0]["material"] = "skin"
        emitters["embers"]["share"] = [{"parameter": "intensity"}]
        emitters["embers"]["init"].update(
            shape={"kind": "surface", "mesh": "coal_bed"}, velocity=[{"kind": "outward", "speed": 50}]
        )
        emitters["smoke"]["share"] = [{"parameter": "intensity", "none": 2, "all": 1}]
        effect["emitters"].append(body)

    change(folder, "manifest.json", carry)
    change(folder, "effect.json", burn)
    return folder


def on_a_mesh(folder: Path) -> Path:
    """The brazier, with embers that are born all over the bed of coals."""

    def spread(effect: Json) -> None:
        embers = next(emitter for emitter in effect["emitters"] if emitter["id"] == "embers")
        embers["init"]["shape"] = {"kind": "surface", "mesh": "coal_bed"}

    shutil.copytree(BRAZIER, folder)
    change(folder, "effect.json", spread)
    return folder


@pytest.fixture(scope="module")
def checks(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[Json, Json]]:
    """For each effect the report of `check` and the plan."""
    folder = tmp_path_factory.mktemp("plans")
    effects = {
        "brazier": BRAZIER,
        "variety": variety.write(folder / "variety"),
        "lit": lit.write(folder / "lit"),
        "conformance": conformance.write(folder / "conformance"),
        "conformance-born": conformance.write(folder / "conformance-born", "conformance-born"),
        "conformance-share": conformance.write(folder / "conformance-share", "conformance-share"),
        "conformance-loop": conformance.write(folder / "conformance-loop", "conformance-loop"),
        "on-a-creature": on_a_creature(folder / "on-a-creature"),
        "on-a-mesh": on_a_mesh(folder / "on-a-mesh"),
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


@pytest.mark.parametrize("name", ["brazier", "variety", "lit", "conformance", "conformance-born", "conformance-loop"])
def test_the_engine_has_everything_that_a_plan_asks_for(name: str, checks: dict[str, tuple[Json, Json]]) -> None:
    made = recipe(checks[name][1], CATALOGUE, "/Game/VFX")
    assert made["systems"] and all(system["emitters"] for system in made["systems"])
    assert made["materials"] and all(m["master"].startswith("/Game/VFX/Masters/M_UZV_") for m in made["materials"])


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


def test_a_triangle_without_an_area_is_not_counted(tmp_path: Path) -> None:
    """Unreal leaves it out, and the export compares the numbers. An icicle has seven of them at its tip."""
    folder, file = on_a_mesh(tmp_path / "effect"), tmp_path / "plan.json"
    mesh = MESHES["icicle"]()
    (folder / "models/coal_bed.glb").write_bytes(mesh)

    def signed(manifest: Json) -> None:
        manifest["assets"][2]["sha256"] = hashlib.sha256(mesh).hexdigest()

    change(folder, "manifest.json", signed)
    report("check", folder, "--target", "niagara", "--plan", file)
    assert json.loads(file.read_text("utf8"))["meshes"][0]["triangles"] == 2 * 7 * 18 - 7


def test_what_is_lit_says_how(checks: dict[str, tuple[Json, Json]]) -> None:
    plan = checks["lit"][1]
    masters = {
        material["name"]: next(m for m in plan["masters"] if m["name"] == material["master"])
        for material in plan["materials"]
    }
    smoke = {name for name, master in masters.items() if master["smoke"]}
    assert smoke == {"MI_Lit_Cloud", "MI_Lit_Far", "MI_Lit_Near", "MI_Lit_Thin", "MI_Lit_Trail_Ribbon"}
    # Only what a layer gives comes out of the node beside its result.
    beside = {name: [output["name"] for output in master["outputs"]] for name, master in masters.items()}
    assert beside.pop("MI_Lit_Cloud") == ["faces", "own_light"]
    assert beside.pop("MI_Lit_Molten") == ["faces", "dull", "shine", "own_light"]
    assert beside.pop("MI_Lit_Pool_Mesh") == beside.pop("MI_Lit_Drop_Mesh") == ["faces", "dull", "shine"]
    assert beside.pop("MI_Lit_Fog_Volume") == ["faces"]
    assert not any(beside.values())
    faces = masters["MI_Lit_Cloud"]["normal"]
    assert "RoundNormal(at, uv.xy, faces.xy)" in faces["code"] and faces["inputs"][-1]["is"] == "faces"
    assert all("RoundNormal(at, " in masters[name]["normal"]["code"] for name in smoke)
    # What bends the normal is given that of the mesh, not the one that it makes.
    molten = masters["MI_Lit_Molten"]
    assert molten["normal"]["code"] == "return faces;\n" and molten["outputs"][0]["numbers"] == 3
    assert {"vertex_normal", "from_camera"} <= {entry["is"] for entry in molten["inputs"]}
    assert masters["MI_Lit_Mark_Decal"]["normal"]["code"] == "return float3(0, 0, 1);\n"
    assert masters["MI_Lit_Glass_Mesh"]["normal"] is None and masters["MI_Lit_Stone"]["normal"] is None


def test_a_volume_is_a_box_that_is_looked_into(checks: dict[str, tuple[Json, Json]]) -> None:
    plan = checks["variety"][1]
    name = next(m["master"] for m in plan["materials"] if m["name"] == "MI_Variety_Haze_Volume")
    master = next(m for m in plan["masters"] if m["name"] == name)
    assert master["volume"] and not master["decal"] and not master["smoke"]
    assert {"box_across", "box_along", "box_up"} <= {entry["is"] for entry in master["inputs"]}
    assert not any(m["volume"] for m in plan["masters"] if m is not master)


def test_a_light_reaches_what_is_seen_through_only_where_something_is_lit(tmp_path: Path) -> None:
    """Such a light costs more in Unreal."""

    def reaches(effect: Path) -> list[bool]:
        report("check", effect, "--target", "niagara", "--plan", tmp_path / "plan.json")
        plan = json.loads((tmp_path / "plan.json").read_text("utf8"))
        renderers = [r for e in plan["systems"][0]["emitters"] for r in e["renderers"]]
        return [r["properties"]["bAffectsTranslucency"] for r in renderers if r["kind"] == "Light"]

    assert reaches(BRAZIER) == [True]
    shutil.copytree(BRAZIER, tmp_path / "solid")
    lamp = next(
        e
        for e in json.loads((BRAZIER / "effect.json").read_text("utf8"))["emitters"]
        if e["render"][0]["kind"] == "light"
    )

    def leave_smoke(effect: Json) -> None:
        next(e for e in effect["emitters"] if e["id"] == lamp["id"])["render"][0]["on_smoke"] = False

    change(tmp_path / "solid", "effect.json", leave_smoke)
    assert reaches(tmp_path / "solid") == [False]
    shutil.copytree(BRAZIER, tmp_path / "effect")
    change(tmp_path / "effect", "effect.json", lambda effect: effect["materials"]["smoke"].pop("lighting"))
    assert reaches(tmp_path / "effect") == [False]


def test_what_the_game_sets_thins_the_births(checks: dict[str, tuple[Json, Json]]) -> None:
    """None are asked for where the share is 0, and in between chance decides for each particle, as in our simulator."""
    answer, plan = checks["on-a-creature"]
    assert "share" in answer["supported"]
    emitters = {emitter["name"]: json.dumps(emitter["modules"]) for emitter in plan["systems"][0]["emitters"]}
    assert "saturate((User.intensity - 0.0) * 1.0)) > 0.0 ?" in emitters["embers"]
    assert "saturate((User.intensity - 2.0) * (-1.0))) > 0.0 ?" in emitters["smoke"]
    assert all(("Particles.UZV.Stays < 0.5" in emitters[name]) == (name in ("embers", "smoke")) for name in emitters)


def test_what_the_game_already_has_is_left_out(checks: dict[str, tuple[Json, Json]]) -> None:
    """The body only stands in for the character. No system can cover that one: the game puts a material over it."""
    answer, plan = checks["on-a-creature"]
    assert len(plan["systems"]) == 1 and "body" not in plan
    names = {emitter["name"] for emitter in plan["systems"][0]["emitters"]}
    assert "embers" in names and not names & {"body", "coals"}
    assert not any("CoalBed" in mesh["name"] for mesh in plan["meshes"])
    assert {"renderer.cover", "shape.surface.carrier"} <= {entry["feature"] for entry in answer["approximated"]}


def test_what_covers_a_character_is_one_material(checks: dict[str, tuple[Json, Json]]) -> None:
    """It has no particle, so what a particle would bring comes from parameters: the clock, and what the game sets."""
    plan = checks["on-a-creature"][1]
    over = next(m for m in plan["materials"] if m["name"] == plan["systems"][0]["over"])
    assert over["scalars"] == {"Began": 0, "Seconds": -1, "Random": 0.5, "intensity": 1}
    master = next(m for m in plan["masters"] if m["name"] == over["master"])
    assert master["worn"] and master["blend"] == "AlphaComposite"
    assert {"time", "scalar"} <= {entry["is"] for entry in master["inputs"]}
    assert not {"color", "opacity", "age", "random", "dynamic"} & {entry["is"] for entry in master["inputs"]}
    assert "saturate((set_Intensity - 0.0) * 1.0)" in master["code"]


def test_what_leaves_the_skin_is_born_on_the_character(checks: dict[str, tuple[Json, Json]]) -> None:
    """Epic's module finds the skeletal mesh that the system is attached to, and `outward` is where the skin faces."""
    embers = next(e for e in checks["on-a-creature"][1]["systems"][0]["emitters"] if e["name"] == "embers")
    kinds = [module.get("module") for module in embers["modules"]]
    assert kinds.index("SkeletalMeshLocation") < kinds.index("InitializeParticle")
    chosen = dict(next(m for m in embers["modules"] if m.get("module") == "SkeletalMeshLocation")["inputs"])
    assert chosen["Mesh Sampling Type"]["value"] == "Surface (Triangles)" and "Skeletal Mesh" not in chosen
    speeds = [m["inputs"] for m in embers["modules"] if m.get("module") == "AddVelocity"]
    assert len(speeds) == 1 and "Particles.UZV.Facing" in json.dumps(speeds)


def test_a_mesh_of_the_effect_can_be_born_on(checks: dict[str, tuple[Json, Json]]) -> None:
    answer, plan = checks["on-a-mesh"]
    assert "shape.surface" in answer["supported"]
    assert [mesh.get("sampled") for mesh in plan["meshes"]] == [True]
    made = recipe(plan, CATALOGUE, "/Game/VFX")
    text = json.dumps(made["systems"])
    assert plan["meshes"][0]["name"] in text and "DefaultMeshOnly" in text


def test_the_photographs_have_what_only_the_preview_shows(tmp_path: Path) -> None:
    file = tmp_path / "plan.json"

    def lamp(effect: Json) -> None:
        glow = next(emitter for emitter in effect["emitters"] if emitter["render"][0]["kind"] == "light")
        effect["emitters"].append({**copy.deepcopy(glow), "id": "lamp", "stand_in": True})
        effect["materials"]["coals"]["blend"] = "solid"

    creature = on_a_creature(tmp_path / "effect")
    change(creature, "effect.json", lamp)
    report("check", creature, "--target", "niagara", "--stand-ins", "--plan", file)
    plan = json.loads(file.read_text("utf8"))
    main, stands = plan["systems"]
    assert stands["name"] == main["name"] + "_StandIn" and [e["name"] for e in stands["emitters"]] == ["lamp"]
    assert "over" in main and "over" not in stands
    body = next(mesh for mesh in plan["meshes"] if mesh["name"] == plan["body"]["mesh"])
    assert body["skeletal"]
    skin = next(m for m in plan["materials"] if m["name"] == plan["body"]["material"])
    assert next(m for m in plan["masters"] if m["name"] == skin["master"])["blend"] == "Opaque"
    recipe(plan, CATALOGUE, "/Game/VFX")


def test_what_is_random_in_a_ribbon_is_the_same_all_along(checks: dict[str, tuple[Json, Json]]) -> None:
    """The layers move the texture by it, and two particles that differ would stretch it between them."""
    ribbons = [
        (dict(emitter["modules"][0]["set"]), dict(module["inputs"]))
        for system in checks["variety"][1]["systems"]
        for emitter in system["emitters"]
        for module in emitter["modules"]
        if module.get("module") == "InitializeParticle" and emitter["renderers"][0]["kind"] == "Ribbon"
    ]
    assert len(ribbons) == 1
    born, first = ribbons[0]
    chance = first["Material Random"]["expression"]
    assert "Emitter.UZV.Seed" in chance and "Particles." not in chance
    assert born["Emitter.UZV.Seed"]["expression"].startswith("((Engine.System.RandomSeed + ")


def worked_out(expression: str, **names: int) -> Any:
    """The numbers of Python have no end, but no shift in these expressions lets the bits above 32 in."""
    for name, value in names.items():
        expression = expression.replace(name.replace("_", "."), f"({value})")
    return eval(expression, {"__builtins__": {}}, {"float": float})


def test_what_lives_for_whole_turns_goes_by_their_count(tmp_path: Path) -> None:
    """Its age and the clock of the emitter are sums of many steps, and round apart: a frame would stay empty."""
    folder, file = conformance.write(tmp_path / "effect", "conformance-seam"), tmp_path / "plan.json"
    report("check", folder, "--target", "niagara", "--plan", file)
    ends = {}
    for emitter in json.loads(file.read_text("utf8"))["systems"][0]["emitters"]:
        inputs = {m["module"]: dict(m["inputs"]) for m in emitter["modules"] if "module" in m}
        assert inputs["ParticleState"]["Kill Particles When Lifetime Has Elapsed"]["value"] is False
        ends[emitter["name"]] = inputs["KillParticles"]["Kill Particles"]["expression"]
    left = "Particles.Age >= Particles.Lifetime + 0.01"
    turns = {"vigil": 1, "watch": 1, "pair": 2}
    assert ends == {n: f"Emitter.UZV.Burst - Particles.UZV.Burst >= {t} || {left}" for n, t in turns.items()}


def test_chance_makes_the_same_particles_as_our_simulator(checks: dict[str, tuple[Json, Json]], tmp_path: Path) -> None:
    system = checks["conformance-loop"][1]["systems"][0]
    emitter = next(e for e in system["emitters"] if e["name"] == "spray")
    sets = {
        name: value["expression"]
        for m in emitter["modules"]
        for name, value in m.get("set", [])
        if "expression" in value
    }
    effect = conformance.write(tmp_path / "effect", "conformance-loop")
    program = PROGRAM.with_name("uzvfx-tests.exe")
    subprocess.run([program, "simulate", effect, "40", tmp_path / "steps.json"], check=True, capture_output=True)
    steps = json.loads((tmp_path / "steps.json").read_text("utf8"))
    seed = emitter["properties"]["randomSeed"]
    for turn, step in ((0, 10), (1, 40)):
        who = worked_out(
            sets["Emitter.UZV.Turn"],
            Engine_System_RandomSeed=system["properties"]["randomSeed"],
            Emitter_LoopCount=turn,
        )
        rate = worked_out(sets["Emitter.UZV.Rate"], Emitter_UZV_Turn=who)
        born = [particle for particle in steps[step - 1]["spray"] if particle["age"] < 10 / 60]
        assert 20 <= rate <= 60 and abs(len(born) - rate * 10 / 60) <= 1
    lives = []
    for number in range(len(steps[9]["spray"])):
        who = worked_out(sets["Particles.UZV.Identity"], Emitter_RandomSeed=seed, Particles_UniqueID=number)
        lives.append(worked_out(sets["Particles.UZV.Life"], Particles_UZV_Identity=who))
    assert len(set(lives)) > 2 and lives == pytest.approx(
        [particle["life"] for particle in steps[9]["spray"]], abs=1e-6
    )


def test_no_emitter_has_a_name_that_unreal_refuses_or_mixes_up(tmp_path: Path) -> None:
    folder = conformance.write(tmp_path / "effect", "conformance-loop")
    effect = json.loads((folder / "effect.json").read_text("utf8"))
    puff = {"kind": "sprite", "material": "puff"}
    glow = {"kind": "light", "color": [1, 1, 1], "intensity": 1, "radius": 100}
    effect["emitters"] = [
        {**effect["emitters"][0], "id": "local", "render": [puff]},
        {**effect["emitters"][0], "id": "flash", "render": [puff, glow, {**glow, "radius": 200}]},
    ]
    (folder / "effect.json").write_text(json.dumps(effect), "utf8")
    file = tmp_path / "plan.json"
    report("check", folder, "--target", "niagara", "--plan", file)
    plan = json.loads(file.read_text("utf8"))
    assert [e["name"] for e in plan["systems"][0]["emitters"]] == ["local_b", "flash", "flash_b", "flash_c"]


def test_the_clock_of_every_emitter_counts_the_first_step(checks: dict[str, tuple[Json, Json]]) -> None:
    """Niagara leaves it out; bursts and rates would come late, and a loop would have a gap (see conformance.py)."""
    for _, made in checks.values():
        for emitter in (e for system in made["systems"] for e in system["emitters"]):
            clock, state = emitter["modules"][:2]
            assert clock["stack"] == "EmitterSpawnScript" and "Emitter.LoopedAge" in dict(clock["set"])
            assert state["module"] == "EmitterState"


def test_what_a_step_reads_from_the_last_one_is_kept(checks: dict[str, tuple[Json, Json]]) -> None:
    """Unreal cuts what only an earlier writer of a value reads: the drag, for the floor changes the velocity too."""
    emitters = {e["name"]: e for s in checks["conformance-born"][1]["systems"] for e in s["emitters"]}
    kept = [name.removeprefix("Particles.UZV.") for name in emitters["hail"]["properties"]["attributesToPreserve"]]
    assert kept == ["Drag", "FirstSpriteSize", "FloorUp", "Scale"]
    # A particle that is to become itself remembers that, and all that it will be.
    assert {"Particles.UZV.Born", "Particles.UZV.Wait", "Particles.UZV.OwnVelocity"} <= set(
        emitters["splash"]["properties"]["attributesToPreserve"]
    )
    # What each step works out anew costs no memory.
    assert "Particles.UZV.LeadStep" not in emitters["splash"]["properties"]["attributesToPreserve"]
    assert "attributesToPreserve" not in emitters["stream"]["properties"]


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


def of_particles(plan: Json) -> tuple[Json, list[Any]]:
    """The first emitter whose material takes numbers from its particles, and all that is set for its renderers."""
    for emitter in plan["systems"][0]["emitters"]:
        for module in emitter["modules"]:
            if any(name == DYNAMIC for name, _ in module.get("set", [])):
                return emitter, module["set"]
    raise AssertionError("no material takes numbers")


def forget_a_number(plan: Json) -> None:
    outputs = of_particles(plan)[1]
    outputs[:] = [given for given in outputs if given[0] != DYNAMIC]


def give_an_unread_number(plan: Json) -> None:
    outputs = of_particles(plan)[1]
    outputs.append([f"{DYNAMIC}3", {"type": "vector4", "value": [0, 0, 0, 0]}])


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
        (forget_a_number, "reads ['Particles.DynamicMaterialParameter'], and"),
        (give_an_unread_number, "sets ['Particles.DynamicMaterialParameter3'], and none of its materials reads it"),
    ],
)
def test_a_plan_that_the_engine_cannot_follow_is_refused(
    plan: Json, edit: Callable[[Json], None], message: str
) -> None:
    edit(plan)
    with pytest.raises(PlanError, match=re.escape(message)):
        recipe(plan, CATALOGUE, "/Game/VFX")


def test_a_master_has_its_name_from_its_content(checks: dict[str, tuple[Json, Json]]) -> None:
    """So effects share it, and a project keeps what it has."""
    masters = {name: {m["name"]: m for m in made["masters"]} for name, (_, made) in checks.items()}
    assert masters["conformance"].keys() & masters["variety"].keys()
    known: dict[str, Json] = {}
    for own in masters.values():
        for name, master in own.items():
            assert known.setdefault(name, master) == master
    codes = [json.dumps({**master, "name": ""}, sort_keys=True) for master in known.values()]
    assert len(set(codes)) == len(codes), "no two names for one content"
    for master in known.values():
        inputs = [entry["name"] for entry in master["inputs"]]
        assert len(set(inputs)) == len(inputs)
        assert all(re.search(rf"\b{name}\b", master["code"]) for name in inputs), "nothing is asked for in vain"


def changed(folder: Path, edit: Callable[[Json], None]) -> Path:
    """The brazier with another effect.json."""
    shutil.copytree(BRAZIER, folder)
    file = folder / "effect.json"
    effect = json.loads(file.read_text("utf8"))
    edit(effect)
    file.write_text(json.dumps(effect), "utf8")
    return folder


def plan_of(effect: Path) -> Json:
    file = effect.parent / "plan.json"
    report("check", effect, "--target", "niagara", "--plan", file)
    content: Json = json.loads(file.read_text("utf8"))
    return content


@pytest.mark.parametrize(
    ("other", "emitters"),
    [
        ("ember", [(None, {"Flame": 28, "Ember": 3})]),
        # The two need other numbers from their particles, so each has an emitter, which rests at the other levels.
        ("smoke", [(28, {"Flame": 28}), (3, {"Smoke": 3})]),
    ],
)
def test_a_cheaper_material_takes_the_place_of_another_at_its_quality_level(
    tmp_path: Path, other: str, emitters: list[tuple[int | None, dict[str, int]]]
) -> None:
    def cheapen(effect: Json) -> None:
        effect["tiers"] = {level: {"materials": {"flame": other}} for level in ("low", "medium")}

    made = plan_of(changed(tmp_path / "effect", cheapen))

    def levels(part: Json) -> int | None:
        mask: int | None = part["properties"].get("platforms", {}).get("qualityLevelMask")
        return mask

    found = [
        (levels(e), {r["material"].removeprefix("MI_AbyssalBrazierFlame_"): levels(r) for r in e["renderers"]})
        for e in made["systems"][0]["emitters"]
        if e["name"].startswith("flame_body")
    ]
    assert found == emitters
    assert recipe(made, CATALOGUE, "/Game/VFX")["systems"]


def test_a_material_that_wants_too_much_from_its_particles_is_refused(tmp_path: Path) -> None:
    def crowd(effect: Json) -> None:
        fade = {"layer": "layer.opacity", "inputs": {"value": {"random": [0.5, 1]}}}
        effect["materials"]["ember"]["layers"] = [fade] * 17

    result = run("check", changed(tmp_path / "effect", crowd), "--target", "niagara")
    errors = json.loads(result.stdout)["errors"]
    assert result.returncode != 0 and "takes 17 numbers that differ between particles" in errors[0]["message"]


def test_the_relief_of_a_mesh_is_for_whatever_has_a_normal(tmp_path: Path) -> None:
    def carved(material: str, blend: str) -> Path:
        folder = lit.write(tmp_path / material / "effect")
        change(
            folder,
            "effect.json",
            lambda effect: effect["materials"].update({material: {**effect["materials"]["molten"], "blend": blend}}),
        )
        return folder

    made = plan_of(carved("trail", "solid"))
    names = {material["name"]: material["master"] for material in made["materials"]}
    ribbon = next(m for m in made["masters"] if m["name"] == names["MI_Lit_Trail_Ribbon"])
    assert ribbon["normal"]["code"] == "return faces;\n"
    assert [output["name"] for output in ribbon["outputs"]] == ["faces", "dull", "shine", "own_light"]
    result = run("check", carved("mark", "alpha"), "--target", "niagara")
    errors = json.loads(result.stdout)["errors"]
    assert result.returncode != 0 and "bends the surface under a decal" in errors[0]["message"]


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
    wanted = recipe(plan, CATALOGUE, "/Game/VFX")["systems"][0]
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
