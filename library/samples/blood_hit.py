"""A blow that lands, forward: a sheet of blood that tears into drops, a short mist, spots where the drops fall, and a
wet patch that dries. It is dark: blood by torchlight is nearly black, and red only where it is thin."""

from library.kit import (
    Sample,
    book_material,
    born,
    chance,
    cone,
    curve,
    do,
    drop_material,
    emitter,
    floor,
    liquid_material,
    read,
    smooth,
    sprite,
    use,
)

GRAVITY = do("acceleration", [0, 0, -980])
WOUND = [0, 0, 118]
AWAY = [1, 0, 0.42]
BLOOD, THIN = [0.15, 0.0065, 0.0055], [0.13, 0.009, 0.007]

SAMPLE = Sample(
    "Blood hit",
    "Attacks",
    ["blood", "impact", "melee"],
    {
        "duration": 3.4,
        "loop": False,
        "seed": 433,
        "bounds": {"min": [-170, -310, -100], "max": [580, 210, 460]},
        "curves": {
            "torn": smooth([0, 0.02], [0.3, 0.06], [0.7, 0.12], [1, 0.34]),
            "mist": smooth([0, 0.7], [0.25, 0.4], [1, 0]),
            "open": smooth([0, 0.5], [0.3, 1], [1, 1.4]),
            "wet": smooth([0, 0.9], [0.05, 0.42], [0.2, 0.26], [0.75, 0.3], [1, 1.1]),
            "spot": smooth([0, 0.5], [0.03, 0.22], [0.75, 0.26], [1, 1.1]),
            "whole": smooth([0, 1], [0.7, 1], [1, 0.3]),
        },
        "phases": [{"id": "hit", "kind": "impact", "start": 0, "duration": 0.6}],
        "emitters": [
            emitter(
                "sheet",
                "hit",
                {"count": 3},
                chance(0.3, 0.42),
                sprite("sheet", facing="velocity", pivot=[0.5, 0.03]),
                {
                    "position": WOUND,
                    "velocity": [cone(AWAY, 24, chance(160, 420))],
                    "size": chance(180, 320),
                    "color": BLOOD,
                },
                [do("drag", 1.5), do("acceleration", [0, 0, -300])],
                importance="important",
            ),
            emitter(
                "back",
                "hit",
                {"count": 1},
                0.34,
                sprite("sheet", facing="velocity", pivot=[0.5, 0.03]),
                {"position": WOUND, "velocity": [cone([-1, 0, 0.7], 20, 30)], "size": 120, "color": BLOOD},
            ),
            emitter(
                "mist",
                "hit",
                {"count": 4},
                chance(0.35, 0.6),
                sprite("mist"),
                {
                    "position": WOUND,
                    "velocity": [cone(AWAY, 24, chance(60, 320))],
                    "size": chance(46, 95),
                    "rotation": chance(-180, 180),
                    "color": THIN,
                },
                [do("drag", 5), do("scale_size", curve("open"))],
            ),
            emitter(
                "drops",
                "hit",
                {"count": chance(62, 78)},
                1.4,
                sprite("drop", facing="velocity", stretch=0.022, sort="none"),
                {
                    "position": WOUND,
                    "velocity": [cone(AWAY, 30, chance(100, 560)), cone([0, 0, 1], 60, chance(0, 90))],
                    "size": {"width": chance(1, 3.6), "height": chance(2, 5)},
                    "color": [0.24, 0.012, 0.01],
                },
                [GRAVITY, do("drag", 0.4), do("scale_size", curve("whole")), {**floor(), "die": True}],
                importance="important",
            ),
            emitter(
                "spots",
                "hit",
                born("drops", "death", 1),
                2.2,
                {"kind": "decal", "material": "spot", "depth": 12},
                {"size": chance(6, 34), "rotation": chance(0, 360), "color": [0.05, 0.0024, 0.002]},
            ),
            emitter(
                "patch",
                "hit",
                {"count": 2, "delay": 0.34},
                chance(2.7, 3),
                sprite("patch", facing="ground", sort="none"),
                {
                    "shape": {"kind": "disc", "radius": 42},
                    "position": [150, 0, 2],
                    "size": chance(120, 190),
                    "rotation": chance(0, 360),
                    "color": [0.05, 0.0024, 0.002],
                },
                importance="important",
            ),
        ],
        "materials": {
            "sheet": liquid_material("spurt", curve("torn"), pace=0.75),
            "mist": book_material("puff", curve("mist"), pace=0.62, soft=20),
            "drop": drop_material(0.92),
            "spot": {
                "blend": "alpha",
                "lighting": "lit",
                "layers": [
                    use("scroll", tile=[0.7, 0.7], speed=[0, 0]),
                    read("smoke", "noise_fine"),
                    use("radial_mask", stretch=[1, 1], power=0.6),
                    use("erosion", threshold=curve("spot"), softness=0.12),
                    use("opacity", value=0.9),
                ],
            },
            "patch": {
                "blend": "cover",
                "lighting": "lit",
                "layers": [
                    use("scroll", tile=[0.9, 0.9], speed=[0, 0]),
                    read("smoke", "noise"),
                    use(
                        "waves",
                        map={"texture": "smoke", "channel": "noise"},
                        tile=[1.4, 1.4],
                        speed=[0, 0],
                        strength=0.03,
                    ),
                    use("gloss", least=0.8, most=0.86),
                    use("radial_mask", stretch=[1, 1], power=0.8),
                    use("erosion", threshold=curve("wet"), softness=0.07),
                    use("coverage", value=0.93),
                ],
            },
        },
        "tiers": {"low": {"spawn_scale": 0.6, "disable": ["mist", "back"]}, "medium": {"spawn_scale": 0.8}},
    },
    importance="important",
)
