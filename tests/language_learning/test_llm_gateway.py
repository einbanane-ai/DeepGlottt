from __future__ import annotations

import json

import httpx
from starlette.testclient import TestClient

from deepglottt.language_learning.llm_gateway import create_app, without_thinking


class Upstreams(httpx.AsyncBaseTransport):
    """Fake Mac and Pi Ollama servers; the Mac can be switched off."""

    def __init__(self) -> None:
        self.mac_up = True
        self.seen: list[tuple[str, dict]] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        body = json.loads(request.content or b"{}")
        self.seen.append((host, body))
        if host == "mac" and not self.mac_up:
            raise httpx.ConnectTimeout("asleep", request=request)
        payload = json.dumps({"from": host}).encode()
        return httpx.Response(
            200, headers={"content-type": "application/json"}, stream=httpx.ByteStream(payload)
        )


def chat(client: TestClient):
    return client.post(
        "/v1/chat/completions",
        json={"model": "deepglottt-main", "messages": [{"role": "user", "content": "hi"}]},
    )


def test_mac_answers_when_awake_and_pi_takes_over_without_thinking() -> None:
    upstreams = Upstreams()
    now = [0.0]
    client = TestClient(create_app("http://mac", "http://pi", upstreams, clock=lambda: now[0]))

    response = chat(client)
    assert response.json() == {"from": "mac"}
    assert response.headers["x-llm-upstream"] == "mac"
    assert "reasoning_effort" not in upstreams.seen[-1][1]

    upstreams.mac_up = False
    response = chat(client)
    assert response.json() == {"from": "pi"}
    assert upstreams.seen[-1][1]["reasoning_effort"] == "none"

    # The sleeping Mac is skipped for a while: straight to the Pi.
    upstreams.seen.clear()
    chat(client)
    assert [host for host, _ in upstreams.seen] == ["pi"]

    # Later it's tried again, and used once it's back.
    upstreams.mac_up = True
    now[0] += 31
    assert chat(client).json() == {"from": "mac"}


def test_without_thinking_handles_both_api_styles() -> None:
    native = json.loads(without_thinking("/api/chat", json.dumps({"model": "m"}).encode()))
    assert native["think"] is False
    assert without_thinking("/api/tags", b"") == b""
    assert without_thinking("/v1/chat/completions", b"not json") == b"not json"


def test_warms_pi_models_at_startup_and_retries_until_ollama_is_up() -> None:
    class SlowStart(Upstreams):
        def __init__(self) -> None:
            super().__init__()
            self.refusals = 2

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/generate" and self.refusals:
                self.refusals -= 1
                raise httpx.ConnectError("not up yet", request=request)
            return await super().handle_async_request(request)

    upstreams = SlowStart()
    app = create_app(None, "http://pi", upstreams, warm=["gemma4:e2b"], warm_retry_seconds=0.01)
    with TestClient(app):
        import time as _time

        deadline = _time.monotonic() + 2
        while not upstreams.seen and _time.monotonic() < deadline:
            _time.sleep(0.01)
    assert upstreams.seen == [("pi", {"model": "gemma4:e2b", "keep_alive": -1})]


def test_the_pi_takes_over_when_the_mac_drops_the_connection() -> None:
    for error in (httpx.ReadError, httpx.WriteError, httpx.ReadTimeout):
        upstreams = Upstreams()

        async def fail(request: httpx.Request, error=error, answer=upstreams.handle_async_request):
            if request.url.host == "mac":
                raise error("dropped", request=request)
            return await answer(request)

        upstreams.handle_async_request = fail
        client = TestClient(create_app("http://mac", "http://pi", upstreams))
        assert chat(client).json() == {"from": "pi"}
