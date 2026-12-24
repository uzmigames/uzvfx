"""The vendoring tool: import, record of a change, and every disagreement that `check` reports."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from tools.vendoring import vendor

COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A thirdparty folder imported from a made-up UzPainter commit."""

    def git(_repository: Path, *arguments: str) -> bytes:
        if arguments[0] == "log":
            return f"{COMMIT} 2026-12-20T10:00:00-03:00\n".encode()
        package = arguments[-1]
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for name, data in {"LICENSE": b"licence\r\n", "src/a.cpp": b"int a;\n"}.items():
                member = tarfile.TarInfo(f"{package}/{name}")
                member.size = len(data)
                tar.addfile(member, io.BytesIO(data))
        return archive.getvalue()

    monkeypatch.setattr(vendor, "git", git)
    assert vendor.import_packages(tmp_path, Path("painter"), "HEAD") == list(vendor.PACKAGES)
    assert vendor.check(tmp_path) == []
    return tmp_path


def test_import_keeps_bytes_and_origin_and_skips_what_is_here(folder: Path) -> None:
    assert (folder / "volk/LICENSE").read_bytes() == b"licence\r\n"
    assert vendor.load(folder)["packages"]["volk"]["commit"] == COMMIT
    (folder / "volk/src/a.cpp").write_bytes(b"int b;\n")
    assert vendor.import_packages(folder, Path("painter"), "HEAD") == []
    assert (folder / "volk/src/a.cpp").read_bytes() == b"int b;\n"


def test_check_reports_changed_missing_and_unknown_files(folder: Path) -> None:
    (folder / "volk/src/a.cpp").write_bytes(b"int b;\n")
    (folder / "volk/LICENSE").unlink()
    (folder / "vma/new.h").write_bytes(b"")
    (folder / "other").mkdir()
    assert sorted(vendor.check(folder)) == [
        "other: not a vendored package",
        "vma/new.h: not in the manifest",
        "volk/LICENSE: missing",
        "volk/src/a.cpp: differs from its record",
    ]


def test_a_package_from_its_authors_is_checked_like_the_others(folder: Path) -> None:
    with pytest.raises(SystemExit, match="no files"):
        vendor.add(folder, "imgui", "https://example.org", COMMIT, "2026-12-24")
    (folder / "imgui").mkdir()
    (folder / "imgui/imgui.h").write_bytes(b"int c;\r\n")
    assert vendor.check(folder) == ["imgui: not a vendored package"]
    vendor.add(folder, "imgui", "https://example.org", COMMIT, "2026-12-24")
    assert vendor.check(folder) == []
    assert vendor.load(folder)["packages"]["imgui"]["source"] == "https://example.org"
    (folder / "imgui/imgui.h").write_bytes(b"int d;\n")
    assert vendor.check(folder) == ["imgui/imgui.h: differs from its record"]
    with pytest.raises(SystemExit, match="already"):
        vendor.add(folder, "imgui", "https://example.org", COMMIT, "2026-12-24")


def test_a_recorded_change_must_be_named_and_described(folder: Path) -> None:
    (folder / "volk/src/a.cpp").write_bytes(b"int b;\n")
    vendor.record(folder, "volk/src/a.cpp", ["UZV-MOD-001"])
    assert vendor.check(folder) == [
        "volk/src/a.cpp: does not name UZV-MOD-001",
        "UZV-MOD-001: used, but not described in MODIFICATIONS.md",
    ]
    (folder / "volk/src/a.cpp").write_bytes(b"int b;  // UZV-MOD-001\n")
    vendor.record(folder, "volk/src/a.cpp", ["UZV-MOD-001"])
    log = folder / "MODIFICATIONS.md"
    log.write_text("## UZV-MOD-001: b\n", encoding="utf-8")
    assert vendor.check(folder) == []
    log.write_text("## UZV-MOD-001: b\n\n## UZV-MOD-002: c\n", encoding="utf-8")
    assert vendor.check(folder) == ["UZV-MOD-002: described, but no file uses it"]


def test_record_refuses_a_file_that_is_not_vendored(folder: Path) -> None:
    with pytest.raises(SystemExit):
        vendor.record(folder, "volk/none.h", ["UZV-MOD-001"])


def test_the_vendored_files_agree_with_their_record() -> None:
    assert vendor.check(vendor.ROOT / "thirdparty") == []
