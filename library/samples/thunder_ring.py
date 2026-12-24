"""The floor discharges into whoever stands there, a breath of silence, and all of it leaves again as a ring. Where its
runners end, the sky answers with a stroke of its own."""

from library.kit import (
    bolt_material,
    born,
    chance,
    cone,
    curve,
    do,
    drawn_material,
    emitter,
    linear,
    outward,
    smooth,
    sprite,
)
from library.lightning import CORE, DUST, HALO, UP, burn, burst, chips, crawl, lamp, puffs, sparks, spell

BLOW, RUN = 1.05, 0.34  # seconds: when it leaves, and how long the runners take

SAMPLE = spell(
    "Thunder ring",
    ["area", "nova"],
    4.6,
    251,
    ([-1040, -1030, -820], [1030, 1030, 1270]),
    [
        {"id": "gather", "kind": "anticipation", "start": 0, "duration": BLOW - 0.12},
        {"id": "blow", "kind": "impact", "start": BLOW, "duration": 0.5},
        {"id": "settle", "kind": "dissipation", "start": BLOW + RUN, "duration": 2.8},
    ],
    [
        crawl(
            "called",
            "gather",
            {"rate": 46},
            {"kind": "disc", "radius": 430, "inner_radius": 90},
            (90, 240),
            chance(0.07, 0.17),
            {"position": [0, 0, 5], "rotation": chance(0, 360)},
        ),
        burst(
            "climbing",
            "gather",
            {"rate": 26, "delay": 0.2},
            (90, 210),
            UP,
            30,
            {"shape": {"kind": "disc", "radius": 60}, "position": [0, 0, 4]},
        ),
        emitter(
            "drawn",
            "gather",
            {"count": 1},
            BLOW - 0.12,
            sprite("drawn", facing="ground", sort="none"),
            {"position": [0, 0, 5], "size": 1150, "color": DUST},
        ),
        lamp("gather_lamp", "gather", BLOW - 0.12, "gathering_lamp", [0, 0, 120], 900),
        # It leaves.
        emitter(
            "ring",
            "blow",
            {"count": 2},
            chance(0.34, 0.46),
            {"kind": "mesh", "mesh": "lash", "material": "lash", "sort": "none"},
            {"position": [0, 0, 26], "scale": chance(6.2, 7.2), "orientation": {"random": [[0, 0, 0], [0, 0, 360]]}},
            [do("scale_size", curve("widen"))],
            importance="gameplay",
        ),
        burst(
            "out",
            "blow",
            {"count": 18},
            (260, 620),
            UP,
            94,
            {
                "position": [0, 0, 90],
                "velocity": [outward(1), cone(UP, 60, 0.7)],
                "shape": {"kind": "disc", "radius": 20},
            },
        ),
        emitter(
            "runners",
            "blow",
            {"count": 7},
            RUN,
            sprite("runner", facing="velocity", pivot=[0.5, 0.9], sort="none"),
            {
                "shape": {"kind": "disc", "radius": 90, "inner_radius": 80},
                "position": [0, 0, 10],
                "velocity": [outward(chance(1300, 1750))],
                "size": {"width": 130, "height": 340},
            },
            importance="gameplay",
        ),
        burn("figure", "blow", {"count": 1}, 1350, 3, {}),
        emitter(
            "flash_of_blow",
            "blow",
            {"count": 1},
            0.09,
            sprite("flash", sort="none"),
            {"position": [0, 0, 90], "size": 900, "color": [2.6, 3, 4]},
            [do("scale_opacity", curve("snap"))],
            importance="important",
        ),
        lamp("blow_lamp", "blow", 0.9, "blow_lamp", [0, 0, 190], 2100),
        emitter(
            "push",
            "blow",
            {"count": 1},
            1,
            sprite("wave", facing="ground", sort="none"),
            {"position": [0, 0, 10], "size": 1900, "rotation": chance(0, 360), "color": DUST},
            importance="important",
        ),
        puffs(
            "driven",
            "blow",
            {"count": 20},
            (150, 290),
            (900, 1900),
            {"shape": {"kind": "disc", "radius": 120, "inner_radius": 100}, "position": [0, 0, 50], "color": DUST},
        ),
        sparks("metal", "blow", {"count": 70}, (400, 1500), 86, {"position": [0, 0, 20]}),
        chips(
            "torn",
            "blow",
            {"count": chance(16, 22)},
            "splinter",
            (0.12, 0.45),
            (260, 700),
            {"shape": {"kind": "disc", "radius": 420, "inner_radius": 90}, "position": [0, 0, 8]},
        ),
        # The sky answers.
        emitter(
            "answers",
            "blow",
            born("runners", "death", 1),
            0.62,
            [sprite(what, facing="velocity", pivot=[0.5, 0], sort="none") for what in ("stroke", "afterglow")],
            {
                "position": [0, 0, -8],
                "velocity": [cone(UP, 13, 1)],
                "size": {"width": chance(230, 360), "height": 1050},
            },
            importance="gameplay",
        ),
        burn("feet", "blow", born("runners", "death", 1), chance(330, 520), 2.6, {"position": [0, 0, -7]}),
        sparks("metal_of_feet", "blow", born("runners", "death", 9), (250, 1000), 70, {}),
        puffs("smoke_of_feet", "blow", born("runners", "death", 2), (110, 200), (0, 0), {"position": [0, 0, 26]}),
        lamp("answer_lamp", "settle", 0.7, "answer_lamp", [0, 0, 420], 2300),
        crawl(
            "leftover",
            "settle",
            {"rate": 30, "duration": 1.3},
            {"kind": "disc", "radius": 640, "inner_radius": 60},
            (80, 220),
            chance(0.05, 0.15),
            {"position": [0, 0, 5], "rotation": chance(0, 360)},
        ),
    ],
    curves={
        "gathering_lamp": linear(
            [0, 0], [0.2, 14], [0.27, 6], [0.5, 34], [0.56, 16], [0.8, 70], [0.86, 30], [0.96, 90], [1, 0]
        ),
        "drawn_in": smooth([0, 0], [0.4, 0.7], [0.9, 1], [1, 0]),
        "widen": smooth([0, 0.08], [0.35, 0.6], [1, 1]),
        "lashing": linear([0, 1.4], [0.5, 1], [0.8, 0.5], [1, 0]),
        "blow_lamp": linear([0, 420], [0.06, 120], [0.14, 24], [0.2, 170], [0.3, 20], [0.5, 6], [1, 0]),
        "answer_lamp": linear(
            [0, 0], [0.09, 4], [0.1, 240], [0.18, 110], [0.3, 12], [0.32, 150], [0.44, 20], [0.55, 90], [0.7, 4], [1, 0]
        ),
    },
    materials={
        "drawn": drawn_material(curve("drawn_in")),
        "lash": bolt_material(CORE, HALO, curve("lashing"), rate=30),
        "runner": bolt_material(CORE, HALO, 1, rate=34, book="arc"),
    },
)
