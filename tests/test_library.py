"""The samples of library/: each one is built from its source, keeps the rules of the format, and moves as it should.

They are built where `python -m library.build` puts them, so a texture is generated only when its source changed.
"""

from __future__ import annotations

import pytest

from library import build
from tests.program import ROOT, report

OUT = ROOT / "zig-out" / "library"


@pytest.mark.parametrize("name", build.names())
def test_a_sample_passes_the_review(name: str) -> None:
    result = report("review", build.build(name, OUT), "--out", OUT / f"{name}.ours")
    assert result["errors"] == []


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
    whole = build.layer("ramp", "void Ramp(inout Layer l, Texture2D gradient, SamplerState gradient_sampler) {\n}\n")
    assert whole["inputs"] == [{"name": "gradient", "type": "texture"}]
