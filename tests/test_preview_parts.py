"""`uzvfx preview`, one particle at a time: axes, directions, the front of a mesh, and the ways to save a texture."""

from __future__ import annotations

import json
import shutil
import struct
import zlib
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from tests.fixtures import lit, variety
from tests.fixtures.brazier_assets import png
from tests.program import BRAZIER, Picture, change, report

SPRITE = {"kind": "sprite", "material": "paint"}
GROUND = SPRITE | {"facing": "ground"}
DECAL = {"kind": "decal", "material": "paint", "depth": 30}
ALONG = SPRITE | {"facing": "velocity"}
PLAIN = {"size": 120, "color": [1, 1, 1]}
TO_X = PLAIN | {"velocity": [{"kind": "cone", "direction": [1, 0, 0], "speed": 0.01}]}

UPRIGHT = ["upper left", "upper right", "lower left", "lower right"]
# Counter-clockwise by a quarter: the upper right corner goes to the upper left.
TURNED = ["upper right", "lower right", "upper left", "lower left"]
# The top points to +X, which is to the right of the picture.
LYING = ["lower left", "upper left", "lower right", "upper right"]


def one_thing(
    folder: Path,
    render: dict[str, Any],
    init: dict[str, Any],
    material: dict[str, Any],
    shader: str = "",
    height: float = 0,
    layers: Sequence[dict[str, Any]] = (),
) -> Path:
    """The brazier with a single emitter: one particle, drawn as given, in the middle of a box of 4 m that is centred
    `height` above the floor. `shader` is the body of a layer called `layer.own`; `layers` are those of
    shaders/layers that the material takes beside it."""
    x, y, z = init.get("position", [0, 0, 0])
    init = init | {"position": [x, y, z + height]}
    shutil.copytree(BRAZIER, folder)
    source = "void Own(inout Layer l) {\n" + shader + "\n}\n"
    (folder / "shaders/own.hlsl").write_text(source, encoding="ascii", newline="\n")
    own = variety.layer("own", "Own", "output", {}) | {"sha256": "0" * 64}
    for entry in layers:
        shutil.copy(variety.LAYERS / Path(entry["file"]).name, folder / entry["file"])
    given = [own, *({**entry, "sha256": "0" * 64} for entry in layers)]
    change(folder, "manifest.json", lambda m: m["assets"].extend(given))
    emitter = {
        "id": "thing",
        "phase": "burn",
        "importance": "important",
        "space": "world",
        "spawn": {"count": 1},
        "life": 1,
        "init": init,
        "render": [render],
    }
    effect = {
        "duration": 1,
        "loop": False,
        "seed": 1,
        "bounds": {"min": [-200, -200, height - 200], "max": [200, 200, height + 200]},
        "phases": [{"id": "burn", "kind": "sustain", "start": 0, "duration": 1}],
        "emitters": [emitter],
        "materials": {"paint": {"layers": [{"layer": "layer.own"}]} | material},
    }
    (folder / "effect.json").write_text(json.dumps(effect), encoding="utf-8")
    report("pack", folder, "--update-hashes", "--out", folder.with_suffix(".uzvc"))
    return folder


# The second part is for the blend mode `distort` only.
SHOW_UV = "l.color = float3(l.uv0.x > 0.5, l.uv0.y > 0.5, 0) * 50; l.offset = float2(20, 0);"


def corners(picture: Picture, away: float = 0.04) -> list[str]:
    """What the test texture shows at the upper left, upper right, lower left and lower right of the middle."""
    names = {(0, 0): "upper left", (1, 0): "upper right", (0, 1): "lower left", (1, 1): "lower right"}
    seen = []
    for y in (0.5 - away, 0.5 + away):
        for x in (0.5 - away, 0.5 + away):
            red, green, _ = picture.at(x, y)
            seen.append(names[int(red > 180), int(green > 180)])
    return seen


# Name: renderer, start values, blend mode, height, what must be seen.
Seen = Callable[[Picture], bool]
CASES: dict[str, tuple[dict[str, Any], dict[str, Any], str, float, Seen]] = {
    "camera": (SPRITE, PLAIN, "solid", 200, lambda p: corners(p) == UPRIGHT),
    "rotation": (SPRITE, PLAIN | {"rotation": 90}, "solid", 200, lambda p: corners(p) == TURNED),
    "ground": (GROUND, PLAIN, "solid", 200, lambda p: corners(p) == LYING),
    "decal": (DECAL, PLAIN, "alpha", 0, lambda p: corners(p) == LYING),
    "velocity": (ALONG, TO_X, "solid", 200, lambda p: corners(p) == LYING),
    # The particle is at the pivot, so a sprite with the pivot at its lower left is above and to the right.
    "pivot": (SPRITE | {"pivot": [0, 0]}, PLAIN, "solid", 200, lambda p: p.at(0.6, 0.4)[0] > 100 > p.at(0.4, 0.6)[0]),
    # The floor is dark on the left and light on the right of the middle. Behind the sprite, the border is 20 cm to
    # the right.
    "distortion": (
        SPRITE,
        PLAIN,
        "distort",
        200,
        lambda p: p.at(0.515, 0.5)[0] < 50 < p.at(0.55, 0.5)[0] and p.at(0.515, 0.7)[0] > 50,
    ),
    "right is +X": (
        SPRITE,
        PLAIN | {"position": [100, 0, 0], "size": 30},
        "solid",
        200,
        lambda p: max(p.at(0.67, 0.51)) > 200,
    ),
    "up is +Z": (
        SPRITE,
        PLAIN | {"position": [0, 0, 100], "size": 30},
        "solid",
        200,
        lambda p: max(p.at(0.51, 0.38)) > 200,
    ),
}


def side_by_side[T, R](action: Callable[[T], R], items: list[T]) -> list[R]:
    """Each one is a process of its own, and four of them do not fill the machine."""
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(action, items))


@pytest.fixture(scope="module")
def pictures(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Picture]:
    folder = tmp_path_factory.mktemp("directions")

    def draw(number: int) -> Picture:
        render, init, blend, height, _ = list(CASES.values())[number]
        effect = one_thing(folder / f"case_{number}", render, init, {"blend": blend}, SHOW_UV, height)
        report("preview", effect, "--out", folder / f"out_{number}")
        return Picture(folder / f"out_{number}" / "poster.png")

    return dict(zip(CASES, side_by_side(draw, list(range(len(CASES)))), strict=True))


@pytest.mark.parametrize("name", CASES)
def test_axes_and_directions(name: str, pictures: dict[str, Picture]) -> None:
    assert CASES[name][4](pictures[name]), corners(pictures[name])


def test_a_ribbon_with_tiles_knows_how_far_along_it_a_place_is(tmp_path: Path) -> None:
    ribbon = {"kind": "ribbon", "material": "paint", "tile_length": 30}
    folder = one_thing(tmp_path / "ribbon", ribbon, {"size": 60}, {"blend": "solid"}, SHOW_UV, height=200)

    def draw_a_line(effect: dict[str, Any]) -> None:
        effect["curves"] = {"line": {"interpolation": "linear", "keys": [[0, -100, 0, 200], [1, 100, 0, 200]]}}
        effect["emitters"][0] |= {"spawn": {"rate": 30}, "init": {"size": 60, "position": {"curve": "line"}}}

    change(folder, "effect.json", draw_a_line)
    report("preview", folder, "--out", tmp_path / "out")
    picture = Picture(tmp_path / "out/poster.png")
    row = [picture.at(x / 1024, 0.48) for x in range(1024)]
    ribbon_x = [x for x, pixel in enumerate(row) if pixel[1] > 200]
    older = [x for x in ribbon_x if row[x][0] > 200]
    # The oldest particle is on the left, where the share is 1.
    assert older[0] == ribbon_x[0] and older == list(range(older[0], older[-1] + 1))
    assert 0.35 < len(older) / len(ribbon_x) < 0.65


def test_a_volume_stands_on_its_particle_and_is_looked_into(tmp_path: Path) -> None:
    """A box of 120 x 120 cm on the ground and 100 cm high. Its layer is told where the view comes in and goes out."""
    volume = {"kind": "volume", "material": "paint", "height": 100}
    inside = "all(l.enter > -0.01) && all(l.enter < 1.01) && all(l.leave > -0.01) && all(l.leave < 1.01)"
    shader = f"l.color = float3({inside}, distance(l.enter, l.leave) > 0.3, l.extent.z == 100) * 50;"
    folder = one_thing(tmp_path / "volume", volume, PLAIN, {"blend": "alpha"}, shader, height=200)
    report("preview", folder, "--out", tmp_path / "out", "--validate")
    picture = Picture(tmp_path / "out/poster.png")
    assert min(picture.at(0.5, 0.42)) > 200
    around = [picture.at(0.5, 0.62), picture.at(0.3, 0.42), picture.at(0.7, 0.42), picture.at(0.5, 0.2)]
    assert all(max(place) < 200 for place in around)


def test_the_front_of_a_mesh_is_the_side_its_file_says(tmp_path: Path) -> None:
    mesh = {"kind": "mesh", "mesh": "coal_bed", "material": "paint"}
    one_sided = {"blend": "additive", "two_sided": False}

    def coverage(roll: int) -> float:
        init = {"orientation": [roll, 0, 0], "scale": 2}
        folder = one_thing(tmp_path / f"turned_{roll}", mesh, init, one_sided, height=200)
        frames = report("preview", folder, "--out", tmp_path / f"out_{roll}")["frames"]
        return max(float(f["coverage"]) for f in frames)

    front, back = side_by_side(coverage, [0, 180])
    assert front > 0.01 and back == 0


def test_a_png_reads_the_same_in_every_encoding(tmp_path: Path) -> None:
    """The five filters of rows, 8 and 16 bits, and grey against RGB."""
    size = 16
    values = [[(x * 13 + y * 29 + x * y) % 256 for x in range(size)] for y in range(size)]

    def encode(filter_type: int, channels: int, wide: bool) -> bytes:
        step = channels * (2 if wide else 1)
        lines, before = b"", bytes(size * step)
        for row in values:
            raw = b"".join(bytes([v]) * step for v in row)
            line = bytearray()
            for i, byte in enumerate(raw):
                left, up = raw[i - step] if i >= step else 0, before[i]
                corner = before[i - step] if i >= step else 0
                near = min((left, up, corner), key=lambda g: abs(left + up - corner - g))
                line.append((byte - (0, left, up, (left + up) // 2, near)[filter_type]) & 255)
            lines, before = lines + bytes([filter_type]) + line, raw
        file = bytearray(png(size, size, channels, bytes(size * size * channels)))
        head = struct.pack(">IIBBBBB", size, size, 16 if wide else 8, {1: 0, 3: 2}[channels], 0, 0, 0)

        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

        return bytes(file[:8]) + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(lines)) + chunk(b"IEND", b"")

    def sheet(way: tuple[int, int, bool]) -> bytes:
        folder = tmp_path / "_".join(str(int(part)) for part in way)
        shutil.copytree(BRAZIER, folder)
        (folder / "textures/noise.png").write_bytes(encode(*way))
        change(folder, "manifest.json", lambda m: m["assets"][0].update(channels={"r": "noise"}))
        effect = folder / "effect.json"
        effect.write_bytes(effect.read_bytes().replace(b"noise_fine", b"noise"))
        report("pack", folder, "--update-hashes", "--out", folder.with_suffix(".uzvc"))
        report("preview", folder, "--out", folder / "preview")
        return (folder / "preview/sheet.png").read_bytes()

    ways = [(0, 1, False), (1, 3, False), (2, 1, True), (3, 3, True), (4, 3, False), (4, 1, True)]
    assert len(set(side_by_side(sheet, ways))) == 1


def test_a_pull_draws_what_is_behind_towards_its_middle(tmp_path: Path) -> None:
    """The floor is dark on one side and light on the other, and the middle of the sprite is on one of them."""

    def light(name: str, side: float, strength: float) -> float:
        layer = variety.layer("pull", "Pull", "output", {"strength": "float", "hole": "float"})
        material = {
            "blend": "distort",
            "layers": [{"layer": "layer.pull", "inputs": {"strength": strength, "hole": 0}}],
        }
        folder = one_thing(tmp_path / name, GROUND, PLAIN | {"position": [side, 0, 0]}, material, layers=[layer])
        frames = report("preview", folder, "--out", tmp_path / (name + ".out"))["frames"]
        return max((float(frame["light"]) for frame in frames), key=abs)

    assert light("dark", -30, 25) > 0 > light("light", 30, 25)
    assert light("pushed", -30, -25) < 0


def test_smoke_is_round_and_a_lamp_shines_on_it_and_through_it(tmp_path: Path) -> None:
    report("preview", lit.write(tmp_path / "lit"), "--out", tmp_path / "out")
    sheet = Picture(tmp_path / "out" / "sheet.png")

    def warmth(x: int, y: int) -> int:
        """Red over blue, at a pixel of the seventh frame."""
        red, _, blue = sheet.at((2 * 384 + x) / sheet.width, (384 + y) / sheet.height)
        return red - blue

    # Far from the lamp it has the colour of the sky, and is darker at the bottom.
    assert warmth(111, 192) < 0
    assert (
        sum(sheet.at((2 * 384 + 111) / sheet.width, (384 + y) / sheet.height)[1] * k for y, k in ((178, 1), (208, -1)))
        > 8
    )
    # The lamp is below the second one, and behind the third, which is thin.
    assert warmth(246, 207) > 30 and warmth(246, 180) < 10
    assert warmth(180, 192) > 60
