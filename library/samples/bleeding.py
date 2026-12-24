"""A creature that bleeds: three wounds soak the skin, the blood runs down in strands, spurts with the heart, drips, and
a pool grows below."""

from library.creature import AMOUNT, GRAVITY, cover, covered, given_off, state, wrapped
from library.kit import born, chance, cone, curve, do, drop_material, floor, liquid_material, read, smooth, sprite, use

BLOOD, DRIED = [0.105, 0.0042, 0.0034], [0.055, 0.0026, 0.0022]
CHEST, BELLY, THIGH = [8.8, 8, 142], [4.7, -7, 118], [6, 14, 76]
POINT = {"kind": "point"}

SAMPLE = state(
    "Bleeding",
    ["blood"],
    331,
    ([-90, -100, -20], [110, 100, 200]),
    [
        cover("blood", BLOOD),
        given_off(
            "spurts",
            {"rate": 1.25},
            chance(0.34, 0.46),
            sprite("spurt", facing="velocity", pivot=[0.5, 0.03]),
            {
                "shape": POINT,
                "position": CHEST,
                "velocity": [cone([1, 0.35, 0.25], 14, 60)],
                "size": chance(34, 58),
                "color": BLOOD,
            },
            [do("acceleration", [0, 0, -260])],
        ),
        given_off(
            "drips",
            {"rate": 26},
            1.3,
            sprite("drop", facing="velocity", stretch=0.02, sort="none"),
            {
                "shape": {"kind": "box", "size": [6, 34, 66]},
                "position": [6, 2, 82],
                "velocity": [cone([1, 0, 0], 60, chance(4, 26))],
                "size": {"width": chance(0.9, 2.4), "height": chance(1.6, 3.6)},
                "color": [0.14, 0.006, 0.005],
            },
            [GRAVITY, {**floor(), "die": True}],
        ),
        given_off(
            "spots",
            born("drips", "death", 1),
            2.6,
            {"kind": "decal", "material": "spot", "depth": 10},
            {"shape": POINT, "size": chance(5, 20), "rotation": chance(0, 360), "color": DRIED},
            importance="cosmetic",
        ),
        given_off(
            "pool",
            {"rate": 0.5},
            4,
            sprite("pool", facing="ground", sort="none"),
            {"shape": POINT, "position": [6, 2, 1], "size": 128, "rotation": chance(0, 360), "color": DRIED},
        ),
    ],
    {
        "torn": smooth([0, 0.02], [0.3, 0.06], [0.7, 0.12], [1, 0.34]),
        "spot": smooth([0, 0.5], [0.05, 0.24], [0.7, 0.28], [1, 1.1]),
        "filled": smooth([0, 0.9], [0.45, 0.32], [0.55, 0.32], [1, 1.1]),
    },
    {
        "blood": covered(
            wrapped(15, 16),
            use("gloss", least=0.88, most=0.88),
            use("bleed", first=[*CHEST, 7], second=[*BELLY, 5.5], third=[*THIGH, 6], amount=AMOUNT, reach=74),
        ),
        "spurt": liquid_material("spurt", curve("torn"), pace=0.75),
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
        "pool": {
            "blend": "cover",
            "lighting": "lit",
            "layers": [
                use("scroll", tile=[0.8, 0.8], speed=[0, 0]),
                read("smoke", "noise"),
                use("gloss", least=0.8, most=0.8),
                use("radial_mask", stretch=[1, 1], power=0.7),
                use("erosion", threshold=curve("filled"), softness=0.08),
            ],
        },
    },
    category="Attacks",
)
