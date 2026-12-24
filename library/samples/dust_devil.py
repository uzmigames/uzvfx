"""A small whirlwind on dry ground: a simulated funnel, dust that climbs around it, straws and a ring at its foot."""

from library.kit import (
    STAY,
    Json,
    Sample,
    book_material,
    chance,
    cone,
    curve,
    do,
    emitter,
    noise,
    smooth,
    sprite,
    use,
)

AXIS = {"module": "vortex", "center": [0, 0, 0], "axis": [0, 0, 1]}


def pull(strength: float, height: float) -> Json:
    return {"module": "attract", "target": [0, 0, height], "strength": strength}


SAMPLE = Sample(
    "Dust devil",
    "Biomes",
    ["wind", "dust", "loop"],
    {
        "duration": 4,
        "loop": True,
        "seed": 73,
        "bounds": {"min": [-1130, -1130, -1130], "max": [1130, 1130, 1130]},
        "curves": {
            "stay": STAY,
            "thin": smooth([0, 0], [0.18, 0.8], [0.6, 0.6], [1, 0]),
            "open": smooth([0, 0.5], [1, 1.7]),
            "whole": smooth([0, 0], [0.1, 1], [0.85, 1], [1, 0]),
        },
        "phases": [{"id": "turn", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "whirl",
                "turn",
                {"rate": 0.5},
                4,
                sprite("whirl", pivot=[0.5, 0.02], sort="none"),
                {"size": {"width": 900, "height": 1000}, "start_frame": chance(0, 16), "color": [0.46, 0.38, 0.28]},
                [do("scale_opacity", curve("stay"))],
                space="local",
                importance="important",
            ),
            emitter(
                "foot",
                "turn",
                {"rate": 13},
                chance(0.9, 1.5),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 90, "inner_radius": 50},
                    "position": [0, 0, 22],
                    "velocity": [cone([0, 0, 1], 60, chance(20, 70))],
                    "size": chance(130, 210),
                    "rotation": chance(-180, 180),
                    "color": [0.46, 0.38, 0.28],
                },
                [{**AXIS, "strength": 420}, pull(330, 20), do("drag", 2), do("scale_size", curve("open"))],
                space="local",
            ),
            emitter(
                "climb",
                "turn",
                {"rate": 14},
                chance(1.4, 2.2),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 55, "inner_radius": 25},
                    "position": [0, 0, 30],
                    "velocity": [cone([0, 0, 1], 12, chance(100, 200))],
                    "size": chance(95, 160),
                    "rotation": chance(-180, 180),
                    "color": [0.46, 0.38, 0.28],
                },
                [
                    {**AXIS, "strength": 480},
                    pull(620, 520),
                    do("drag", 2),
                    do("spin", chance(-90, -30)),
                    do("scale_size", curve("open")),
                ],
                space="local",
            ),
            emitter(
                "straws",
                "turn",
                {"rate": 40},
                chance(1.2, 2.2),
                sprite("straw", facing="velocity", stretch=0.012, sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 120, "inner_radius": 40},
                    "position": [0, 0, 20],
                    "velocity": [cone([0, 0, 1], 16, chance(140, 330))],
                    "size": {"width": chance(1.4, 2.6), "height": chance(4, 11)},
                    "color": [0.3, 0.23, 0.12],
                },
                [
                    {**AXIS, "strength": 760},
                    pull(800, 460),
                    noise(200, 0.01),
                    do("drag", 2),
                    do("scale_opacity", curve("whole")),
                ],
                space="local",
            ),
        ],
        "materials": {
            "dust": book_material("puff", curve("thin"), pace=0.7, soft=40),
            "straw": {"blend": "alpha", "lighting": "lit", "layers": [use("radial_mask", stretch=[1, 1], power=0.25)]},
            "whirl": book_material("whirl", 1.3, mirror=0, soft=50),
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["straws"]}, "medium": {"spawn_scale": 0.8}},
    },
)
