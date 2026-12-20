"""Check command isolation and cleanup with a real Docker engine when enabled."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from patchtrials.cli import main
from patchtrials.container import OUTPUT_LIMIT, run_container
from patchtrials.trace import load


class ContainerInputTests(unittest.TestCase):
    def test_invalid_commands_and_limits_fail_before_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            for command, timeout in [([], 30), ([""], 30), (["python"], 0), (["python"], float("nan"))]:
                with self.subTest(command=command, timeout=timeout), self.assertRaises(ValueError):
                    run_container(workspace, command, timeout=timeout)

    def test_cli_routes_arguments_to_runner_validation(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()) as error:
            root = Path(directory)
            self.assertEqual(
                main(
                    [
                        "run-container",
                        str(root),
                        "--output",
                        str(root / "result.json"),
                        "--timeout",
                        "0",
                        "--command",
                        "python",
                        "--version",
                    ]
                ),
                2,
            )
            self.assertIn("Timeout must be a positive finite number", error.getvalue())
            self.assertFalse((root / "result.json").exists())


@unittest.skipUnless(
    os.environ.get("PATCHTRIALS_DOCKER_TESTS") == "1", "Enable real Docker integration tests"
)
class DockerIntegrationTests(unittest.TestCase):
    def assert_container_removed(self, result):
        probe = subprocess.run(
            ["docker", "inspect", result["container_name"]],
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(probe.returncode, 0)
        self.assertIsNone(result["cleanup_error"])

    def test_demo_uses_container_tests_through_the_cli(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            self.assertEqual(main(["demo", "--backend", "docker", "--output", str(root)]), 0)
            single, team = load(root / "single.json"), load(root / "team.json")
            self.assertEqual(single["outcome"], "failed")
            self.assertEqual(team["outcome"], "passed")
            self.assertEqual(team["backend"], "docker")
            for trace in (single, team):
                for event in trace["events"]:
                    if event["kind"] == "test":
                        self.assert_container_removed(json.loads(event["artifact"]))

    def test_cli_copies_workspace_and_preserves_real_exit_code(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            workspace = root / "source"
            workspace.mkdir()
            source = workspace / "value.txt"
            source.write_text("original")
            script = (
                "from pathlib import Path; "
                "p=Path('value.txt'); assert p.read_text() == 'original'; "
                "p.write_text('changed'); print('container executed'); raise SystemExit(7)"
            )
            trace_path = root / "run.json"
            self.assertEqual(
                main(
                    [
                        "run-container",
                        str(workspace),
                        "--output",
                        str(trace_path),
                        "--html",
                        str(root / "report.html"),
                        "--command",
                        "python",
                        "-c",
                        script,
                    ]
                ),
                7,
            )
            trace = load(trace_path)
            result = trace["execution_result"]
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["exit_code"], 7)
            self.assertIn("container executed", result["output"])
            self.assertEqual(source.read_text(), "original")
            self.assertEqual(trace["outcome"], "not_evaluated")
            self.assertTrue((root / "report.html").is_file())
            self.assert_container_removed(result)

    def test_timeout_removes_container_and_its_child_processes(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_container(
                Path(directory),
                [
                    "python",
                    "-u",
                    "-c",
                    "import subprocess,time; subprocess.Popen(['sleep','60']); print('started'); time.sleep(60)",
                ],
                timeout=2,
            )
        self.assertEqual(result["status"], "timed_out")
        self.assertIsNone(result["exit_code"])
        self.assertIn("started", result["output"])
        self.assertIsNone(result["error"])
        self.assert_container_removed(result)

    def test_output_limit_and_network_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_container(
                Path(directory),
                [
                    "python",
                    "-c",
                    "import socket; "
                    "s=socket.socket(); s.settimeout(1); "
                    "assert s.connect_ex(('1.1.1.1',53)) != 0; "
                    f"print('x' * {OUTPUT_LIMIT + 1000})",
                ],
            )
        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(result["output_truncated"])
        self.assertEqual(len(result["output"]), OUTPUT_LIMIT)
        self.assert_container_removed(result)

    def test_failed_startup_retains_infrastructure_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_container(Path(directory), ["patchtrials-command-that-does-not-exist"])
        self.assertEqual(result["status"], "infrastructure_error")
        self.assertIsNone(result["exit_code"])
        self.assertTrue(result["error"])
        self.assert_container_removed(result)
