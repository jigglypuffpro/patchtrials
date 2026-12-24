"""Exercise the frozen-suite protocol locally and with real Docker when enabled."""

import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchtrials.cli import main
from patchtrials.demo import FIXED, ORIGINAL, PARTIAL, TESTS
from patchtrials.evaluate import evaluate_python
from patchtrials.evaluate import test_result as parse_result
from patchtrials.trace import load

MIXED_OUTPUT_TEST = """
    def test_mixed_output(self):
        import os
        import sys
        self.assertEqual(os.fstat(sys.stdout.fileno()), os.fstat(sys.stderr.fileno()))
        sys.stdout.write('stdout without newline')
        sys.stdout.flush()
        sys.stderr.write('stderr without newline')
        sys.stderr.flush()
"""


def fixture(root, candidate=FIXED, original=ORIGINAL, tests=TESTS):
    paths = [root / name for name in ("original", "candidate", "suite")]
    for path in paths:
        path.mkdir()
    (paths[0] / "pagination.py").write_text(original)
    (paths[1] / "pagination.py").write_text(candidate)
    (paths[2] / "test_pagination.py").write_text(tests)
    return paths


def trusted_local_fixture(workspace, command, *, trusted_suite, **kwargs):
    """Only used with this test module's authored fixture, never external code."""
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(trusted_suite / "runner.py"), str(workspace)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return {
        "container_name": "local-protocol-fixture",
        "status": "completed",
        "exit_code": result.returncode,
        "output": result.stdout + result.stderr,
        "error": None,
        "cleanup_error": None,
        "output_truncated": False,
    }


class EvaluationTests(unittest.TestCase):
    def test_runner_serializes_mixed_output_before_its_result_record(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = fixture(Path(directory), tests=TESTS + MIXED_OUTPUT_TEST)
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = evaluate_python(*paths)
        self.assertEqual(trace["outcome"], "passed", trace["evaluation"])
        for record in trace["evaluation"]["runs"].values():
            self.assertIsNone(record["protocol_error"])
            self.assertIn("stdout without newlinestderr without newline", record["execution"]["output"])

    def test_same_frozen_suite_distinguishes_partial_and_complete_repairs(self):
        for candidate, expected in ((FIXED, "passed"), (PARTIAL, "failed")):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                paths = fixture(Path(directory), candidate=candidate)
                with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                    trace = evaluate_python(*paths)
                self.assertEqual(trace["outcome"], expected, trace["evaluation"])
                details = trace["evaluation"]
                expected_manifest = {"test_pagination.py": hashlib.sha256(TESTS.encode()).hexdigest()}
                self.assertEqual(details["test_manifest"], expected_manifest)
                baseline, proposed = (details["runs"][name]["tests"] for name in ("original", "candidate"))
                self.assertGreater(baseline["failures"], 0)
                self.assertEqual(baseline["test_ids"], proposed["test_ids"])
                for result in (baseline, proposed):
                    self.assertEqual(result["manifest_before"], expected_manifest)
                    self.assertEqual(result["manifest_after"], expected_manifest)
                self.assertEqual((paths[0] / "pagination.py").read_text(), ORIGINAL)
                self.assertEqual((paths[2] / "test_pagination.py").read_text(), TESTS)

    def test_inconclusive_baselines_and_unsupported_suites_never_pass(self):
        cases = [
            (FIXED, TESTS),
            ("raise RuntimeError('broken import')\n", TESTS),
            (ORIGINAL, "# No unittest cases\n"),
            (
                ORIGINAL,
                TESTS.replace("class PaginationTests", "@unittest.skip('fixture')\nclass PaginationTests"),
            ),
            (
                ORIGINAL,
                TESTS.replace(
                    "    def test_full_page", "    @unittest.expectedFailure\n    def test_full_page"
                ),
            ),
        ]
        for original, tests in cases:
            with (
                self.subTest(original=original[:20], tests=tests[:20]),
                tempfile.TemporaryDirectory() as directory,
            ):
                paths = fixture(Path(directory), original=original, tests=tests)
                with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                    trace = evaluate_python(*paths)
                self.assertEqual(trace["outcome"], "not_evaluated")

    def test_incomplete_execution_and_invalid_evidence_remain_unevaluated(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = fixture(Path(directory))
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                trace = evaluate_python(*paths)
            detail = trace["evaluation"]
            valid = detail["runs"]["candidate"]["execution"]
            manifest = detail["test_manifest"]
            for change in (
                {"status": "timed_out"},
                {"cleanup_error": "cleanup failed"},
                {"output_truncated": True},
                {"output": "process exited without evaluator result"},
                {"exit_code": 9},
            ):
                with self.subTest(change=change):
                    result, error = parse_result({**valid, **change}, manifest)
                    self.assertIsNone(result)
                    self.assertTrue(error)
            result, error = parse_result(valid, {"different.py": "wrong"})
            self.assertIsNone(result)
            self.assertIn("manifest", error)
            with patch("patchtrials.evaluate.run_container", return_value={**valid, "status": "timed_out"}):
                self.assertEqual(evaluate_python(*paths)["outcome"], "not_evaluated")

    def test_invalid_input_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = fixture(root)
            (paths[1] / "linked.py").symlink_to(paths[0] / "pagination.py")
            with (
                patch("patchtrials.evaluate.run_container") as execute,
                self.assertRaisesRegex(ValueError, "symlinks"),
            ):
                evaluate_python(*paths)
            execute.assert_not_called()

    def test_cli_preserves_inputs_and_returns_evaluation_status(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            paths = fixture(root)
            output = root / "result.json"
            arguments = [
                "evaluate-python",
                *map(str, paths),
                "--output",
                str(output),
                "--html",
                str(root / "report.html"),
            ]
            with patch("patchtrials.evaluate.run_container", side_effect=trusted_local_fixture):
                self.assertEqual(main(arguments), 0)
            self.assertEqual(load(output)["outcome"], "passed")
            self.assertTrue((root / "report.html").is_file())
            with (
                patch("patchtrials.evaluate.run_container") as execute,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(main([*arguments, "--output", str(paths[0] / "pagination.py")]), 2)
            execute.assert_not_called()
            self.assertEqual((paths[0] / "pagination.py").read_text(), ORIGINAL)


@unittest.skipUnless(
    os.environ.get("PATCHTRIALS_DOCKER_TESTS") == "1", "Enable real Docker integration tests"
)
class DockerEvaluationTests(unittest.TestCase):
    def test_mixed_stream_output_retains_structured_result(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = fixture(Path(directory), tests=TESTS + MIXED_OUTPUT_TEST)
            trace = evaluate_python(*paths)
            self.assertEqual(trace["outcome"], "passed", trace["evaluation"])
            for record in trace["evaluation"]["runs"].values():
                self.assertIsNone(record["protocol_error"])
                self.assertIn("stdout without newlinestderr without newline", record["execution"]["output"])
            self.check_cleanup(trace)

    def check_cleanup(self, trace):
        for record in trace["evaluation"]["runs"].values():
            result = record["execution"]
            self.assertTrue(result["protected_suite"])
            self.assertIsNone(result["cleanup_error"])
            probe = subprocess.run(["docker", "inspect", result["container_name"]], capture_output=True)
            self.assertNotEqual(probe.returncode, 0)

    def test_cli_evaluates_a_real_repair_and_preserves_host_files(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            paths = fixture(root)
            output = root / "evaluation.json"
            self.assertEqual(main(["evaluate-python", *map(str, paths), "--output", str(output)]), 0)
            trace = load(output)
            self.assertEqual(trace["outcome"], "passed", trace["evaluation"])
            self.assertEqual(trace["evaluation"]["runs"]["original"]["tests"]["tests_run"], 4)
            self.assertEqual((paths[0] / "pagination.py").read_text(), ORIGINAL)
            self.assertEqual((paths[2] / "test_pagination.py").read_text(), TESTS)
            self.check_cleanup(trace)

    def test_suite_and_runner_cannot_be_changed_by_the_candidate_user(self):
        protection = """
    def test_protected_files(self):
        import os
        from pathlib import Path
        root = Path('/patchtrials-evaluator')
        self.assertNotEqual(os.getuid(), 0)
        for path in (root, root / 'runner.py', root / 'tests', root / 'tests/test_pagination.py'):
            self.assertEqual(path.stat().st_uid, 0)
        with self.assertRaises(PermissionError):
            (root / 'tests/test_pagination.py').write_text('changed')
        with self.assertRaises(PermissionError):
            (root / 'runner.py').chmod(0o777)
        with self.assertRaises(PermissionError):
            (root / 'tests').rename(root / 'replaced')
"""
        with tempfile.TemporaryDirectory() as directory:
            paths = fixture(Path(directory), tests=TESTS + protection)
            trace = evaluate_python(*paths)
            self.assertEqual(trace["outcome"], "passed", trace["evaluation"])
            self.assertEqual(trace["evaluation"]["runs"]["candidate"]["tests"]["tests_run"], 5)
            self.check_cleanup(trace)
