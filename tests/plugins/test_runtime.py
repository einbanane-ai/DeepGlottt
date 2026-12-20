"""Runtime gate and Tool/Capability worker contract tests."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from deepglottt.core.capability_protocol import CapabilityManifest, TurnCapability
from deepglottt.core.context import UnifiedContext
from deepglottt.plugins.manifest import parse_manifest
from deepglottt.plugins.registry import PluginInstallation, PluginRegistry
import deepglottt.plugins.runtime as runtime
from deepglottt.plugins.runtime import (
    PluginRuntimeError,
    PluginWorkerCapability,
    PluginWorkerTool,
    entry_point_allowed,
)
from deepglottt.runtime.stream_bus import StreamBus


def _raw_manifest() -> dict:
    return {
        "schema_version": "deepglottt.plugin/v1",
        "id": "org.deepglottt.learning_echo",
        "name": "Learning Echo Example",
        "version": "1.0.0",
        "description_i18n": {"en": "Example"},
        "author": "DeepGlottt",
        "license": "Apache-2.0",
        "homepage": "https://example.com",
        "source_url": "https://example.com/source",
        "compatibility": {
            "deepglottt": ">=1.6,<3",
            "api": {"tool": "1", "capability": "1", "http_route": "1"},
        },
        "permissions": {"network": []},
        "dependencies": [],
        "extensions": [
            {"type": "tool", "id": "learning_echo", "entry_point": "learning_echo.worker"},
            {
                "type": "capability",
                "id": "learning_echo_capability",
                "entry_point": "learning_echo.worker",
            },
            {
                "type": "http_route",
                "id": "learning_echo_http",
                "entry_point": "learning_echo.worker",
                "path": "/echo",
                "methods": ["POST"],
                "auth": "public",
            },
        ],
    }


def _installation(tmp_path: Path) -> PluginInstallation:
    venv_path = tmp_path / "venv"
    venv_path.mkdir(exist_ok=True)
    return PluginInstallation(
        version="1.0.0",
        artifact_path=tmp_path / "artifact.whl",
        artifact_sha256="0" * 64,
        venv_path=venv_path,
        python_path=Path(sys.executable),
        installed_at="2026-09-07T00:00:00+00:00",
    )


def _registry(tmp_path: Path) -> PluginRegistry:
    manifest = parse_manifest(_raw_manifest())
    registry = PluginRegistry(
        state_path=tmp_path / "plugins.json",
        installed_distributions=[],
        deepglottt_version="1.6.0",
    )
    installation = _installation(tmp_path)
    state = registry.state_snapshot()
    state["plugins"][manifest.id] = {
        "manifest": manifest.to_dict(),
        "installation": installation.to_dict(),
        "history": [],
    }
    registry.replace_state(state)
    return registry


def test_entry_point_gate_requires_exact_permission_approval(tmp_path) -> None:
    registry = _registry(tmp_path)

    assert not entry_point_allowed(
        registry, extension_type="tool", entry_point="learning_echo.worker"
    )
    registry.approve("org.deepglottt.learning_echo")
    assert entry_point_allowed(registry, extension_type="tool", entry_point="learning_echo.worker")
    registry.set_enabled("org.deepglottt.learning_echo", False)
    assert not entry_point_allowed(
        registry, extension_type="tool", entry_point="learning_echo.worker"
    )


def test_http_worker_response_status_and_headers_are_whitelisted(tmp_path, monkeypatch) -> None:
    manifest = parse_manifest(_raw_manifest())
    installation = _installation(tmp_path)

    class FixedClient:
        def __init__(self, response: dict) -> None:
            self.response = response
            self.payload: dict | None = None

        def request(self, operation: str, payload: dict | None = None) -> dict:
            assert operation == "handle_http"
            assert payload is not None and payload["http"]["auth"] == "public"
            self.payload = payload
            return self.response

    valid = runtime.PluginWorkerHttpRoute(
        manifest=manifest,
        installation=installation,
        extension_id="learning_echo_http",
    )
    client = FixedClient({"http": {"status": 201, "headers": {"cache-control": "no-store"}}})
    monkeypatch.setattr(valid, "_client", client)
    assert valid.handle(method="POST", path="/echo", query={}).body is None
    assert client.payload == {
        "http": {
            "method": "POST",
            "path": "/echo",
            "query": {},
            "body": None,
            "auth": "public",
        }
    }

    invalid_cases = [
        {"http": {"status": 301}},
        {"http": {"status": 200, "headers": {"Set-Cookie": "session=secret"}}},
        {"http": {"status": 200, "headers": {"Cache-Control": "public"}}},
        {"http": {"status": 204, "body": {}}},
        {"http": None},
    ]
    for response in invalid_cases:
        rejected = runtime.PluginWorkerHttpRoute(
            manifest=manifest,
            installation=installation,
            extension_id="learning_echo_http",
        )
        monkeypatch.setattr(rejected, "_client", FixedClient(response))
        with pytest.raises(PluginRuntimeError, match="handle_http"):
            rejected.handle(method="POST", path="/echo", query={})


def test_worker_permission_declaration_cannot_exceed_manifest(tmp_path, monkeypatch) -> None:
    manifest = parse_manifest(_raw_manifest())
    client = runtime._WorkerClient(
        python_path=Path(sys.executable),
        venv_path=tmp_path / "venv",
        module="learning_echo.worker",
        permissions=dict(manifest.permissions.scopes),
    )

    with pytest.raises(PluginRuntimeError, match="unapproved network"):
        client.validate_permissions({"network": ["https://unapproved.example"]})


def test_worker_error_response_is_rejected(tmp_path, monkeypatch) -> None:
    client = runtime._WorkerClient(
        python_path=Path(sys.executable),
        venv_path=tmp_path / "venv",
        module="learning_echo.worker",
        permissions={},
    )
    monkeypatch.setattr(
        runtime,
        "_run_worker",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout='{"error": "contract violation"}', stderr=""
        ),
    )

    with pytest.raises(PluginRuntimeError, match="contract violation"):
        client.request("describe_tool")


def test_one_failed_worker_does_not_block_other_managed_extensions(tmp_path, monkeypatch) -> None:
    registry = _registry(tmp_path)
    registry.approve("org.deepglottt.learning_echo")

    class _Capability(TurnCapability):
        manifest = CapabilityManifest(name="learning_echo_capability", description="Echo")

        async def run(self, context: UnifiedContext, stream) -> None:
            return None

    def broken_tool(**_kwargs):
        raise runtime.PluginRuntimeError("worker unavailable")

    monkeypatch.setattr(runtime, "PluginWorkerTool", broken_tool)
    monkeypatch.setattr(runtime, "PluginWorkerCapability", lambda **_kwargs: _Capability())

    workers = runtime.load_enabled_workers(registry)

    assert isinstance(workers[0], _Capability)


_WINDOWS_SYSTEM_ENV = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "PATHEXT")


def test_worker_env_keeps_windows_system_variables_only(monkeypatch, tmp_path) -> None:
    for key in _WINDOWS_SYSTEM_ENV:
        monkeypatch.setenv(key, os.environ.get(key) or str(tmp_path))
    monkeypatch.setenv("DEEPGLOTTT_TEST_PROVIDER_KEY", "not-for-plugins")

    env = runtime._clean_env()

    assert {key: env.get(key) for key in _WINDOWS_SYSTEM_ENV} == {
        key: os.environ[key] for key in _WINDOWS_SYSTEM_ENV
    }
    assert "DEEPGLOTTT_TEST_PROVIDER_KEY" not in env


def test_worker_env_can_open_a_socket() -> None:
    # On Windows a child without SYSTEMROOT fails here with WinError 10106,
    # before any plugin code (asyncio, httpx, ...) gets to run.
    probe = "import socket; socket.socket().close()"
    completed = subprocess.run(
        [sys.executable, "-c", probe], env=runtime._clean_env(), capture_output=True
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
