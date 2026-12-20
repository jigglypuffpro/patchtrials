"""Scripted fixture with real subprocess tests; no LLM calls or model claims."""

import difflib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from patchtrials.container import run_container
from patchtrials.trace import FORMAT, save

ISSUE = "Pagination drops the last item and accepts invalid page numbers or sizes."
ORIGINAL = """def paginate(items, page, size):
    start = (page - 1) * size
    return items[start:start + size - 1]
"""
PARTIAL = """def paginate(items, page, size):
    start = (page - 1) * size
    return items[start:start + size]
"""
FIXED = """def paginate(items, page, size):
    if page < 1 or size < 1:
        raise ValueError("page and size must be positive")
    start = (page - 1) * size
    return items[start:start + size]
"""
TESTS = """import unittest
from pagination import paginate


class PaginationTests(unittest.TestCase):
    def test_full_page(self):
        self.assertEqual(paginate(list(range(10)), 1, 3), [0, 1, 2])

    def test_last_page(self):
        self.assertEqual(paginate(list(range(10)), 4, 3), [9])

    def test_empty_page(self):
        self.assertEqual(paginate([], 1, 3), [])

    def test_invalid_arguments(self):
        for page, size in [(0, 3), (-1, 3), (1, 0), (1, -2)]:
            with self.subTest(page=page, size=size):
                with self.assertRaises(ValueError):
                    paginate([1, 2, 3], page, size)
"""


def event(agent: str, kind: str, message: str, artifact: str = "") -> dict:
    return {"agent": agent, "kind": kind, "message": message, "artifact": artifact}


def run_tests(workspace: Path, agent: str, backend: str = "local") -> tuple[dict, bool]:
    if backend == "docker":
        result = run_container(workspace, ["python", "-m", "unittest", "discover", "-v"], timeout=15)
        if result["error"] or result["cleanup_error"] or result["status"] != "completed":
            raise RuntimeError(f"Docker test execution failed: {json.dumps(result)}")
        passed = (
            result["status"] == "completed"
            and result["exit_code"] == 0
            and result["error"] is None
            and result["cleanup_error"] is None
        )
        return event(
            agent,
            "test",
            f"Docker tests · {result['status']} · exit {result['exit_code']}",
            json.dumps(result, indent=2),
        ), passed
    command = [sys.executable, "-m", "unittest", "discover", "-v"]
    try:
        result = subprocess.run(
            command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except subprocess.TimeoutExpired:
        return event(agent, "test", "Test run exceeded 15 seconds."), False
    passed = result.returncode == 0
    output = result.stdout + result.stderr
    message = f"python -m unittest discover -v · exit {result.returncode}"
    return event(agent, "test", message, output), passed


def patch_event(before: str, after: str) -> dict:
    patch = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="a/pagination.py",
            tofile="b/pagination.py",
        )
    )
    return event("developer", "patch", "Update pagination.py", patch)


def run_demo(mode: str, *, backend: str = "local") -> dict:
    if mode not in {"single", "team"}:
        raise ValueError("Demo mode must be single or team")
    if backend not in {"local", "docker"}:
        raise ValueError("Demo backend must be local or docker")
    started = time.monotonic()
    events = [event("coordinator", "issue", ISSUE)]
    with tempfile.TemporaryDirectory(prefix="patchtrials-") as directory:
        workspace = Path(directory)
        source = workspace / "pagination.py"
        source.write_text(ORIGINAL, encoding="utf-8")
        (workspace / "test_pagination.py").write_text(TESTS, encoding="utf-8")
        observation, original_passed = run_tests(workspace, "tester", backend)
        if original_passed:
            raise RuntimeError("Demo fixture failed to reproduce its original defect")
        events.append(observation)
        source.write_text(PARTIAL, encoding="utf-8")
        events.append(patch_event(ORIGINAL, PARTIAL))
        observation, passed = run_tests(workspace, "tester", backend)
        events.append(observation)
        if mode == "team":
            events.append(
                event(
                    "reviewer",
                    "feedback",
                    "The boundary tests still fail. Reject invalid page numbers and sizes.",
                )
            )
            source.write_text(FIXED, encoding="utf-8")
            events.append(patch_event(PARTIAL, FIXED))
            observation, passed = run_tests(workspace, "tester", backend)
            events.append(observation)
            events.append(event("reviewer", "decision", "The unchanged fixture tests pass."))
    return {
        "format": FORMAT,
        "run_id": f"demo-{mode}",
        "issue": ISSUE,
        "execution": "scripted_demo",
        "backend": backend,
        "outcome": "passed" if passed else "failed",
        "cost_usd": 0,
        "duration_seconds": round(time.monotonic() - started, 3),
        "events": events,
    }


def generate(directory: Path, *, backend: str = "local") -> list[Path]:
    paths = []
    for mode in ("single", "team"):
        path = directory / f"{mode}.json"
        save(run_demo(mode, backend=backend), path)
        paths.append(path)
    return paths
