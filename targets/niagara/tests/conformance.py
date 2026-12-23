"""Does Niagara do what the preview shows? Exports an effect, plays it in Unreal and in our simulator, compares both.

    python -B -m targets.niagara.tests.conformance PROJECT.uproject [--no-export] [--evidence FILE.json]

Not part of the gate: it needs Unreal with a GPU, and some minutes. The effects are tests/fixtures/conformance.py. One
particle at a time is compared by its numbers; many particles with chance in them by how their numbers are spread. The
system stands away from the origin and turned by a quarter, so that a mistake between the space of the effect and that
of the world shows. All is played twice: with our steps of 1/60 s, and with steps of uneven length, as a game has them.
There only the births are compared, because movement depends on the step.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from collections.abc import KeysView
from itertools import compress, pairwise
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "targets" / "niagara")]
import host  # noqa: E402
from export import export  # noqa: E402

from tests.fixtures import conformance as fixture  # noqa: E402

WORK = ROOT / "zig-out" / "conformance"
FRAMES = {"conformance": [1, 2, 7, 20, 33, 50, 60, 62], "conformance-loop": [1, 2, 15, 29, 30, 31, 32, 45, 60, 61, 91]}
# The uneven steps jump over the end of the effect and over the seam of the loop.
EVEN, UNEVEN = [1], [1, 2, 2, 3, 1, 1, 4]
# The most that Niagara may differ, in the measure of `compare`.
ONE, MANY, NOISE, WINDOW = 0.01, 1.0, {"speed": 0.15, "reach": 0.3}, 1
ALL = [(effect, e) for effect in (make() for make in fixture.EFFECTS.values()) for e in effect["emitters"]]
EMITTERS = {e["id"]: e for _, e in ALL}
# With uneven steps Niagara spreads what is born in the first and the last step of a window over that whole step, and a
# rate that is a curve is read once per step.
WINDOWS = {e["id"] for effect, e in ALL if "rate" in e["spawn"] and ("duration" in e["spawn"] or not effect["loop"])}
RATE_OF_CURVE = "late"
# A particle may be there or not when it is born or dies in this very moment.
MOMENT = 0.1 / 60
# Always one particle, and never two: the next one of the loop comes when the last one goes.
RELAY = "pulse"
YAW, LOCATION = 90.0, [500.0, -300.0, 40.0]
DEPTH, STRETCH, LIGHT = 20, 0.1, [1, 0.5, 0.2]  # as the fixture has them
Numbers = list[float]
Json = dict[str, Any]

LOOKS = {
    "sprite": {"SpriteSize": "vector2", "SpriteRotation": "float", "Color": "color"},
    "streak": {"SpriteSize": "vector2"},
    "mesh": {"Scale": "vector", "MeshOrientation": "quaternion"},
    "dart": {"MeshOrientation": "quaternion"},
    "decal": {"Scale": "vector", "MeshOrientation": "quaternion", "Color": "color"},
    "ground": {"SpriteFacing": "vector", "SpriteAlignment": "vector", "SpriteRotation": "float"},
    "light": {"Color": "color", "LightRadius": "float"},
    "ribbon": {"RibbonWidth": "float", "RibbonLinkOrder": "float"},
    "ball_many": {"SpriteSize": "vector2", "Lifetime": "float"},
    "line_many": {"Color": "color"},
}


def turned(v: Numbers) -> Numbers:
    """From the axes of the effect to those of the world."""
    s, c = math.sin(math.radians(YAW)), math.cos(math.radians(YAW))
    return [c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]]


def axes_of(quaternion: Numbers) -> list[Numbers]:
    x, y, z, w = quaternion
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)],
        [2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)],
        [2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)],
    ]


def mesh_axes(particle: Json, along: bool) -> list[Numbers]:
    """As src/render/snapshot.cpp turns a mesh."""
    roll, pitch, yaw = (math.radians(a) for a in particle["orientation"])
    sr, cr, sp, cp, sy, cy = (f(a) for a in (roll, pitch, yaw) for f in (math.sin, math.cos))
    x = [cp * cy, cp * sy, sp]
    y = [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp]
    z = [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]
    s, c = math.sin(math.radians(particle["spun"])), math.cos(math.radians(particle["spun"]))
    axes = [[a * c + b * s for a, b in zip(x, y, strict=True)], [b * c - a * s for a, b in zip(x, y, strict=True)], z]
    if along:
        length = math.dist(particle["velocity"], [0, 0, 0])
        front = [v / length for v in particle["velocity"]]
        flat = math.hypot(front[0], front[1])
        side = [-front[1] / flat, front[0] / flat, 0.0]
        up = [front[1] * side[2] - front[2] * side[1], front[2] * side[0] - front[0] * side[2], 0.0]
        up[2] = front[0] * side[1] - front[1] * side[0]
        axes = [[sum(v[i] * w[k] for i, w in enumerate((front, side, up))) for k in range(3)] for v in axes]
    return axes


def expected(name: str, particle: Json) -> dict[str, Any]:
    """The attributes of Niagara that our particle stands for."""
    world = name not in ("vortex", "light")
    place, size, color = particle["position"], particle["size"], [*particle["color"], max(0.0, particle["opacity"])]
    values: dict[str, Any] = {
        "Position": [a + b for a, b in zip(turned(place), LOCATION, strict=True)] if world else place,
        "Velocity": turned(particle["velocity"]) if world else particle["velocity"],
        "Age": particle["age"],
        "Lifetime": particle["life"],
        "SpriteSize": [max(0.0, v) for v in size],
        "SpriteRotation": -particle["rotation"],
        "Color": color,
        "Scale": [max(0.0, particle["scale"])] * 3,
        "RibbonWidth": max(0.0, size[0]),
        "RibbonLinkOrder": particle["age"],
        "LightRadius": 300.0,
        "SpriteFacing": [0.0, 0.0, 1.0],
        "SpriteAlignment": turned([1, 0, 0]),
    }
    if name == "streak":
        values["SpriteSize"][1] += math.dist(particle["velocity"], [0, 0, 0]) * STRETCH
    if name == "light":
        strength = curve_grow(particle["age"] / particle["life"]) * 10000
        values["Color"] = [c * own * strength for c, own in zip(color, LIGHT, strict=False)] + [1.0]
    if name in ("mesh", "dart"):
        values["MeshOrientation"] = [turned(axis) for axis in mesh_axes(particle, name == "dart")]
    if name == "decal":
        turn = math.radians(particle["rotation"])
        across, up = [math.sin(turn), math.cos(turn), 0.0], [math.cos(turn), -math.sin(turn), 0.0]
        values["Scale"] = [size[1] / 100, size[0] / 100, -(DEPTH + 1) / 100]  # a box of 100 cm, its top side below
        values["MeshOrientation"] = [turned(up), turned(across), [0.0, 0.0, 1.0]]
        values["Position"][2] += (1 - DEPTH) / 2
    return values


def curve_grow(at: float) -> float:
    """The curve "grow" of the fixture: cubic, flat at its keys."""
    keys = fixture.effect()["curves"]["grow"]["keys"]
    for (t0, v0), (t1, v1) in pairwise(keys):
        if at <= t1:
            share = (at - t0) / (t1 - t0)
            return float(v0 + (v1 - v0) * share * share * (3 - 2 * share))
    return float(keys[-1][1])


def flat(value: Any) -> Numbers:
    return [n for part in value for n in flat(part)] if isinstance(value, list) else [float(value)]


def apart(name: str, attribute: str, ours: Any, theirs: Any) -> float:
    """The largest difference, as a share of the size of the value; below 1 as a plain difference."""
    a, b = flat(ours), flat(axes_of(theirs) if attribute == "MeshOrientation" else theirs)
    if attribute == "SpriteRotation":
        return abs((a[0] - b[0] + 180) % 360 - 180) / 180
    if attribute == "Position" and name not in ("vortex", "light"):
        a, b = ([v - o for v, o in zip(p, LOCATION, strict=True)] for p in (a, b))
    size = max(1.0, math.hypot(*a) / math.sqrt(len(a)))
    return max(abs(x - y) for x, y in zip(a, b, strict=True)) / size


def spread(a: Numbers, b: Numbers) -> float:
    """Kolmogorov and Smirnov: the largest distance between the two cumulative distributions."""
    a, b, i, j, worst = sorted(a), sorted(b), 0, 0, 0.0
    while i < len(a) and j < len(b):
        at = min(a[i], b[j])
        while i < len(a) and a[i] <= at + 1e-4:
            i += 1
        while j < len(b) and b[j] <= at + 1e-4:
            j += 1
        worst = max(worst, abs(i / len(a) - j / len(b)))
    return worst


def noise(positions: list[Numbers], velocities: list[Numbers]) -> tuple[float, float]:
    """Mean speed, and the distance at which two particles are pushed only half alike."""
    speed = sum(math.hypot(*v) for v in velocities) / len(velocities)
    row = sorted(zip(positions, velocities, strict=True))
    bins: dict[int, list[float]] = {}
    for i, (p, v) in enumerate(row):
        for q, w in row[i + 1 : i + 80]:
            bins.setdefault(int(math.dist(p, q) / 2), []).append(sum(a * b for a, b in zip(v, w, strict=True)))
    power = sum(sum(c * c for c in v) for v in velocities) / len(velocities)
    alike = [(lag * 2 + 1.0, sum(products) / len(products) / power) for lag, products in sorted(bins.items())]
    for (d0, a0), (d1, a1) in pairwise(alike):
        if a1 < 0.5:
            return speed, d0 + (d1 - d0) * (a0 - 0.5) / (a0 - a1)
    return speed, math.inf


def compare(name: str, ours: list[Json], theirs: dict[str, list[Any]]) -> dict[str, float]:
    """For each attribute how far Niagara is from us. For many particles of chance, the distance of the spreads."""
    if not name.endswith("_many"):
        life = EMITTERS[name]["life"]
        here = [MOMENT < age < life - MOMENT for age in theirs["Age"]]
        theirs = {attribute: list(compress(values, here)) for attribute, values in theirs.items()}
        ours = [p for p in ours if MOMENT < p["age"] < life - MOMENT]
    count = len(theirs["Age"])
    wanted = [expected(name, p) for p in sorted(ours, key=lambda p: p["age"])]
    order = sorted(range(count), key=lambda i: theirs["Age"][i])
    if name == "noise_many":
        both = [
            noise([p["Position"] for p in wanted], [p["Velocity"] for p in wanted]),
            noise(theirs["Position"], theirs["Velocity"]),
        ]
        return {"speed": abs(both[1][0] / both[0][0] - 1), "reach": abs(both[1][1] / both[0][1] - 1)}
    out: dict[str, float] = {"count": abs(count - len(ours))}
    if name.endswith("_many"):
        out["count"] /= fixture.MANY
        if not ours or not count:
            return out
        for attribute, values in theirs.items():
            if attribute == "Age":
                continue
            a, b = [flat(p[attribute]) for p in wanted], [flat(v) for v in values]
            channels = [([v[k] for v in a], [v[k] for v in b]) for k in range(len(a[0]))]
            # As a share of the distance that chance alone passes once in a thousand times.
            usual = 1.95 * math.sqrt(1 / len(a) + 1 / len(b))
            out[attribute] = max(spread(*channel) for channel in channels) / usual
        return out
    for attribute, values in theirs.items():
        pairs = zip(wanted, order, strict=False)
        out[attribute] = max((apart(name, attribute, p[attribute], values[i]) for p, i in pairs), default=0.0)
    return out


def prepare(name: str) -> tuple[Json, dict[str, list[list[Json]]]]:
    """The plan of an effect, and by emitter what our simulator says after each step of its system."""
    folder = WORK / name
    if folder.exists():
        shutil.rmtree(folder)
    fixture.write(folder, name)
    plan, simulated = WORK / f"{name}.plan.json", WORK / f"{name}.sim.json"
    effect = fixture.EFFECTS[name]()
    starts, next_start = {}, 60 * effect["duration"]
    for phase in effect["phases"]:
        if isinstance(phase["start"], dict):
            starts[phase["id"]] = next_start
            next_start += 60 * phase["duration"]
    steps = str(int(next_start) + max(FRAMES[name]))
    programs = ROOT / "zig-out" / "bin"
    check = [programs / "uzvfx.exe", "check", folder, "--target", "niagara", "--plan", plan]
    simulate = [programs / "uzvfx-tests.exe", "simulate", folder, steps, simulated]
    for command in (check, simulate):
        subprocess.run([str(part) for part in command], check=True, stdout=subprocess.DEVNULL)
    all_steps = json.loads(simulated.read_text("utf8"))
    ours = {e["id"]: [step[e["id"]] for step in all_steps[starts.get(e["phase"], 0) :]] for e in effect["emitters"]}
    return json.loads(plan.read_text("utf8")), ours


def main() -> int:
    parser = argparse.ArgumentParser(description="Compares Niagara with our simulator")
    parser.add_argument("project", type=Path)
    parser.add_argument("--no-export", action="store_true", help="play the systems of the last run")
    parser.add_argument("--evidence", type=Path, help="a file for the numbers")
    chosen = parser.parse_args()
    always = {"Age": "float", "Position": "position", "Velocity": "vector"}
    ours: dict[str, list[list[Json]]] = {}
    systems = []
    for name in fixture.EFFECTS:
        plan, simulated = prepare(name)
        ours |= simulated
        if not chosen.no_export:
            export(plan, chosen.project, WORK / name, "/Game/VFX")
        for system in plan["systems"]:
            reads = {e["name"]: {**always, **LOOKS.get(e["name"], {})} for e in system["emitters"]}
            path = f"/Game/VFX/{plan['folder']}/{system['name']}"
            systems.append({"path": path, "steps": EVEN, "frames": FRAMES[name], "emitters": reads})
            ages = {e: {"Age": "float"} for e in reads if not e.endswith("_many") and e != RATE_OF_CURVE}
            every = list(range(1, max(FRAMES[name]) + 1))
            if ages:
                systems.append({"path": path, "steps": UNEVEN, "frames": every, "emitters": ages})
    job = {"systems": systems, "place": {"location": LOCATION, "yaw": YAW}}
    script = Path(__file__).with_name("conformance_capture.py")
    outcome = host.run(chosen.project, script, "conformance", job, gpu=True)
    if not outcome.ok or outcome.answer is None:
        print((outcome.answer or {}).get("error"), outcome.log, file=sys.stderr)
        return 1
    return verdict(judge(outcome.answer["systems"], ours), ours.keys(), chosen.evidence)


ABOUT = """Niagara beside our simulator: by emitter of tests/fixtures/conformance.py the worst of all frames. \
Numbers are shares of the size of the value, and seconds for Age. Emitters with _many have chance in them: there it is \
the distance of the spreads, as a share of what chance alone passes once in a thousand times. "uneven" is with steps \
of 1/60 to 4/60 s, "relay" the particles too many or missing where there must always be one."""


def verdict(worst: dict[str, dict[str, float]], names: KeysView[str], evidence: Path | None) -> int:
    failed = 0
    for name, record in sorted(worst.items()):
        limits = dict.fromkeys(record, MANY if name.endswith("_many") else ONE) | NOISE | {"uneven window": WINDOW}
        beyond = [attribute for attribute, value in record.items() if value > limits[attribute]]
        failed += bool(beyond)
        print("FAILED" if beyond else "ok    ", f"{name:11}", "  ".join(f"{a} {v:g}" for a, v in record.items()))
    if evidence:
        limits = {"one": ONE, "_many": MANY, **NOISE, "uneven window": WINDOW}
        content = {"about": ABOUT, "engine": "Unreal 5.9", "limits": limits, "worst": worst}
        evidence.write_text(json.dumps(content, indent=1) + "\n", "utf8", newline="\n")
    return 2 if failed or worst.keys() != names else 0


def judge(systems: list[Json], ours: dict[str, list[list[Json]]]) -> dict[str, dict[str, float]]:
    """By emitter and attribute the worst of all frames. What was played with uneven steps has names of its own."""
    worst: dict[str, dict[str, float]] = {}
    for played in systems:
        for frame, emitters in played["frames"].items():
            for name, theirs in emitters.items():
                found = compare(name, ours[name][int(frame) - 1], theirs)
                if name == RELAY:
                    found["relay"] = abs(len(theirs["Age"]) - 1)
                if played["steps"] != EVEN:
                    found = {f"uneven {key}": value for key, value in found.items()}
                    if name in WINDOWS:
                        found = {"uneven window": found["uneven count"]}
                for attribute, value in found.items():
                    record = worst.setdefault(name, {})
                    record[attribute] = max(record.get(attribute, 0.0), round(value, 5))
    return worst


if __name__ == "__main__":
    sys.exit(main())
