"""DeepGlottt Claude bridge: lets the Pi ask Claude (via this Mac's Claude Code login)
for answers that must be accurate, such as grammar explanations and sentence checks.

Started and stopped by DeepGlottt.app; runs only while the app is open. It listens on
the Tailscale address and answers only the Pi. Each request runs one tool-free
`claude -p` call in an empty folder: no settings, no MCP servers, nothing saved.
Usage counts against the Claude subscription logged in here, not API credits.

    POST /v1/complete  {"system": "...", "prompt": "...", "model": "haiku"}  -> {"text": "..."}
    GET  /health                                                            -> {"ok": true}

Standard library only (macOS's /usr/bin/python3 is 3.9).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("DEEPGLOTTT_BRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("DEEPGLOTTT_BRIDGE_PORT", "11435"))
ALLOWED = set(os.environ.get("DEEPGLOTTT_BRIDGE_CLIENTS", "127.0.0.1").split(","))
CLAUDE = os.environ.get("DEEPGLOTTT_CLAUDE", "/opt/homebrew/bin/claude")
MODELS = {"haiku", "sonnet", "opus"}
TIMEOUT = 120
SLOTS = threading.BoundedSemaphore(2)
WORKDIR = tempfile.mkdtemp(prefix="deepglottt-claude-")


def run_claude(system: str, prompt: str, model: str) -> str:
    command = [
        CLAUDE, "-p", "--model", model, "--tools", "", "--setting-sources", "",
        "--strict-mcp-config", "--no-session-persistence", "--output-format", "text",
        "--system-prompt", system,
    ]  # fmt: skip
    env = dict(os.environ, PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
    result = subprocess.run(
        command, input=prompt, capture_output=True, text=True, timeout=TIMEOUT,
        cwd=WORKDIR, env=env,
    )  # fmt: skip
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[-400:] or "claude failed")
    lines = [line for line in result.stdout.splitlines() if not line.startswith("Warning: ")]
    return "\n".join(lines).strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "DeepGlotttBridge/1"

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self) -> bool:
        if self.client_address[0] in ALLOWED:
            return True
        self._send(403, {"error": "Not allowed."})
        return False

    def do_GET(self) -> None:  # noqa: N802
        if not self._allowed():
            return
        if self.path == "/health":
            self._send(200, {"ok": os.path.exists(CLAUDE)})
        else:
            self._send(404, {"error": "Not found."})

    def do_POST(self) -> None:  # noqa: N802
        if not self._allowed():
            return
        if self.path != "/v1/complete":
            self._send(404, {"error": "Not found."})
            return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 600_000)
            data = json.loads(self.rfile.read(length) or b"{}")
            system, prompt = str(data["system"])[:8000], str(data["prompt"])[:150_000]
        except (ValueError, KeyError):
            self._send(400, {"error": "Send JSON with system and prompt."})
            return
        model = data.get("model") if data.get("model") in MODELS else "haiku"
        if not SLOTS.acquire(timeout=30):
            self._send(503, {"error": "Busy."})
            return
        try:
            self._send(200, {"text": run_claude(system, prompt, model), "model": model})
        except Exception as error:  # noqa: BLE001 - reported to the caller, which falls back
            self._send(502, {"error": str(error)[:400]})
        finally:
            SLOTS.release()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        sys.stderr.write("bridge: " + (format % args) + "\n")


def main() -> None:
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
