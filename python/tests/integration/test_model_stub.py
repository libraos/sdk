"""The stand-in model endpoint that the integration job points the server at."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import httpx
import pytest

from tests.integration.model_stub import ANSWER, Handler

_MESSAGES = [{"role": "user", "content": "hi"}]


@pytest.fixture
def stub() -> Iterator[httpx.Client]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", trust_env=False) as c:
            yield c
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_model_list(stub: httpx.Client) -> None:
    assert stub.get("/v1/models").json()["data"][0]["id"] == "stub"


def test_chat_completion(stub: httpx.Client) -> None:
    body = stub.post("/v1/chat/completions", json={"model": "m", "messages": _MESSAGES}).json()
    assert body["model"] == "m"
    assert body["choices"][0]["message"]["content"] == ANSWER


def test_chat_completion_stream(stub: httpx.Client) -> None:
    resp = stub.post(
        "/v1/chat/completions", json={"model": "m", "messages": _MESSAGES, "stream": True}
    )
    assert resp.headers["Content-Type"] == "text/event-stream"
    events = [line.removeprefix("data: ") for line in resp.text.split("\n\n") if line]
    assert events.pop() == "[DONE]"
    deltas = [json.loads(e)["choices"][0]["delta"] for e in events]
    assert "".join(d.get("content", "") for d in deltas) == ANSWER


def test_unknown_path_is_404(stub: httpx.Client) -> None:
    assert stub.get("/v1/other").status_code == 404
    assert stub.post("/v1/embeddings", json={"input": "x"}).status_code == 404
    # The refused body was read, so the connection still works.
    assert stub.get("/v1/models").status_code == 200


def test_bad_body_is_400(stub: httpx.Client) -> None:
    assert stub.post("/v1/chat/completions", content=b"not json").status_code == 400
