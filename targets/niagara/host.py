"""Starts one Unreal process for one job and waits for it. Host side: standard library only, no `unreal` here.

A job is a JSON object. The script that runs inside Unreal reads it from the file named by UZVFX_JOB and writes its
answer to the file named by "out" (see job.py). For an asset that already exists, start the build inside `replacing`:
Unreal crashes when it saves a new asset over a file it did not load.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ENGINE = Path(os.environ.get("UZVFX_UNREAL", "W:/UE_5.9"))


@dataclass(frozen=True)
class Outcome:
    exit_code: int | None  # None: killed by the time limit
    seconds: float
    answer: dict[str, Any] | None  # None: the script did not reach its end
    log: Path

    @property
    def crashed(self) -> bool:
        return "=== Critical error: ===" in self.log.read_text("utf8", "replace")

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and self.answer is not None and self.answer.get("error") is None


def content_file(project: Path, package: str) -> Path:
    """The file of an asset package of the project, such as "/Game/VFX/NS_Fire"."""
    if not package.startswith("/Game/"):
        raise ValueError(f"not a package of the project: {package}")
    return project.resolve().parent / "Content" / (package.removeprefix("/Game/") + ".uasset")


@contextmanager
def replacing(project: Path, package: str) -> Iterator[None]:
    """Keeps the old asset out of Unreal's sight while the body builds the new one at the same path and reads it back.

    Users of the asset hold its path, not its file, so they find the new one. If the body raises, the old file comes
    back. An export that was killed half-way leaves the old file in Saved/uzvfx/replaced; the next one puts it back if
    it fails too.
    """
    target = content_file(project, package)
    aside = (
        project.resolve().parent
        / "Saved"
        / "uzvfx"
        / "replaced"
        / target.relative_to(project.resolve().parent / "Content")
    )
    aside.parent.mkdir(parents=True, exist_ok=True)
    if aside.exists():
        target.unlink(missing_ok=True)  # what the killed export left, not a finished asset
    elif target.exists():
        os.replace(target, aside)
    try:
        yield
        if not target.exists():
            raise FileNotFoundError(f"the build left no asset: {target}")
    except BaseException:
        if aside.exists():
            os.replace(aside, target)
        else:
            target.unlink(missing_ok=True)
        raise
    aside.unlink(missing_ok=True)


def run(
    project: Path, script: Path, name: str, job: dict[str, Any], timeout: float = 600, gpu: bool = False
) -> Outcome:
    """Runs `script` in the editor commandlet, without window or GPU.

    With `gpu` it runs in the whole editor instead, off screen: Niagara simulates nothing in the commandlet. Such a
    script starts with `main_over_frames` of job.py, which also closes the editor.
    Job, answer and log stay in <project>/Saved/uzvfx.
    """
    folder = project.resolve().parent / "Saved" / "uzvfx"
    folder.mkdir(parents=True, exist_ok=True)
    job_file, out, log = (folder / f"{name}.{kind}" for kind in ("job.json", "out.json", "log"))
    out.unlink(missing_ok=True)
    job_file.write_text(json.dumps({**job, "out": out.as_posix()}, indent=1), "utf8")
    command = [
        str(ENGINE / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe"),
        str(project.resolve()),
        *(
            # An empty map, because the one that the project opens can take a minute.
            ["/Engine/Maps/Entry", f"-ExecCmds=py {script.resolve().as_posix()}", "-RenderOffscreen"]
            if gpu
            else ["-run=pythonscript", f"-script={script.resolve().as_posix()}", "-NullRHI"]
        ),
        "-unattended",
        "-nop4",
        "-nosplash",
        "-stdout",
        "-FullStdOutLogOutput",
    ]
    environment = {**os.environ, "UZVFX_JOB": job_file.as_posix(), "UE_PYTHONPATH": str(HERE)}
    start = time.monotonic()
    with log.open("wb") as stream:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, env=environment
        )
        try:
            code: int | None = process.wait(timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            code = None
    answer = json.loads(out.read_text("utf8")) if out.exists() else None
    return Outcome(code, round(time.monotonic() - start, 1), answer, log)
