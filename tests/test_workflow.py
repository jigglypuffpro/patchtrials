"""Verify the actual CLI, immutable fixture tests, and untrusted trace rendering."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from patchtrials.cli import main
from patchtrials.demo import run_demo
from patchtrials.report import render, summary
from patchtrials.trace import load, save, validate


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.single = run_demo("single")
        cls.team = run_demo("team")

    def test_scripted_candidates_run_against_real_tests(self):
        self.assertEqual(self.single["outcome"], "failed")
        self.assertEqual(self.team["outcome"], "passed")
        checks = [e for e in self.team["events"] if e["kind"] == "test"]
        self.assertIn("FAIL", checks[0]["artifact"])
        self.assertIn("FAIL", checks[1]["artifact"])
        self.assertIn("OK", checks[2]["artifact"])

    def test_html_escapes_untrusted_agent_content(self):
        trace = copy.deepcopy(self.team)
        trace["events"][0]["message"] = '<script>alert("x")</script>'
        trace["events"][0]["artifact"] = '<img src=x onerror="alert(1)">'
        html = render([trace])
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img ", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Scripted offline demonstration", html)

    def test_missing_cost_remains_unknown(self):
        trace = copy.deepcopy(self.team)
        trace.pop("cost_usd")
        self.assertIsNone(summary(trace)["cost_usd"])
        self.assertIn("Unknown", render([trace]))

    def test_invalid_traces_are_rejected(self):
        for update in (
            {"format": "other"},
            {"events": "bad"},
            {"outcome": "success"},
            {"outcome": []},
            {"cost_usd": float("nan")},
            {"duration_seconds": -1},
            {"cost_usd": True},
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate({**self.team, **update})

    def test_saved_trace_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            save(self.team, path)
            self.assertEqual(load(path), self.team)

    def test_cli_creates_demo_and_comparison(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()) as output:
            dest = Path(directory)
            self.assertEqual(main(["demo", "--output", str(dest)]), 0)
            self.assertTrue((dest / "report.html").is_file())
            output.truncate(0)
            output.seek(0)
            self.assertEqual(main(["compare", str(dest / "single.json"), str(dest / "team.json")]), 0)
            self.assertEqual([r["outcome"] for r in json.loads(output.getvalue())], ["failed", "passed"])

    def test_cli_explains_malformed_file(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()) as error:
            path = Path(directory) / "invalid.json"
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(main(["compare", str(path)]), 2)
            self.assertIn("Expected a patchtrials/1 run object", error.getvalue())
