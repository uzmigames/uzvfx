"""`uzvfx review`: a good effect passes, and each kind of broken movement is named."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.fixtures import variety
from tests.program import BRAZIER, change, report

Json = dict[str, Any]


def emitter(effect: Json, name: str) -> Json:
    found: Json = next(e for e in effect["emitters"] if e["id"] == name)
    return found


def test_a_loop_and_an_effect_with_an_event_pass(tmp_path: Path) -> None:
    result = report("review", BRAZIER, "--out", tmp_path / "loop")
    assert result["errors"] == [] and result["warnings"] == []
    assert result["movement"]["first_seen"] == 0 and result["movement"]["last_seen"] == 4
    assert result["steps"] == {"first": 240, "last": 480, "events": {}}
    assert [frame["step"] for frame in result["frames"]] == list(range(240, 480, 15))

    result = report("review", variety.write(tmp_path / "variety"), "--out", tmp_path / "once")
    assert result["errors"] == []
    # The swing starts after 0.1 s; the hit comes at the end of the timed phases.
    assert result["movement"]["first_seen"] == pytest.approx(0.1, abs=0.02)
    assert result["steps"]["events"] == {"hit": 72}
    assert 0 < result["movement"]["tail"] <= 1.1


def unseen(effect: Json) -> None:
    for each in effect["emitters"]:
        each["init"]["opacity"] = 0


def endless(effect: Json) -> None:
    effect["loop"] = False
    emitter(effect, "smoke")["life"] = 60


def outside(effect: Json) -> None:
    emitter(effect, "embers")["init"]["position"] = [0, 0, 900]


def gap(effect: Json) -> None:
    emitter(effect, "coals")["life"] = 3.2


def snaps_back(effect: Json) -> None:
    effect["curves"]["grow"] = {"interpolation": "linear", "keys": [[0, 1], [1, 1.8]]}
    emitter(effect, "coals")["simulate"] = [{"module": "scale_size", "value": {"curve": "grow"}}]


def hard_burst(effect: Json) -> None:
    embers = emitter(effect, "embers")
    embers |= {"spawn": {"count": 30}, "life": 1}
    embers["simulate"] = [module for module in embers["simulate"] if module["module"] != "scale_opacity"]


@pytest.mark.parametrize(
    ("breaks", "path", "reason"),
    [
        (unseen, "/emitters", "it is never seen"),
        (endless, "/phases", "particles live for 60.0 s after the last phase"),
        (outside, "/bounds", "particles leave the box"),
        (gap, "/emitters/0", "'coals' jumps where the loop starts again"),
        (snaps_back, "/emitters/0", "'coals' jumps where the loop starts again"),
        (hard_burst, "/emitters/4", "'embers' jumps where the loop starts again"),
    ],
)
def test_what_is_broken_is_named(tmp_path: Path, breaks: Callable[[Json], None], path: str, reason: str) -> None:
    folder = tmp_path / "effect"
    shutil.copytree(BRAZIER, folder)
    change(folder, "effect.json", breaks)
    errors = report("review", folder, "--out", tmp_path / "out", status=2)["errors"]
    assert any(error["path"] == path and error["message"].startswith(reason) for error in errors), errors
    # A preview shows it all the same, so that the author can look at it.
    report("preview", folder, "--out", tmp_path / "out")


def test_a_burst_that_fades_in_is_no_jump(tmp_path: Path) -> None:
    folder = tmp_path / "effect"
    shutil.copytree(BRAZIER, folder)
    change(folder, "effect.json", lambda effect: emitter(effect, "flame_body").update(spawn={"count": 40}))
    assert report("review", folder, "--out", tmp_path / "out")["errors"] == []


def test_an_emitter_that_shows_nothing_is_a_warning(tmp_path: Path) -> None:
    folder = tmp_path / "effect"
    shutil.copytree(BRAZIER, folder)
    change(folder, "effect.json", lambda effect: emitter(effect, "smoke")["init"].update(opacity=0))
    warnings = report("review", folder, "--out", tmp_path / "out")["warnings"]
    assert [(w["path"], w["message"]) for w in warnings] == [("/emitters/1", "'smoke' alone is never seen")]
