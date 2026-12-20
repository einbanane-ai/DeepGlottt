from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "configure_local_models", ROOT / "scripts/configure_local_models.py"
)
configure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configure)


def test_local_models_become_active_and_other_services_stay(tmp_path: Path) -> None:
    path = tmp_path / "model_catalog.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "services": {
                    "llm": {
                        "active_profile_id": "old",
                        "active_model_id": "m",
                        "profiles": [{"id": "old", "models": []}],
                    },
                    "tts": {"active_profile_id": "voice", "profiles": [{"id": "voice"}]},
                },
            }
        )
    )
    assert configure.main([str(path)]) == 0
    catalog = json.loads(path.read_text())
    llm = catalog["services"]["llm"]
    assert llm["active_profile_id"] == "deepglottt-gateway"
    assert llm["profiles"][0]["base_url"] == "http://llm-gateway:8080/v1"
    assert [p["id"] for p in llm["profiles"]] == ["deepglottt-gateway", "old"]
    assert catalog["services"]["task"]["active_model_id"] == "gemma4-e2b"
    assert catalog["services"]["embedding"]["profiles"][0]["models"][0]["dimension"] == "768"
    assert catalog["services"]["tts"]["active_profile_id"] == "voice"
    assert path.with_suffix(".json.bak").exists()
    # Running it again doesn't duplicate profiles.
    configure.main([str(path)])
    assert len(json.loads(path.read_text())["services"]["llm"]["profiles"]) == 2
