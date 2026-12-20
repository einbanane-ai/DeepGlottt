"""Point DeepGlottt at its local models (no API keys, no credits).

    python scripts/configure_local_models.py data/user/settings/model_catalog.json

- llm (main: chat, tutor, heavy agents): the LLM gateway, i.e. Gemma 4 12B on the
  Mac when it's awake, Gemma 4 E2B on the Pi otherwise
  (deepglottt/language_learning/llm_gateway.py)
- task (titles, suggestions, lookups): Gemma 4 E2B on the Pi, always, without thinking
- embedding (knowledge bases / textbooks): EmbeddingGemma on the Pi

Other services in the catalog are left alone. The previous file is kept as *.bak.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

GATEWAY = "http://llm-gateway:8080/v1"
PI_OLLAMA = "http://ollama:11434/v1"
GEMMA_CAPABILITIES = {"tools": True, "json_output": True}


def profile(pid: str, name: str, base_url: str, models: list[dict]) -> dict:
    return {
        "id": pid,
        "name": name,
        "binding": "ollama",
        "base_url": base_url,
        "api_key": "ollama",
        "api_version": "",
        "extra_headers": {},
        "models": models,
    }


LOCAL_SERVICES = {
    "llm": profile(
        "deepglottt-gateway",
        "DeepGlottt local (Mac, Pi fallback)",
        GATEWAY,
        [
            {
                "id": "deepglottt-main",
                "name": "Gemma 4 12B on the Mac (E2B on the Pi when it's away)",
                "model": "deepglottt-main",
                "capabilities": GEMMA_CAPABILITIES,
                # Answer directly: thinking first turns a 5-second reply into a 1-2 minute one.
                # A conversation can still ask for more reasoning from the chat composer.
                "reasoning_effort": "none",
            }
        ],
    ),
    "task": profile(
        "deepglottt-pi",
        "DeepGlottt Pi",
        PI_OLLAMA,
        [
            {
                "id": "gemma4-e2b",
                "name": "Gemma 4 E2B on the Pi",
                "model": "gemma4:e2b",
                "capabilities": GEMMA_CAPABILITIES,
                # Quick calls: thinking first makes the Pi ~20x slower.
                "reasoning_effort": "none",
            }
        ],
    ),
    "embedding": profile(
        "deepglottt-pi-embed",
        "DeepGlottt Pi embeddings",
        PI_OLLAMA,
        [
            {
                "id": "embeddinggemma",
                "name": "EmbeddingGemma on the Pi",
                "model": "embeddinggemma",
                "dimension": "768",
            }
        ],
    ),
}


def configure(catalog: dict) -> dict:
    catalog.setdefault("version", 1)
    services = catalog.setdefault("services", {})
    for name, new_profile in LOCAL_SERVICES.items():
        service = services.setdefault(name, {"profiles": []})
        profiles = [p for p in service.get("profiles", []) if p.get("id") != new_profile["id"]]
        service["profiles"] = [new_profile, *profiles]
        service["active_profile_id"] = new_profile["id"]
        service["active_model_id"] = new_profile["models"][0]["id"]
    return catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("catalog", type=Path)
    args = parser.parse_args(argv)
    catalog = {}
    if args.catalog.exists():
        shutil.copy2(args.catalog, args.catalog.with_suffix(".json.bak"))
        catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    args.catalog.parent.mkdir(parents=True, exist_ok=True)
    args.catalog.write_text(json.dumps(configure(catalog), indent=2) + "\n", encoding="utf-8")
    print(f"Local models configured in {args.catalog}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
