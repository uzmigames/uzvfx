"""A quiet blessing around a character: the light of a candle, warm dust that climbs in it, a breath of haze that turns
around the feet, and a thin smouldering rim that says how far it reaches."""

from library.kit import (
    Sample,
    book_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    noise,
    outward,
    smooth,
    sprite,
    warning_material,
)

UP = [0, 0, 1]
CANDLE = [1, 0.62, 0.3]

SAMPLE = Sample(
    "Healing aura",
    "Spells",
    ["heal", "light", "loop"],
    {
        "duration": 4,
        "loop": True,
        "seed": 89,
        "bounds": {"min": [-290, -340, -130], "max": [290, 290, 240]},
        "curves": {
            "show": smooth([0, 0], [0.2, 1], [0.7, 0.8], [1, 0]),
            "rim": smooth([0, 0], [0.3, 0.8], [0.7, 0.8], [1, 0]),
            "haze": smooth([0, 0], [0.3, 0.3], [0.6, 0.24], [1, 0]),
            "open": smooth([0, 0.75], [1, 1.25]),
            "flicker": smooth(
                [0, 1.5], [0.12, 1.8], [0.2, 1.45], [0.37, 1.9], [0.5, 1.55], [0.62, 1.75], [0.8, 1.4], [1, 1.5]
            ),
        },
        "phases": [{"id": "bless", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "rim",
                "bless",
                {"rate": 1},
                2.6,
                sprite("rim", facing="ground", sort="none"),
                {"position": [0, 0, 2], "size": 330, "rotation": chance(-180, 180)},
                [do("spin", 6)],
                space="local",
                importance="important",
            ),
            emitter(
                "haze",
                "bless",
                {"rate": 6},
                chance(2, 3.2),
                sprite("haze"),
                {
                    "shape": {"kind": "disc", "radius": 130, "inner_radius": 70},
                    "position": [0, 0, 26],
                    "velocity": [outward(chance(-14, 10)), cone(UP, 30, chance(6, 26))],
                    "size": chance(120, 190),
                    "rotation": chance(-180, 180),
                    "color": [0.5, 0.44, 0.37],
                },
                [
                    {"module": "vortex", "center": [0, 0, 0], "axis": UP, "strength": 42},
                    do("drag", 0.6),
                    do("scale_size", curve("open")),
                ],
                space="local",
            ),
            emitter(
                "dust",
                "bless",
                {"rate": 26},
                chance(1.6, 3),
                sprite("mote", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 140, "inner_radius": 10},
                    "position": [0, 0, 8],
                    "velocity": [cone(UP, 8, chance(35, 95))],
                    "size": chance(1.6, 3.6),
                    "color": [3.6, 2, 0.75],
                },
                [
                    {"module": "vortex", "center": [0, 0, 0], "axis": UP, "strength": 60},
                    noise(60, 0.014),
                    do("drag", 0.5),
                    do("scale_opacity", curve("show")),
                ],
                space="local",
                importance="important",
            ),
            emitter(
                "light",
                "bless",
                {"count": 1},
                4,
                {"kind": "light", "color": CANDLE, "intensity": curve("flicker"), "radius": 400},
                {"position": [40, 30, 130]},
                space="local",
            ),
        ],
        "materials": {
            "rim": warning_material("ramp_burn", curve("rim"), 0.13),
            "haze": book_material("puff", curve("haze"), pace=0.8, soft=40),
            "mote": glow(1.6, 5),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["haze"]}, "medium": {"spawn_scale": 0.8}},
    },
    group="Light",
)
