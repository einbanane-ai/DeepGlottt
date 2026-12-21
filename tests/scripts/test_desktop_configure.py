"""The Mac app's setup helper: writes the chosen AI into the model catalog."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "desktop_configure", ROOT / "apps/desktop/configure.py"
)
configure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configure)


@pytest.fixture(autouse=True)
def no_app_init(monkeypatch):
    # The real one points the process's runtime home at tmp_path; the folder is enough here.
    monkeypatch.setattr(configure, "init_home", lambda home: None)


def catalog(home: Path) -> dict:
    return json.loads((home / "data/user/settings/model_catalog.json").read_text())


def test_cloud_key_comes_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPGLOTTT_SETUP_KEY", "sk-test")
    configure.main(
        ["--home", str(tmp_path), "--ai", "cloud", "--provider", "openai", "--model", "m1"]
    )
    cat = catalog(tmp_path)
    for service in ("llm", "task"):
        s = cat["services"][service]
        assert s["active_profile_id"] == configure.PROFILE_ID
        profile = s["profiles"][0]
        assert profile["binding"] == "openai"
        assert profile["base_url"] == "https://api.openai.com/v1"
        assert profile["api_key"] == "sk-test"
        assert profile["models"][0]["model"] == "m1"
    path = tmp_path / "data/user/settings/model_catalog.json"
    assert path.stat().st_mode & 0o077 == 0


def test_local_and_claude_profiles(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPGLOTTT_SETUP_KEY", raising=False)
    configure.main(
        [
            "--home",
            str(tmp_path),
            "--ai",
            "local",
            "--base-url",
            "http://127.0.0.1:11439/v1",
            "--model",
            "gemma4:e2b",
        ]
    )
    profile = catalog(tmp_path)["services"]["llm"]["profiles"][0]
    assert (profile["binding"], profile["base_url"]) == ("ollama", "http://127.0.0.1:11439/v1")
    assert profile["models"][0]["reasoning_effort"] == "none"
    configure.main(["--home", str(tmp_path), "--ai", "claude", "--model", "sonnet"])
    profiles = catalog(tmp_path)["services"]["llm"]["profiles"]
    assert len(profiles) == 1 and profiles[0]["binding"] == "claude_code"


def test_none_removes_only_our_profile(tmp_path, monkeypatch):
    settings = tmp_path / "data/user/settings"
    settings.mkdir(parents=True)
    theirs = {"id": "mine", "binding": "openai", "models": [{"id": "x"}]}
    (settings / "model_catalog.json").write_text(
        json.dumps(
            {
                "services": {
                    "llm": {
                        "profiles": [theirs],
                        "active_profile_id": "mine",
                        "active_model_id": "x",
                    }
                }
            }
        )
    )
    monkeypatch.setenv("DEEPGLOTTT_SETUP_KEY", "k")
    configure.main(["--home", str(tmp_path), "--ai", "cloud", "--provider", "groq", "--model", "g"])
    assert [p["id"] for p in catalog(tmp_path)["services"]["llm"]["profiles"]] == [
        configure.PROFILE_ID,
        "mine",
    ]
    configure.main(["--home", str(tmp_path), "--ai", "none"])
    llm = catalog(tmp_path)["services"]["llm"]
    assert [p["id"] for p in llm["profiles"]] == ["mine"]
    assert llm["active_profile_id"] is None
    assert (settings / "model_catalog.json.bak").exists()


def test_cloud_without_key_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPGLOTTT_SETUP_KEY", raising=False)
    with pytest.raises(SystemExit):
        configure.main(
            ["--home", str(tmp_path), "--ai", "cloud", "--provider", "openai", "--model", "m"]
        )


def test_language_only_on_the_first_setup(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(configure, "set_language", lambda home, lang: calls.append(lang))
    configure.main(["--home", str(tmp_path), "--ai", "none", "--language", "de"])
    assert calls == ["de"]
    interface = tmp_path / "data/user/settings/interface.json"
    interface.write_text('{"language": "fr"}')
    configure.main(["--home", str(tmp_path), "--ai", "none", "--language", "de"])
    assert calls == ["de"]  # the learner's own choice stays
