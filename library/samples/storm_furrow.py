"""A blow into the floor, and what it lets loose: it runs away under the stone and tears it open, slab after slab, and a
row of strokes walks along with it."""

from library.kit import (
    bolt_material,
    born,
    chance,
    cone,
    curve,
    do,
    emitter,
    glow,
    linear,
    smooth,
    sprite,
)
from library.lightning import (
    CORE,
    DUST,
    HALO,
    PALE,
    STONE,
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

START, STEPS, WIDE, PACE = -640, 7, 190, 13  # of the row: where, how many, how far apart, how many a second
BLOW = 0.55
LONG = STEPS * WIDE
MIDDLE = START + LONG / 2 + 60
ROW = {"kind": "grid", "count": [STEPS, 1, 1], "size": [LONG, 0, 0]}
WALK = {"rate": PACE, "delay": 0.05, "duration": (STEPS + 0.5) / PACE}


def plates(name: str, side: float) -> dict[str, object]:
    """Slabs that the stroke breaks out, on one side of the furrow. They stay, and sink back."""
    lean = side * -48
    return emitter(
        name,
        "run",
        WALK,
        2.5,
        {"kind": "mesh", "mesh": "slab", "material": "slab"},
        {
            "shape": ROW,
            "position": [MIDDLE, side * 58, 4],
            "scale": chance(1.7, 3),
            "orientation": {"random": [[lean - 12, -20, 140], [lean + 16, 20, 220]]},
            "color": STONE,
        },
        [do("scale_size", curve("broken_out"))],
        importance="gameplay",
    )


SAMPLE = spell(
    "Storm furrow",
    ["line", "impact"],
    4.6,
    283,
    ([-1240, -950, -460], [1110, 580, 1250]),
    [
        {"id": "raise", "kind": "anticipation", "start": 0, "duration": BLOW},
        {"id": "blow", "kind": "impact", "start": BLOW, "duration": 0.4},
        {"id": "run", "kind": "travel", "start": BLOW, "duration": 0.9},
        {"id": "settle", "kind": "dissipation", "start": BLOW + 0.5, "duration": 2.6},
    ],
    [
        crawl(
            "called",
            "raise",
            {"rate": 40},
            {"kind": "disc", "radius": 260, "inner_radius": 50},
            (80, 200),
            chance(0.07, 0.16),
            {"position": [START, 0, 5], "rotation": chance(0, 360)},
        ),
        lamp("raise_lamp", "raise", BLOW, "raising", [START, 0, 150], 800),
        # The blow.
        jump("from_sky", "blow", [START, 0, 0], [START - 60, 40, 1000], chance(280, 420), 0.6, 2),
        burst("out", "blow", {"count": 12, "delay": 0.05}, (180, 420), UP, 92, {"position": [START, 0, 20]}),
        burn("first", "blow", {"count": 1, "delay": 0.05}, 760, 3, {"position": [START, 0, 3]}),
        emitter(
            "flash_of_blow",
            "blow",
            {"count": 1, "delay": 0.05},
            0.09,
            sprite("flash", sort="none"),
            {"position": [START, 0, 60], "size": 700, "color": [2.6, 3, 4]},
            [do("scale_opacity", curve("snap"))],
            importance="important",
        ),
        lamp("blow_lamp", "blow", 0.7, "blow_lamp", [START, 0, 180], 1600),
        emitter(
            "push",
            "blow",
            {"count": 1, "delay": 0.05},
            0.95,
            sprite("wave", facing="ground", sort="none"),
            {"position": [START, 0, 10], "size": 1050, "rotation": chance(0, 360), "color": DUST},
            importance="important",
        ),
        # It runs.
        emitter(
            "runner",
            "run",
            {"count": 2, "delay": 0.05},
            LONG / (WIDE * PACE),
            [
                sprite("running", facing="velocity", pivot=[0.5, 0.9], sort="none"),
                {"kind": "light", "color": PALE, "intensity": 70, "radius": 900},
            ],
            {
                "position": [START + 60, 0, 14],
                "velocity": [cone([1, 0, 0], 0, WIDE * PACE)],
                "size": {"width": chance(110, 170), "height": chance(380, 480)},
            },
            importance="gameplay",
        ),
        emitter(
            "row",
            "run",
            WALK,
            0.55,
            [sprite(what, facing="velocity", pivot=[0.5, 0], sort="none") for what in ("stroke", "afterglow")],
            {
                "shape": ROW,
                "position": [MIDDLE, 0, 0],
                "velocity": [cone(UP, 11, 1)],
                "size": {"width": chance(200, 330), "height": chance(820, 980)},
            },
            importance="gameplay",
        ),
        plates("left_plates", -1),
        plates("right_plates", 1),
        burn("figures", "run", WALK, chance(420, 640), 2.9, {"shape": ROW, "position": [MIDDLE, 0, 3]}),
        chips(
            "rubble",
            "run",
            born("runner", "path", 34),
            "boulder",
            (0.06, 0.24),
            (300, 760),
            {"position": [0, 0, 6]},
        ),
        puffs(
            "torn_up",
            "run",
            born("runner", "path", 22),
            (120, 240),
            (0, 0),
            {"position": [0, 0, 30], "velocity": [cone([0.25, 0, 1], 48, chance(90, 420))], "color": DUST},
        ),
        sparks("metal", "run", born("runner", "path", 80), (250, 1100), 56, {}),
        # What stays.
        crawl(
            "leftover",
            "settle",
            {"rate": 30, "duration": 1.2},
            {"kind": "box", "size": [LONG, 260, 0]},
            (70, 190),
            chance(0.05, 0.15),
            {"position": [MIDDLE, 0, 6], "rotation": chance(0, 360)},
        ),
        puffs(
            "smoulder",
            "settle",
            {"rate": 13, "duration": 1.4},
            (100, 190),
            (0, 0),
            {
                "shape": {"kind": "box", "size": [LONG, 90, 0]},
                "position": [MIDDLE, 0, 30],
                "velocity": [cone([0.12, 0, 1], 16, chance(60, 160))],
                "opacity": 0.6,
            },
        ),
    ],
    curves={
        "raising": linear([0, 0], [0.4, 20], [0.48, 8], [0.85, 60], [1, 0]),
        "blow_lamp": linear(
            [0, 4], [0.08, 6], [0.09, 380], [0.16, 90], [0.26, 16], [0.3, 200], [0.4, 20], [0.6, 5], [1, 0]
        ),
        "broken_out": smooth([0, 0.1], [0.03, 1.1], [0.06, 1], [0.85, 1], [1, 0.05]),
    },
    materials={
        "running": bolt_material(CORE, HALO, 1, rate=34, book="arc"),
        "flash": glow(3, 60),
    },
)
