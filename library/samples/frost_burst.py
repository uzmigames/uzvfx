"""Ice that breaks out of the ground: a cold flash, crystals that shoot up in two rings, a wave of mist, bright dust."""

from library.kit import (
    Json,
    Sample,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    linear,
    noise,
    outward,
    read,
    smoke_material,
    smooth,
    sprite,
    use,
)


def spikes(
    name: str, count: int, delay: float, inner: float, outer: float, scale: tuple[float, float], lean: float
) -> Json:
    return emitter(
        name,
        "burst",
        {"count": count, "delay": delay},
        chance(1.5, 1.9),
        {"kind": "mesh", "mesh": "crystal", "material": "ice"},
        {
            "shape": {"kind": "disc", "radius": outer, "inner_radius": inner},
            "position": [0, 0, -4],
            "scale": chance(*scale),
            "orientation": {"random": [[-lean, -lean, 0], [lean, lean, 360]]},
            "color": [0.42, 0.68, 0.95],
        },
        [do("scale_size", curve("shoot"))],
        importance="important",
    )


SAMPLE = Sample(
    "Frost burst",
    "Spells",
    ["ice", "burst", "area"],
    {
        "duration": 2,
        "loop": False,
        "seed": 101,
        "bounds": {"min": [-610, -550, -350], "max": [640, 600, 510]},
        "curves": {
            "shoot": smooth([0, 0.02], [0.06, 1.12], [0.1, 1], [0.86, 0.97], [1, 0]),
            "snap": linear([0, 1], [0.3, 0.6], [1, 0]),
            "ring": smooth([0, 0.1], [0.4, 0.75], [1, 1]),
            "wear": smooth([0, 0.15], [1, 0.85]),
            "show": smooth([0, 0], [0.12, 0.7], [1, 0]),
            "open": smooth([0, 0.45], [0.3, 1], [1, 1.7]),
            "lamp": linear([0, 5], [0.15, 3], [1, 0]),
            "whole": smooth([0, 0], [0.1, 1], [0.6, 1], [1, 0]),
            "frozen": smooth([0, 0], [0.06, 0.95], [0.75, 0.9], [1, 0]),
        },
        "phases": [{"id": "burst", "kind": "impact", "start": 0, "duration": 2}],
        "emitters": [
            emitter(
                "frozen_floor",
                "burst",
                {"count": 1},
                2.8,
                {"kind": "decal", "material": "frozen", "depth": 20},
                {"size": 640, "rotation": chance(0, 360)},
            ),
            spikes("tall", 7, 0, 0, 90, (1.3, 2.1), 16),
            spikes("low", 16, 0.07, 110, 215, (0.6, 1.2), 30),
            emitter(
                "mist",
                "burst",
                {"count": 24},
                chance(1, 1.9),
                sprite("mist"),
                {
                    "shape": {"kind": "disc", "radius": 80, "inner_radius": 50},
                    "position": [0, 0, 24],
                    "velocity": [outward(chance(380, 900))],
                    "size": {"width": chance(140, 230), "height": chance(80, 140)},
                    "color": [0.55, 0.7, 0.86],
                },
                [do("drag", 3), do("scale_size", curve("open"))],
            ),
            emitter(
                "ring",
                "burst",
                {"count": 1},
                0.4,
                sprite("ring", facing="ground", sort="none"),
                {"position": [0, 0, 10], "size": 820},
                [do("scale_size", curve("ring"))],
                importance="important",
            ),
            emitter(
                "dust",
                "burst",
                {"count": 46},
                chance(0.9, 1.9),
                sprite("dust", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 150},
                    "position": [0, 0, 60],
                    "velocity": [cone([0, 0, 1], 50, chance(140, 430))],
                    "size": chance(4, 9),
                    "color": [1.5, 2.8, 4.6],
                },
                [
                    do("acceleration", [0, 0, -330]),
                    noise(90, 0.01),
                    do("drag", 1.6),
                    do("scale_opacity", curve("whole")),
                ],
            ),
            emitter(
                "flash",
                "burst",
                {"count": 1},
                0.16,
                sprite("flash", sort="none"),
                {"position": [0, 0, 70], "size": 520, "color": [1.4, 3, 6]},
                [do("scale_opacity", curve("snap"))],
            ),
            emitter(
                "light",
                "burst",
                {"count": 1},
                0.9,
                {"kind": "light", "color": [0.35, 0.7, 1], "intensity": curve("lamp"), "radius": 900},
                {"position": [0, 0, 130]},
            ),
        ],
        "materials": {
            "ice": {
                "blend": "solid",
                "two_sided": False,
                "layers": [
                    use("scroll", tile=[0.5, 0.5], speed=[0, 0]),
                    read("smoke", "edge"),
                    use("ramp", gradient={"texture": "ramp_frost"}, intensity=0.75, offset=0.05),
                ],
                "lighting": "lit",
            },
            "mist": smoke_material(curve("wear"), curve("show"), tile=0.5, soft=50),
            "frozen": {
                "blend": "cover",
                "layers": [
                    use("scroll", tile=[1.2, 1.2], speed=[0, 0]),
                    read("smoke", "edge"),
                    use("radial_mask", stretch=[1, 1], power=0.6),
                    use("erosion", threshold=0.18, softness=0.5),
                    use("ramp", gradient={"texture": "ramp_frost"}, intensity=0.3, offset=-0.16),
                    use("opacity", value=curve("frozen")),
                    use("coverage", value=0.8),
                ],
            },
            "ring": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[1, 1], speed=[0, 0]),
                    read("smoke", "noise"),
                    use("mask", map={"texture": "rings", "channel": "mask"}, bend=0.05),
                    use("ramp", gradient={"texture": "ramp_frost"}, intensity=1.2, offset=0.05),
                    use("opacity", value=curve("snap")),
                ],
            },
            "dust": glow(2.2, 5),
            "flash": glow(3, 50),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["mist"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="important",
)
