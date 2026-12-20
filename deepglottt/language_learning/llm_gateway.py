"""DeepGlottt LLM gateway: one Ollama/OpenAI-compatible endpoint for the "main" model.

Heavy requests go to the Mac (Gemma 4 12B over Tailscale) when it's awake. When the
Mac doesn't answer within CONNECT_TIMEOUT, the request goes to the Pi's own Ollama
(Gemma 4 E2B) instead, with thinking switched off, since a small CPU model that thinks
first takes ~20x longer. A Mac that failed is skipped for MAC_RETRY_SECONDS, so only
one request pays the timeout. Both servers carry the model name "deepglottt-main".

    python -m deepglottt.language_learning.llm_gateway      # listens on :8080

Environment: DEEPGLOTTT_MAC_LLM, DEEPGLOTTT_PI_LLM (base URLs, e.g. http://ollama:11434),
DEEPGLOTTT_PI_WARM_MODELS (comma-separated Pi models to load at startup and keep loaded:
loading one cold from disk can take longer than the short timeouts of title, hint and
suggestion calls, and a timed-out call aborts the load, so it would never get warm).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import logging
import os
import time

import httpx
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 2.0
WARM_ATTEMPTS = 20
WARM_RETRY_SECONDS = 15.0
MAC_RETRY_SECONDS = 30.0
HOP_HEADERS = {
    "host", "connection", "keep-alive", "transfer-encoding", "content-length",
    "proxy-connection", "te", "trailer", "upgrade",
}  # fmt: skip
GENERATE_PATHS = ("/chat/completions", "/completions", "/api/chat", "/api/generate")


def without_thinking(path: str, body: bytes) -> bytes:
    """Ask the Pi's small model to answer directly instead of reasoning first."""
    if not body or not path.endswith(GENERATE_PATHS):
        return body
    try:
        data = json.loads(body)
    except ValueError:
        return body
    if not isinstance(data, dict):
        return body
    if path.startswith("/api/"):
        data["think"] = False
    else:
        data["reasoning_effort"] = "none"
        data.pop("reasoning", None)
    return json.dumps(data).encode()


async def warm_models(
    client: httpx.AsyncClient, pi_url: str, models: list[str], retry_seconds: float
) -> None:
    """Load each Pi model now and keep it loaded (Ollama starts after us, so retry)."""
    for model in models:
        for _ in range(WARM_ATTEMPTS):
            try:
                response = await client.post(
                    pi_url.rstrip("/") + "/api/generate",
                    json={"model": model, "keep_alive": -1},
                )
                if response.is_success:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(retry_seconds)
        else:
            logger.warning("could not warm %s on %s", model, pi_url)


def create_app(
    mac_url: str | None,
    pi_url: str,
    transport: httpx.AsyncBaseTransport | None = None,
    clock=time.monotonic,
    warm: list[str] | None = None,
    warm_retry_seconds: float = WARM_RETRY_SECONDS,
) -> Starlette:
    client = httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(connect=CONNECT_TIMEOUT, read=600.0, write=60.0, pool=10.0),
    )
    state = {"mac_down_until": 0.0}

    async def proxy(request: Request):
        body = await request.body()
        path = request.url.path
        query = f"?{request.url.query}" if request.url.query else ""
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS}
        targets = []
        if mac_url and clock() >= state["mac_down_until"]:
            targets.append(("mac", mac_url, body))
        targets.append(("pi", pi_url, without_thinking(path, body)))
        for name, base, content in targets:
            upstream = client.build_request(
                request.method, base.rstrip("/") + path + query, headers=headers, content=content
            )
            try:
                response = await client.send(upstream, stream=True)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError):
                if name == "mac":
                    state["mac_down_until"] = clock() + MAC_RETRY_SECONDS
                    continue
                return JSONResponse({"error": "No local model is reachable."}, status_code=502)
            if name == "mac":
                state["mac_down_until"] = 0.0
            out_headers = {
                k: v for k, v in response.headers.items() if k.lower() not in HOP_HEADERS
            }
            out_headers["X-LLM-Upstream"] = name
            return StreamingResponse(
                response.aiter_raw(),
                status_code=response.status_code,
                headers=out_headers,
                background=BackgroundTask(response.aclose),
            )
        return JSONResponse({"error": "No local model is reachable."}, status_code=502)

    @asynccontextmanager
    async def lifespan(_app):
        task = (
            asyncio.create_task(warm_models(client, pi_url, warm, warm_retry_seconds))
            if warm
            else None
        )
        yield
        if task:
            task.cancel()
        await client.aclose()

    methods = ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"]
    return Starlette(routes=[Route("/{path:path}", proxy, methods=methods)], lifespan=lifespan)


def main() -> None:
    import uvicorn

    app = create_app(
        os.environ.get("DEEPGLOTTT_MAC_LLM"),
        os.environ.get("DEEPGLOTTT_PI_LLM", "http://ollama:11434"),
        warm=[
            m.strip()
            for m in os.environ.get("DEEPGLOTTT_PI_WARM_MODELS", "").split(",")
            if m.strip()
        ],
    )
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), log_level="warning")


if __name__ == "__main__":
    main()
