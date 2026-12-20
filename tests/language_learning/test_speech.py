from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deepglottt.api.routers import languages
from deepglottt.language_learning import speech


def test_read_aloud_marks_each_word() -> None:
    result = speech.compare("Ich wohne in einem kleinen Haus.", "Ich wohne im kleine Maus", "de")
    marks = {w["text"]: w["mark"] for w in result["words"]}
    assert marks["Ich"] == marks["wohne"] == "ok"
    assert marks["kleinen"] == "close"
    assert marks["einem"] == "missed"
    assert 0 < result["score"] < 1


def test_read_aloud_ignores_case_punctuation_and_kana_script() -> None:
    assert speech.compare("Bonjour, l'ami !", "bonjour l’ami", "fr")["score"] == 1.0
    assert speech.compare("ワタシは学生です。", "わたしは学生です", "ja")["score"] == 1.0


def test_whisper_repeats_are_collapsed() -> None:
    assert speech._collapse_repeats(["Hallo.", "Hallo.", "Hallo.", "Tschüss."]) == [
        "Hallo.",
        "Tschüss.",
    ]


def test_empty_and_oversized_recordings_are_refused() -> None:
    with pytest.raises(ValueError, match="No audio"):
        speech.transcribe(b"", "de")
    with pytest.raises(ValueError, match="too long"):
        speech.transcribe(b"0" * (speech.MAX_BYTES + 1), "de")
    with pytest.raises(KeyError):
        speech.transcribe(b"abc", "xx")


def test_speech_route_transcribes_and_compares(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        speech, "transcribe", lambda audio, code: {"text": "Guten Morgen", "seconds": 1.2}
    )
    app = FastAPI()
    app.include_router(languages.router, prefix="/api/languages")
    client = TestClient(app)
    response = client.post(
        "/api/languages/de/speech",
        files={"audio": ("speech.webm", b"fake", "audio/webm")},
        data={"expected": "Guten Morgen!"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "Guten Morgen" and body["comparison"]["score"] == 1.0


@pytest.mark.skipif(
    not os.environ.get("DEEPGLOTTT_SPEECH_E2E") or not shutil.which("say"),
    reason="downloads a model; set DEEPGLOTTT_SPEECH_E2E=1 on a Mac",
)
def test_real_recognition_of_a_spoken_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "de.aiff"
    subprocess.run(["say", "-v", "Anna", "-o", str(clip), "Guten Morgen"], check=True)
    monkeypatch.setattr(speech, "model_dir", lambda: tmp_path)
    monkeypatch.setattr(speech, "MODEL", "tiny")
    monkeypatch.setattr(speech, "_model", None)
    text = speech.transcribe(clip.read_bytes(), "de")["text"]
    assert "morgen" in text.lower()
