"""A quiet blessing around a character: a ring on the floor, a low curtain of light, motes that climb and a band."""

import math

from library.kit import Sample, chance, cone, curve, do, emitter, glow, linear, noise, read, smooth, sprite, use

# Twice around while the band climbs.
TURN = [[i / 30, 78 * math.cos(i * math.tau / 15), 78 * math.sin(i * math.tau / 15), 12 + 5 * i] for i in range(31)]

SAMPLE = Sample(
    "Healing aura",
    "Spells",
    ["heal", "holy", "loop"],
    {
        "duration": 3,
        "loop": True,
        "seed": 89,
        "bounds": {"min": [-270, -270, -190], "max": [270, 270, 240]},
        "curves": {
            "helix": linear(*([round(value, 3) for value in key] for key in TURN)),
            "show": smooth([0, 0], [0.2, 1], [0.7, 0.8], [1, 0]),
            "ring_show": smooth([0, 0], [0.3, 0.8], [0.7, 0.8], [1, 0]),
            "open": smooth([0, 0.7], [1, 1.08]),
            "thin": smooth([0, 1], [1, 0.15]),
            "lamp": smooth([0, 0.55], [0.5, 0.8], [1, 0.55]),
        },
        "phases": [{"id": "bless", "kind": "sustain", "start": 0, "duration": 3}],
        "emitters": [
            emitter(
                "floor",
                "bless",
                {"rate": 1.4},
                2.1,
                sprite("floor", facing="ground", sort="none"),
                {"position": [0, 0, 2], "size": 300, "rotation": chance(-180, 180)},
                [do("spin", 24), do("scale_size", curve("open"))],
                space="local",
            ),
            emitter(
                "curtain",
                "bless",
                {"rate": 1.6},
                1.9,
                {"kind": "mesh", "mesh": "wall", "material": "curtain"},
                {"scale": chance(0.95, 1.2), "orientation": [0, 0, 30], "color": [1, 0.92, 0.7]},
                [do("spin", 30), do("scale_opacity", curve("show"))],
                space="local",
            ),
            emitter(
                "band",
                "bless",
                {"rate": 40},
                0.75,
                {"kind": "ribbon", "material": "band"},
                {"position": curve("helix"), "size": 24},
                [do("scale_size", curve("thin"))],
                space="local",
            ),
            emitter(
                "motes",
                "bless",
                {"rate": 20},
                chance(1.2, 2.2),
                sprite("mote", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 105, "inner_radius": 30},
                    "position": [0, 0, 8],
                    "velocity": [cone([0, 0, 1], 6, chance(45, 110))],
                    "size": chance(5, 13),
                    "color": [3.4, 2.7, 1.1],
                },
                [noise(46, 0.014), do("drag", 0.4), do("scale_opacity", curve("show"))],
                space="local",
            ),
            emitter(
                "light",
                "bless",
                {"count": 1},
                3,
                {"kind": "light", "color": [1, 0.78, 0.38], "intensity": curve("lamp"), "radius": 330},
                {"position": [0, 0, 70]},
                space="local",
            ),
        ],
        "materials": {
            "floor": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[1.4, 1.4], speed=[0.02, 0.03]),
                    read("smoke", "noise_fine"),
                    use("mask", map={"texture": "rings", "channel": "edge"}, bend=0.02),
                    use("ramp", gradient={"texture": "ramp_holy"}, intensity=0.8, offset=-0.1),
                    use("opacity", value=curve("ring_show")),
                ],
            },
            "curtain": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[4, 0.5], speed=[0.03, -0.22]),
                    read("flame", "noise_fine"),
                    use("radial_mask", stretch=[0, 1], power=1.4),
                    use("ramp", gradient={"texture": "ramp_holy"}, intensity=0.35, offset=-0.12),
                    use("soft_depth", distance=10),
                ],
            },
            "band": {
                "blend": "additive",
                "layers": [
                    use("radial_mask", stretch=[0.15, 1], power=2.6),
                    use("ramp", gradient={"texture": "ramp_holy"}, intensity=0.9, offset=-0.2),
                ],
            },
            "mote": glow(2.6, 8),
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["curtain"]}, "medium": {"spawn_scale": 0.8}},
    },
)
