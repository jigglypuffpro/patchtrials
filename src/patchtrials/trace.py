"""Versioned run records. Reading a trace never executes its contents."""

import json
import math
from pathlib import Path

FORMAT = "patchtrials/1"
OUTCOMES = {"passed", "failed", "not_evaluated"}
EVENT_FIELDS = ("agent", "kind", "message", "artifact")


def validate(trace: dict) -> dict:
    if not isinstance(trace, dict) or trace.get("format") != FORMAT:
        raise ValueError(f"Expected a {FORMAT} run object")
    for field in ("run_id", "issue", "execution"):
        if not isinstance(trace.get(field), str) or not trace[field].strip():
            raise ValueError(f"{field} must be a nonempty string")
    if not isinstance(trace.get("outcome"), str) or trace["outcome"] not in OUTCOMES:
        raise ValueError("outcome must be passed, failed, or not_evaluated")
    if trace.get("agent_exit") is not None and not isinstance(trace["agent_exit"], str):
        raise ValueError("agent_exit must be null or a string")
    events = trace.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Each event must be an object")
        for field in EVENT_FIELDS:
            if not isinstance(event.get(field), str):
                raise ValueError(f"Event {field} must be a string")
    for field in ("cost_usd", "duration_seconds"):
        value = trace.get(field)
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"{field} must be null or a finite nonnegative number")
    return trace


def load(path: Path) -> dict:
    return validate(json.loads(path.read_text(encoding="utf-8")))


def save(trace: dict, path: Path) -> None:
    validate(trace)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace, indent=2, allow_nan=False) + "\n", encoding="utf-8")
