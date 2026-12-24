"""Lightning that is held out of the hand for as long as one likes: a few thick strokes that look for the target, hair
around them, and a floor that burns wherever they touch it."""

from library.kit import bolt_material, chance, cone, curve, do, emitter, glow, outward, sprite
from library.lightning import CORE, HALO, PALE, burn, burst, crawl, puffs, sparks, spell

HAND, WAY = [-430, 0, 134], [1, 0, -0.13]
FIELD = {"kind": "box", "size": [520, 420, 0]}

SAMPLE = spell(
    "Storm grasp",
    ["channel", "cone", "loop"],
    2.4,
    263,
    ([-690, -420, -300], [620, 380, 490]),
    [{"id": "held", "kind": "sustain", "start": 0, "duration": 2.4}],
    [
        emitter(
            "forks",
            "held",
            {"rate": 17},
            chance(0.1, 0.24),
            sprite("fork", facing="velocity", pivot=[0.5, 0], sort="none"),
            {
                "position": HAND,
                "velocity": [cone(WAY, 11, 1)],
                "size": {"width": chance(170, 330), "height": chance(620, 780)},
            },
            importance="gameplay",
        ),
        burst("hair", "held", {"rate": 44}, (170, 430), WAY, 27, {"position": HAND}),
        crawl(
            "around_hand",
            "held",
            {"rate": 26},
            {"kind": "sphere", "radius": 22},
            (50, 130),
            chance(0.05, 0.13),
            {"position": HAND, "velocity": [outward(1)], "facing": "velocity"},
        ),
        # Each light is short, so that it flickers without a pattern.
        emitter(
            "fist",
            "held",
            {"rate": 14},
            chance(0.08, 0.22),
            [
                sprite("flash", sort="none"),
                {"kind": "light", "color": PALE, "intensity": curve("flicker"), "radius": 900},
            ],
            {"position": HAND, "size": chance(90, 150), "color": [1.1, 1.14, 1.26]},
            [do("scale_opacity", curve("cling"))],
            importance="important",
        ),
        emitter(
            "far_light",
            "held",
            {"rate": 9},
            chance(0.08, 0.2),
            {"kind": "light", "color": PALE, "intensity": curve("flicker"), "radius": 1000},
            {"shape": FIELD, "position": [160, 0, 90]},
            importance="important",
        ),
        burn("touched", "held", {"rate": 5}, chance(170, 330), 1.7, {"shape": FIELD, "position": [160, 0, 3]}),
        crawl(
            "crawling",
            "held",
            {"rate": 26},
            FIELD,
            (70, 190),
            chance(0.05, 0.15),
            {"position": [120, 0, 5], "rotation": chance(0, 360)},
        ),
        sparks("metal", "held", {"rate": 44}, (150, 620), 66, {"shape": FIELD, "position": [160, 0, 6]}),
        puffs(
            "haze",
            "held",
            {"rate": 7},
            (90, 170),
            (0, 0),
            {
                "shape": FIELD,
                "position": [180, 0, 30],
                "velocity": [cone([0.6, 0, 1], 24, chance(50, 150))],
                "opacity": 0.5,
            },
        ),
    ],
    curves={"flicker": {"interpolation": "linear", "keys": [[0, 4], [0.15, 30], [0.5, 12], [1, 0]]}},
    materials={"fork": bolt_material(CORE, HALO, curve("cling"), rate=0), "flash": glow(3, 60)},
    loop=True,
)
