"""One stroke that leaps from body to body: each leap finds the next, then the whole chain burns once more at the same
moment, and whoever it went through still twitches with it."""

from library.kit import Json, chance, cone, curve, do, emitter, linear, outward, sprite
from library.lightning import UP, burn, burst, crawl, jump, lamp, puffs, sparks, spell

HAND = [-640, 60, 132]
BODIES = [[-190, -230, 104], [240, 190, 104], [650, -120, 104]]
CAST, STEP, AGAIN = 0.5, 0.17, 1.12  # seconds: the first leap, from one to the next, and all of them once more


def struck(number: int) -> list[Json]:
    """A leap, and what it does to the one that it hits."""
    a, b = ([HAND, *BODIES])[number], BODIES[number]
    late, ground = STEP * number, [b[0], b[1], 3]
    return [
        jump(f"leap_{number}", "leap", a, b, chance(130, 260), 0.62, 2, late),
        jump(f"again_{number}", "all", a, b, chance(110, 210), 0.5),
        burst(f"out_{number}", "leap", {"count": 9, "delay": late + 0.06}, (110, 260), UP, 130, {"position": b}),
        burn(
            f"figure_{number}", "leap", {"count": 1, "delay": late + 0.06}, 480 + 60 * number, 2.7, {"position": ground}
        ),
        lamp(f"lamp_{number}", "leap", 0.62, "leap_lamp", [b[0], b[1], 150], 1100, late),
        sparks(f"sparks_{number}", "leap", {"count": 26, "delay": late + 0.07}, (200, 900), 80, {"position": b}),
        emitter(
            f"twitch_{number}",
            "leap",
            {"rate": 22, "delay": late + 0.15, "duration": 1.5},
            chance(0.06, 0.17),
            sprite("cling", facing="velocity", sort="none"),
            {
                "shape": {"kind": "cylinder", "radius": 26, "height": 130},
                "position": [b[0], b[1], 95],
                "velocity": [outward(0.2), cone(UP, 50, 1)],
                "size": chance(50, 120),
                "opacity": chance(0.3, 0.9),
            },
            importance="important",
        ),
    ]


SAMPLE = spell(
    "Chain lightning",
    ["chain", "impact"],
    3.8,
    223,
    ([-810, -620, -140], [1090, 560, 480]),
    [
        {"id": "gather", "kind": "anticipation", "start": 0, "duration": CAST},
        {"id": "leap", "kind": "travel", "start": CAST, "duration": 2.2},
        {"id": "all", "kind": "impact", "start": AGAIN, "duration": 0.4},
        {"id": "settle", "kind": "dissipation", "start": AGAIN, "duration": 2},
    ],
    [
        crawl(
            "reaching",
            "gather",
            {"rate": 36},
            {"kind": "sphere", "radius": 26},
            (50, 130),
            chance(0.06, 0.15),
            {"position": HAND, "velocity": [outward(1)], "facing": "velocity"},
        ),
        emitter(
            "fist",
            "gather",
            {"count": 1},
            CAST,
            [
                sprite("flash", sort="none"),
                {"kind": "light", "color": [0.62, 0.75, 1], "intensity": curve("fist_lamp"), "radius": 700},
            ],
            {"position": HAND, "size": 110, "color": [1.5, 1.8, 2.6]},
            [do("scale_opacity", curve("gathering"))],
        ),
        *(each for number in range(3) for each in struck(number)),
        lamp("lamp_of_all", "all", 0.5, "leap_lamp", [240, 0, 200], 2000),
        puffs(
            "smoke",
            "settle",
            {"rate": 14, "duration": 1.2},
            (70, 140),
            (0, 0),
            {
                "shape": {"kind": "line", "from": BODIES[0], "to": BODIES[1]},
                "velocity": [cone([0.12, 0, 1], 16, chance(40, 120))],
                "opacity": 0.35,
            },
        ),
    ],
    curves={
        "gathering": linear([0, 0], [0.4, 0.5], [0.48, 0.25], [0.85, 1.3], [1, 0]),
        "fist_lamp": linear([0, 0], [0.4, 18], [0.48, 9], [0.85, 60], [1, 0]),
        "leap_lamp": linear(
            [0, 0], [0.09, 2], [0.1, 170], [0.17, 50], [0.3, 6], [0.32, 90], [0.45, 10], [0.7, 4], [1, 0]
        ),
    },
)
