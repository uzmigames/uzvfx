"""Fireflies over grass: a few points that wander and blink, each with a halo, and some that light the floor."""

from library.kit import Json, Sample, chance, cone, curve, do, emitter, glow, noise, smooth, sprite

BLINK: list[list[float]] = [
    [0, 0],
    [0.1, 1],
    [0.22, 0.1],
    [0.36, 0.9],
    [0.5, 0.05],
    [0.66, 1],
    [0.8, 0.2],
    [0.9, 0.8],
    [1, 0],
]
WANDER = [noise(110, 0.012, [6, 4, 9]), do("drag", 0.9), do("limit_speed", 62)]


def flies(name: str, rate: float, render: list[Json]) -> Json:
    return emitter(
        name,
        "night",
        {"rate": rate},
        chance(4, 6.5),
        render,
        {
            "shape": {"kind": "box", "size": [620, 620, 130]},
            "position": [0, 0, 95],
            "velocity": [cone([0, 0, 1], 90, chance(10, 45))],
            "size": chance(9, 15),
            "color": [2.6, 2.7, 0.8],
        },
        [*WANDER, do("scale_opacity", curve("blink"))],
    )


SAMPLE = Sample(
    "Fireflies",
    "Biomes",
    ["life", "night", "loop"],
    {
        "duration": 6,
        "loop": True,
        "seed": 71,
        "bounds": {"min": [-620, -560, -290], "max": [550, 510, 440]},
        "curves": {
            "blink": smooth(*BLINK),
            "lamp": smooth(*([at, value * 0.045] for at, value in BLINK)),
        },
        "phases": [{"id": "night", "kind": "sustain", "start": 0, "duration": 6}],
        "emitters": [
            flies("points", 3.4, [sprite("point", sort="none")]),
            flies(
                "lamps",
                0.9,
                [
                    sprite("point", sort="none"),
                    {"kind": "light", "color": [0.95, 1, 0.5], "intensity": curve("lamp"), "radius": 170},
                ],
            ),
            emitter(
                "pollen",
                "night",
                {"rate": 9},
                chance(4, 6),
                sprite("point", sort="none"),
                {
                    "shape": {"kind": "box", "size": [700, 700, 220]},
                    "position": [0, 0, 130],
                    "velocity": [cone([1, 0.4, 0.2], 30, chance(6, 18))],
                    "size": chance(5, 9),
                    "color": [0.3, 0.3, 0.24],
                    "opacity": chance(0.2, 0.6),
                },
                [noise(20, 0.01), do("scale_opacity", curve("blink"))],
            ),
        ],
        "materials": {"point": glow(5, 8)},
        "tiers": {"low": {"disable": ["pollen", "lamps"]}},
    },
)
