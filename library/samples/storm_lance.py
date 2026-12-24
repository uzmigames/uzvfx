"""A lance of lightning: drawn out of the air and the ground into a fist, held for a breath, and thrown. It is so fast
one sees the way it took more than the lance, and then the stroke that runs through that way when it hits."""

from library.kit import bolt_material, chance, cone, curve, do, emitter, glow, linear, outward, smooth, sprite
from library.lightning import (
    CORE,
    DUST,
    HALO,
    PALE,
    UP,
    burn,
    burst,
    chips,
    crawl,
    jump,
    lamp,
    puffs,
    sparks,
    spell,
)

HAND, TARGET = [-520, 0, 132], [520, 0, 84]
THROW, HIT = 0.95, 1.17  # seconds
WAY = [b - a for a, b in zip(HAND, TARGET, strict=True)]
FAST = sum(part * part for part in WAY) ** 0.5 / (HIT - THROW)
PATH = {"kind": "grid", "count": [9, 1, 1], "size": [1000, 0, 0]}

SAMPLE = spell(
    "Storm lance",
    ["projectile", "impact"],
    4,
    211,
    ([-980, -640, -370], [1250, 640, 560]),
    [
        {"id": "gather", "kind": "anticipation", "start": 0, "duration": THROW},
        {"id": "throw", "kind": "travel", "start": THROW, "duration": HIT - THROW},
        {"id": "hit", "kind": "impact", "start": HIT, "duration": 0.4},
        {"id": "settle", "kind": "dissipation", "start": HIT + 0.05, "duration": 2.7},
    ],
    [
        # Drawn into the fist.
        crawl(
            "reaching",
            "gather",
            {"rate": 30},
            {"kind": "sphere", "radius": 34},
            (60, 150),
            chance(0.06, 0.16),
            {"position": HAND, "velocity": [outward(1)], "facing": "velocity"},
        ),
        crawl(
            "rising",
            "gather",
            {"rate": 24},
            {"kind": "disc", "radius": 190, "inner_radius": 40},
            (70, 170),
            chance(0.06, 0.16),
            {"position": [HAND[0], 0, 5], "rotation": chance(0, 360)},
        ),
        emitter(
            "motes",
            "gather",
            {"rate": 70, "duration": 0.7},
            chance(0.16, 0.3),
            sprite("spark", facing="velocity", stretch=0.05, sort="none"),
            {
                "shape": {"kind": "sphere", "radius": 170, "inner_radius": 110},
                "position": HAND,
                "velocity": [outward(chance(-700, -420))],
                "size": chance(1, 2.2),
                "color": [7, 8, 11],
            },
        ),
        emitter(
            "held",
            "gather",
            {"count": 4, "delay": 0.15},
            THROW - 0.15,
            sprite("held", facing="velocity", pivot=[0.5, 0.45], sort="none"),
            {
                "position": HAND,
                "velocity": [cone(WAY, 0, 1)],
                "size": {"width": chance(70, 130), "height": chance(330, 400)},
            },
            [do("scale_size", curve("drawn_out"))],
            importance="gameplay",
        ),
        emitter(
            "fist",
            "gather",
            {"count": 1},
            THROW,
            sprite("flash", sort="none"),
            {"position": HAND, "size": 120, "color": [1.5, 1.8, 2.6]},
            [do("scale_opacity", curve("gathering"))],
        ),
        lamp("fist_lamp", "gather", THROW, "gathering_lamp", HAND, 760),
        # The throw, and the way that it leaves in the air.
        emitter(
            "lance",
            "throw",
            {"count": 3},
            HIT - THROW,
            [
                sprite("flying", facing="velocity", pivot=[0.5, 0.85], sort="none"),
                {"kind": "light", "color": PALE, "intensity": 40, "radius": 900},
            ],
            {"position": HAND, "velocity": [cone(WAY, 0, FAST)], "size": {"width": chance(70, 120), "height": 430}},
            importance="gameplay",
        ),
        jump("channel", "throw", HAND, TARGET, chance(120, 230), 0.8, 2, HIT - THROW - 0.09),
        crawl(
            "below",
            "throw",
            {"rate": 90, "delay": 0.03},
            {"kind": "line", "from": [-440, 0, 0], "to": [480, 0, 0]},
            (70, 190),
            chance(0.08, 0.24),
            {"position": [0, 0, 5], "rotation": chance(0, 360)},
        ),
        puffs(
            "wake",
            "throw",
            {"rate": 45, "delay": 0.02},
            (110, 190),
            (0, 0),
            {
                "shape": PATH,
                "position": [0, 0, 24],
                "velocity": [cone([0.7, 0, 0.5], 40, chance(40, 190))],
                "color": DUST,
                "opacity": 0.5,
            },
        ),
        # The hit.
        burst(
            "through",
            "hit",
            {"count": 13},
            (170, 420),
            [1, 0, 0.12],
            48,
            {"position": TARGET},
        ),
        burst("torn", "hit", {"rate": 40, "duration": 0.3}, (110, 260), UP, 100, {"position": TARGET}),
        burn("figure", "hit", {"count": 1}, 820, 2.8, {"position": [560, 0, 3]}),
        emitter(
            "flash_of_hit",
            "hit",
            {"count": 1},
            0.09,
            sprite("flash", sort="none"),
            {"position": TARGET, "size": 620, "color": [2.6, 3, 4]},
            [do("scale_opacity", curve("snap"))],
            importance="important",
        ),
        lamp("hit_lamp", "hit", 0.8, "hit_lamp", [500, 0, 130], 1700),
        emitter(
            "push",
            "hit",
            {"count": 1},
            0.9,
            sprite("wave", facing="ground", sort="none"),
            {"position": [560, 0, 10], "size": 1000, "rotation": chance(0, 360), "color": DUST},
            importance="important",
        ),
        puffs(
            "driven",
            "hit",
            {"count": 10},
            (130, 260),
            (0, 0),
            {"position": [530, 0, 60], "velocity": [cone([1, 0, 0.35], 46, chance(160, 760))]},
        ),
        sparks("metal", "hit", {"count": 64}, (300, 1500), 52, {"position": TARGET}, [1, 0, 0.45]),
        chips(
            "chips", "hit", {"count": chance(14, 20)}, "splinter", (0.12, 0.4), (260, 640), {"position": [560, 0, 12]}
        ),
        # What stays.
        crawl(
            "leftover",
            "settle",
            {"rate": 22, "duration": 1.1},
            {"kind": "disc", "radius": 280, "inner_radius": 30},
            (70, 190),
            chance(0.05, 0.15),
            {"position": [560, 0, 5], "rotation": chance(0, 360)},
        ),
        puffs(
            "smoulder",
            "settle",
            {"rate": 7, "duration": 1.5},
            (90, 170),
            (0, 0),
            {
                "shape": {"kind": "disc", "radius": 150},
                "position": [560, 0, 26],
                "velocity": [cone([0.12, 0, 1], 16, chance(60, 150))],
                "opacity": 0.6,
            },
        ),
    ],
    curves={
        "drawn_out": smooth([0, 0.12], [0.45, 0.8], [0.8, 1], [1, 1.05]),
        "gathering": linear([0, 0], [0.3, 0.4], [0.36, 0.2], [0.6, 0.8], [0.66, 0.5], [0.9, 1.3], [1, 0.5]),
        "gathering_lamp": linear([0, 0], [0.3, 16], [0.36, 8], [0.6, 34], [0.66, 18], [0.9, 60], [1, 30]),
        "holding": linear([0, 0.1], [0.3, 0.5], [0.36, 0.25], [0.6, 0.7], [0.68, 0.4], [0.92, 1.3], [1, 0.8]),
        "hit_lamp": linear([0, 300], [0.06, 90], [0.14, 20], [0.2, 170], [0.3, 24], [0.42, 60], [0.6, 5], [1, 0]),
    },
    materials={
        "held": bolt_material(CORE, HALO, curve("holding"), rate=26, book="arc"),
        "flying": bolt_material([26, 28, 33], [1, 1.35, 2], 1, rate=40, book="arc"),
        "flash": glow(3, 60),
    },
)
