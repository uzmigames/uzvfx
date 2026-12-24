"""A creature on fire: the skin chars from the feet up with a glowing front, flames cling to it, and soot rises."""

from library.creature import TALL, UP, breath, charred, cover, given_off, state
from library.kit import book_material, chance, cone, curve, do, noise, outward, smooth, sprite

SOOT, SPARK = [0.045, 0.04, 0.037], [30, 10, 2]

SAMPLE = state(
    "Burning",
    ["fire"],
    311,
    ([-270, -270, -150], [260, 270, 570]),
    [
        cover("char", [0.011, 0.0095, 0.0085]),
        given_off(
            "flames",
            {"rate": 46},
            chance(0.45, 0.85),
            sprite("flame", pivot=[0.5, 0.2]),
            {
                "velocity": [outward(chance(2, 14)), cone(UP, 12, chance(20, 70))],
                "size": chance(55, 125),
                "start_frame": chance(0, 40),
                "color": SOOT,
            },
        ),
        given_off(
            "tongues",
            {"rate": 11},
            chance(0.6, 1),
            sprite("flame", pivot=[0.5, 0.2]),
            {
                "shape": {"kind": "disc", "radius": 20},
                "position": [-3, 0, 140],
                "velocity": [cone(UP, 10, chance(30, 80))],
                "size": chance(150, 250),
                "start_frame": chance(0, 40),
                "color": SOOT,
            },
        ),
        given_off(
            "embers",
            {"rate": 22},
            chance(0.7, 1.6),
            sprite("spark", facing="velocity", stretch=0.03, sort="none"),
            {
                "velocity": [outward(chance(10, 60)), cone(UP, 30, chance(60, 190))],
                "size": chance(1, 2.4),
                "color": SPARK,
            },
            [noise(330, 0.012), do("drag", 0.8), do("scale_color", curve("cooling"))],
            "cosmetic",
        ),
        breath(
            "soot",
            7,
            (60, 110),
            SOOT,
            {
                "shape": {"kind": "disc", "radius": 24},
                "position": [0, 0, TALL],
                "velocity": [cone([0.15, 0, 1], 12, chance(80, 150))],
            },
        ),
        given_off(
            "light",
            {"rate": 8},
            chance(0.2, 0.36),
            {"kind": "light", "color": [1, 0.42, 0.14], "intensity": curve("lamp"), "radius": 520},
            {"shape": {"kind": "disc", "radius": 45}, "position": [0, 0, 120]},
        ),
    ],
    {
        "burning": smooth([0, 0], [0.15, 1], [0.6, 0.8], [1, 0]),
        "dying": smooth([0, 0], [0.5, 0.12], [1, 0.95]),
        "lamp": smooth([0, 0], [0.3, 3.4], [1, 0]),
    },
    {
        "char": charred(),
        "flame": book_material("lick", curve("burning"), fire=16, cooled=curve("dying"), soft=10),
    },
    group="Fire",
)
