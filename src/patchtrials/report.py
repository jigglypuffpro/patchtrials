"""Portable HTML reports containing escaped, inert trace content."""

from html import escape
from pathlib import Path

from patchtrials.trace import validate

STYLE = """
:root{color-scheme:light;font-family:system-ui,sans-serif;color:#172c30;background:#f3f5f1}
body{max-width:1100px;margin:0 auto;padding:40px 24px}h1{font-size:40px;letter-spacing:-1.5px;margin:8px 0}
h2{font-size:24px;margin-top:40px}p{line-height:1.6}header{border-bottom:2px solid #244c43;padding-bottom:24px}
.notice{background:#fff4ce;padding:16px;border-left:4px solid #af7b19}.meta{color:#52625c}
table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:14px;border-bottom:1px solid #d7dfd6}
th{font-size:13px;color:#52625c}article{background:white;padding:20px;margin:14px 0;border:1px solid #d7dfd6;border-radius:8px}
.event-label{font-weight:650;color:#28584b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f5f1;padding:16px;font-size:13px}
summary{cursor:pointer;padding:8px 0} .passed{color:#216044}.failed{color:#a1392c}
@media(max-width:600px){body{padding:20px 12px}h1{font-size:32px}table{font-size:12px}th,td{padding:8px}}
"""


def summary(trace: dict) -> dict:
    validate(trace)
    return {
        "run_id": trace["run_id"],
        "execution": trace["execution"],
        "outcome": trace["outcome"],
        "agent_exit": trace.get("agent_exit"),
        "cost_usd": trace.get("cost_usd"),
        "duration_seconds": trace.get("duration_seconds"),
        "test_runs": (
            None
            if trace["execution"] in {"imported_trajectory", "container_command", "model_request"}
            else sum(event["kind"] == "test" for event in trace["events"])
        ),
        "messages": len(trace["events"]),
    }


def metric(value, money: bool = False) -> str:
    if value is None:
        return "Unknown"
    return f"${value:.4f}" if money else f"{value:.3f}s"


def render(traces: list[dict]) -> str:
    if not traces:
        raise ValueError("At least one trace is required")
    rows, timelines = [], []
    for trace in traces:
        info = summary(trace)
        name = escape(info["run_id"])
        outcome = escape(info["outcome"])
        agent_exit = escape(info["agent_exit"] or "Unknown")
        test_runs = "Unknown" if info["test_runs"] is None else str(info["test_runs"])
        rows.append(
            f"<tr><td>{name}</td><td>{escape(info['execution'])}</td>"
            f'<td class="{outcome}">{outcome}</td>'
            f"<td>{agent_exit}</td>"
            f"<td>{metric(info['cost_usd'], money=True)}</td>"
            f"<td>{metric(info['duration_seconds'])}</td><td>{test_runs}</td></tr>"
        )
        events = []
        for item in trace["events"]:
            artifact = ""
            if item["artifact"]:
                artifact = f"<details><summary>View evidence</summary><pre>{escape(item['artifact'])}</pre></details>"
            events.append(
                f'<article><div class="event-label">{escape(item["agent"])} · {escape(item["kind"])}</div>'
                f"<p>{escape(item['message'])}</p>{artifact}</article>"
            )
        timelines.append(
            f"<section><h2>{name}</h2><p>{escape(trace['issue'])}</p>{''.join(events)}</section>"
        )
    notice = ""
    if any(trace["execution"] == "scripted_demo" for trace in traces):
        notice = (
            '<p class="notice">Scripted offline demonstration. Roles and patches are predetermined. '
            "Tests execute locally. These results illustrate the reporting workflow and do not measure LLM performance "
            "or establish an advantage for multiple agents.</p>"
        )
    if any(trace["execution"] == "imported_trajectory" for trace in traces):
        notice += (
            '<p class="notice">Imported messages are recorded evidence. Agent exit status describes '
            "how the run ended. Test correctness remains unevaluated, and test counts and elapsed time "
            "remain unknown. Recorded commands are displayed as text.</p>"
        )
    if any(trace["execution"] == "container_command" for trace in traces):
        notice += (
            '<p class="notice">Container command results include exit status, output and cleanup evidence. '
            "Correctness remains unevaluated until an independent evaluator checks the result.</p>"
        )
    if any(trace["execution"] == "model_request" for trace in traces):
        notice += (
            '<p class="notice">Model responses include provider-reported usage when available. '
            "Monetary cost remains unknown, and correctness requires independent evaluation.</p>"
        )
    if any(trace["execution"] == "frozen_python_evaluation" for trace in traces):
        notice += (
            '<p class="notice">Frozen-suite evaluation uses separately supplied unittest files. '
            "A pass requires an assertion failure on the original and the same test IDs passing on the candidate. "
            "This result covers the supplied tests and assumes cooperative candidate code.</p>"
        )
    if any(
        trace["execution"]
        in {"scripted_team_fixture", "model_team_run", "scripted_single_fixture", "model_single_run"}
        for trace in traces
    ):
        notice += (
            '<p class="notice">Bounded repair runs freeze tests before candidate generation. '
            "Outcome describes the latest candidate's evaluation; agent exit records acceptance, exhaustion, or failure. "
            "A reviewer cannot accept a failing suite. Evaluation assumes cooperative candidate code.</p>"
        )
    if any(trace["execution"] in {"scripted_team_fixture", "scripted_single_fixture"} for trace in traces):
        notice += (
            '<p class="notice">Scripted response fixture. No model API was called. '
            "Authored responses validate orchestration behavior and establish no model-performance advantage.</p>"
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>PatchTrials run comparison</title><style>{STYLE}</style></head><body>"
        '<header><p class="meta">PatchTrials</p><h1>Coding-agent run comparison</h1>'
        "<p>Inspect patches, feedback, and test execution in one report.</p></header>"
        f'{notice}<h2>Results</h2><p class="meta">Outcomes are recorded by the run producer. '
        "A passed suite covers its tested behavior. Missing cost and timing stay unknown.</p>"
        "<table><thead><tr><th>Run</th><th>Execution</th><th>Outcome</th><th>Agent exit</th><th>Model cost</th>"
        f"<th>Elapsed</th><th>Test runs</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        f"{''.join(timelines)}</body></html>"
    )


def write_report(traces: list[dict], path: Path) -> None:
    html = render(traces)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
