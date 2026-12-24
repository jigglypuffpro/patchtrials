"""Exercise a shared evaluator and content-pinned public development tasks."""

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_evaluate import trusted_local_fixture
from test_model import endpoint

from patchtrials.cli import main
from patchtrials.evaluate import manifest
from patchtrials.model import ChatClient
from patchtrials.study import load_task_set, run_fixture_study
from patchtrials.team import FixtureClient, run_single, run_team
from patchtrials.trace import load

BUNDLE = Path(__file__).resolve().parents[1] / "examples/development-v1/task-set.json"


def task_inputs(arm="single"):
    bundle = load_task_set(BUNDLE)
    root, task = bundle["root"], bundle["tasks"][0]
    return (
        root / task["source"],
        (root / task["issue"]).read_text(),
        root / task["tests"],
        FixtureClient(json.loads((root / task[f"{arm}_fixture"]).read_text())),
    )


class StudyTests(unittest.TestCase):
    def test_baseline_and_team_use_identical_tests_with_shared_caps(self):
        source, issue, tests, single = task_inputs()
        team = task_inputs("team")[-1]
        with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
            baseline = run_single(source, issue, tests, single, max_calls=5, max_attempts=5)
            combined = run_team(source, issue, team, tests_dir=tests, max_calls=5, max_attempts=5)
        for trace in (baseline, combined):
            self.assertEqual((trace["agent_exit"], trace["outcome"]), ("accepted", "passed"))
            self.assertEqual(trace["team"]["limits"], {"max_calls": 5, "max_attempts": 5})
            self.assertEqual(trace["team"]["test_source"], "provided")
            self.assertEqual(trace["team"]["test_manifest"], manifest(tests))
            self.assertEqual([item["outcome"] for item in trace["team"]["evaluations"]], ["failed", "passed"])
            self.assertFalse(
                any(event["agent"] == "tester" and event["kind"] == "request" for event in trace["events"])
            )
        self.assertEqual(baseline["team"]["calls_attempted"], 2)
        self.assertEqual(combined["team"]["calls_attempted"], 4)
        self.assertFalse(any(event["agent"] == "reviewer" for event in baseline["events"]))
        self.assertEqual(baseline["execution"], "scripted_single_fixture")

    def test_single_budget_and_original_failure_requirements(self):
        source, issue, tests, client = task_inputs()
        with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
            trace = run_single(source, issue, tests, client, max_calls=1)
        self.assertEqual((trace["agent_exit"], trace["outcome"]), ("exhausted", "failed"))
        self.assertEqual(client.calls, 1)
        bundle = load_task_set(BUNDLE)
        reference = bundle["root"] / bundle["tasks"][0]["reference"]
        client = task_inputs()[-1]
        with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
            trace = run_single(reference, issue, tests, client)
        self.assertEqual((trace["agent_exit"], trace["outcome"]), ("failed", "not_evaluated"))
        self.assertEqual(client.calls, 1)

    def test_pins_reject_changed_missing_added_and_linked_files(self):
        for change in ("changed", "missing", "added", "linked", "escape", "duplicate"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "bundle"
                shutil.copytree(BUNDLE.parent, root)
                path = root / BUNDLE.name
                document = json.loads(path.read_text())
                issue = root / document["tasks"][0]["issue"]
                if change == "changed":
                    issue.write_text(issue.read_text() + "changed")
                elif change == "missing":
                    issue.unlink()
                elif change == "added":
                    (root / "extra.py").write_text("# unpinned")
                elif change == "linked":
                    (root / "linked.py").symlink_to(issue)
                else:
                    if change == "escape":
                        document["tasks"][0]["source"] = "../outside"
                    else:
                        document["tasks"][1]["id"] = document["tasks"][0]["id"]
                    path.write_text(json.dumps(document))
                with self.assertRaises(ValueError):
                    load_task_set(path)
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["check-tasks", str(path)]), 2)

    def test_fixture_study_exports_ten_complete_cases_without_changing_pins(self):
        before = load_task_set(BUNDLE)["bundle_sha256"]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "study"
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                result = run_fixture_study(BUNDLE, output)
            self.assertEqual(len(result["cases"]), 10)
            self.assertFalse(result["performance_evaluation"])
            self.assertEqual(result["mode"], "scripted-fixture")
            self.assertTrue((output / "report.html").is_file())
            for index in range(0, 10, 2):
                single, team = result["cases"][index : index + 2]
                self.assertEqual(single["test_manifest"], team["test_manifest"])
            for case in result["cases"]:
                self.assertEqual((case["agent_exit"], case["outcome"]), ("accepted", "passed"))
                trace = load(output / case["trace"])
                self.assertEqual(trace["study"]["bundle_sha256"], before)
                self.assertEqual(trace["cost_usd"], 0)
                self.assertEqual(trace["team"]["candidate_attempts"], 2)
                bundle = load_task_set(BUNDLE)
                task = next(task for task in bundle["tasks"] if task["id"] == case["task_id"])
                self.assertEqual(
                    manifest(output / Path(case["trace"]).parent / "candidate"),
                    manifest(bundle["root"] / task["reference"]),
                )
                for evaluation in trace["team"]["evaluations"]:
                    baseline = evaluation["evaluation"]["runs"]["original"]["tests"]
                    self.assertGreater(baseline["failures"], 0)
                    self.assertEqual(baseline["errors"], 0)
            self.assertEqual(json.loads((output / "summary.json").read_text()), result)
        self.assertEqual(load_task_set(BUNDLE)["bundle_sha256"], before)

    def test_cli_baseline_exports_and_fixture_study_retains_failed_cases(self):
        actual_run = subprocess.run

        def probe_or_run(arguments, **kwargs):
            if arguments[:2] == ["/fixture/docker", "version"]:
                return subprocess.CompletedProcess(arguments, 0)
            return actual_run(arguments, **kwargs)

        bundle = load_task_set(BUNDLE)
        root, task = bundle["root"], bundle["tasks"][0]
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["check-tasks", str(BUNDLE)]), 0)
            output = Path(directory) / "single"
            arguments = [
                "single-run",
                str(root / task["source"]),
                "--issue-file",
                str(root / task["issue"]),
                "--tests",
                str(root / task["tests"]),
                "--fixture",
                str(root / task["single_fixture"]),
                "--output",
                str(output),
            ]
            with (
                patch("patchtrials.cli.shutil.which", return_value="/fixture/docker"),
                patch("patchtrials.cli.subprocess.run", side_effect=probe_or_run),
                patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture),
            ):
                self.assertEqual(main(arguments), 0)
            self.assertEqual(load(output / "trace.json")["execution"], "scripted_single_fixture")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(arguments), 2)
                self.assertEqual(main([*arguments, "--output", str(root / task["tests"] / "run")]), 2)
            output = Path(directory) / "exhausted-study"
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                self.assertEqual(
                    main(["study-fixture", str(BUNDLE), "--output", str(output), "--max-calls", "1"]), 1
                )
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(len(summary["cases"]), 10)
            self.assertTrue(all(case["agent_exit"] == "exhausted" for case in summary["cases"]))

    def test_single_http_adapter_preserves_usage_and_configuration(self):
        source, issue, tests, fixture = task_inputs()
        replies = iter(fixture.responses)

        def reply(request):
            envelope = json.loads(request["body"]["messages"][-1]["content"])
            self.assertEqual((envelope["role"], envelope["strategy"]), ("developer", "single"))
            return {
                "model": "local-contract-fixture",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(next(replies)["content"])},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            }

        with endpoint(reply) as (url, received):
            client = ChatClient(
                url, "fixture-alias", api_key="fixture-private-key", max_calls=2, max_output_tokens=64
            )
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_single(source, issue, tests, client, max_calls=2)
        self.assertEqual(trace["agent_exit"], "accepted")
        self.assertEqual(len(received), 2)
        self.assertEqual(trace["team"]["backend"]["max_output_tokens"], 64)
        self.assertNotIn("fixture-private-key", json.dumps(trace))
        self.assertIsNone(trace["cost_usd"])
        responses = [
            json.loads(event["artifact"]) for event in trace["events"] if event["kind"] == "model_response"
        ]
        self.assertTrue(all(result["usage"]["total_tokens"] == 30 for result in responses))

    def test_invalid_configuration_stops_before_calls_and_output(self):
        source, issue, tests, client = task_inputs()
        with self.assertRaisesRegex(ValueError, "requires"):
            run_team(source, issue, client, strategy="single")
        with self.assertRaises(ValueError):
            run_team(source, issue, client, strategy="unknown")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "invalid"
            with self.assertRaises(ValueError):
                run_fixture_study(BUNDLE, output, max_calls=0)
            self.assertFalse(output.exists())
        self.assertEqual(client.calls, 0)

    def test_comparison_manifest_mismatch_blocks_case_export(self):
        source, issue, tests, client = task_inputs()
        with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
            trace = run_single(source, issue, tests, client)
        wrong = copy.deepcopy(trace)
        wrong["team"]["test_manifest"] = {"wrong.py": "wrong"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "mismatch"
            with (
                patch("patchtrials.study.run_team", return_value=wrong),
                self.assertRaisesRegex(RuntimeError, "shared test suite"),
            ):
                run_fixture_study(BUNDLE, output)
            self.assertFalse((output / "pagination/single/trace.json").exists())


@unittest.skipUnless(
    os.environ.get("PATCHTRIALS_DOCKER_TESTS") == "1", "Enable real Docker integration tests"
)
class DockerStudyTests(unittest.TestCase):
    def test_all_ten_fixture_runs_use_real_frozen_evaluation_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            output = Path(directory) / "study"
            code = main(["study-fixture", str(BUNDLE), "--output", str(output)])
            result = json.loads((output / "summary.json").read_text())
            failures = []
            for case in result["cases"]:
                if case["agent_exit"] != "accepted":
                    trace = load(output / case["trace"])
                    failures.append(
                        {
                            "task": case["task_id"],
                            "arm": case["arm"],
                            "reason": trace["team"]["termination_reason"],
                            "evaluations": [
                                {
                                    "reason": evaluation["evaluation"]["reason"],
                                    "runs": {
                                        name: {
                                            "protocol_error": record["protocol_error"],
                                            "execution": record["execution"],
                                        }
                                        for name, record in evaluation["evaluation"]["runs"].items()
                                    },
                                }
                                for evaluation in trace["team"]["evaluations"]
                            ],
                        }
                    )
            if failures and os.environ.get("CI"):
                shutil.copytree(output, Path("runs/failed-study"), dirs_exist_ok=True)
            self.assertEqual(code, 0, json.dumps(failures, indent=2))
            self.assertEqual(len(result["cases"]), 10)
            self.assertFalse(result["performance_evaluation"])
            for case in result["cases"]:
                self.assertEqual((case["agent_exit"], case["outcome"]), ("accepted", "passed"))
                trace = load(output / case["trace"])
                self.assertEqual(trace["team"]["test_manifest"], case["test_manifest"])
                self.assertEqual(
                    [item["outcome"] for item in trace["team"]["evaluations"]], ["failed", "passed"]
                )
                for evaluation in trace["team"]["evaluations"]:
                    for record in evaluation["evaluation"]["runs"].values():
                        execution = record["execution"]
                        self.assertIsNone(execution["cleanup_error"])
                        probe = subprocess.run(
                            ["docker", "inspect", execution["container_name"]], capture_output=True
                        )
                        self.assertNotEqual(probe.returncode, 0)
        load_task_set(BUNDLE)
