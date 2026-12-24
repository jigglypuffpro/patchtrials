"""Pinned development tasks and an explicitly scripted comparison smoke run."""

import hashlib
import json
import math
from pathlib import Path, PurePosixPath

from patchtrials.evaluate import manifest
from patchtrials.report import summary, write_report
from patchtrials.team import FixtureClient, export_team, run_team, safe_path


def load_task_set(path: Path) -> dict:
    path = path.resolve()
    root = path.parent
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("format") != "patchtrials-task-set/1":
        raise ValueError("Expected a patchtrials-task-set/1 object")
    if document.get("split") != "development":
        raise ValueError("This fixture runner only supports public development tasks")
    if not isinstance(document.get("id"), str) or not document["id"].strip():
        raise ValueError("Task set must have a nonempty identifier")
    for entry in root.rglob("*"):
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError("Task sets must contain regular files/directories without symlinks")
    files = manifest(root)
    files.pop(path.name)
    directories = sorted(entry.relative_to(root).as_posix() for entry in root.rglob("*") if entry.is_dir())
    if files != document.get("files") or directories != document.get("directories"):
        raise ValueError("Task-set content or directory structure does not match its pins")
    tasks = document.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("A nonempty task list is required")
    seen = set()
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("Each task must be an object")
        identifier = task.get("id")
        if not safe_path(identifier) or len(PurePosixPath(identifier).parts) != 1 or identifier in seen:
            raise ValueError("Task IDs must be unique normalized names")
        seen.add(identifier)
        for field in ("source", "tests", "reference", "issue", "single_fixture", "team_fixture"):
            relative = task.get(field)
            if not safe_path(relative):
                raise ValueError(f"Task {field} must be a normalized relative path")
            location = root / relative
            if field in {"source", "tests", "reference"}:
                valid = location.is_dir()
            else:
                valid = location.is_file() and relative in files
            if not valid:
                raise ValueError(f"Task {field} does not exist in the pinned task set")
    return {**document, "root": root, "bundle_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def run_fixture_study(
    task_set: Path,
    output: Path,
    *,
    max_calls: int = 5,
    max_attempts: int = 5,
    image: str = "python:3.12-slim",
    timeout: float = 30,
) -> dict:
    bundle = load_task_set(task_set)
    root = bundle["root"]
    if output.exists() or output.resolve().is_relative_to(root):
        raise ValueError("Study output must be a new directory outside the pinned task set")
    for limit in (max_calls, max_attempts):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Shared call and candidate limits must be positive integers")
    if (
        not math.isfinite(timeout)
        or timeout <= 0
        or not isinstance(image, str)
        or not image.strip()
        or "\x00" in image
    ):
        raise ValueError("A positive finite timeout and nonempty image are required")
    output.mkdir(parents=True)
    traces, cases = [], []
    limits = {"max_calls": max_calls, "max_attempts": max_attempts}
    for task in bundle["tasks"]:
        frozen = manifest(root / task["tests"])
        for arm in ("single", "team"):
            fixture = json.loads((root / task[f"{arm}_fixture"]).read_text(encoding="utf-8"))
            trace = run_team(
                root / task["source"],
                (root / task["issue"]).read_text(encoding="utf-8"),
                FixtureClient(fixture),
                strategy=arm,
                tests_dir=root / task["tests"],
                image=image,
                timeout=timeout,
                **limits,
            )
            if trace["team"]["test_manifest"] != frozen:
                raise RuntimeError("Comparison arm did not use the pinned shared test suite")
            trace["study"] = {
                "task_set": bundle["id"],
                "bundle_sha256": bundle["bundle_sha256"],
                "task_id": task["id"],
                "arm": arm,
                "split": "development",
            }
            relative = Path(task["id"]) / arm
            export_team(trace, output / relative)
            traces.append(trace)
            cases.append(
                {
                    **summary(trace),
                    "task_id": task["id"],
                    "arm": arm,
                    "trace": (relative / "trace.json").as_posix(),
                    "test_manifest": frozen,
                    "calls_attempted": trace["team"]["calls_attempted"],
                    "candidate_attempts": trace["team"]["candidate_attempts"],
                }
            )
    result = {
        "format": "patchtrials-study/1",
        "mode": "scripted-fixture",
        "performance_evaluation": False,
        "task_set": bundle["id"],
        "bundle_sha256": bundle["bundle_sha256"],
        "protocol": "shared-frozen-tests/1",
        "limits": limits,
        "image": image,
        "timeout": timeout,
        "cases": cases,
    }
    (output / "summary.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_report(traces, output / "report.html")
    return result
