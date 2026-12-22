import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from patchtrials.container import execution_trace, run_container
from patchtrials.demo import generate
from patchtrials.evaluate import evaluate_python
from patchtrials.mini import import_trajectory
from patchtrials.model import ChatClient, model_trace
from patchtrials.report import summary, write_report
from patchtrials.team import FixtureClient, export_team, run_team
from patchtrials.trace import load, save


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare coding-agent runs and inspect their evidence.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run the scripted offline fixture with real local tests")
    demo.add_argument("--output", type=Path, default=Path("runs/demo"))
    demo.add_argument("--backend", choices=["local", "docker"], default="local")
    compare = commands.add_parser("compare", help="Compare versioned JSON traces without executing them")
    compare.add_argument("traces", nargs="+", type=Path)
    compare.add_argument("--html", type=Path)
    importer = commands.add_parser("import-mini", help="Import recorded mini-SWE-agent messages")
    importer.add_argument("source", type=Path)
    importer.add_argument("--output", type=Path, required=True)
    importer.add_argument("--html", type=Path)
    importer.add_argument("--run-id")
    importer.add_argument("--issue", help="Override the issue inferred from the first user message")
    runner = commands.add_parser(
        "run-container", help="Run an explicit command in a disposable Docker workspace"
    )
    runner.add_argument("workspace", type=Path)
    runner.add_argument("--image", default="python:3.12-slim")
    runner.add_argument("--timeout", type=float, default=30)
    runner.add_argument("--output", type=Path, required=True)
    runner.add_argument("--html", type=Path)
    runner.add_argument("--command", dest="arguments", nargs=argparse.REMAINDER, required=True)
    model = commands.add_parser("model-request", help="Request one response from a configured chat endpoint")
    model.add_argument("--base-url", required=True)
    model.add_argument("--model", required=True)
    model.add_argument("--prompt-file", type=Path, required=True)
    model.add_argument("--api-key-env", default="PATCHTRIALS_API_KEY")
    model.add_argument("--max-output-tokens", type=int, default=512)
    model.add_argument("--timeout", type=float, default=30)
    model.add_argument("--output", type=Path, required=True)
    model.add_argument("--html", type=Path)
    evaluator = commands.add_parser(
        "evaluate-python", help="Check two revisions against independent frozen unittest files"
    )
    evaluator.add_argument("original", type=Path)
    evaluator.add_argument("candidate", type=Path)
    evaluator.add_argument("tests", type=Path)
    evaluator.add_argument("--image", default="python:3.12-slim")
    evaluator.add_argument("--timeout", type=float, default=30)
    evaluator.add_argument("--output", type=Path, required=True)
    evaluator.add_argument("--html", type=Path)
    team = commands.add_parser("team-run", help="Run bounded tester/developer/reviewer JSON handoffs")
    team.add_argument("workspace", type=Path)
    team.add_argument("--issue-file", type=Path, required=True)
    provider = team.add_mutually_exclusive_group(required=True)
    provider.add_argument("--fixture", type=Path)
    provider.add_argument("--base-url")
    team.add_argument("--model")
    team.add_argument("--api-key-env", default="PATCHTRIALS_API_KEY")
    team.add_argument("--max-output-tokens", type=int, default=4096)
    team.add_argument("--max-calls", type=int, default=5)
    team.add_argument("--max-attempts", type=int, default=2)
    team.add_argument("--image", default="python:3.12-slim")
    team.add_argument("--timeout", type=float, default=30)
    team.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "team-run":
            if args.output.exists() or args.output.resolve().is_relative_to(args.workspace.resolve()):
                raise ValueError("Team output must be a new directory outside the input workspace")
            if args.base_url and not args.model:
                raise ValueError("--model is required with --base-url")
            docker = shutil.which("docker")
            if docker is None:
                raise RuntimeError(
                    "Docker CLI is unavailable. Team evaluation requires a running Docker engine."
                )
            try:
                probe = subprocess.run(
                    [docker, "version", "--format", "{{.Server.Version}}"],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                raise RuntimeError("Docker engine check timed out") from None
            if probe.returncode:
                raise RuntimeError("Docker engine is unavailable")
            client = (
                FixtureClient(json.loads(args.fixture.read_text(encoding="utf-8")))
                if args.fixture
                else ChatClient(
                    args.base_url,
                    args.model,
                    api_key=os.environ.get(args.api_key_env),
                    max_calls=args.max_calls,
                    max_output_tokens=args.max_output_tokens,
                    timeout=args.timeout,
                )
            )
            trace = run_team(
                args.workspace,
                args.issue_file.read_text(encoding="utf-8"),
                client,
                max_attempts=args.max_attempts,
                max_calls=args.max_calls,
                image=args.image,
                timeout=args.timeout,
            )
            export_team(trace, args.output)
            print(
                f"Team {trace['agent_exit']} · tests {trace['outcome']}. Report: {args.output / 'report.html'}"
            )
            return {"accepted": 0, "exhausted": 1, "failed": 2}[trace["agent_exit"]]
        if args.command == "evaluate-python":
            inputs = [path.resolve() for path in (args.original, args.candidate, args.tests)]
            outputs = [args.output.resolve()] + ([args.html.resolve()] if args.html else [])
            if len(set(outputs)) != len(outputs) or any(
                output.is_relative_to(source) for output in outputs for source in inputs
            ):
                raise ValueError("Evaluation outputs must be distinct and outside all input directories")
            trace = evaluate_python(
                args.original, args.candidate, args.tests, image=args.image, timeout=args.timeout
            )
            save(trace, args.output)
            if args.html:
                write_report([trace], args.html)
            print(f"Frozen-suite evaluation: {trace['outcome']}. Trace: {args.output}")
            return {"passed": 0, "failed": 1, "not_evaluated": 2}[trace["outcome"]]
        if args.command == "model-request":
            paths = [args.prompt_file.resolve(), args.output.resolve()]
            if args.html:
                paths.append(args.html.resolve())
            if len(set(paths)) != len(paths):
                raise ValueError("Prompt, output, and HTML paths must be different")
            prompt = args.prompt_file.read_text(encoding="utf-8")
            if not prompt.strip():
                raise ValueError("Prompt file must contain text")
            client = ChatClient(
                args.base_url,
                args.model,
                api_key=os.environ.get(args.api_key_env),
                max_calls=1,
                max_output_tokens=args.max_output_tokens,
                timeout=args.timeout,
            )
            result = client.complete([{"role": "user", "content": prompt}])
            trace = model_trace(prompt, result)
            save(trace, args.output)
            if args.html:
                write_report([trace], args.html)
            print(f"Model response saved to {args.output}. Correctness remains unevaluated.")
            return 0
        if args.command == "run-container":
            if args.html and args.output.resolve() == args.html.resolve():
                raise ValueError("Output and HTML paths must be different")
            result = run_container(args.workspace, args.arguments, image=args.image, timeout=args.timeout)
            trace = execution_trace(result)
            save(trace, args.output)
            if args.html:
                write_report([trace], args.html)
            print(json.dumps(result, indent=2))
            if result["error"] or result["cleanup_error"]:
                return 2
            return 124 if result["status"] == "timed_out" else result["exit_code"]
        if args.command == "demo":
            paths = generate(args.output, backend=args.backend)
            report_path = args.output / "report.html"
            write_report([load(path) for path in paths], report_path)
            print(f"Scripted demo complete. Report: {report_path.resolve()}")
            return 0
        if args.command == "import-mini":
            paths = [args.source.resolve(), args.output.resolve()]
            if args.html:
                paths.append(args.html.resolve())
            if len(set(paths)) != len(paths):
                raise ValueError("Source, output, and HTML paths must be different")
            trace = import_trajectory(args.source, run_id=args.run_id, issue=args.issue)
            save(trace, args.output)
            if args.html:
                write_report([trace], args.html)
            print(f"Imported {len(trace['events'])} messages. Test outcome: not_evaluated.")
            return 0
        traces = [load(path) for path in args.traces]
        if args.html:
            write_report(traces, args.html)
        print(json.dumps([summary(trace) for trace in traces], indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"patchtrials: {error}", file=sys.stderr)
        return 2
