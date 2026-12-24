"""What still runs through somebody after a stroke: it crawls over the body, leaps to the floor, and smokes."""

from library.kit import bolt_material, chance, cone, curve, emitter, outward, sprite
from library.lightning import PALE, UP, burn, crawl, puffs, sparks, spell

BODY = {"kind": "cylinder", "radius": 27, "height": 140}

SAMPLE = spell(
    "Electrocuted",
    ["status", "loop"],
    2,
    271,
    ([-130, -120, -80], [140, 160, 290]),
    [{"id": "held", "kind": "sustain", "start": 0, "duration": 2}],
    [
        crawl(
            "over_body",
            "held",
            {"rate": 24},
            BODY,
            (45, 120),
            chance(0.06, 0.18),
            {"position": [0, 0, 96], "velocity": [outward(0.25), cone(UP, 45, 1)], "facing": "velocity"},
        ),
        emitter(
            "to_floor",
            "held",
            {"rate": 5},
            chance(0.08, 0.16),
            sprite("downward", facing="velocity", pivot=[0.5, 0], sort="none"),
            {
                "position": [0, 0, 78],
                "velocity": [cone([0, 0, -1], 42, 1)],
                "size": {"width": chance(35, 70), "height": chance(82, 112)},
            },
            importance="important",
        ),
        emitter(
            "light",
            "held",
            {"rate": 9},
            chance(0.07, 0.2),
            {"kind": "light", "color": PALE, "intensity": curve("flicker"), "radius": 420},
            {"position": [0, 0, 120], "shape": {"kind": "disc", "radius": 40}},
            importance="important",
        ),
        burn(
            "under_feet",
            "held",
            {"rate": 1.5},
            chance(90, 170),
            1.6,
            {"shape": {"kind": "disc", "radius": 55}},
        ),
        sparks("drops", "held", {"rate": 11}, (60, 260), 80, {"shape": BODY, "position": [0, 0, 100]}),
        puffs(
            "smoke",
            "held",
            {"rate": 5},
            (34, 62),
            (0, 0),
            {
                "shape": BODY,
                "position": [0, 0, 120],
                "velocity": [cone([0.1, 0, 1], 14, chance(30, 80))],
                "opacity": 0.4,
            },
        ),
    ],
    curves={"flicker": {"interpolation": "linear", "keys": [[0, 2], [0.15, 16], [0.5, 6], [1, 0]]}},
    materials={"downward": bolt_material([12, 13.5, 17], [0.4, 0.53, 0.8], curve("cling"), rate=24)},
    loop=True,
)
