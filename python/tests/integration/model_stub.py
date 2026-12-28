"""A stand-in for an OpenAI-compatible model endpoint, standard library only.

The integration job points the LibraOS server at it, so the job needs no model
key. It serves the model list and chat completions, with and without streaming.
The answer is always ``ANSWER``. Any other path is a 404.

    python tests/integration/model_stub.py --port 9999

The name does not match ``test_*.py``, so pytest does not collect it. Its own
tests are in test_model_stub.py.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

ANSWER = "PONG"
_USAGE = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        if self.path == "/v1/models":
            self._json(200, {"object": "list", "data": [{"id": "stub", "object": "model"}]})
        else:
            self._error(404, f"no such path: {self.path}")

    def do_POST(self) -> None:
        # Read the body first: the connection is reused for the next request.
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path != "/v1/chat/completions":
            self._error(404, f"no such path: {self.path}")
            return
        try:
            request = json.loads(raw)
        except ValueError:
            request = None
        if not isinstance(request, dict):
            self._error(400, "the body is not a JSON object")
            return
        model = request.get("model", "stub")
        if request.get("stream"):
            self._stream(model)
        else:
            message = {"role": "assistant", "content": ANSWER}
            choice = {"index": 0, "message": message, "finish_reason": "stop"}
            self._json(200, _completion("chat.completion", model, choice, usage=_USAGE))

    def _stream(self, model: str) -> None:
        kind = "chat.completion.chunk"
        text = {"index": 0, "delta": {"role": "assistant", "content": ANSWER}, "finish_reason": None}
        stop = {"index": 0, "delta": {}, "finish_reason": "stop"}
        chunks = [_completion(kind, model, text), _completion(kind, model, stop, usage=_USAGE)]
        lines = [json.dumps(chunk) for chunk in chunks] + ["[DONE]"]
        self._send(200, "text/event-stream", "".join(f"data: {line}\n\n" for line in lines))

    def _json(self, status: int, body: dict[str, Any]) -> None:
        self._send(status, "application/json", json.dumps(body))

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": {"message": message, "type": "invalid_request_error"}})

    def _send(self, status: int, content_type: str, body: str) -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _completion(kind: str, model: str, choice: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"id": "stub", "object": kind, "created": 0, "model": model, "choices": [choice], **extra}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stand-in for an OpenAI-compatible endpoint")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9999)
    args = parser.parse_args()
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
