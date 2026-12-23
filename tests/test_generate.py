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


def test_a_ramp_is_saved_as_srgb(tmp_path: Path) -> None:
    stops = [[0, 0, 0, 0], [0.5, 0.5, 0.2, 0], [1, 1, 1, 1]]
    result, out = make(tmp_path, {"size": [257, 4], "ramp": {"stops": stops}})
    assert result["color_space"] == "srgb" and not result["tiling"]
    ramp = Picture(out)
    assert ramp.at(0, 0) == (0, 0, 0) and ramp.at(0.999, 0.9) == (255, 255, 255)
    assert ramp.at(128.5 / 257, 0.5) == (188, 124, 0)  # 0.5 and 0.2 of light


@pytest.mark.parametrize(
    ("source", "path", "reason"),
    [
        ({"size": [64, 64]}, "", ""),
        ({"size": [64, 64], "channels": {"r": CLOUDS | {"cells": [16, 4]}}}, "/channels/r", "too fine for 64 pixels"),
        ({"size": [64, 64], "channels": {"r": CLOUDS | {"octaves": 9}}}, "/channels/r/octaves", ""),
        ({"size": [64, 9000], "channels": {"r": CLOUDS}}, "/size/1", ""),
        ({"size": [8, 8], "ramp": {"stops": [[0, 0, 0, 0], [0.5, 1, 1, 1]]}}, "/ramp/stops", "the last at 1"),
        ({"size": [8, 8], "ramp": {"stops": [[0, 0, 0, 0], [0, 1, 1, 1], [1, 1, 1, 1]]}}, "/ramp/stops/1", "not after"),
    ],
)
def test_a_wrong_source_is_refused_with_its_place(
    tmp_path: Path, source: dict[str, Any], path: str, reason: str
) -> None:
    result, out = make(tmp_path, source, status=2)
    assert not out.exists()
    assert any(error["path"] == path and reason in error["message"] for error in result["errors"]), result["errors"]
