"""Ash after a fire: grey flakes that rock in the air, a few that still glow, and a thin dirty haze."""

from library.kit import (
    Sample,
    chance,
    cone,
    curve,
    do,
    emitter,
    floor,
    glow,
    noise,
    read,
    smoke_material,
    smooth,
    sprite,
    use,
)

BOX = {"kind": "box", "size": [900, 900, 700]}

SAMPLE = Sample(
    "Falling ash",
    "Biomes",
    ["ash", "fire", "loop"],
    {
        "duration": 6,
        "loop": True,
        "seed": 43,
        "bounds": {"min": [-1000, -1000, -500], "max": [1000, 1000, 1200]},
        "curves": {
            "show": smooth([0, 0], [0.12, 1], [0.85, 1], [1, 0]),
            "haze": smooth([0, 0], [0.35, 0.15], [0.7, 0.15], [1, 0]),
            "die": smooth([0, 1, 1, 1], [0.45, 1, 0.5, 0.25], [0.8, 0.35, 0.06, 0.02], [1, 0.05, 0.01, 0.01]),
            "pulse": smooth([0, 0.6], [0.2, 1], [0.35, 0.5], [0.5, 0.95], [0.7, 0.4], [1, 0]),
        },
        "phases": [{"id": "fall", "kind": "sustain", "start": 0, "duration": 6}],
        "emitters": [
            emitter(
                "haze",
                "fall",
                {"rate": 2.5},
                chance(5, 7),
                sprite("haze"),
                {
                    "shape": {"kind": "box", "size": [700, 700, 160]},
                    "position": [0, 0, 130],
                    "velocity": [cone([1, 0.3, 0], 15, chance(10, 26))],
                    "size": chance(460, 680),
                    "rotation": chance(-180, 180),
                    "color": [0.24, 0.2, 0.18],
                },
            ),
            emitter(
                "flakes",
                "fall",
                {"rate": 120},
                chance(5, 7),
                sprite("flake", sort="none"),
                {
                    "shape": BOX,
                    "position": [0, 0, 440],
                    "velocity": [cone([0.25, 0.1, -1], 22, chance(38, 80))],
                    "size": {"width": chance(4, 11), "height": chance(3, 7)},
                    "rotation": chance(-180, 180),
                    "color": [0.23, 0.21, 0.2],
                },
                [
                    noise(70, 0.008, [10, 0, 20]),
                    do("limit_speed", 105),
                    do("spin", chance(-140, 140)),
                    do("scale_opacity", curve("show")),
                    floor(0, 4),
                ],
            ),
            emitter(
                "glowing",
                "fall",
                {"rate": 16},
                chance(3.5, 6),
                sprite("ember", sort="none"),
                {
                    "shape": BOX,
                    "position": [0, 0, 400],
                    "velocity": [cone([0.25, 0.1, -1], 40, chance(20, 70))],
                    "size": chance(2, 4.2),
                    "color": [11, 3.4, 0.7],
                },
                [
                    noise(120, 0.01, [10, 0, 30]),
                    do("limit_speed", 120),
                    do("scale_color", curve("die")),
                    do("scale_opacity", curve("pulse")),
                ],
            ),
        ],
        "materials": {
            "flake": {
                "blend": "alpha",
                "lighting": "lit",
                "layers": [
                    use("scroll", tile=[0.12, 0.12], speed=[0, 0]),
                    read("smoke", "height"),
                    use("radial_mask", stretch=[1, 1], power=0.35),
                    use("erosion", threshold=0.5, softness=0.12),
                ],
            },
            "ember": glow(1.2, 3),
            "haze": smoke_material(0.25, curve("haze"), tile=0.4, softness=0.8, soft=120),
        },
        "tiers": {"low": {"spawn_scale": 0.4, "disable": ["haze"]}, "medium": {"spawn_scale": 0.7}},
    },
)
