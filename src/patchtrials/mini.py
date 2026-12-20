"""Read recorded mini-SWE-agent messages without replaying their actions."""

import json
from pathlib import Path

from patchtrials.trace import FORMAT, validate


def import_trajectory(path: Path, *, run_id: str | None = None, issue: str | None = None) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    info = {}
    source_format = None
    if isinstance(document, list):
        messages = document
    elif isinstance(document, dict):
        source_format = document.get("trajectory_format")
        if source_format not in (None, "mini-swe-agent-1.1"):
            raise ValueError(f"Unsupported mini-SWE-agent trajectory format: {source_format!r}")
        messages = document.get("messages")
        info = document.get("info", {})
    else:
        raise ValueError("Expected a mini-SWE-agent object or a list of messages")
    if not isinstance(messages, list):
        raise ValueError("Trajectory messages must be a list")
    if not isinstance(info, dict):
        raise ValueError("Trajectory info must be an object")
    stats = info.get("model_stats", {})
    if not isinstance(stats, dict):
        raise ValueError("Trajectory model_stats must be an object")

    events = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise ValueError(f"Trajectory message {index + 1} must be an object")
        role = message.get("role") or message.get("type") or "unknown"
        if not isinstance(role, str):
            raise ValueError(f"Trajectory message {index + 1} role must be a string")
        content = message.get("content")
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=True)
        if issue is None and role == "user" and isinstance(content, str) and content.strip():
            issue = content
        events.append(
            {
                "agent": role,
                "kind": "recorded_message",
                "message": text,
                "artifact": json.dumps(message, indent=2, ensure_ascii=True, allow_nan=False),
            }
        )

    return validate(
        {
            "format": FORMAT,
            "run_id": path.stem if run_id is None else run_id,
            "issue": "Imported mini-SWE-agent trajectory" if issue is None else issue,
            "execution": "imported_trajectory",
            "outcome": "not_evaluated",
            "agent_exit": info.get("exit_status"),
            "cost_usd": stats.get("instance_cost"),
            "duration_seconds": None,
            "events": events,
            "source": {"adapter": "mini-SWE-agent", "trajectory_format": source_format, "info": info},
        }
    )
