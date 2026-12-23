"""Which way of re-exporting a Niagara system survives? Host side: python -B replacement_proof.py [method ...]

Each method exports versions 2, 3, 1, 2 and 3 over version 1, which a level and a Blueprint use, and stops at its first
failure. After each export a new process reads everything back. When every method runs, the result goes to EVIDENCE.
Everything is written to /Game/Proof of the spike project, which git ignores; the folder is emptied at the start.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host  # noqa: E402

PROJECT = ROOT / "spikes/niagara-headless/NiagaraHeadless.uproject"
EVIDENCE = ROOT / "docs/analysis/uzvfx-foundation/evidence/niagara-replacement.json"
CONTENT = PROJECT.parent / "Content"
ORDER = (2, 3, 1, 2, 3)
Step = tuple[str, dict[str, Any]]


class Method:
    """One folder with a system, a level and a Blueprint, and the list of processes that were run on it."""

    def __init__(self, name: str) -> None:
        self.name, self.folder = name, f"/Game/Proof/{name}"
        self.system, self.staging = f"{self.folder}/NS_Effect", f"{self.folder}/NS_Effect_Staging"
        self.users = {"level": f"{self.folder}/L_Effect", "blueprint": f"{self.folder}/BP_Effect"}
        self.processes: list[dict[str, Any]] = []

    def process(self, *steps: Step) -> host.Outcome:
        """The steps run in order in one new Unreal process."""
        result = host.run(
            PROJECT,
            Path(__file__).with_name("replacement_steps.py"),
            f"{self.name}-{len(self.processes)}",
            {"steps": steps},
        )
        answers = result.answer or {}
        shown = ("deleted", "renamed", "consolidated", "file_was_still_there")
        self.processes.append(
            {
                "steps": [name for name, _ in steps],
                "seconds": result.seconds,
                "exit_code": result.exit_code,
                "crashed": result.crashed,
                "error": (answers.get("error") or "").strip().splitlines()[-1:] or None,
                "answers": [{k: v for k, v in a.items() if k in shown} for a in answers.get("steps", [])],
            }
        )
        print(self.name, self.processes[-1], flush=True)
        return result


def control(m: Method, version: int) -> None:
    m.process(("delete", {"path": m.system}), ("build", {"path": m.system, "version": version}))


def control_without_file(m: Method, version: int) -> None:
    m.process(
        ("delete", {"path": m.system}),
        ("remove_file", {"path": m.system}),
        ("build", {"path": m.system, "version": version}),
    )


def staged(m: Method, version: int) -> None:
    m.process(("build", {"path": m.staging, "version": version}))
    m.process(("read", {"path": m.staging}))


def staging_one_process(m: Method, version: int) -> None:
    staged(m, version)
    m.process(("delete", {"path": m.system}), ("rename", {"path": m.staging, "to": m.system}))


def staging_two_processes(m: Method, version: int) -> None:
    staged(m, version)
    m.process(("delete", {"path": m.system}))
    m.process(("rename", {"path": m.staging, "to": m.system}))


def staging_consolidate(m: Method, version: int) -> None:
    staged(m, version)
    m.process(("consolidate", {"path": m.system, "to": m.staging}))


def delete_then_build(m: Method, version: int) -> None:
    m.process(("delete", {"path": m.system}))
    m.process(("build", {"path": m.system, "version": version}))


def file_aside_then_build(m: Method, version: int) -> None:
    with host.replacing(PROJECT, m.system):
        if not m.process(("build", {"path": m.system, "version": version})).ok:
            raise RuntimeError("the build failed")


def build_over(m: Method, version: int) -> None:
    m.process(("build", {"path": m.system, "version": version}))


def in_place(m: Method, version: int) -> None:
    m.process(("edit_in_place", {"path": m.system, "version": version}))


METHODS: dict[str, tuple[str, Callable[[Method, int], None]]] = {
    "Control": ("delete and create again in the same process: the known crash", control),
    "ControlWithoutFile": (
        "the same process deletes, also removes the file itself, and creates again: is it the process or the file?",
        control_without_file,
    ),
    "StagingOneProcess": (
        "build under a staging name; new process: read it; new process: delete the old, rename the staging one",
        staging_one_process,
    ),
    "StagingTwoProcesses": ("the same, with the delete and the rename in separate processes", staging_two_processes),
    "StagingConsolidate": ("build under a staging name, then consolidate the old asset into it", staging_consolidate),
    "DeleteThenBuild": ("one process deletes the old asset, the next one builds at the final path", delete_then_build),
    "FileAsideThenBuild": (
        "the old .uasset is moved out of the project before Unreal starts, then one process builds at the final path",
        file_aside_then_build,
    ),
    "BuildOver": ("one process builds at the final path, without deleting or loading the old asset", build_over),
    "InPlace": ("one process loads the asset, removes its emitters and user variables, and fills it again", in_place),
}


def digest(content: Any) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:16]


def check(m: Method, version: int, expected: dict[int, Any]) -> dict[str, Any]:
    result = m.process(("verify", {"folder": m.folder, "system": m.system, **m.users}))
    folder = CONTENT / m.folder.removeprefix("/Game/")
    files = sorted(f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file())
    if not result.ok:
        return {"version": version, "passed": False, "files": files, "error": m.processes[-1]["error"]}
    read = result.answer["steps"][0]  # type: ignore[index]
    path = f"{m.system}.NS_Effect"
    level = read["level_components"]
    values = {v["name"]: v["value"]["value"] for c in level for v in c["variables"]}
    checks = {
        "content_is_the_new_version": read["content"] == expected[version],
        "level_uses_the_asset": [c["system"] for c in level] == [path]
        and read["references_on_disk"][m.users["level"]] == [m.system],
        "blueprint_uses_the_asset": read["blueprint_system"] == path
        and read["references_on_disk"][m.users["blueprint"]] == [m.system],
        "override_in_the_level_kept": values.get("Intensity") == {"value": 9},
        "no_leftovers": sorted(read["assets"].items())
        == [(m.users["blueprint"], "Blueprint"), (m.users["level"], "World"), (m.system, "NiagaraSystem")]
        and files == ["BP_Effect.uasset", "L_Effect.umap", "NS_Effect.uasset"],
    }
    state = read[
        "compile"
    ]  # None: the tool waits for the end of the compile, and a commandlet without frames never gets there
    return {
        "version": version,
        "passed": all(checks.values()),
        "checks": checks,
        "compile": state and {"status": state["aggregateStatus"], "errors": state["bHasErrors"]},
        "content": digest(read["content"]),
        "assets": read["assets"],
        "files": files,
        "file_bytes": (folder / "NS_Effect.uasset").stat().st_size,
        "emitters": [e["emitterName"] for e in read["content"]["summary"]["emitters"]],
        "level_uses": [c["system"] for c in level],
        "blueprint_uses": read["blueprint_system"],
        "variables_seen_by_the_level": values,
    }


def prove(name: str, expected: dict[int, Any]) -> dict[str, Any]:
    description, export = METHODS[name]
    m = Method(name)
    m.process(("build", {"path": m.system, "version": 1}), ("referencers", {"system": m.system, **m.users}))
    rounds = [check(m, 1, expected)]
    for version in ORDER:
        before = len(m.processes)
        try:
            export(m, version)
        except RuntimeError as error:  # from `replacing`: the old file is back, and the check below records the failure
            print(name, error, flush=True)
        crashed = any(p["exit_code"] != 0 for p in m.processes[before:])
        seconds = round(sum(p["seconds"] for p in m.processes[before:]), 1)
        rounds.append({**check(m, version, expected), "export_seconds": seconds, "export_without_crash": not crashed})
        print(name, json.dumps(rounds[-1]), flush=True)
        if crashed or not rounds[-1]["passed"]:
            break
    passed = len(rounds) == 1 + len(ORDER) and all(r["passed"] and r.get("export_without_crash", True) for r in rounds)
    print(name, "PASSED" if passed else "FAILED", flush=True)
    return {"description": description, "passed": passed, "rounds": rounds, "processes": m.processes}


def prove_recovery(expected: dict[int, Any]) -> dict[str, Any]:
    """The old asset comes back when the export fails after its save, and when a former export was killed half-way."""
    m = Method("Recovery")
    m.process(("build", {"path": m.system, "version": 1}), ("referencers", {"system": m.system, **m.users}))
    rounds = []
    for killed_before in (False, True):
        if killed_before:  # the state that a killed export leaves: no asset, the old file aside
            aside = PROJECT.parent / "Saved/uzvfx/replaced/Proof/Recovery/NS_Effect.uasset"
            os.replace(host.content_file(PROJECT, m.system), aside)
        try:
            with host.replacing(PROJECT, m.system):
                failed = not m.process(("build", {"path": m.system, "version": 2}), ("fail", {})).ok
                if failed:
                    raise RuntimeError("the export failed, as intended")
        except RuntimeError:
            pass
        rounds.append(
            {"former_export_killed": killed_before, "export_failed_as_intended": failed, **check(m, 1, expected)}
        )
        print("Recovery", json.dumps(rounds[-1]), flush=True)
    passed = all(r["passed"] and r["export_failed_as_intended"] for r in rounds)
    return {"description": prove_recovery.__doc__, "passed": passed, "rounds": rounds, "processes": m.processes}


def main() -> int:
    chosen = sys.argv[1:] or list(METHODS)
    shutil.rmtree(CONTENT / "Proof", ignore_errors=True)
    reference = Method("Reference")
    expected: dict[int, Any] = {}
    for version in (1, 2, 3):
        path = f"{reference.folder}/NS_V{version}"
        if not reference.process(("build", {"path": path, "version": version})).ok:
            return 2
        expected[version] = reference.process(("read", {"path": path})).answer["steps"][0]["content"]  # type: ignore[index]
    results = {name: prove(name, expected) for name in chosen}
    if len(chosen) == len(METHODS):
        build = json.loads((host.ENGINE / "Engine/Build/Build.version").read_text("utf8"))
        version_name = f"{build['MajorVersion']}.{build['MinorVersion']}.{build['PatchVersion']}"
        EVIDENCE.write_text(
            json.dumps(
                {
                    "engine": f"UE {version_name} (CL {build['Changelist']})",
                    "command": "python -B targets/niagara/tests/replacement_proof.py",
                    "expected_content": {str(v): digest(c) for v, c in expected.items()},
                    "methods": results,
                    "recovery": prove_recovery(expected),
                },
                indent=1,
            )
            + "\n",
            "utf8",
            newline="\n",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
