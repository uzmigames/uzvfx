"""The single file: same bytes for the same content, readable by others, and hostile archives refused."""

from __future__ import annotations

import json
import shutil
import struct
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.program import BRAZIER, report, run


@pytest.fixture(scope="module")
def packed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("packed") / "brazier.uzvc"
    assert report("pack", BRAZIER, "--out", path)["warnings"] == []
    return path


def contents(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_two_packs_and_a_pack_of_the_unpacked_folder_are_identical(packed: Path, tmp_path: Path) -> None:
    again, folder, third = tmp_path / "again.uzvc", tmp_path / "folder", tmp_path / "third.uzvc"
    report("pack", BRAZIER, "--out", again)
    assert again.read_bytes() == packed.read_bytes()
    report("unpack", packed, "--out", folder)
    report("pack", folder, "--out", third)
    assert third.read_bytes() == packed.read_bytes()


def test_the_way_json_was_typed_does_not_change_the_package(packed: Path, tmp_path: Path) -> None:
    folder = tmp_path / "typed"
    shutil.copytree(BRAZIER, folder)
    for name in ("manifest.json", "effect.json"):
        document = json.loads((folder / name).read_bytes())
        shuffled = dict(reversed(document.items()))
        (folder / name).write_text(json.dumps(shuffled, indent=7), encoding="utf-8")
    report("pack", folder, "--out", tmp_path / "typed.uzvc")
    assert (tmp_path / "typed.uzvc").read_bytes() == packed.read_bytes()


def test_python_opens_the_package_and_finds_the_same_files(packed: Path) -> None:
    with zipfile.ZipFile(packed) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
        assert names == sorted(names)
        source = contents(BRAZIER)
        assert set(names) == set(source)
        for entry in archive.infolist():
            assert entry.date_time == (1980, 1, 1, 0, 0, 0)
            assert entry.compress_type == (
                zipfile.ZIP_STORED if entry.filename.endswith(".png") else zipfile.ZIP_DEFLATED
            )
            if entry.filename.endswith(".json"):
                assert json.loads(archive.read(entry)) == json.loads(source[entry.filename])
            else:
                assert archive.read(entry) == source[entry.filename]


def test_a_package_written_by_another_tool_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "other.uzvc"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, data in contents(BRAZIER).items():
            archive.writestr(name, data)
    assert report("validate", path)["errors"] == []


def test_inspect_describes_folder_and_file_alike(packed: Path) -> None:
    file, folder = report("inspect", packed), report("inspect", BRAZIER)
    for field in ("id", "name", "category", "tags", "importance", "effect"):
        assert file[field] == folder[field]
    effect = file["effect"]
    assert [e["id"] for e in effect["emitters"]][:2] == ["coals", "smoke"]
    assert effect["render_passes"] == 7 and effect["parameters"] == ["intensity", "tint"]
    # coals 1, smoke 5 x 3.2, body 26 x 1.1, core 14 x 0.6, embers 18 x 1.8, heat 4 x 1.4, glow 1
    assert effect["particles_at_most"] == 93
    assert file["packed_bytes"] == packed.stat().st_size


def test_working_files_stay_out(packed: Path, tmp_path: Path) -> None:
    folder = tmp_path / "with_sources"
    shutil.copytree(BRAZIER, folder)
    (folder / "sources").mkdir()
    (folder / "sources" / "Flame v2.blend").write_bytes(b"x")
    # What `preview` writes beside the three files that do enter.
    (folder / "preview").mkdir(exist_ok=True)
    for name in ("breakdown.png", "game.png", "preview.log"):
        (folder / "preview" / name).write_bytes(b"x")
    result = report("pack", folder, "--out", tmp_path / "out.uzvc")
    assert result["left_out"] == [
        "preview/breakdown.png",
        "preview/game.png",
        "preview/preview.log",
        "sources/Flame v2.blend",
    ]
    assert (tmp_path / "out.uzvc").read_bytes() == packed.read_bytes()


def test_a_changed_asset_needs_its_new_hash(tmp_path: Path) -> None:
    folder, out = tmp_path / "changed", tmp_path / "changed.uzvc"
    shutil.copytree(BRAZIER, folder)
    shader = folder / "shaders" / "opacity.hlsl"
    shader.write_bytes(shader.read_bytes() + b"// changed\n")
    errors = report("pack", folder, "--out", out, status=2)["errors"]
    assert [e["file"] for e in errors] == ["manifest.json"] and "'shaders/opacity.hlsl'" in errors[0]["message"]
    assert not out.exists()
    assert report("pack", folder, "--out", out, "--update-hashes")["updated_hashes"] == ["shaders/opacity.hlsl"]
    assert report("pack", folder, "--out", out, "--update-hashes")["updated_hashes"] == []


def test_unpack_never_writes_over_something(packed: Path, tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_text("mine", encoding="utf-8")
    result = run("unpack", packed, "--out", tmp_path)
    assert result.returncode == 1 and "not an empty folder" in result.stderr
    assert contents(tmp_path) == {"keep.txt": b"mine"}


# ── hostile archives ───────────────────────────────────────────────────────


def archive(entries: list[tuple[str, bytes]], method: int = 0) -> bytearray:
    """A ZIP written by hand, so that every field can be wrong."""
    body, directory = bytearray(), bytearray()
    for name, data in entries:
        packed_data = data
        if method == 8:
            packer = zlib.compressobj(9, zlib.DEFLATED, -15)
            packed_data = packer.compress(data) + packer.flush()
        text = name.encode()
        fields = struct.pack(
            "<HHHIIIIHH", 20, 0, method, 0x210000, zlib.crc32(data), len(packed_data), len(data), len(text), 0
        )
        directory += b"PK\1\2" + struct.pack("<H", 20) + fields + struct.pack("<HHHII", 0, 0, 0, 0, len(body)) + text
        body += b"PK\3\4" + fields + text + packed_data
    end = struct.pack("<HHHHIIH", 0, 0, len(entries), len(entries), len(directory), len(body), 0)
    return body + directory + b"PK\5\6" + end


def patched(data: bytearray, where: bytes, offset: int, form: str, value: int) -> bytearray:
    """`data` with one field changed, at `offset` from the last place where `where` appears."""
    struct.pack_into(form, data, data.rindex(where) + offset, value)
    return data


ONE = [("effect.json", b"{}")]
CENTRAL, END = b"PK\1\2", b"PK\5\6"

HOSTILE: dict[str, tuple[Callable[[], bytes | bytearray], str]] = {
    "parent folder": (lambda: archive([("../evil.json", b"{}")]), "wrong character"),
    "absolute path": (lambda: archive([("/evil.json", b"{}")]), "wrong character"),
    "drive letter": (lambda: archive([("c:/evil.json", b"{}")]), "only a-z"),
    "backslash": (lambda: archive([("a\\..\\evil.json", b"{}")]), "only a-z"),
    "upper case": (lambda: archive([("Effect.json", b"{}")]), "only a-z"),
    "device name": (lambda: archive([("textures/nul.png", b"")]), "device name"),
    "empty name": (lambda: archive([("", b"")]), "1 to 100 characters"),
    "folder entry": (lambda: archive([("textures/", b"")]), "wrong character"),
    "same name twice": (lambda: archive([*ONE, *ONE]), "twice"),
    "too many files": (lambda: archive([(f"f{i}", b"") for i in range(257)]), "more than 256 files"),
    "compression bomb": (lambda: archive([("effect.json", bytes(2 << 20))], 8), "more than 250 times"),
    "size that lies": (
        lambda: patched(archive([("effect.json", b"x" * 500)], 8), CENTRAL, 24, "<I", 90),
        "data is damaged",
    ),
    "huge size": (lambda: patched(archive(ONE, 8), CENTRAL, 24, "<I", 300 << 20), "larger than 256 MiB"),
    "wrong checksum": (lambda: patched(archive(ONE), CENTRAL, 16, "<I", 1), "checksum"),
    "encrypted": (lambda: patched(archive(ONE), CENTRAL, 8, "<H", 1), "encrypted"),
    "other method": (lambda: patched(archive(ONE), CENTRAL, 10, "<H", 12), "method 12"),
    "two entries on one": (
        lambda: patched(archive([*ONE, ("b", b"{}")]), CENTRAL, 42, "<I", 0),
        "not where the directory says",
    ),
    "entry past the end": (
        lambda: patched(archive(ONE), CENTRAL, 42, "<I", 0x7FFFFFFF),
        "not where the directory says",
    ),
    "other local name": (lambda: archive(ONE).replace(b"effect.json", b"effecT.json", 1), "another name"),
    "directory elsewhere": (lambda: patched(archive(ONE), END, 16, "<I", 3), "not where it says"),
    "fewer entries than told": (
        lambda: patched(patched(archive(ONE), END, 8, "<H", 2), END, 10, "<H", 2),
        "directory is damaged",
    ),
    "more entries than told": (
        lambda: patched(patched(archive([*ONE, ("b", b"")]), END, 8, "<H", 1), END, 10, "<H", 1),
        "damaged",
    ),
    "bytes after the end": (lambda: archive(ONE) + b"x", "no directory"),
    "cut short": (lambda: archive(ONE)[:-5], "no directory"),
    "not an archive": (lambda: b"hello", "no directory"),
    "empty file": (lambda: b"", "no directory"),
}


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_archives_are_refused_and_nothing_is_written(name: str, tmp_path: Path) -> None:
    make, message = HOSTILE[name]
    path, folder = tmp_path / "hostile.uzvc", tmp_path / "out"
    path.write_bytes(make())
    errors = report("unpack", path, "--out", folder, status=2)["errors"]
    assert len(errors) == 1 and message in errors[0]["message"], errors
    assert [p.name for p in tmp_path.iterdir()] == ["hostile.uzvc"]


def test_every_single_damaged_byte_is_noticed_or_harmless(packed: Path, tmp_path: Path) -> None:
    """Never a crash: a package with one byte changed is refused, or has the same content."""
    original = packed.read_bytes()
    path = tmp_path / "damaged.uzvc"
    for position in range(0, len(original), len(original) // 60):
        damaged = bytearray(original)
        damaged[position] ^= 0xFF
        path.write_bytes(damaged)
        result = run("validate", path)
        assert result.returncode in (0, 2), (position, result.returncode, result.stderr)
        if result.returncode == 0:
            with zipfile.ZipFile(path) as changed, zipfile.ZipFile(packed) as good:
                assert all(changed.read(n) == good.read(n) for n in good.namelist()), position
