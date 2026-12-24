"""Bounded, structured tester/developer/reviewer handoffs for Python repairs."""

import difflib
import json
import math
import tempfile
import time
from pathlib import Path, PurePosixPath

from patchtrials.evaluate import evaluate_python, manifest, snapshot
from patchtrials.report import write_report
from patchtrials.trace import FORMAT, save

PROTOCOL = "patchtrials-team/1"
MAX_FILES = 50
MAX_BYTES = 256 * 1024
INSTRUCTIONS = {
    "tester": "Propose independent unittest files from the issue and original code. Return only JSON "
    '{"files":{"test_name.py":"full file text"},"rationale":"reason"}. No candidate exists yet.',
    "developer": "Repair the Python project using the frozen tests and recorded feedback. Return only JSON "
    '{"files":{"relative.py":"full replacement text"},"rationale":"reason"}. No shell commands or deletions.',
    "reviewer": "Review the candidate and actual frozen-suite evidence. Return only JSON "
    '{"decision":"accept" or "revise","reason":"reason grounded in evidence"}.',
}


class BudgetReached(RuntimeError):
    pass


class FixtureClient:
    """Authored responses exercise the coordinator without a model API."""

    def __init__(self, document: dict):
        if not isinstance(document, dict) or document.get("format") != "patchtrials-team-fixture/1":
            raise ValueError("Expected a patchtrials-team-fixture/1 object")
        if not isinstance(document.get("responses"), list):
            raise ValueError("Fixture responses must be a list")
        self.responses = document["responses"]
        self.calls = 0

    def complete(self, messages: list[dict]) -> dict:
        role = json.loads(messages[-1]["content"])["role"]
        if self.calls >= len(self.responses):
            raise RuntimeError("Scripted response fixture exhausted")
        response = self.responses[self.calls]
        self.calls += 1
        if not isinstance(response, dict) or response.get("role") != role:
            raise ValueError("Fixture response role does not match the requested handoff")
        return {
            "message": {"role": "assistant", "content": json.dumps(response.get("content"))},
            "usage": None,
            "requested_model": "scripted-fixture",
            "response_model": "scripted-fixture",
            "response_id": f"fixture-{self.calls}",
            "duration_seconds": 0,
        }


def safe_path(name: str) -> bool:
    return (
        isinstance(name, str)
        and bool(name)
        and "\\" not in name
        and "\x00" not in name
        and not PurePosixPath(name).is_absolute()
        and ".." not in PurePosixPath(name).parts
        and str(PurePosixPath(name)) == name
        and name != "."
    )


def check_files(files: dict, *, python_only: bool = False) -> dict:
    if not isinstance(files, dict) or not files or len(files) > MAX_FILES:
        raise ValueError(f"A nonempty file map with at most {MAX_FILES} files is required")
    for name, content in files.items():
        if not safe_path(name) or not isinstance(content, str) or (python_only and not name.endswith(".py")):
            raise ValueError(
                "Files require normalized relative paths and text; proposals must be Python files"
            )
        if any(parent.as_posix() in files for parent in PurePosixPath(name).parents if str(parent) != "."):
            raise ValueError("A file path cannot also be a parent directory")
    if sum(len(value.encode("utf-8")) for value in files.values()) > MAX_BYTES:
        raise ValueError("File contents exceed the 256 KiB limit")
    return files


def write_files(files: dict, directory: Path) -> None:
    for name, content in check_files(files).items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def source_paths(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise ValueError("Workspace must be an existing directory")
    paths, size = [], 0
    for path in directory.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("Team inputs require regular files/directories without symlinks")
        if path.is_file():
            paths.append(path)
            size += path.stat().st_size
            if len(paths) > MAX_FILES or size > MAX_BYTES:
                raise ValueError("Team inputs support at most 50 files and 256 KiB of text")
    return sorted(paths)


def read_files(directory: Path) -> dict:
    paths = source_paths(directory)
    return check_files(
        {path.relative_to(directory).as_posix(): path.read_bytes().decode("utf-8") for path in paths}
    )


def run_team(
    workspace: Path,
    issue: str,
    client,
    *,
    max_attempts: int = 2,
    max_calls: int = 5,
    image: str = "python:3.12-slim",
    timeout: float = 30,
    tests_dir: Path | None = None,
    strategy: str = "team",
) -> dict:
    if not isinstance(strategy, str) or strategy not in {"single", "team"}:
        raise ValueError("Strategy must be single or team")
    if strategy == "single" and tests_dir is None:
        raise ValueError("The single-agent baseline requires separately supplied frozen tests")
    for name, limit in (("max_attempts", max_attempts), ("max_calls", max_calls)):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError(f"{name} must be a positive integer")
    if not isinstance(issue, str) or not issue.strip() or len(issue.encode("utf-8")) > 16384:
        raise ValueError("Issue must contain text and fit within 16 KiB")
    if (
        not math.isfinite(timeout)
        or timeout <= 0
        or not isinstance(image, str)
        or not image.strip()
        or "\x00" in image
    ):
        raise ValueError("A positive finite timeout and a nonempty image reference are required")
    started = time.monotonic()
    events, evaluations = [], []
    calls, attempts = 0, 0
    frozen, tests = {}, {}
    termination, reason, outcome = "exhausted", "Candidate attempt limit reached", "not_evaluated"

    def event(agent, kind, message, artifact=None):
        events.append(
            {
                "agent": agent,
                "kind": kind,
                "message": message,
                "artifact": json.dumps(artifact, indent=2) if artifact is not None else "",
            }
        )

    def request(role, payload):
        nonlocal calls
        if calls >= max_calls:
            raise BudgetReached("Shared model call limit reached")
        envelope = {"protocol": PROTOCOL, "strategy": strategy, "role": role, "issue": issue, **payload}
        calls += 1
        event(role, "request", f"{role} handoff · call {calls}", envelope)
        response = client.complete(
            [
                {"role": "system", "content": INSTRUCTIONS[role]},
                {"role": "user", "content": json.dumps(envelope)},
            ]
        )
        event(role, "model_response", f"{role} response · call {calls}", response)
        message = response.get("message")
        if (
            not isinstance(message, dict)
            or message.get("role") != "assistant"
            or message.get("tool_calls")
            or not isinstance(message.get("content"), str)
        ):
            raise ValueError("Handoffs require a JSON text response without tool calls")
        document = json.loads(message["content"])
        expected = {"decision", "reason"} if role == "reviewer" else {"files", "rationale"}
        if not isinstance(document, dict) or set(document) != expected:
            raise ValueError(f"Invalid {role} response fields")
        explanation = document.get("reason" if role == "reviewer" else "rationale")
        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError("Handoff explanation must contain text")
        if role == "reviewer":
            if not isinstance(document["decision"], str) or document["decision"] not in {"accept", "revise"}:
                raise ValueError("Reviewer decision must be accept or revise")
        else:
            check_files(document["files"], python_only=True)
        return document

    with tempfile.TemporaryDirectory(prefix="patchtrials-team-") as directory:
        root = Path(directory)
        original = root / "original"
        source_paths(workspace.resolve())
        snapshot(workspace, original)
        current = read_files(original)
        original_files = dict(current)
        original_manifest = manifest(original)
        original_directories = [
            path.relative_to(original).as_posix() for path in sorted(original.rglob("*")) if path.is_dir()
        ]
        if any(not safe_path(name) for name in original_directories):
            raise ValueError("Workspace directory names must use normalized relative paths")
        suite = root / "tests"
        candidate = root / "candidate"
        snapshot(original, candidate)
        try:
            if tests_dir is None:
                proposal = request("tester", {"original_files": original_files})
                tests = proposal["files"]
            else:
                tests = check_files(read_files(tests_dir.resolve()), python_only=True)
            if not any(PurePosixPath(name).name.startswith("test") for name in tests):
                raise ValueError("Tester must supply at least one test*.py file")
            write_files(tests, suite)
            frozen = manifest(suite)
            event("tester", "freeze", "Freeze independent tests before generating candidates", frozen)
            feedback = None
            for attempt in range(1, max_attempts + 1):
                replacement = request(
                    "developer",
                    {
                        "attempt": attempt,
                        "current_files": current,
                        "frozen_tests": tests,
                        "test_manifest": frozen,
                        "feedback": feedback,
                    },
                )
                proposed = check_files({**current, **replacement["files"]})
                if any((candidate / name).is_dir() for name in replacement["files"]):
                    raise ValueError("A candidate file cannot replace an existing directory")
                attempts = attempt
                patch = "".join(
                    "".join(
                        difflib.unified_diff(
                            current.get(name, "").splitlines(keepends=True),
                            text.splitlines(keepends=True),
                            fromfile=f"a/{name}",
                            tofile=f"b/{name}",
                        )
                    )
                    for name, text in replacement["files"].items()
                )
                current = proposed
                outcome = "not_evaluated"
                write_files(current, candidate)
                event(
                    "developer",
                    "patch",
                    f"Candidate {attempt}",
                    {"diff": patch, "rationale": replacement["rationale"]},
                )
                if manifest(suite) != frozen:
                    raise RuntimeError("Frozen suite changed before evaluation")
                evaluation = evaluate_python(original, candidate, suite, image=image, timeout=timeout)
                evaluations.append(evaluation)
                outcome = evaluation["outcome"]
                for observation in evaluation["events"]:
                    events.append(
                        {**observation, "message": f"Candidate {attempt}: {observation['message']}"}
                    )
                if manifest(suite) != frozen or evaluation["evaluation"]["test_manifest"] != frozen:
                    outcome = "not_evaluated"
                    raise RuntimeError("Evaluation did not use the frozen suite")
                if outcome == "not_evaluated":
                    raise RuntimeError("Independent evaluation is inconclusive")
                if strategy == "single":
                    if outcome == "passed":
                        termination, reason = "accepted", "Developer candidate passed the frozen suite"
                        event("tester", "decision", reason)
                        break
                    feedback = {"evaluation": evaluation}
                    continue
                review = request(
                    "reviewer",
                    {
                        "attempt": attempt,
                        "original_files": original_files,
                        "patch": patch,
                        "candidate_files": current,
                        "frozen_tests": tests,
                        "evaluation": evaluation,
                    },
                )
                accepted = review["decision"] == "accept" and outcome == "passed"
                event(
                    "reviewer",
                    "decision",
                    "accepted" if accepted else "revision requested",
                    {
                        **review,
                        "test_outcome": outcome,
                        "acceptance_blocked": review["decision"] == "accept" and not accepted,
                    },
                )
                if accepted:
                    termination, reason = "accepted", "Reviewer accepted a candidate passing the frozen suite"
                    break
                feedback = {"review": review, "evaluation": evaluation}
        except BudgetReached as error:
            termination, reason = "exhausted", str(error)
        except (ValueError, RuntimeError, OSError) as error:
            termination, reason = "failed", str(error)
        event("coordinator", "termination", f"{termination}: {reason}")
    return {
        "format": FORMAT,
        "run_id": f"{strategy}-{time.time_ns()}",
        "issue": issue,
        "execution": f"scripted_{strategy}_fixture"
        if isinstance(client, FixtureClient)
        else f"model_{strategy}_run",
        "agent_exit": termination,
        "outcome": outcome,
        "cost_usd": 0 if isinstance(client, FixtureClient) else None,
        "duration_seconds": round(time.monotonic() - started, 3),
        "events": events,
        "team": {
            "protocol": PROTOCOL,
            "strategy": strategy,
            "test_source": "provided" if tests_dir is not None else "generated",
            "backend": {
                "requested_model": getattr(
                    client, "model", "scripted-fixture" if isinstance(client, FixtureClient) else None
                ),
                "max_output_tokens": getattr(client, "max_output_tokens", None),
                "socket_timeout": getattr(client, "timeout", None),
            },
            "termination_reason": reason,
            "limits": {"max_calls": max_calls, "max_attempts": max_attempts},
            "calls_attempted": calls,
            "candidate_attempts": attempts,
            "original_manifest": original_manifest,
            "source_directories": original_directories,
            "test_manifest": frozen,
            "frozen_tests": tests,
            "evaluations": evaluations,
            "candidate_files": current,
        },
    }


def run_single(workspace: Path, issue: str, tests: Path, client, **kwargs) -> dict:
    """Use one developer with evaluation feedback and the shared execution engine."""
    return run_team(
        workspace, issue, client, tests_dir=tests, strategy="single", **{"max_attempts": 5, **kwargs}
    )


def export_team(trace: dict, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    save(trace, directory / "trace.json")
    write_report([trace], directory / "report.html")
    if trace["team"]["candidate_attempts"]:
        for name in trace["team"].get("source_directories", []):
            if not safe_path(name):
                raise ValueError("Invalid exported directory path")
            (directory / "candidate" / name).mkdir(parents=True, exist_ok=True)
        write_files(trace["team"]["candidate_files"], directory / "candidate")
    if trace["team"]["frozen_tests"]:
        write_files(trace["team"]["frozen_tests"], directory / "tests")
