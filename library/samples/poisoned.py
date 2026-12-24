"""A poisoned creature: dark veins run from the head down under a sick skin, boils swell and burst, it drips and
fumes."""

from library.creature import AMOUNT, GRAVITY, TALL, UP, breath, cover, covered, given_off, state, wrapped
from library.kit import born, chance, cone, curve, do, drop_material, floor, outward, read, smooth, sprite, use

BILE, FUME = [0.1, 0.112, 0.026], [0.15, 0.16, 0.085]

SAMPLE = state(
    "Poisoned",
    ["poison"],
    317,
    ([-150, -160, -80], [140, 160, 380]),
    [
        cover("sick"),
        given_off(
            "boils",
            {"rate": 40},
            chance(0.8, 1.7),
            {"kind": "mesh", "mesh": "ball", "material": "boil"},
            {"scale": chance(0.012, 0.045), "color": [0.23, 0.21, 0.09]},
            [do("scale_size", curve("boil"))],
            space="local",
        ),
        given_off(
            "drips",
            {"rate": 12},
            1.3,
            sprite("drop", facing="velocity", stretch=0.02, sort="none"),
            {
                "velocity": [outward(chance(2, 12))],
                "size": {"width": chance(1, 2.4), "height": chance(1.6, 3.4)},
                "color": BILE,
            },
            [GRAVITY, {**floor(), "die": True}],
        ),
        given_off(
            "spots",
            born("drips", "death", 1),
            2.2,
            {"kind": "decal", "material": "spot", "depth": 10},
            {
                "shape": {"kind": "point"},
                "size": chance(5, 18),
                "rotation": chance(0, 360),
                "color": [0.026, 0.03, 0.008],
            },
            importance="cosmetic",
        ),
        breath(
            "fumes",
            13,
            (36, 84),
            FUME,
            {"opacity": 0.6, "velocity": [outward(chance(4, 20)), cone(UP, 25, chance(18, 52))]},
        ),
    ],
    {
        "boil": smooth([0, 0], [0.75, 1], [0.9, 1.25], [0.94, 0.2], [1, 0]),
        "spot": smooth([0, 0.5], [0.05, 0.24], [0.7, 0.28], [1, 1.1]),
    },
    {
        "sick": covered(
            wrapped(46, 1.7, "veins"),
            use("relief", channels=[0, 0.7, 0.2, 0.1], height=0.5),
            use("spread", amount=AMOUNT, **{"from": TALL, "to": 0}, rough=0.55, wide=0.3),
            use("fester", vein=[0.017, 0.022, 0.009], stain=[0.155, 0.17, 0.062], thin=0.48, least=0.84),
        ),
        "boil": {"blend": "solid", "lighting": "lit", "layers": [use("gloss", least=0.8, most=0.8)]},
        "drop": drop_material(0.85),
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
    },
    group="Poison",
)
