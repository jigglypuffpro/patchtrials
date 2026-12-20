import argparse
import json
import sys
from pathlib import Path

from patchtrials.demo import generate
from patchtrials.mini import import_trajectory
from patchtrials.report import summary, write_report
from patchtrials.trace import load, save


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare coding-agent runs and inspect their evidence.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run the scripted offline fixture with real local tests")
    demo.add_argument("--output", type=Path, default=Path("runs/demo"))
    compare = commands.add_parser("compare", help="Compare versioned JSON traces without executing them")
    compare.add_argument("traces", nargs="+", type=Path)
    compare.add_argument("--html", type=Path)
    importer = commands.add_parser("import-mini", help="Import recorded mini-SWE-agent messages")
    importer.add_argument("source", type=Path)
    importer.add_argument("--output", type=Path, required=True)
    importer.add_argument("--html", type=Path)
    importer.add_argument("--run-id")
    importer.add_argument("--issue", help="Override the issue inferred from the first user message")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            paths = generate(args.output)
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
