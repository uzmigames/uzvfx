"""A bolt that flies ten metres, leaves light and motes behind it and bursts where it ends."""

from library.kit import Sample, born, chance, cone, curve, do, emitter, glow, noise, outward, read, smooth, sprite, use

FORWARD = [1, 0, 0]

SAMPLE = Sample(
    "Arcane bolt",
    "Spells",
    ["arcane", "projectile", "impact"],
    {
        "duration": 1.2,
        "loop": False,
        "seed": 101,
        "bounds": {"min": [-570, -280, -160], "max": [830, 280, 400]},
        "curves": {
            "fade": smooth([0, 1], [0.35, 0.7], [1, 0]),
            "thin": smooth([0, 1], [0.4, 0.55], [1, 0.05]),
            "grow": smooth([0, 0.25], [0.35, 0.85], [1, 1]),
            "wear": smooth([0, 0.1], [1, 0.9]),
            "lamp": smooth([0, 3], [0.5, 3.6], [1, 3]),
            "blink": smooth([0, 10], [0.3, 4.5], [1, 0]),
        },
        "phases": [{"id": "flight", "kind": "travel", "start": 0, "duration": 1.2}],
        "emitters": [
            emitter(
                "wake",
                "flight",
                born("bolt", "path", 75, 0.05),
                chance(0.22, 0.4),
                sprite("veil", sort="none"),
                {
                    "shape": {"kind": "sphere", "radius": 6},
                    "size": chance(42, 70),
                    "rotation": chance(-180, 180),
                    "color": [0.5, 0.2, 1.3],
                },
                [do("scale_size", curve("thin"))],
            ),
            emitter(
                "motes",
                "flight",
                born("bolt", "path", 110, 0.12),
                chance(0.35, 0.8),
                sprite("spark", facing="velocity", stretch=0.012, sort="none"),
                {
                    "shape": {"kind": "sphere", "radius": 14},
                    "velocity": [outward(chance(10, 90))],
                    "size": chance(2.5, 5),
                    "color": [6, 2.4, 14],
                },
                [noise(420, 0.02), do("drag", 2.2), do("scale_opacity", curve("fade"))],
            ),
            emitter(
                "bolt",
                "flight",
                {"count": 1},
                0.75,
                [
                    sprite("core", facing="velocity", stretch=0.045, sort="none"),
                    {"kind": "light", "color": [0.55, 0.3, 1], "intensity": curve("lamp"), "radius": 520},
                ],
                {"position": [-450, 0, 110], "velocity": [cone(FORWARD, 0, 1250)], "size": 34, "color": [7, 3.4, 15]},
                importance="gameplay",
            ),
            emitter(
                "ring",
                "flight",
                born("bolt", "death", 1),
                0.32,
                sprite("ring", sort="none"),
                {"size": 330, "color": [2.4, 1, 5.5]},
                [do("scale_size", curve("grow"))],
                importance="important",
            ),
            emitter(
                "shards",
                "flight",
                born("bolt", "death", 34, 0.12),
                chance(0.25, 0.6),
                sprite("spark", facing="velocity", stretch=0.035, sort="none"),
                {"velocity": [outward(chance(260, 900))], "size": chance(3, 6), "color": [8, 3.4, 17]},
                [do("acceleration", [0, 0, -500]), do("drag", 3), do("scale_opacity", curve("fade"))],
            ),
            emitter(
                "puff",
                "flight",
                born("bolt", "death", 9, 0.04),
                chance(0.35, 0.6),
                sprite("veil", sort="none"),
                {
                    "velocity": [outward(chance(90, 260))],
                    "size": chance(110, 190),
                    "rotation": chance(-180, 180),
                    "color": [0.4, 0.16, 1.1],
                },
                [do("drag", 3), do("scale_size", curve("grow"))],
            ),
            emitter(
                "flash",
                "flight",
                born("bolt", "death", 1),
                0.14,
                [
                    sprite("flash", sort="none"),
                    {"kind": "light", "color": [0.55, 0.3, 1], "intensity": curve("blink"), "radius": 900},
                ],
                {"size": 300, "color": [0.75, 0.42, 1.5]},
                [do("scale_opacity", curve("fade"))],
                importance="important",
            ),
        ],
        "materials": {
            "core": glow(1.3, 6),
            "spark": glow(1.4, 5),
            "flash": glow(4, 9),
            "ring": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[0.8, 0.8], speed=[0, 0]),
                    read("smoke", "noise"),
                    use("mask", map={"texture": "rings", "channel": "edge"}, bend=0.05),
                    use("opacity", value=curve("fade")),
                ],
            },
            "veil": {
                "blend": "additive",
                "layers": [
                    use("scroll", tile=[0.5, 0.5], speed=[0.06, 0.1]),
                    read("smoke", "noise"),
                    use("radial_mask", stretch=[1, 1], power=0.9),
                    use("erosion", threshold=curve("wear"), softness=0.5),
                    use("opacity", value=curve("fade")),
                    use("soft_depth", distance=14),
                ],
            },
        },
        "tiers": {"low": {"spawn_scale": 0.5, "disable": ["puff"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="gameplay",
)
