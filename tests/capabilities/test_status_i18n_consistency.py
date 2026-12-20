"""Guards against StatusI18n status-message drift for the visualize capability.

A capability that calls ``i18n.t("some_key", "default", ...)`` must have
``some_key`` defined in ``agents/<module>/prompts/{en,zh}/<capability>.yaml``
under the ``status:`` section. If it isn't, ``StatusI18n.t`` silently falls back to the
English ``default`` — so non-English users see English status text while the
code looks fine. This drift actually happened during the visualize Stage-3
rewrite (the yaml lagged the code: missing keys + orphan keys); these tests keep
it from recurring.

Scoped to ``visualize`` for now; the three checks are written generically and
can be parametrized over more capabilities once their yamls use the same
``status:`` layout.
"""

from __future__ import annotations

from pathlib import Path
import re

import yaml

_REPO = Path(__file__).resolve().parents[2]
_PROMPTS = _REPO / "deepglottt" / "agents" / "visualize" / "prompts"
_CODE = _REPO / "deepglottt" / "agents" / "visualize" / "capability.py"


def _status_keys(lang: str) -> set[str]:
    data = yaml.safe_load((_PROMPTS / lang / "visualize.yaml").read_text(encoding="utf-8")) or {}
    status = data.get("status") if isinstance(data, dict) else None
    return set((status or {}).keys())


def _code() -> str:
    return _CODE.read_text(encoding="utf-8")
