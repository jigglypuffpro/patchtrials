"""A bounded client for OpenAI-compatible Chat Completions endpoints."""

import json
import math
import threading
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from patchtrials.trace import FORMAT

RESPONSE_LIMIT = 1024 * 1024


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


class ChatClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str | None = None,
        max_calls: int = 5,
        max_output_tokens: int = 512,
        timeout: float = 30,
    ):
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Base URL must be an HTTP(S) API root without credentials, query, or fragment")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("A model identifier is required")
        for name, value in (("max_calls", max_calls), ("max_output_tokens", max_output_tokens)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Timeout must be a positive finite number")
        if api_key and ("\n" in api_key or "\r" in api_key):
            raise ValueError("API key must be a single-line value")
        self.endpoint = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.max_calls = max_calls
        self.max_output_tokens = max_output_tokens
        self.timeout = timeout
        self._api_key = api_key
        self._calls = 0
        self._lock = threading.Lock()

    @property
    def calls(self) -> int:
        with self._lock:
            return self._calls

    def complete(self, messages: list[dict], *, tools: list[dict] | None = None) -> dict:
        if (
            not isinstance(messages, list)
            or not messages
            or any(not isinstance(message, dict) for message in messages)
        ):
            raise ValueError("messages must be a nonempty list of objects")
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "max_completion_tokens": self.max_output_tokens,
        }
        if tools is not None:
            if not isinstance(tools, list) or any(not isinstance(tool, dict) for tool in tools):
                raise ValueError("tools must be a list of objects")
            payload["tools"] = tools
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        with self._lock:
            if self._calls >= self.max_calls:
                raise RuntimeError("Model call limit reached")
            self._calls += 1
            attempt = self._calls
        started = time.monotonic()
        try:
            with build_opener(NoRedirects()).open(request, timeout=self.timeout) as response:
                raw = response.read(RESPONSE_LIMIT + 1)
                request_id = response.headers.get("x-request-id")
        except HTTPError as error:
            status = error.code
            error.close()
            raise RuntimeError(
                f"Model endpoint returned HTTP {status}. The attempt counts toward the call limit."
            ) from None
        except (URLError, OSError, HTTPException):
            raise RuntimeError(
                "Model request failed or timed out. The attempt counts toward the call limit."
            ) from None
        if len(raw) > RESPONSE_LIMIT:
            raise ValueError("Model response exceeds the 1 MiB limit")
        try:
            document = json.loads(raw)
        except (ValueError, UnicodeError):
            raise ValueError("Model endpoint returned invalid JSON") from None
        if (
            not isinstance(document, dict)
            or not isinstance(document.get("choices"), list)
            or not document["choices"]
        ):
            raise ValueError("Model response must contain a nonempty choices list")
        choice = document["choices"][0]
        if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
            raise ValueError("Model response must contain an assistant message")
        message = choice["message"]
        if message.get("role") != "assistant":
            raise ValueError("Model response message role must be assistant")
        if message.get("content") is not None and not isinstance(message["content"], str):
            raise ValueError("Assistant content must be text or null")
        if message.get("tool_calls") is not None and (
            not isinstance(message["tool_calls"], list)
            or any(not isinstance(tool, dict) for tool in message["tool_calls"])
        ):
            raise ValueError("Assistant tool_calls must be a list of objects or null")
        usage = document.get("usage")
        if usage is not None:
            if not isinstance(usage, dict):
                raise ValueError("Model usage must be an object or null")
            for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
                value = usage.get(field)
                if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                    raise ValueError(f"Model usage {field} must be a nonnegative integer")
        return {
            "message": message,
            "usage": usage,
            "requested_model": self.model,
            "response_model": document.get("model"),
            "response_id": document.get("id"),
            "request_id": request_id,
            "finish_reason": choice.get("finish_reason"),
            "attempt": attempt,
            "max_output_tokens": self.max_output_tokens,
            "duration_seconds": round(time.monotonic() - started, 3),
        }


def model_trace(prompt: str, result: dict) -> dict:
    content = result["message"].get("content")
    return {
        "format": FORMAT,
        "run_id": f"model-{time.time_ns()}",
        "issue": prompt,
        "execution": "model_request",
        "outcome": "not_evaluated",
        "cost_usd": None,
        "duration_seconds": result["duration_seconds"],
        "events": [
            {
                "agent": "model",
                "kind": "model_response",
                "message": content if isinstance(content, str) else json.dumps(result["message"]),
                "artifact": json.dumps(result, indent=2),
            }
        ],
        "model_result": result,
    }
