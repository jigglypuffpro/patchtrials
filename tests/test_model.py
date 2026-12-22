"""Check the real HTTP client against a local contract-test server."""

import io
import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from patchtrials.cli import main
from patchtrials.model import RESPONSE_LIMIT, ChatClient, model_trace
from patchtrials.report import summary
from patchtrials.trace import load

REPLY = {
    "id": "fixture-response",
    "model": "fixture-model-version",
    "choices": [
        {"message": {"role": "assistant", "content": "Inspect pagination.py."}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25},
}


@contextmanager
def endpoint(reply=REPLY, *, status=200, headers=None, delay=0):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            received.append(
                {
                    "path": self.path,
                    "body": json.loads(body),
                    "authorization": self.headers.get("Authorization"),
                }
            )
            if delay:
                time.sleep(delay)
            document = reply(received[-1]) if callable(reply) else reply
            raw = document if isinstance(document, bytes) else json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("x-request-id", "fixture-request")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", received
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


class ModelTests(unittest.TestCase):
    def test_request_contract_usage_and_secret_handling(self):
        with endpoint() as (url, received):
            client = ChatClient(
                url, "fixture-alias", api_key="fixture-secret", max_calls=1, max_output_tokens=64
            )
            result = client.complete([{"role": "user", "content": "Inspect the issue."}])
            with self.assertRaisesRegex(RuntimeError, "call limit"):
                client.complete([{"role": "user", "content": "Second request"}])
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["path"], "/v1/chat/completions")
        self.assertEqual(received[0]["authorization"], "Bearer fixture-secret")
        self.assertEqual(received[0]["body"]["max_completion_tokens"], 64)
        self.assertFalse(received[0]["body"]["stream"])
        self.assertEqual(result["usage"], REPLY["usage"])
        self.assertEqual(result["requested_model"], "fixture-alias")
        self.assertEqual(result["response_model"], "fixture-model-version")
        self.assertEqual(result["request_id"], "fixture-request")
        trace = model_trace("Inspect the issue.", result)
        self.assertNotIn("fixture-secret", json.dumps(trace))
        self.assertIsNone(trace["cost_usd"])
        self.assertIsNone(summary(trace)["test_runs"])
        self.assertEqual(trace["outcome"], "not_evaluated")

    def test_tool_calls_and_missing_usage_survive(self):
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": '{"path":"x.py"}'},
                }
            ],
        }
        with endpoint({"choices": [{"message": message, "finish_reason": "tool_calls"}]}) as (url, received):
            result = ChatClient(url, "fixture").complete(
                [{"role": "user", "content": "Inspect"}],
                tools=[{"type": "function", "function": {"name": "read_file"}}],
            )
        self.assertEqual(result["message"], message)
        self.assertIsNone(result["usage"])
        self.assertEqual(received[0]["body"]["tools"][0]["function"]["name"], "read_file")

    def test_concurrent_call_limit_is_shared(self):
        with endpoint() as (url, received):
            client = ChatClient(url, "fixture", max_calls=1)
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [
                    pool.submit(client.complete, [{"role": "user", "content": "Inspect"}]) for _ in range(4)
                ]
                successes = 0
                for future in futures:
                    try:
                        future.result()
                        successes += 1
                    except RuntimeError as error:
                        self.assertIn("call limit", str(error))
            self.assertEqual(successes, 1)
            self.assertEqual(client.calls, 1)
            self.assertEqual(len(received), 1)

    def test_http_errors_consume_one_attempt_without_retry(self):
        for status in (401, 429, 500):
            with (
                self.subTest(status=status),
                endpoint(b"private-provider-diagnostic", status=status) as (url, received),
            ):
                client = ChatClient(url, "fixture", max_calls=1)
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}") as error:
                    client.complete([{"role": "user", "content": "Inspect"}])
                self.assertNotIn("private-provider-diagnostic", str(error.exception))
                self.assertEqual(client.calls, 1)
                self.assertEqual(len(received), 1)

    def test_redirects_are_not_followed(self):
        with endpoint() as (target, target_requests):
            with endpoint(status=302, headers={"Location": target + "/receive"}) as (url, received):
                with self.assertRaisesRegex(RuntimeError, "HTTP 302"):
                    ChatClient(url, "fixture", api_key="fixture-secret").complete(
                        [{"role": "user", "content": "Inspect"}]
                    )
        self.assertEqual(len(received), 1)
        self.assertEqual(target_requests, [])

    def test_timeout_and_oversized_reply_fail_cleanly(self):
        with endpoint(delay=0.2) as (url, received):
            client = ChatClient(url, "fixture", timeout=0.05)
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                client.complete([{"role": "user", "content": "Inspect"}])
            self.assertEqual(client.calls, 1)
        with endpoint(b"x" * (RESPONSE_LIMIT + 1)) as (url, received):
            with self.assertRaisesRegex(ValueError, "1 MiB"):
                ChatClient(url, "fixture").complete([{"role": "user", "content": "Inspect"}])

    def test_malformed_replies_are_rejected(self):
        replies = [
            b"bad-json",
            [],
            {"choices": []},
            {"choices": [{}]},
            {"choices": [{"message": {"content": {"bad": "shape"}}}]},
            {"choices": [{"message": {"role": "user", "content": "Wrong role"}}]},
            {"choices": [{"message": {"role": "assistant", "tool_calls": ["bad"]}}]},
            {**REPLY, "usage": {"prompt_tokens": -1}},
            {**REPLY, "usage": "bad"},
        ]
        for reply in replies:
            with self.subTest(reply=reply), endpoint(reply) as (url, received), self.assertRaises(ValueError):
                ChatClient(url, "fixture").complete([{"role": "user", "content": "Inspect"}])

    def test_cli_records_request_and_preserves_prompt(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            endpoint() as (url, received),
            redirect_stdout(io.StringIO()),
        ):
            root = Path(directory)
            prompt, output = root / "issue.txt", root / "response.json"
            prompt.write_text("Inspect the issue.")
            arguments = [
                "model-request",
                "--base-url",
                url,
                "--model",
                "fixture",
                "--prompt-file",
                str(prompt),
                "--api-key-env",
                "PATCHTRIALS_TEST_UNUSED_KEY",
                "--output",
                str(output),
                "--html",
                str(root / "report.html"),
            ]
            self.assertEqual(main(arguments), 0)
            self.assertEqual(load(output)["model_result"]["usage"], REPLY["usage"])
            self.assertEqual(prompt.read_text(), "Inspect the issue.")
            self.assertTrue((root / "report.html").is_file())
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main([*arguments, "--output", str(prompt)]), 2)
            self.assertEqual(len(received), 1)

    def test_configuration_rejects_invalid_limits_and_url_secrets(self):
        for config in (
            {"max_calls": 0},
            {"max_output_tokens": True},
            {"timeout": float("nan")},
            {"api_key": "secret\nvalue"},
        ):
            with self.subTest(config=config), self.assertRaises(ValueError):
                ChatClient("http://127.0.0.1/v1", "fixture", **config)
        for url in (
            "file:///tmp/model",
            "https://secret:password@example.com/v1",
            "https://example.com/v1?key=secret",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ChatClient(url, "fixture")
