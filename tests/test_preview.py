"""`uzvfx preview`: whole effects are equal in every run, and refused when they cannot be drawn right."""

from __future__ import annotations

import json
import shutil
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

from tests.fixtures import lit, parity, variety
from tests.program import BRAZIER, change, report


@pytest.fixture(scope="module")
def brazier(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("brazier")
    return out, report("preview", BRAZIER, "--out", out, "--breakdown", "--validate")


def test_brazier_is_whole_in_every_frame(brazier: tuple[Path, dict[str, Any]]) -> None:
    out, result = brazier
    assert result["errors"] == [] and result["warnings"] == []
    frames = result["frames"]
    assert [f["time"] for f in frames] == [i / 4 for i in range(16)]
    # The coals and the light live exactly one period: the next ones take over without a gap.
    assert all(f["particles"] > 60 and f["coverage"] > 0.01 and f["light"] > 0.1 for f in frames)
    assert result["particles_at_most"] >= max(f["particles"] for f in frames)
    sizes = {"sheet.png": (1536, 1536), "poster.png": (1024, 1024), "game.png": (1280, 720)}
    assert set(sizes) < set(result["files"])
    for name, size in sizes.items():
        assert struct.unpack(">II", (out / name).read_bytes()[16:24]) == size


def test_the_file_and_another_run_give_the_same_bytes(brazier: tuple[Path, dict[str, Any]], tmp_path: Path) -> None:
    out, _ = brazier
    report("pack", BRAZIER, "--out", tmp_path / "b.uzvc")
    report("preview", tmp_path / "b.uzvc", "--out", tmp_path / "again", "--breakdown")
    for name in ("sheet.png", "poster.png", "game.png", "breakdown.png", "report.json"):
        assert (tmp_path / "again" / name).read_bytes() == (out / name).read_bytes(), name
    # Without the option, nothing of the earlier run stays beside the new pictures.
    report("preview", BRAZIER, "--out", tmp_path / "again")
    assert not (tmp_path / "again/breakdown.png").exists()


def test_breakdown_shows_every_emitter_and_what_each_layer_does(brazier: tuple[Path, dict[str, Any]]) -> None:
    parts = {part["shows"]: part for part in brazier[1]["breakdown"]}
    effect = json.loads((BRAZIER / "effect.json").read_bytes())
    everything = parts["everything"]
    for emitter in effect["emitters"]:
        only, without = parts["only " + emitter["id"]], parts["no " + emitter["id"]]
        assert only != without
        if emitter["id"] != "glow":  # a light is seen on the floor, which belongs to the scene
            assert only["coverage"] > 0 and without != everything
    for material, content in effect["materials"].items():
        assert parts["material " + material]["coverage"] > 0
        for layer in content["layers"]:
            assert f"{material} no {layer['layer'].removeprefix('layer.')}" in parts
    flame = parts["material flame"]
    assert parts["flame no radial_mask"]["coverage"] > 1.5 * flame["coverage"]
    assert parts["flame no erosion"]["coverage"] > flame["coverage"]
    assert parts["flame no coverage"]["light"] != flame["light"]
    assert parts["heat no refraction"]["coverage"] == 0


def test_a_material_is_shown_without_the_others_of_its_emitter(tmp_path: Path) -> None:
    folder = tmp_path / "two"
    shutil.copytree(BRAZIER, folder)

    def add_a_bright_twin(effect: dict[str, Any]) -> None:
        effect["materials"]["twin"] = effect["materials"]["ember"]
        effect["emitters"][1]["render"].append({"kind": "sprite", "material": "twin"})

    change(folder, "effect.json", add_a_bright_twin)
    result = report("preview", folder, "--out", tmp_path / "out", "--breakdown")
    parts = {part["shows"]: part for part in result["breakdown"]}
    # Both belong to the emitter `smoke` alone.
    assert parts["material smoke"]["light"] < 0 < parts["material twin"]["light"]


def test_a_changed_curve_is_seen_and_compiles_nothing(brazier: tuple[Path, dict[str, Any]], tmp_path: Path) -> None:
    folder = tmp_path / "changed"
    shutil.copytree(BRAZIER, folder)

    def erode_sooner(effect: dict[str, Any]) -> None:
        effect["curves"]["erode"]["keys"] = [[0, 0.4], [0.3, 0.6], [1, 0.95]]

    change(folder, "effect.json", erode_sooner)
    result = report("preview", folder, "--out", tmp_path / "out")
    assert result["shaders"]["compiled"] == 0
    assert (tmp_path / "out/sheet.png").read_bytes() != (brazier[0] / "sheet.png").read_bytes()
    before = [f["coverage"] for f in brazier[1]["frames"]]
    assert all(after["coverage"] < 0.9 * was for after, was in zip(result["frames"], before, strict=True))


def test_every_renderer_draws_without_debug_messages(tmp_path: Path) -> None:
    folder = variety.write(tmp_path / "variety")
    result = report("preview", folder, "--out", tmp_path / "out", "--breakdown", "--validate")
    assert [w["message"] for w in result["warnings"]] == [
        f"nothing uses 'layer.{x}'" for x in ("mask", "refraction", "soft_depth", "wobble")
    ]
    frames = result["frames"]
    # The swing starts at 0.1 s; the event comes when the timed part of 1.2 s is over; then all of it ends.
    assert frames[0]["particles"] == 0 and frames[0]["coverage"] == 0 and "bounds" not in frames[0]
    assert frames[1]["coverage"] > 0
    quiet, hit = (next(f for f in frames if f["time"] >= t) for t in (1.0, 1.2))
    assert quiet["particles"] <= 1 and hit["particles"] >= 14
    assert 1.2 + 0.8 <= result["seconds"] <= 1.2 + 1.2
    parts = {part["shows"]: part for part in result["breakdown"]}
    for name in ("ring", "pieces", "shell", "puff", "mark", "haze"):
        assert parts["only " + name]["coverage"] > 0, name
    assert parts["only mark"]["light"] < 0  # the scorched floor is darker
    assert parts["shell no fresnel"]["light"] > parts["material shell"]["light"]
    assert parts["puff no flipbook"]["light"] > parts["material puff"]["light"]


def test_simulated_sheets_and_reliefs_draw(tmp_path: Path) -> None:
    def parts(folder: Path) -> dict[str, float]:
        result = report("preview", folder, "--out", folder.with_suffix(".out"), "--breakdown", "--validate")
        known = ("nothing uses", "is unusual", "leave the box")
        assert not [w for w in result["warnings"] if not any(text in w["message"] for text in known)]
        return {part["shows"]: part["light"] * part["coverage"] for part in result["breakdown"]}

    light = parts(lit.write(tmp_path / "lit"))
    whole = light["material molten"]
    assert light["molten no seams"] < whole and light["molten no rim"] < whole
    for layer in ("molten no carved", "molten no skin"):
        assert abs(light[layer] - whole) > 0.02 * whole, layer
    assert light["cloud no burn"] < light["material cloud"]
    for layer in ("pool no waves", "pool no water", "drop no lens", "drop no clear"):
        drawn = light["material " + layer.split()[0]]
        assert abs(light[layer] - drawn) > 0.02 * drawn, layer
    assert light["only fog"]
    light = parts(parity.write(tmp_path / "parity"))
    assert light["smoke_book no burn"] < light["material smoke_book"]
    assert light["fire_book no fire_book"] != light["material fire_book"] > 0
    assert light["tail no tail"] > light["material tail"] and light["tear no tear"] > light["material tear"]
    for layer in ("polar no polar", "strike no strike", "strike no filament", "brand no brand"):
        drawn = light["material " + layer.split()[0]]
        assert abs(light[layer] - drawn) > 0.02 * drawn, layer


def refuse(folder: Path, out: Path) -> dict[str, Any]:
    report("pack", folder, "--update-hashes", "--out", folder.with_suffix(".uzvc"))
    errors = report("preview", folder, "--out", out, status=2)["errors"]
    assert len(errors) == 1
    error: dict[str, Any] = errors[0]
    return error


def test_the_cost_is_that_of_the_effect_in_a_game(tmp_path: Path) -> None:
    folder = variety.write(tmp_path / "variety")
    cost = report("preview", folder, "--out", tmp_path / "out", "--cost")["cost"]
    assert (cost["width"], cost["height"], len(cost["frames"])) == (1920, 1080, 16)
    assert cost["milliseconds"] == cost["frames"][cost["frame"]] == max(cost["frames"]) > 0
    assert min(cost["frames"]) < cost["milliseconds"] / 4, "nothing is there at the beginning"
    assert set(cost["emitters"]) == {emitter["id"] for emitter in variety.effect()["emitters"]}


def test_what_cannot_be_drawn_is_refused_with_its_file(tmp_path: Path) -> None:
    def copy(name: str) -> Path:
        shutil.copytree(BRAZIER, tmp_path / name)
        return tmp_path / name

    folder = copy("shader")
    path = folder / "shaders/erosion.hlsl"
    path.write_bytes(path.read_bytes().replace(b"smoothstep(threshold", b"undeclared(threshold"))
    error = refuse(folder, tmp_path / "out")
    assert "shaders/erosion.hlsl:4" in error["message"] and "undeclared" in error["message"]

    folder = copy("pixels")
    data = bytearray((folder / "textures/noise.png").read_bytes())
    data[len(data) // 2] ^= 0xFF
    (folder / "textures/noise.png").write_bytes(data)
    assert refuse(folder, tmp_path / "out") == {
        "file": "textures/noise.png",
        "path": "",
        "message": "has damaged pixels",
    }

    folder = copy("exr")
    (folder / "textures/noise.png").unlink()
    (folder / "textures/noise.exr").write_bytes(b"\x76\x2f\x31\x01" + bytes(64))
    change(folder, "manifest.json", lambda m: m["assets"][0].update(file="textures/noise.exr"))
    error = refuse(folder, tmp_path / "out")
    assert error["file"] == "textures/noise.exr" and "OpenEXR" in error["message"]

    folder = copy("many")
    change(folder, "effect.json", lambda e: e["emitters"][1]["spawn"].update(rate=1000000))
    error = refuse(folder, tmp_path / "out")
    assert error["file"] == "effect.json" and "too much to simulate" in error["message"]


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        (b'"indices":3', b'"indices":9', "names something it does not have"),
        (b'"count":25', b'"count":99', "beyond its end"),
        (b'"nodes":[0]', b'"nodes":[-1]', "names something it does not have"),
        (b'"componentType":5123', b'"componentType":5122', "unknown type"),
        (b'"nodes":[{"mesh":0', b'"nodes":[{"mesh":""', "wrong type"),
        (b'"name":"coal_bed"', b'"children":[0]  ', "two parents, or inside itself"),
        (b'"nodes":[{"mesh":0', b'"nodes":[{"children":[1,1]},{"mesh":0', "two parents, or inside itself"),
        (b'"nodes":[{"mesh":0', b'"nodes":[{"scale":[1e39,1,1],"mesh":0', "not a number"),
    ],
)
def test_a_damaged_mesh_is_refused(tmp_path: Path, before: bytes, after: bytes, reason: str) -> None:
    folder = tmp_path / "mesh"
    shutil.copytree(BRAZIER, folder)
    path = folder / "models/coal_bed.glb"
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    text = data[20 : 20 + size].rstrip(b" ")
    assert before in text
    text = text.replace(before, after, 1)
    text += b" " * (-len(text) % 4)
    rest = data[20 + size :]
    body = struct.pack("<I4s", len(text), b"JSON") + text + rest
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)
    error = refuse(folder, tmp_path / "out")
    assert error["file"] == "models/coal_bed.glb" and reason in error["message"]


def test_a_failed_run_leaves_no_picture_of_an_earlier_one(tmp_path: Path) -> None:
    folder, out = tmp_path / "effect", tmp_path / "out"
    shutil.copytree(BRAZIER, folder)
    out.mkdir()
    for name in ("poster.png", "sheet.png", "game.png", "breakdown.png"):
        (out / name).write_bytes(b"old")
    change(folder, "effect.json", lambda e: e["emitters"][1]["spawn"].update(rate=1000000))
    refuse(folder, out)
    assert sorted(p.name for p in out.iterdir()) == ["preview.log", "report.json"]


def test_work_and_memory_are_limited_before_they_are_spent(tmp_path: Path) -> None:
    def refused(name: str, edit: Any) -> str:
        folder = tmp_path / name
        shutil.copytree(BRAZIER, folder)
        edit(folder)
        return str(refuse(folder, tmp_path / "out")["message"])

    def short_lives(folder: Path) -> None:
        change(folder, "effect.json", lambda e: e["emitters"][1].update(spawn={"rate": 1e9}, life=1e-9))

    assert "too much to simulate" in refused("births", short_lives)

    def wide_textures(folder: Path) -> None:
        # Black pictures of 8192 x 8192, which are small as files and large in memory.
        side = 8192
        data = b"\x89PNG\r\n\x1a\n"
        header = struct.pack(">IIBBBBB", side, side, 1, 0, 0, 0, 0)
        for kind, content in (
            (b"IHDR", header),
            (b"IDAT", zlib.compress(bytes((side // 8 + 1) * side))),
            (b"IEND", b""),
        ):
            data += struct.pack(">I", len(content)) + kind + content + struct.pack(">I", zlib.crc32(kind + content))
        manifest = json.loads((folder / "manifest.json").read_bytes())
        for i in range(4):
            (folder / f"textures/wide_{i}.png").write_bytes(data)
            wide = {"id": f"wide_{i}", "file": f"textures/wide_{i}.png", "channels": {"r": "noise"}}
            manifest["assets"].append(manifest["assets"][0] | wide)
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    assert "above 2 GiB" in refused("textures", wide_textures)

    def many_inputs(folder: Path) -> None:
        def edit(effect: dict[str, Any]) -> None:
            del effect["tiers"]
            effect.update(loop=False, duration=0.1, phases=[effect["phases"][0] | {"duration": 0.1}])
            smoke = effect["emitters"][1] | {"spawn": {"count": 10000}, "life": 0.1}
            smoke["render"] = [{"kind": "sprite", "material": "flame"}] * 8
            effect["emitters"] = [smoke | {"id": f"smoke_{i}"} for i in range(9)]

        change(folder, "effect.json", edit)

    assert "too much to draw" in refused("inputs", many_inputs)


def test_breakdown_of_the_largest_effect_fits_a_texture(tmp_path: Path) -> None:
    folder = tmp_path / "large"
    shutil.copytree(BRAZIER, folder)

    def grow(effect: dict[str, Any]) -> None:
        del effect["tiers"]
        ember = next(e for e in effect["emitters"] if e["id"] == "embers")
        layers = effect["materials"]["ember"]["layers"]
        effect["materials"] = {f"m{i}": effect["materials"]["ember"] | {"layers": layers[:1] * 11} for i in range(2)}
        effect["emitters"] = [
            ember | {"id": f"e{i}", "spawn": {"count": 1}, "render": [{"kind": "sprite", "material": f"m{i % 2}"}]}
            for i in range(32)
        ]

    change(folder, "effect.json", grow)
    result = report("preview", folder, "--out", tmp_path / "out", "--breakdown")
    assert len(result["breakdown"]) == 1 + 2 * 32 + 2 * 12


def test_particles_outside_the_box_are_a_warning(tmp_path: Path) -> None:
    folder = tmp_path / "small"
    shutil.copytree(BRAZIER, folder)
    change(folder, "effect.json", lambda e: e["bounds"].update(max=[20, 20, 100]))
    result = report("preview", folder, "--out", tmp_path / "out")
    assert [w["path"] for w in result["warnings"]] == ["/bounds"]
    assert result["bounds"]["measured"]["max"][2] > 100
