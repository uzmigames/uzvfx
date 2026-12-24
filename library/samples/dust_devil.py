"""A small whirlwind on dry ground: a turning funnel, dust that climbs around it, straws and a ring at its foot."""

from library.kit import (
    STAY,
    Json,
    Sample,
    chance,
    cone,
    curve,
    do,
    emitter,
    noise,
    read,
    smoke_material,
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
        "bounds": {"min": [-770, -770, -770], "max": [770, 770, 800]},
        "curves": {
            "stay": STAY,
            "show": smooth([0, 0], [0.18, 0.85], [0.65, 0.65], [1, 0]),
            "wear": smooth([0, 0.3], [1, 0.75]),
            "open": smooth([0, 0.5], [1, 1.7]),
            "whole": smooth([0, 0], [0.1, 1], [0.85, 1], [1, 0]),
        },
        "phases": [{"id": "turn", "kind": "sustain", "start": 0, "duration": 4}],
        "emitters": [
            emitter(
                "funnel",
                "turn",
                {"rate": 0.5},
                4,
                {"kind": "mesh", "mesh": "funnel", "material": "funnel"},
                {"scale": chance(5.2, 6.4), "orientation": [0, 0, 40], "color": [0.42, 0.34, 0.25]},
                [do("spin", chance(-420, -300)), do("scale_opacity", curve("stay"))],
                space="local",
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
                    "size": {"width": chance(110, 170), "height": chance(70, 110)},
                    "color": [0.34, 0.27, 0.19],
                },
                [{**AXIS, "strength": 420}, pull(330, 20), do("drag", 2), do("scale_size", curve("open"))],
                space="local",
            ),
            emitter(
                "climb",
                "turn",
                {"rate": 46},
                chance(1.4, 2.2),
                sprite("dust"),
                {
                    "shape": {"kind": "disc", "radius": 55, "inner_radius": 25},
                    "position": [0, 0, 30],
                    "velocity": [cone([0, 0, 1], 12, chance(100, 200))],
                    "size": chance(70, 120),
                    "rotation": chance(-180, 180),
                    "color": [0.38, 0.3, 0.215],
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
            "dust": smoke_material(curve("wear"), curve("show"), tile=0.5, softness=0.55, soft=40),
            "straw": {"blend": "alpha", "lighting": "lit", "layers": [use("radial_mask", stretch=[1, 1], power=0.25)]},
            "funnel": {
                "blend": "alpha",
                "lighting": "lit",
                "layers": [
                    use("scroll", tile=[3, 1.1], speed=[0.1, 0.5]),
                    read("smoke", "edge"),
                    use("fresnel", power=0.7, least=0.55),
                    use("radial_mask", stretch=[0, 1], power=0.5),
                    use("erosion", threshold=0.3, softness=0.5),
                    use("opacity", value=0.8),
                    use("soft_depth", distance=40),
                ],
            },
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["straws"]}, "medium": {"spawn_scale": 0.8}},
    },
)
