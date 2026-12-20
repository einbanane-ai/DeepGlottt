"""Module boundaries, lifecycle safety and per-turn extension ownership."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys

import pytest

from deepglottt.modules import catalog, lifecycle


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "state_path", lambda: tmp_path / "modules.json")
    monkeypatch.setattr(lifecycle, "state_path", lambda: tmp_path / "modules.json")


def test_installed_distributions_skip_core_and_absent_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(catalog, "source_checkout", lambda: False)
    monkeypatch.setattr(catalog, "installed", lambda name: name in {"server", "web"})

    distributions = catalog.installed_distributions()

    assert distributions == ["deepglottt-server", "deepglottt-web"]


def test_installed_distributions_are_empty_in_a_source_checkout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(catalog, "source_checkout", lambda: True)

    assert catalog.installed_distributions() == []


def test_environment_lock_crosses_process_boundaries():
    command = [
        sys.executable,
        "-c",
        "from deepglottt.modules.lifecycle import environment_lease; "
        "lease=environment_lease(exclusive=True); lease.__enter__()",
    ]
    with lifecycle.environment_lease():
        result = subprocess.run(command, text=True, capture_output=True)
        assert result.returncode != 0
        assert "Environment is in use" in result.stderr
    assert subprocess.run(command, capture_output=True).returncode == 0


def test_invalid_state_is_preserved_and_fails_closed():
    catalog.state_path().write_text('{"schema_version":1,"enabled":{"solve":"yes"}}')
    with pytest.raises(ValueError, match="Invalid module selection"):
        lifecycle.change("enable", "solve")
    assert '"yes"' in catalog.state_path().read_text()


def test_core_cannot_be_removed():
    for action in ("disable", "uninstall"):
        with pytest.raises(lifecycle.ModuleLifecycleError, match="core module"):
            lifecycle.plan(action, "core")


def test_per_turn_factory_once_and_state_isolation(monkeypatch):
    from deepglottt.capabilities import registry
    from deepglottt.core.context import UnifiedContext

    calls = []

    @dataclass
    class Extension:
        name: str = "test_extension"
        owned_tools: tuple = ()

        def is_active(self, context):
            return context.user_message == "activate"

    def factory():
        calls.append(1)
        return Extension()

    monkeypatch.setattr(registry, "BUILTIN_LOOP_CAPABILITY_SPECS", ())
    monkeypatch.setattr(
        registry, "discover_external_loop_capabilities", lambda: (("test_extension", factory),)
    )
    first = UnifiedContext(user_message="idle")
    assert not registry.active_loop_capabilities(first)
    first.user_message = "activate"
    active = registry.active_loop_capabilities(first)[0]
    assert registry.active_loop_capabilities(first)[0] is active
    second = UnifiedContext(user_message="activate")
    assert registry.active_loop_capabilities(second)[0] is not active
    assert len(calls) == 2


def test_manifest_dependency_order_and_path_ownership():
    from build_support import owner

    rows = catalog.manifests()
    for name, row in rows.items():
        order = catalog.dependency_order([name])
        assert order[-1] == name
        for prefix in row["paths"]:
            assert owner(prefix) == catalog.module_for_path(prefix) == name
        for kind in ("capabilities", "loops"):
            for spec in row[kind].values():
                relative = spec["class_path"].split(":")[0].replace(".", "/") + ".py"
                assert catalog.module_for_path(relative) == name


def test_service_callbacks_remain_paired_for_partial_startup():
    from deepglottt.modules.services import module_service_callbacks

    starts = module_service_callbacks("start", None)
    stops = module_service_callbacks("stop", None)
    assert len(starts) == len(stops)
    for start, stop in zip(starts, stops):
        assert start.args[0].replace(":start_", ":stop_") == stop.args[0]


@pytest.mark.parametrize("action", ["install", "uninstall"])
def test_invalid_state_never_modifies_packages(action, monkeypatch):
    catalog.state_path().write_text('{"schema_version":1,"enabled":{"solve":"invalid"}}')
    monkeypatch.setattr(lifecycle, "source_checkout", lambda: False)
    monkeypatch.setattr(lifecycle, "_pip", lambda _argv: pytest.fail("pip mutated invalid state"))
    with pytest.raises(ValueError, match="Invalid module selection"):
        lifecycle.change(action, "solve")


def test_shared_home_is_locked_across_python_environments(tmp_path, monkeypatch):
    with lifecycle.environment_lease():
        monkeypatch.setattr(sys, "prefix", str(tmp_path / "different-environment"))
        with pytest.raises(lifecycle.ModuleLifecycleError, match="in use"):
            with lifecycle.environment_lease(exclusive=True):
                pytest.fail("Another interpreter changed a live deployment")
