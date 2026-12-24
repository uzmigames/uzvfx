"""`uzvfx generate`: the same bytes every time, no seams, and sources that cannot be made are refused."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.program import Picture, report

CLOUDS = {"kind": "noise", "pattern": "clouds", "cells": [4, 4]}


def make(folder: Path, source: dict[str, Any], status: int = 0) -> tuple[dict[str, Any], Path]:
    (folder / "source.json").write_text(json.dumps(source), encoding="utf-8")
    out = folder / "texture.png"
    return report("generate", folder / "source.json", "--out", out, status=status), out


@pytest.mark.parametrize(
    "channel",
    [
        CLOUDS,
        CLOUDS | {"pattern": "ridges", "warp": 0.7, "levels": [0.3, 1]},
        CLOUDS | {"pattern": "bubbles", "octaves": 2, "invert": True},
        {"kind": "flow", "axis": "x", "cells": [4, 4]},
    ],
)
def test_noise_repeats_without_a_seam(tmp_path: Path, channel: dict[str, Any]) -> None:
    result, out = make(tmp_path, {"size": [128, 128], "channels": {"r": channel}})
    assert result["tiling"] and result["color_space"] == "linear"
    rows = Picture(out).rows

    def step(a: list[int], b: list[int]) -> float:
        return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)

    columns = [[row[x] for row in rows] for x in range(128)]
    lines = [list(row) for row in rows]
    for lists in (columns, lines):
        inside = max(step(lists[i], lists[i + 1]) for i in range(127))
        assert step(lists[-1], lists[0]) <= inside


def test_the_same_source_gives_the_same_bytes_and_the_seed_changes_them(tmp_path: Path) -> None:
    source = {"size": [64, 64], "channels": {"r": CLOUDS, "g": CLOUDS | {"seed": 5}}}
    result, out = make(tmp_path, source)
    first = out.read_bytes()
    assert make(tmp_path, source)[0]["sha256"] == result["sha256"] and out.read_bytes() == first
    picture = Picture(out)
    assert picture.channels == 3
    red, green, blue = (bytes(b for row in picture.rows for b in row[c::3]) for c in range(3))
    assert red != green and set(blue) == {0}
    # The whole range is used.
    assert min(red) == 0 and max(red) == 255


def test_masks_and_flow(tmp_path: Path) -> None:
    result, out = make(
        tmp_path, {"size": [64, 64], "channels": {"r": {"kind": "disc", "radius": 0.9, "softness": 0.5}}}
    )
    disc = Picture(out)
    assert not result["tiling"] and disc.channels == 1
    assert disc.at(0.5, 0.5) == (255,) and disc.at(0, 0) == (0,) and disc.at(0.02, 0.5) == (0,)
    _, out = make(
        tmp_path,
        {"size": [64, 64], "channels": {"r": {"kind": "ring", "radius": 0.8, "width": 0.4, "outer_width": 0.1}}},
    )
    ring = Picture(out)
    assert ring.at(0.5, 0.5) == (0,) and ring.at(0.9, 0.5)[0] > 240 and ring.at(0.97, 0.5) == (0,)
    _, out = make(tmp_path, {"size": [64, 128], "channels": {"r": {"kind": "streak"}}})
    streak = Picture(out)
    assert streak.at(0.5, 0.2)[0] > 250 > streak.at(0.5, 0.6)[0] > streak.at(0.5, 0.95)[0]
    axes = {slot: {"kind": "flow", "axis": axis, "cells": [2, 2]} for slot, axis in (("r", "x"), ("g", "y"))}
    _, out = make(tmp_path, {"size": [64, 64], "channels": axes})
    flow = Picture(out)
    pairs = [(row[x * 3] - 127.5, row[x * 3 + 1] - 127.5) for row in flow.rows for x in range(64)]
    assert 126 < max((x * x + y * y) ** 0.5 for x, y in pairs) < 129


def test_cracks_run_out_from_the_middle_and_the_width_does_not_move_them(tmp_path: Path) -> None:
    lines = {"kind": "cracks", "arms": 8, "width": 0.04, "seed": 3}
    channels = {"r": lines, "g": lines | {"width": 0.2}, "b": lines | {"seed": 4}}
    result, out = make(tmp_path, {"size": [128, 128], "channels": channels})
    assert not result["tiling"]
    picture = Picture(out)
    assert min(picture.at(0.5, 0.5)) > 200
    red, green, blue = (bytes(b for row in picture.rows for b in row[c::3]) for c in range(3))
    assert (
        red != blue and all(wide >= thin for thin, wide in zip(red, green, strict=True)) and sum(green) > 2 * sum(red)
    )
    # All around, thinner on the way out, and never cut at the border.
    lit = [(i % 128 - 63.5, i // 128 - 63.5) for i, value in enumerate(red) if value > 40]
    assert all(any(x * a + y * b > 30 for x, y in lit) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    near = sum((x * x + y * y) ** 0.5 < 20 for x, y in lit) / 20**2
    far = sum(40 < (x * x + y * y) ** 0.5 < 60 for x, y in lit) / (60**2 - 40**2)
    assert near > 3 * far
    assert not any(red[i] for i in range(128 * 128) if i % 128 in (0, 127) or i // 128 in (0, 127))


def test_lightning_runs_down_and_each_frame_is_another(tmp_path: Path) -> None:
    line = {"kind": "bolt", "width": 0.1, "seed": 3}
    source = {
        "size": [128, 128],
        "sheet": {"columns": 2, "rows": 1},
        "channels": {"r": line, "g": line | {"width": 0.4}},
    }
    _, out = make(tmp_path, source)
    rows = Picture(out).rows
    frames = [[row[x : x + 192] for row in rows] for x in (0, 192)]
    assert frames[0] != frames[1]
    for frame in frames:
        assert all(max(row[0::3]) > 60 for row in frame), "whole from the top to the bottom"
        assert not any(max(row[:3]) or max(row[-3:]) for row in frame), "nothing at the sides"
        assert sum(sum(row[1::3]) for row in frame) > 2 * sum(sum(row[0::3]) for row in frame)


def test_lightning_runs_out_of_the_middle_and_glows(tmp_path: Path) -> None:
    line = {"kind": "bolt", "width": 0.04, "arms": 9, "seed": 3}
    glow = line | {"glow": 0.3}
    _, out = make(tmp_path, {"size": [128, 128], "channels": {"r": line, "g": glow}})
    rows = Picture(out).rows
    lit = [[(x - 63.5, y - 63.5) for y in range(128) for x in range(128) if rows[y][3 * x + c] > 20] for c in (0, 1)]
    for side in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        assert any(x * side[0] + y * side[1] > 20 for x, y in lit[0])
    assert len(lit[1]) > 3 * len(lit[0]) and set(lit[0]) - set(lit[1]) == set(), "the light is around the line"
    border = [*rows[0], *rows[127], *(value for row in rows for value in (*row[:3], *row[-3:]))]
    assert max(border) < 3


def test_a_ramp_is_saved_as_srgb(tmp_path: Path) -> None:
    stops = [[0, 0, 0, 0], [0.5, 0.5, 0.2, 0], [1, 1, 1, 1]]
    result, out = make(tmp_path, {"size": [257, 4], "ramp": {"stops": stops}})
    assert result["color_space"] == "srgb" and not result["tiling"]
    ramp = Picture(out)
    assert ramp.at(0, 0) == (0, 0, 0) and ramp.at(0.999, 0.9) == (255, 255, 255)
    assert ramp.at(128.5 / 257, 0.5) == (188, 124, 0)  # 0.5 and 0.2 of light


FIRE = {
    "columns": 4,
    "rows": 2,
    "cells": 32,
    "seconds": 0.7,
    "lift": 4,
    "fire": {"rate": 5},
    "sources": [{"at": [0, 0, 0.15], "radius": 0.15, "heat": 1, "smoke": 1, "fuel": 0.5}],
}
LATE = {"at": [0, 0, 0.5], "radius": 0.1, "from": 0.4, "to": 0.4}


def simulated(folder: Path, **changes: Any) -> tuple[dict[str, Any], list[list[bytes]], list[list[bytes]]]:
    """The report, and by frame the channels of both sheets."""
    result, out = make(folder, {"size": [128, 64], "simulation": FIRE | changes})
    sheets = []
    for picture in (Picture(out), Picture(out.with_name("texture_light.png"))):
        assert (picture.width, picture.height) == (128, 64)
        c = picture.channels
        cells = [
            [row[x * 32 * c : (x + 1) * 32 * c] for row in picture.rows[y * 32 : y * 32 + 32]]
            for y in (0, 1)
            for x in range(4)
        ]
        sheets.append([[bytes(b"".join(cell)[i::c]) for i in range(c)] for cell in cells])
    return result, sheets[0], sheets[1]


def height(cover: bytes) -> float:
    """Where the middle of what covers is, from 0 at the lower edge to 1."""
    return 1 - sum(value * (i // 32 + 0.5) / 32 for i, value in enumerate(cover)) / sum(cover)


def test_smoke_and_fire_rise_and_say_which_way(tmp_path: Path) -> None:
    result, body, light = simulated(tmp_path)
    assert (result["columns"], result["rows"], result["frames"], result["loop"]) == (4, 2, 8, False)
    assert len(body[0]) == 4 and len(light[0]) == 3
    heights = [height(frame[1]) for frame in body[1:]]
    assert heights == sorted(heights) and heights[-1] > heights[0] + 0.1
    heat, cover, _, down = body[4]
    middle = max(range(len(cover)), key=lambda i: cover[i])
    assert max(heat) > 60 and cover[middle] > 150 and down[middle] < 120  # up in the picture is less than 128
    # From the side where the light comes in: the left border of the cloud faces left, and its middle is darker.
    row = middle // 32 * 32
    seen = [x for x in range(32) if cover[row + x] > 60]
    assert light[4][0][row + seen[0]] < 118 < 138 < light[4][0][row + seen[-1]]
    assert light[4][2][row + sum(seen) // len(seen)] < light[4][2][row + seen[0]]


def test_drops_are_thrown_and_fall_back(tmp_path: Path) -> None:
    jet = {"at": [0, 0, 0.12], "radius": 0.06, "smoke": 4, "push": [0, 0, 2]}
    thrown = {"sources": [jet], "lift": -5, "floor": 0.1, "seconds": 0.9, "drops": {"count": 4000}}
    _, body, _ = simulated(tmp_path, **thrown)
    cover = [frame[1] for frame in body]
    heights = [height(frame) for frame in cover[:6]]
    top = heights.index(max(heights))
    assert 1 < top < 5 and heights[top] > heights[0] + 0.1, "up, and down again"
    assert not any(any(frame[32 * 31 :]) for frame in cover), "nothing under the floor"
    assert sum(cover[7]) < sum(cover[3]) / 4, "what has fallen is gone"
    # In the picture 128 stands still; less is up and more is down.
    way = [sum(d * c for d, c in zip(body[i][3], cover[i], strict=True)) / sum(cover[i]) for i in (0, top + 1)]
    assert way[0] < 126 and way[1] > 129
    # On a ring they fly outwards, and what leaves later is not there yet.
    ring = {"at": [0, 0, 0.3], "ring": 0.1, "radius": 0.05, "smoke": 4, "push": [1, 0, 0], "uneven": 0}
    _, body, _ = simulated(
        tmp_path, **(thrown | {"sources": [ring | {"from": 0.2, "to": 0.21}], "view": "top", "lift": 0})
    )
    assert not any(body[0][1]) and any(body[3][1])
    wide = [max(abs(i % 32 - 15.5) for i, c in enumerate(body[f][1]) if c > 40) for f in (2, 4)]
    assert wide[1] > wide[0] + 3


def test_a_simulation_can_loop_be_seen_from_above_and_stand_on_a_floor(tmp_path: Path) -> None:
    result, body, _ = simulated(tmp_path, begin=0.5, overlap=0.35)
    assert result["loop"]

    def apart(a: bytes, b: bytes) -> int:
        return sum(abs(x - y) for x, y in zip(a, b, strict=True))

    steps = [apart(body[i][1], body[(i + 1) % 8][1]) for i in range(8)]
    assert steps[-1] <= max(steps[:-1]) * 1.2
    hot = [{"at": [0, 0, 0.3], "radius": 0.2, "heat": 20}]
    _, body, _ = simulated(tmp_path, sources=hot, cooling=10)
    assert max(body[1][0]) > 60, "what is very hot is not cold after one step"
    _, body, _ = simulated(tmp_path, view="top", depth=0.5)
    assert 0.4 < height(body[-1][1]) < 0.6
    _, body, _ = simulated(tmp_path, floor=0.25, lift=-4)
    assert not any(body[-1][1][32 * 25 :]), "nothing under the floor"
    _, finer, _ = simulated(tmp_path, floor=0.25, lift=-4, steps=180)
    assert 0 < apart(finer[4][1], body[4][1]) < 0.4 * sum(body[4][1]), "nearly the same with twice the steps"


@pytest.mark.parametrize(
    ("source", "path", "reason"),
    [
        ({"size": [64, 64]}, "", ""),
        ({"size": [64, 64], "channels": {"r": CLOUDS | {"cells": [16, 4]}}}, "/channels/r", "too fine for 64 pixels"),
        ({"size": [64, 64], "channels": {"r": CLOUDS | {"octaves": 9}}}, "/channels/r/octaves", ""),
        ({"size": [64, 9000], "channels": {"r": CLOUDS}}, "/size/1", ""),
        ({"size": [8, 8], "ramp": {"stops": [[0, 0, 0, 0], [0.5, 1, 1, 1]]}}, "/ramp/stops", "the last at 1"),
        ({"size": [64, 64], "sheet": {"columns": 3, "rows": 1}, "channels": {"r": CLOUDS}}, "/size/0", "3 frames"),
        ({"size": [128, 128], "simulation": FIRE}, "/size", "4x2 square frames"),
        ({"size": [32, 32], "simulation": FIRE | {"columns": 1, "rows": 1}}, "/simulation/columns", "does not move"),
        ({"size": [128, 64], "simulation": FIRE | {"cells": 1000}}, "/simulation/cells", ""),
        ({"size": [4096, 2048], "simulation": FIRE | {"columns": 2, "rows": 1}}, "/size", "more than 1024 pixels"),
        ({"size": [128, 64], "simulation": FIRE | {"fire": {}}}, "/simulation/sources/0/fuel", "nothing burns"),
        ({"size": [128, 64], "simulation": FIRE | {"sources": [LATE]}}, "/simulation/sources/0/to", "before it begins"),
        ({"size": [8, 8], "ramp": {"stops": [[0, 0, 0, 0], [0, 1, 1, 1], [1, 1, 1, 1]]}}, "/ramp/stops/1", "not after"),
    ],
)
def test_a_wrong_source_is_refused_with_its_place(
    tmp_path: Path, source: dict[str, Any], path: str, reason: str
) -> None:
    result, out = make(tmp_path, source, status=2)
    assert not out.exists()
    assert any(error["path"] == path and reason in error["message"] for error in result["errors"]), result["errors"]
