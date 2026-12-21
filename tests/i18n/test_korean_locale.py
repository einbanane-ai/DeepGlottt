"""Korean is a selectable interface language, so the server must keep it."""

from __future__ import annotations

import pytest

from deepglottt.api.routers.settings import LanguageUpdate, UISettingsUpdate
from deepglottt.services.config.launch_settings import _normalize_language as _launch_language
from deepglottt.services.config.settings_spec import _LANGUAGE_CHOICES
from deepglottt.services.settings.interface_settings import _normalize_language


@pytest.mark.parametrize("raw", ["ko", "KO", " ko-KR ", "ko_KR", "korean", "한국어"])
def test_normalizer_accepts_korean_spellings(raw: str) -> None:
    assert _normalize_language(raw) == "ko"
    assert _launch_language(raw) == "ko"


def test_settings_offer_korean() -> None:
    assert "ko" in {code for code, _label, _desc in _LANGUAGE_CHOICES}


def test_saving_korean_is_accepted() -> None:
    assert LanguageUpdate(language="ko").language == "ko"
    assert UISettingsUpdate(language="ko").language == "ko"

