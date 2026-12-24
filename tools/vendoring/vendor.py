"""Third-party code of UzVFX: copied from UzPainter or from its authors, with its origin and a hash per file.

    python tools/vendoring/vendor.py import --painter <UzPainter checkout> [--commit HEAD]
    python tools/vendoring/vendor.py add <package> --source <address> --commit <commit> --date <date>
    python tools/vendoring/vendor.py record <package>/<file> UZV-MOD-001
    python tools/vendoring/vendor.py check

`import` reads the files from a commit of UzPainter, never from its working tree, and skips a package that is
already here: to take a newer one, delete its folder first. `add` registers the files of a folder that came
from somewhere else, as they are. `record` registers a file changed in this
repository; the change must be described in thirdparty/MODIFICATIONS.md and the file must name it. `check`
fails when any file differs from its record.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

PACKAGES = (
    "uzengine-render-core",
    "agility",
    "d3d12ma",
    "directx-headers",
    "directxmath",
    "dxc",
    "spdlog",
    "spirv-reflect",
    "tracy",
    "vma",
    "volk",
    "vulkan-headers",
    "zlib",
)

MOD_ID = re.compile(r"UZV-MOD-\d{3}")
OWN_FILES = {"MANIFEST.json", "MODIFICATIONS.md"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(folder: Path) -> dict[str, Any]:
    path = folder / "MANIFEST.json"
    if not path.exists():
        return {"format": 1, "packages": {}}
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def save(folder: Path, manifest: dict[str, Any]) -> None:
    text = json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    (folder / "MANIFEST.json").write_text(text, encoding="utf-8", newline="\n")


def git(repository: Path, *arguments: str) -> bytes:
    command = ["git", "-c", "core.autocrlf=false", "-C", str(repository), *arguments]
    return subprocess.run(command, check=True, capture_output=True).stdout


def import_packages(folder: Path, painter: Path, ref: str) -> list[str]:
    """Copies the packages that are not here yet; returns their names."""
    commit, date = git(painter, "log", "-1", "--format=%H %cI", ref).decode().split()
    manifest = load(folder)
    imported = []
    for package in PACKAGES:
        if (folder / package).exists():
            continue
        archive = git(painter, "archive", "--format=tar", commit, f"thirdparty/{package}")
        files = {}
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                source = tar.extractfile(member)
                if source is None:
                    continue
                data = source.read()
                relative = member.name.removeprefix(f"thirdparty/{package}/")
                target = folder / package / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                files[relative] = sha256(data)
        manifest["packages"][package] = {
            "source": f"UzPainter thirdparty/{package}",
            "commit": commit,
            "date": date,
            "files": files,
            "modified": {},
        }
        imported.append(package)
    save(folder, manifest)
    return imported


def add(folder: Path, package: str, source: str, commit: str, date: str) -> None:
    manifest, base = load(folder), folder / package
    if package in manifest["packages"]:
        raise SystemExit(f"{package} is already in the manifest")
    files = {p.relative_to(base).as_posix(): sha256(p.read_bytes()) for p in sorted(base.rglob("*")) if p.is_file()}
    if not files:
        raise SystemExit(f"{package} has no files")
    entry = {"source": source, "commit": commit, "date": date, "files": files, "modified": {}}
    manifest["packages"][package] = entry
    save(folder, manifest)


def record(folder: Path, file: str, ids: list[str]) -> None:
    package, _, relative = file.replace("\\", "/").partition("/")
    manifest = load(folder)
    entry = manifest["packages"].get(package)
    if entry is None or relative not in entry["files"]:
        raise SystemExit(f"{file} is not a vendored file")
    entry["modified"][relative] = {"ids": sorted(ids), "sha256": sha256((folder / file).read_bytes())}
    save(folder, manifest)


def check(folder: Path) -> list[str]:
    """Every disagreement between the files, the manifest and the log of changes."""
    problems = []
    manifest = load(folder)
    log_path = folder / "MODIFICATIONS.md"
    log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    described = set(re.findall(r"^## (UZV-MOD-\d{3})", log, re.MULTILINE))
    used = set()
    for package, entry in manifest["packages"].items():
        base = folder / package
        present = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}
        problems += [f"{package}/{name}: missing" for name in sorted(entry["files"].keys() - present)]
        problems += [f"{package}/{name}: not in the manifest" for name in sorted(present - entry["files"].keys())]
        for name in sorted(present & entry["files"].keys()):
            data = (base / name).read_bytes()
            change = entry["modified"].get(name)
            expected = change["sha256"] if change else entry["files"][name]
            if sha256(data) != expected:
                problems.append(f"{package}/{name}: differs from its record")
            if change:
                used.update(change["ids"])
                named = set(MOD_ID.findall(data.decode("utf-8", errors="replace")))
                problems += [f"{package}/{name}: does not name {i}" for i in change["ids"] if i not in named]
    known = manifest["packages"].keys() | OWN_FILES
    problems += [f"{p.name}: not a vendored package" for p in sorted(folder.iterdir()) if p.name not in known]
    problems += [f"{i}: used, but not described in MODIFICATIONS.md" for i in sorted(used - described)]
    problems += [f"{i}: described, but no file uses it" for i in sorted(described - used)]
    return problems


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import")
    importer.add_argument("--painter", type=Path, required=True)
    importer.add_argument("--commit", default="HEAD")
    adder = commands.add_parser("add")
    adder.add_argument("package")
    for origin in ("--source", "--commit", "--date"):
        adder.add_argument(origin, required=True)
    recorder = commands.add_parser("record")
    recorder.add_argument("file")
    recorder.add_argument("ids", nargs="+")
    commands.add_parser("check")
    options = parser.parse_args(arguments)
    folder = ROOT / "thirdparty"
    if options.command == "import":
        folder.mkdir(exist_ok=True)
        print("imported:", ", ".join(import_packages(folder, options.painter, options.commit)) or "nothing new")
    elif options.command == "add":
        add(folder, options.package, options.source, options.commit, options.date)
    elif options.command == "record":
        record(folder, options.file, options.ids)
    problems = check(folder)
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"thirdparty: {len(problems)} problems")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
