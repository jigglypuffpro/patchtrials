"""Verify role ordering, frozen evidence, budgets and real coordinator execution."""

import contextlib
import copy
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_evaluate import trusted_local_fixture
from test_model import endpoint

from patchtrials.cli import main
from patchtrials.demo import FIXED, ORIGINAL
from patchtrials.model import ChatClient
from patchtrials.team import FixtureClient, run_team
from patchtrials.trace import load

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FIXTURE = json.loads((EXAMPLES / "team-pagination.json").read_text())
ISSUE = (EXAMPLES / "team-pagination-issue.txt").read_text()


def project(root, source=ORIGINAL):
    path = root / "source"
    path.mkdir()
    (path / "pagination.py").write_text(source)
    return path


class TeamTests(unittest.TestCase):
    def test_two_candidate_handoffs_freeze_tests_and_preserve_feedback(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = project(Path(directory))
            client = FixtureClient(copy.deepcopy(FIXTURE))
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(workspace, ISSUE, client)
            self.assertEqual((trace["agent_exit"], trace["outcome"]), ("accepted", "passed"))
            self.assertEqual((trace["team"]["calls_attempted"], client.calls), (5, 5))
            requests = [event for event in trace["events"] if event["kind"] == "request"]
            self.assertEqual(
                [event["agent"] for event in requests],
                ["tester", "developer", "reviewer", "developer", "reviewer"],
            )
            frozen_index = next(i for i, event in enumerate(trace["events"]) if event["kind"] == "freeze")
            self.assertLess(frozen_index, trace["events"].index(requests[1]))
            feedback = json.loads(requests[3]["artifact"])["feedback"]
            self.assertEqual(feedback["evaluation"]["outcome"], "failed")
            self.assertIn("invalid arguments", feedback["review"]["reason"])
            review_request = json.loads(requests[2]["artifact"])
            self.assertIn("--- a/pagination.py", review_request["patch"])
            self.assertEqual(review_request["original_files"]["pagination.py"], ORIGINAL)
            self.assertEqual([item["outcome"] for item in trace["team"]["evaluations"]], ["failed", "passed"])
            for evaluation in trace["team"]["evaluations"]:
                self.assertEqual(evaluation["evaluation"]["test_manifest"], trace["team"]["test_manifest"])
            self.assertEqual(trace["team"]["candidate_files"]["pagination.py"], FIXED)
            self.assertEqual((workspace / "pagination.py").read_text(), ORIGINAL)
            self.assertEqual(trace["execution"], "scripted_team_fixture")
            self.assertEqual(trace["cost_usd"], 0)

    def test_reviewer_acceptance_cannot_override_failing_tests(self):
        fixture = copy.deepcopy(FIXTURE)
        fixture["responses"][2]["content"] = {"decision": "accept", "reason": "Authored incorrect review"}
        with tempfile.TemporaryDirectory() as directory:
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(project(Path(directory)), ISSUE, FixtureClient(fixture), max_attempts=1)
        self.assertEqual((trace["agent_exit"], trace["outcome"]), ("exhausted", "failed"))
        decision = next(event for event in trace["events"] if event["kind"] == "decision")
        self.assertTrue(json.loads(decision["artifact"])["acceptance_blocked"])

    def test_shared_call_budget_stops_at_each_handoff(self):
        for budget in (1, 2, 3):
            with self.subTest(budget=budget), tempfile.TemporaryDirectory() as directory:
                client = FixtureClient(copy.deepcopy(FIXTURE))
                with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                    trace = run_team(project(Path(directory)), ISSUE, client, max_calls=budget)
                self.assertEqual(trace["agent_exit"], "exhausted")
                self.assertEqual(trace["team"]["calls_attempted"], budget)
                self.assertEqual(client.calls, budget)
                self.assertIn("call limit", trace["team"]["termination_reason"])
        fixture = copy.deepcopy(FIXTURE)
        fixture["responses"][1]["content"]["files"]["pagination.py"] = FIXED
        with tempfile.TemporaryDirectory() as directory:
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(project(Path(directory)), ISSUE, FixtureClient(fixture), max_calls=2)
        self.assertEqual((trace["agent_exit"], trace["outcome"]), ("exhausted", "passed"))

    def test_invalid_file_proposals_fail_without_writing_outside_workspace(self):
        invalid = [
            {"../escaped.py": "bad"},
            {"/absolute.py": "bad"},
            {"a\\bad.py": "bad"},
            {"a.py": 1},
            {"a.py": "", "a.py/child.py": ""},
            {"not-python.txt": "bad"},
        ]
        for files in invalid:
            with self.subTest(files=files), tempfile.TemporaryDirectory() as directory:
                fixture = copy.deepcopy(FIXTURE)
                fixture["responses"][0]["content"]["files"] = files
                with patch("patchtrials.evaluate.run_container") as execute:
                    trace = run_team(project(Path(directory)), ISSUE, FixtureClient(fixture))
                self.assertEqual(trace["agent_exit"], "failed")
                self.assertEqual(trace["team"]["calls_attempted"], 1)
                execute.assert_not_called()
                self.assertFalse((Path(directory) / "escaped.py").exists())

    def test_malformed_decisions_tool_calls_and_model_failures_are_recorded(self):
        fixture = copy.deepcopy(FIXTURE)
        fixture["responses"][2]["content"]["decision"] = []
        with tempfile.TemporaryDirectory() as directory:
            workspace = project(Path(directory))
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(workspace, ISSUE, FixtureClient(fixture))
            self.assertEqual(trace["agent_exit"], "failed")
            measured_first_candidate = trace["team"]["evaluations"][0]
            for reply in (
                {"message": {"content": "invalid json"}},
                {"message": {"content": "{}", "tool_calls": [{"function": {"name": "execute"}}]}},
            ):
                client = FixtureClient(FIXTURE)
                with patch.object(client, "complete", return_value=reply):
                    trace = run_team(workspace, ISSUE, client)
                self.assertEqual(trace["agent_exit"], "failed")
                self.assertEqual(trace["team"]["calls_attempted"], 1)
                self.assertEqual(trace["team"]["candidate_attempts"], 0)
            with patch.object(client, "complete", side_effect=RuntimeError("fixture provider unavailable")):
                trace = run_team(workspace, ISSUE, client)
            self.assertEqual(trace["team"]["calls_attempted"], 1)
            self.assertIn("provider unavailable", trace["team"]["termination_reason"])
            with patch(
                "patchtrials.team.evaluate_python",
                side_effect=[
                    measured_first_candidate,
                    RuntimeError("fixture engine failed on second candidate"),
                ],
            ):
                trace = run_team(workspace, ISSUE, FixtureClient(copy.deepcopy(FIXTURE)))
            self.assertEqual((trace["agent_exit"], trace["outcome"]), ("failed", "not_evaluated"))
            self.assertEqual(trace["team"]["candidate_attempts"], 2)
            self.assertEqual(len(trace["team"]["evaluations"]), 1)

    def test_http_adapter_runs_all_roles_and_keeps_usage_without_credentials(self):
        replies = iter(FIXTURE["responses"])

        def reply(request):
            response = next(replies)
            envelope = json.loads(request["body"]["messages"][-1]["content"])
            self.assertEqual(response["role"], envelope["role"])
            return {
                "model": "local-contract-fixture",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(response["content"])},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            }

        with tempfile.TemporaryDirectory() as directory, endpoint(reply) as (url, received):
            client = ChatClient(url, "contract-fixture", api_key="fixture-only-secret", max_calls=5)
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(project(Path(directory)), ISSUE, client)
        self.assertEqual(trace["agent_exit"], "accepted")
        self.assertEqual(len(received), 5)
        self.assertNotIn("fixture-only-secret", json.dumps(trace))
        self.assertIsNone(trace["cost_usd"])
        responses = [
            json.loads(event["artifact"]) for event in trace["events"] if event["kind"] == "model_response"
        ]
        self.assertEqual([response["attempt"] for response in responses], [1, 2, 3, 4, 5])
        self.assertTrue(all(response["usage"]["total_tokens"] == 30 for response in responses))

    def test_already_passing_original_stops_before_review(self):
        with tempfile.TemporaryDirectory() as directory:
            client = FixtureClient(copy.deepcopy(FIXTURE))
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = run_team(project(Path(directory), FIXED), ISSUE, client)
        self.assertEqual((trace["agent_exit"], trace["outcome"]), ("failed", "not_evaluated"))
        self.assertEqual(client.calls, 2)
        self.assertFalse(any(event["agent"] == "reviewer" for event in trace["events"]))

    def test_cli_exports_replayable_artifacts_without_overwriting_inputs(self):
        actual_run = subprocess.run

        def probe_or_run(arguments, **kwargs):
            if arguments[:2] == ["/fixture/docker", "version"]:
                return subprocess.CompletedProcess(arguments, 0)
            return actual_run(arguments, **kwargs)

        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            workspace = project(root)
            output = root / "run"
            (workspace / "empty-data").mkdir()
            arguments = [
                "team-run",
                str(workspace),
                "--issue-file",
                str(EXAMPLES / "team-pagination-issue.txt"),
                "--fixture",
                str(EXAMPLES / "team-pagination.json"),
                "--output",
                str(output),
            ]
            with (
                patch("patchtrials.cli.shutil.which", return_value="/fixture/docker"),
                patch("patchtrials.cli.subprocess.run", side_effect=probe_or_run),
                patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture),
            ):
                self.assertEqual(main(arguments), 0)
            trace = load(output / "trace.json")
            self.assertEqual(trace["agent_exit"], "accepted")
            self.assertEqual((output / "candidate/pagination.py").read_text(), FIXED)
            self.assertTrue((output / "candidate/empty-data").is_dir())
            self.assertIn("Scripted response fixture", (output / "report.html").read_text())
            self.assertEqual((workspace / "pagination.py").read_text(), ORIGINAL)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(arguments), 2)
                self.assertEqual(main([*arguments, "--output", str(workspace / "run")]), 2)

    def test_invalid_limits_and_large_inputs_fail_before_model_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = project(Path(directory))
            client = FixtureClient(FIXTURE)
            for limits in ({"max_calls": 0}, {"max_attempts": True}, {"timeout": float("nan")}):
                with self.subTest(limits=limits), self.assertRaises(ValueError):
                    run_team(workspace, ISSUE, client, **limits)
            (workspace / "large.py").write_text("x" * (256 * 1024 + 1))
            with self.assertRaisesRegex(ValueError, "256 KiB"):
                run_team(workspace, ISSUE, client)
            (workspace / "large.py").unlink()
            (workspace / "linked.py").symlink_to(workspace / "pagination.py")
            with self.assertRaisesRegex(ValueError, "symlinks"):
                run_team(workspace, ISSUE, client)
            self.assertEqual(client.calls, 0)


@unittest.skipUnless(
    os.environ.get("PATCHTRIALS_DOCKER_TESTS") == "1", "Enable real Docker integration tests"
)
class DockerTeamTests(unittest.TestCase):
    def test_fixture_cli_runs_two_repair_attempts_with_real_frozen_evaluation(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            workspace = project(root)
            output = root / "team"
            self.assertEqual(
                main(
                    [
                        "team-run",
                        str(workspace),
                        "--issue-file",
                        str(EXAMPLES / "team-pagination-issue.txt"),
                        "--fixture",
                        str(EXAMPLES / "team-pagination.json"),
                        "--output",
                        str(output),
                    ]
                ),
                0,
            )
            trace = load(output / "trace.json")
            self.assertEqual((trace["agent_exit"], trace["outcome"]), ("accepted", "passed"))
            self.assertEqual(trace["team"]["candidate_attempts"], 2)
            self.assertEqual(trace["team"]["calls_attempted"], 5)
            self.assertEqual([item["outcome"] for item in trace["team"]["evaluations"]], ["failed", "passed"])
            self.assertEqual((workspace / "pagination.py").read_text(), ORIGINAL)
            self.assertEqual((output / "candidate/pagination.py").read_text(), FIXED)
            for evaluation in trace["team"]["evaluations"]:
                self.assertEqual(evaluation["evaluation"]["test_manifest"], trace["team"]["test_manifest"])
                for record in evaluation["evaluation"]["runs"].values():
                    execution = record["execution"]
                    self.assertIsNone(execution["cleanup_error"])
                    probe = subprocess.run(
                        ["docker", "inspect", execution["container_name"]], capture_output=True
                    )
                    self.assertNotEqual(probe.returncode, 0)
