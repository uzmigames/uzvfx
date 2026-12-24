"""The samples of library/: each one is built from its source, keeps the rules of the format, and moves as it should.

They are built where `python -m library.build` puts them, so a texture is generated only when its source changed.
"""

from __future__ import annotations

import colorsys
import json
import struct
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import pytest

from library import build
from library.models.pieces import PIECES
from library.simulations import SIMULATIONS, text
from tests.program import ROOT, report

OUT = ROOT / "zig-out" / "library"


@pytest.fixture(scope="module")
def reviews(request: pytest.FixtureRequest) -> Iterator[dict[str, Future[dict[str, Any]]]]:
    """Of the samples that this run asks for. They are built one after the other, because they share files, and reviewed
    four at a time, which takes as long as one."""
    asked = [getattr(item, "callspec", None) for item in request.session.items]
    names = [call.params["name"] for call in asked if call and "name" in call.params]
    with ThreadPoolExecutor(4) as pool:
        yield {
            name: pool.submit(report, "review", build.build(name, OUT), "--out", OUT / f"{name}.ours")
            for name in build.names()
            if name in names
        }


@pytest.mark.parametrize("name", build.names())
def test_a_sample_passes_the_review(name: str, reviews: dict[str, Future[dict[str, Any]]]) -> None:
    assert reviews[name].result()["errors"] == []


def colours(node: Any, key: str = "") -> Iterator[list[float]]:
    """Every colour that is written in an effect or in the stops of a gradient."""
    if isinstance(node, dict):
        for name, value in node.items():
            yield from colours(value, name)
    elif isinstance(node, list):
        if key == "stops":
            yield from (stop[1:4] for stop in node)
        elif key in ("color", "core", "halo") and len(node) == 3 and not any(isinstance(part, list) for part in node):
            yield node
        else:
            for value in node:
                yield from colours(value, key)


def neon(red: float, green: float, blue: float) -> bool:
    hue, saturation, value = colorsys.rgb_to_hsv(red, green, blue)
    return 75 / 360 < hue < 340 / 360 and saturation > 0.5 and value > 0.01


def test_only_fire_has_a_strong_colour() -> None:
    """docs/art-direction.md: from green over blue to purple, everything is nearly grey."""
    assert neon(0.24, 1.4, 0.9) and not neon(1, 0.4, 0.1) and not neon(0.7, 0.88, 1)
    sources = {name: build.load(name).effect for name in build.names()}
    ramps = {
        path.stem: json.loads(path.read_text("utf-8")) for path in (build.LIBRARY / "textures").glob("ramp_*.json")
    }
    found = {name: [one for one in colours(node) if neon(*one)] for name, node in {**sources, **ramps}.items()}
    assert {name: bad for name, bad in found.items() if bad} == {}


def test_every_spell_belongs_to_an_element() -> None:
    samples = [build.load(name) for name in build.names()]
    assert {sample.name for sample in samples if (sample.category == "Spells") != bool(sample.group)} == set()
    assert len([sample for sample in samples if sample.group == "Lightning"]) >= 8


def test_the_same_source_gives_the_same_bytes() -> None:
    first = build.build("sparks", OUT).read_bytes()
    assert first == build.build("sparks", OUT).read_bytes()


def test_a_folder_keeps_nothing_of_an_earlier_build() -> None:
    build.build("sparks", OUT)
    old = OUT / "sparks" / "textures" / "old.png"
    old.parent.mkdir(exist_ok=True)
    old.write_bytes(b"old")
    build.build("sparks", OUT)
    assert not old.exists()


def test_the_manifest_says_what_a_layer_takes() -> None:
    sheet = "Texture2D map, SamplerState map_sampler, float4 map_channel, float4 map_sheet"
    entry = build.layer("flipbook", f"// Words.\nvoid Play(inout Layer l, {sheet}, float2 tile) {{\n}}\n")
    assert entry["function"] == "Play" and entry["stage"] == "source"
    assert entry["inputs"] == [{"name": "map", "type": "flipbook"}, {"name": "tile", "type": "float2"}]
    book = build.layer(
        "fire_book", "void Play(inout Layer l, Texture2D a, SamplerState a_sampler, float4 a_sheet) {\n}\n"
    )
    assert book["inputs"] == [{"name": "a", "type": "book"}]
    whole = build.layer("ramp", "void Ramp(inout Layer l, Texture2D gradient, SamplerState gradient_sampler) {\n}\n")
    assert whole["inputs"] == [{"name": "gradient", "type": "texture"}]


def test_a_simulation_gives_two_sheets() -> None:
    body, light = (build.texture(name, OUT)[0] for name in ("column", "column_light"))
    assert (body["columns"], body["frames"], body["loop"], body["fps"]) == (4, 16, True, 10)
    assert body["channels"]["r"] == "temperature" and light["channels"]["b"] == "light"
    assert {key: body[key] for key in ("fps", "loop", "origin")} == {
        key: light[key] for key in ("fps", "loop", "origin")
    }
    once = build.texture("puff", OUT)[0]
    assert not once["loop"] and once["fps"] == 31.5  # 64 pictures have 63 steps between them


def test_a_sheet_of_lines_plays_without_an_end() -> None:
    bolt = build.texture("bolt", OUT)[0]
    assert (bolt["kind"], bolt["columns"], bolt["rows"], bolt["loop"], bolt["fps"]) == ("flipbook", 4, 2, True, 24)


@pytest.mark.parametrize("name", PIECES)
def test_a_piece_is_light_and_has_its_relief(name: str) -> None:
    piece, folder = PIECES[name], ROOT / "library" / "models"
    assert (folder / f"{name}.jpg").exists()
    data = (folder / f"{name}.glb").read_bytes()
    document = json.loads(data[20 : 20 + struct.unpack("<I", data[12:16])[0]])
    place, *_, index = document["accessors"]
    assert 0.5 * piece.triangles <= index["count"] / 3 <= 1.1 * piece.triangles
    low, high = place["min"], place["max"]
    assert max(b - a for a, b in zip(low, high, strict=True)) == pytest.approx(piece.metres, rel=0.05)
    assert low[1] == pytest.approx(0, abs=0.05 * piece.metres) if piece.stands else low[1] < 0 < high[1]
    header = (folder / f"{name}.png").read_bytes()[16:26]
    assert struct.unpack(">IIBB", header) == (piece.pixels, piece.pixels, 8, 6)


def test_the_simulations_are_those_of_their_list() -> None:
    for name, simulation in SIMULATIONS.items():
        assert (ROOT / "library" / "textures" / f"{name}.json").read_text("utf8") == text(simulation)
