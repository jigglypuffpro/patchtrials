"""Compare two Python revisions against one separately supplied, frozen suite."""

import hashlib
import json
import shutil
import tempfile
import time
from pathlib import Path

from patchtrials.container import run_container
from patchtrials.trace import FORMAT

MARKER = "PATCHTRIALS_TEST_RESULT="
RUNNER = '''"""Trusted unittest runner, copied outside the candidate workspace."""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

# Docker multiplexes stdout/stderr independently. One underlying pipe preserves
# test-log/result ordering, including writes from imported code or subprocesses.
os.dup2(sys.stdout.fileno(), sys.stderr.fileno())
root = Path(__file__).resolve().parent
def manifest():
    return {p.relative_to(root / "tests").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((root / "tests").rglob("*")) if p.is_file()}

before = manifest()
sys.path.append(sys.argv[1])
class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_ids = []
    def startTest(self, test):
        self.test_ids.append(test.id())
        super().startTest(test)

suite = unittest.TestLoader().discover(str(root / "tests"), pattern="test*.py")
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, resultclass=Result).run(suite)
payload = {"tests_run": result.testsRun, "failures": len(result.failures),
           "errors": len(result.errors), "skipped": len(result.skipped),
           "expected_failures": len(result.expectedFailures),
           "unexpected_successes": len(result.unexpectedSuccesses),
           "test_ids": result.test_ids, "manifest_before": before,
           "manifest_after": manifest()}
print("\\nPATCHTRIALS_TEST_RESULT=" + json.dumps(payload), flush=True)
raise SystemExit(0 if result.wasSuccessful() else 1)
'''


def snapshot(source: Path, destination: Path) -> None:
    source = source.resolve()
    if not source.is_dir():
        raise ValueError("Revision and suite inputs must be existing directories")
    for path in source.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("Evaluation inputs must contain regular files/directories without symlinks")
    shutil.copytree(source, destination)
    for path in [destination, *destination.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)


def manifest(directory: Path) -> dict:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def test_result(execution: dict, expected_manifest: dict) -> tuple[dict | None, str | None]:
    if (
        execution["status"] != "completed"
        or execution["error"]
        or execution["cleanup_error"]
        or execution["output_truncated"]
    ):
        return None, "Execution was incomplete, truncated, or had infrastructure/cleanup errors"
    records = [line[len(MARKER) :] for line in execution["output"].splitlines() if line.startswith(MARKER)]
    if len(records) != 1:
        return None, "Expected exactly one evaluator result record"
    try:
        result = json.loads(records[0])
        if not isinstance(result, dict):
            raise ValueError
        for field in (
            "tests_run",
            "failures",
            "errors",
            "skipped",
            "expected_failures",
            "unexpected_successes",
        ):
            value = result[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError
        ids = result["test_ids"]
        if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
            raise ValueError
        if result["tests_run"] != len(ids) or len(set(ids)) != len(ids) or not ids:
            raise ValueError
        if result["manifest_before"] != expected_manifest or result["manifest_after"] != expected_manifest:
            return None, "Frozen test manifest did not match"
        expected_exit = int(bool(result["failures"] or result["errors"] or result["unexpected_successes"]))
        if execution["exit_code"] != expected_exit:
            return None, "Evaluator result disagreed with the process exit code"
        if result["skipped"] or result["expected_failures"] or result["unexpected_successes"]:
            return None, "Skipped and expected-failure tests are unsupported by this protocol"
    except (ValueError, KeyError, TypeError):
        return None, "Malformed or empty evaluator result"
    return result, None


def evaluate_python(
    original: Path, candidate: Path, tests: Path, *, image: str = "python:3.12-slim", timeout: float = 30
) -> dict:
    started = time.monotonic()
    records, events, sources = {}, [], {}
    with tempfile.TemporaryDirectory(prefix="patchtrials-evaluation-") as directory:
        root = Path(directory)
        protected = root / "protected"
        protected.mkdir(mode=0o755)
        snapshot(tests, protected / "tests")
        frozen = manifest(protected / "tests")
        if not any(Path(name).name.startswith("test") and name.endswith(".py") for name in frozen):
            raise ValueError("The independent suite must include a test*.py file")
        runner = protected / "runner.py"
        runner.write_text(RUNNER, encoding="utf-8")
        runner.chmod(0o644)
        # Snapshot both inputs before executing either revision.
        for label, source in (("original", original), ("candidate", candidate)):
            snapshot(source, root / label)
            sources[label] = manifest(root / label)
        for label in ("original", "candidate"):
            workspace = root / label
            execution = run_container(
                workspace,
                ["python", "-I", "-B", "/patchtrials-evaluator/runner.py", f"/workspace/{label}"],
                image=image,
                timeout=timeout,
                trusted_suite=protected,
            )
            result, error = test_result(execution, frozen)
            records[label] = {"execution": execution, "tests": result, "protocol_error": error}
            events.append(
                {
                    "agent": "tester",
                    "kind": "test",
                    "message": f"{label}: {error or 'suite completed'}",
                    "artifact": json.dumps(records[label], indent=2),
                }
            )
    baseline, proposed = records["original"]["tests"], records["candidate"]["tests"]
    outcome = "not_evaluated"
    reason = "Both runs require complete evaluator evidence"
    if baseline is not None and proposed is not None:
        if baseline["errors"] or not baseline["failures"]:
            reason = "Original must reproduce an assertion failure without test errors"
        elif baseline["test_ids"] != proposed["test_ids"]:
            reason = "Original and candidate discovered different test IDs"
        else:
            outcome = "failed" if proposed["failures"] or proposed["errors"] else "passed"
            reason = (
                "Frozen suite still fails on candidate"
                if outcome == "failed"
                else "Original fails and candidate passes the same frozen suite"
            )
    events.append({"agent": "tester", "kind": "evaluation", "message": reason, "artifact": ""})
    return {
        "format": FORMAT,
        "run_id": f"evaluation-{time.time_ns()}",
        "issue": "Evaluate a Python repair against separately supplied frozen tests",
        "execution": "frozen_python_evaluation",
        "outcome": outcome,
        "cost_usd": 0,
        "duration_seconds": round(time.monotonic() - started, 3),
        "events": events,
        "evaluation": {
            "protocol": "frozen-unittest/1",
            "reason": reason,
            "test_manifest": frozen,
            "source_manifests": sources,
            "runner_sha256": hashlib.sha256(RUNNER.encode()).hexdigest(),
            "runs": records,
        },
    }
