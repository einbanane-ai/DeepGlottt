"""Point the desktop app's DeepGlottt at the AI chosen during setup.

Run by DeepGlottt for Mac with its own Python, after the packages are installed:

    python configure.py --home DIR --ai local --base-url http://127.0.0.1:11439/v1 --model gemma4:e2b
    python configure.py --home DIR --ai cloud --provider openai --model gpt-x   (key in DEEPGLOTTT_SETUP_KEY)
    python configure.py --home DIR --ai claude --model sonnet
    python configure.py --home DIR --ai none
    python configure.py --home DIR --ai none --language de   (first setup: the app starts in German)

Writes the chat and quick-task models into DIR/data/user/settings/model_catalog.json. Profiles
made in Settings → Language models stay; the previous file is kept as *.bak. The key comes from
the environment so it never shows in the process list.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

# The one profile this script owns; anything the learner adds in Settings stays.
PROFILE_ID = "deepglottt-desktop"
SERVICES = ("llm", "task")
GENERAL = {"tools": True, "json_output": True}

PROVIDERS = {
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "anthropic": ("Anthropic", "https://api.anthropic.com/v1"),
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com"),
    "xai": ("xAI (Grok)", "https://api.x.ai/v1"),
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "custom": ("Custom", ""),
}


def build_profile(args: argparse.Namespace, key: str) -> dict | None:
    if args.ai == "none":
        return None
    if args.ai == "local":
        name, binding, base_url, api_key = "On this Mac (Ollama)", "ollama", args.base_url, "ollama"
        model = {"capabilities": GENERAL, "reasoning_effort": "none"}
    elif args.ai == "claude":
        name, binding, base_url, api_key = "Claude (your Claude sign-in)", "claude_code", "", ""
        model = {}
    else:
        if args.provider not in PROVIDERS:
            raise SystemExit(f"Unknown provider: {args.provider}")
        label, default_url = PROVIDERS[args.provider]
        base_url = args.base_url or default_url
        if not base_url:
            raise SystemExit("A custom provider needs --base-url.")
        if not key:
            raise SystemExit("No key given (DEEPGLOTTT_SETUP_KEY is empty).")
        name, binding, api_key = label, args.provider, key
        model = {"capabilities": GENERAL}
    if not args.model:
        raise SystemExit("--model is required.")
    return {
        "id": PROFILE_ID,
        "name": name,
        "binding": binding,
        "base_url": base_url,
        "api_key": api_key,
        "api_version": "",
        "extra_headers": {},
        "models": [{"id": "main", "name": args.model, "model": args.model, **model}],
    }


def configure(catalog: dict, profile: dict | None) -> dict:
    catalog.setdefault("version", 1)
    services = catalog.setdefault("services", {})
    for name in SERVICES:
        service = services.setdefault(name, {"profiles": []})
        others = [p for p in service.get("profiles", []) if p.get("id") != PROFILE_ID]
        if profile is None:
            service["profiles"] = others
            if service.get("active_profile_id") == PROFILE_ID:
                service["active_profile_id"] = None
                service["active_model_id"] = None
            continue
        service["profiles"] = [profile, *others]
        service["active_profile_id"] = PROFILE_ID
        service["active_model_id"] = "main"
    return catalog


def set_language(home: Path, language: str) -> None:
    """Starts the interface, and the tutor's replies, in the language of the setup screens."""
    from deepglottt.services.settings.interface_settings import (
        _normalize_language,
        update_ui_settings,
    )

    code = _normalize_language(language)
    update_ui_settings({"language": code, "response_language": code})


def init_home(home: Path) -> None:
    """Creates data/user/settings with the app's defaults on a first run."""
    os.environ["DEEPGLOTTT_HOME"] = str(home)
    from deepglottt.services.setup import init_user_directories

    init_user_directories(home)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--ai", choices=("local", "cloud", "claude", "none"), required=True)
    parser.add_argument("--provider", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--language", default="", help="only used on the first setup")
    args = parser.parse_args(argv)

    home = args.home.expanduser().resolve()
    first = not (home / "data" / "user" / "settings" / "interface.json").exists()
    init_home(home)
    if first and args.language:
        set_language(home, args.language)

    profile = build_profile(args, os.environ.get("DEEPGLOTTT_SETUP_KEY", "").strip())
    path = home / "data" / "user" / "settings" / "model_catalog.json"
    catalog = {}
    if path.exists():
        shutil.copy2(path, path.with_suffix(".json.bak"))
        catalog = json.loads(path.read_text(encoding="utf-8") or "{}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(configure(catalog, profile), indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)  # it can hold an API key
    print(f"AI: {args.ai}" + (f" ({args.model})" if profile else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
