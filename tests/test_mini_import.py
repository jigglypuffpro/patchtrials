"""Exercise real files and the CLI while keeping recorded commands inert."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from patchtrials.cli import main
from patchtrials.mini import import_trajectory
from patchtrials.report import render, summary
from patchtrials.trace import load

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "mini-recorded.traj.json"


class MiniImportTests(unittest.TestCase):
    def test_submission_and_test_claim_are_not_a_verified_outcome(self):
        trace = import_trajectory(EXAMPLE)
        self.assertEqual(trace["agent_exit"], "Submitted")
        self.assertEqual(trace["outcome"], "not_evaluated")
        self.assertIsNone(summary(trace)["test_runs"])
        self.assertIsNone(trace["duration_seconds"])
        self.assertEqual(trace["cost_usd"], 0.004)
        self.assertIn("Test correctness remains unevaluated", render([trace]))
        document = json.loads(EXAMPLE.read_text())
        self.assertEqual([json.loads(event["artifact"]) for event in trace["events"]], document["messages"])
        self.assertEqual(trace["source"]["info"], document["info"])

    def test_legacy_multimodal_and_response_messages_are_preserved(self):
        messages = [
            {"role": "user", "content": "Fix the visible bug."},
            {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "A screenshot"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
                ],
            },
            {"type": "function_call", "name": "bash", "arguments": '{"command":"echo ok"}'},
            {"type": "function_call_output", "call_id": "example", "output": "ok"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_text(json.dumps(messages))
            trace = import_trajectory(path, run_id="custom", issue="Override")
        self.assertEqual(trace["run_id"], "custom")
        self.assertEqual(trace["issue"], "Override")
        self.assertIsNone(trace["cost_usd"])
        self.assertIsNone(trace["agent_exit"])
        self.assertEqual(trace["events"][2]["agent"], "function_call")
        self.assertEqual([json.loads(event["artifact"]) for event in trace["events"]], messages)

    def test_cli_import_does_not_execute_recorded_commands(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            marker = root / "executed"
            source, output, html = root / "source.json", root / "trace.json", root / "report.html"
            document = json.loads(EXAMPLE.read_text())
            document["messages"][2]["extra"]["actions"][0]["command"] = f"touch {marker}"
            source.write_text(json.dumps(document))
            before = source.read_bytes()
            self.assertEqual(
                main(["import-mini", str(source), "--output", str(output), "--html", str(html)]), 0
            )
            self.assertFalse(marker.exists())
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(load(output)["outcome"], "not_evaluated")
            self.assertIn("touch", html.read_text())

    def test_invalid_import_leaves_existing_output_untouched(self):
        original = json.loads(EXAMPLE.read_text())
        documents = [None, {}, {"messages": "bad"}, {"messages": [None]}, {"messages": [], "info": []}]
        for replacement in (
            {"trajectory_format": "mini-swe-agent-99.0"},
            {"info": {"model_stats": {"instance_cost": -1}}},
            {"info": {"model_stats": {"instance_cost": "unknown"}}},
            {"info": {"exit_status": []}},
            {"messages": [{"role": {"unexpected": "object"}}]},
        ):
            documents.append({**copy.deepcopy(original), **replacement})
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            root = Path(directory)
            source, output = root / "source.json", root / "output.json"
            output.write_text("keep existing output")
            for document in documents:
                with self.subTest(document=document):
                    source.write_text(json.dumps(document))
                    self.assertEqual(main(["import-mini", str(source), "--output", str(output)]), 2)
                    self.assertEqual(output.read_text(), "keep existing output")

    def test_cli_rejects_overlapping_paths_before_writing(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            root = Path(directory)
            source, output = root / "source.json", root / "output.json"
            source.write_bytes(EXAMPLE.read_bytes())
            before = source.read_bytes()
            attempts = [
                ["--output", str(source)],
                ["--output", str(output), "--html", str(source)],
                ["--output", str(output), "--html", str(output)],
            ]
            for options in attempts:
                with self.subTest(options=options):
                    self.assertEqual(main(["import-mini", str(source), *options]), 2)
                    self.assertEqual(source.read_bytes(), before)
                    self.assertFalse(output.exists())
