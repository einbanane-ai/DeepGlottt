"""Speaking: offline speech recognition (Whisper on the Pi) and read-aloud scoring.

The browser records a short clip, the server turns it into text with faster-whisper
(nothing leaves the Pi), and, when the learner was reading a known sentence aloud,
compares what was heard with what was written word by word.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
import io
import logging
import os
from pathlib import Path
import re
from typing import Any

from deepglottt.language_learning.languages import require_language

logger = logging.getLogger(__name__)

MODEL = os.environ.get("DEEPGLOTTT_WHISPER_MODEL", "base")  # small is ~3x slower on the Pi
MAX_BYTES = 6 * 1024 * 1024
MAX_SECONDS = 45
SAMPLE_RATE = 16000
SPACELESS = {"ja"}
CLOSE = 0.75  # similarity that counts a word as "nearly right"

_model: Any = None
# CTranslate2 runs about twice as fast on the thread that created the model, so one
# dedicated thread loads it and does every transcription (one at a time).
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")
_loading = False
_load_error: str | None = None


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def model_dir() -> Path:
    from deepglottt.multi_user.paths import get_admin_path_service

    # One copy for the whole server, not one per account.
    path = get_admin_path_service().get_workspace_dir() / "languages" / "whisper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load() -> Any:
    global _model, _load_error
    if _model is None:
        from faster_whisper import WhisperModel

        threads = max(1, min(4, os.cpu_count() or 1))
        try:
            _model = WhisperModel(
                MODEL,
                device="cpu",
                compute_type="int8",
                cpu_threads=threads,
                download_root=str(model_dir()),
            )
            _load_error = None
        except Exception as exc:
            _load_error = str(exc)
            raise
    return _model


def warm_up() -> None:
    """Load the model in the background (the first load downloads it)."""
    global _loading
    if _model is not None or _loading or not available():
        return
    _loading = True

    def run() -> None:
        global _loading
        try:
            _load()
        except Exception:
            logger.warning("speech model could not be loaded", exc_info=True)
        finally:
            _loading = False

    _worker.submit(run)


def status() -> dict:
    return {
        "available": available(),
        "model": MODEL,
        "ready": _model is not None,
        "loading": _loading,
        "error": _load_error,
        # Browsers only allow the microphone over https; where the app is served securely.
        "secure_url": os.environ.get("DEEPGLOTTT_SECURE_URL", "").rstrip("/") or None,
    }


def _decode(audio: bytes):
    from faster_whisper import decode_audio

    return decode_audio(io.BytesIO(audio), sampling_rate=SAMPLE_RATE)


def _collapse_repeats(parts: list[str]) -> list[str]:
    """Whisper can loop on silence and repeat a segment; keep each run once."""
    kept: list[str] = []
    for part in parts:
        if not kept or part != kept[-1]:
            kept.append(part)
    return kept


def _recognize(samples, code: str, prompt: str | None = None) -> list[str]:
    segments, _info = _load().transcribe(
        samples,
        language=code,
        initial_prompt=prompt,
        beam_size=3,
        vad_filter=True,
        condition_on_previous_text=False,  # stops repetition loops
        without_timestamps=True,
        no_speech_threshold=0.6,
    )
    return [s.text.strip() for s in segments if s.no_speech_prob < 0.8 and s.text.strip()]


def _samples(audio: bytes):
    if not audio:
        raise ValueError("No audio was recorded.")
    if len(audio) > MAX_BYTES:
        raise ValueError("The recording is too long. Keep it under 45 seconds.")
    if not available():
        raise RuntimeError("Speech recognition is not installed on the server.")
    try:
        samples = _decode(audio)
    except Exception as exc:
        raise ValueError("The recording could not be read. Try again.") from exc
    seconds = len(samples) / SAMPLE_RATE
    if seconds < 0.3:
        raise ValueError("The recording is empty. Hold the button a little longer.")
    if seconds > MAX_SECONDS:
        raise ValueError("The recording is too long. Keep it under 45 seconds.")
    return samples, seconds


def transcribe(audio: bytes, code: str) -> dict:
    require_language(code)
    samples, seconds = _samples(audio)
    parts = _worker.submit(_recognize, samples, code).result()
    joiner = "" if code in SPACELESS else " "
    text = joiner.join(_collapse_repeats(parts)).strip()
    return {"text": text, "seconds": round(seconds, 1)}


_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
_KANA_SHIFT = ord("ぁ") - ord("ァ")


def _norm(token: str) -> str:
    token = token.lower().replace("’", "'")
    # Katakana and hiragana count as the same sound.
    return "".join(chr(ord(c) + _KANA_SHIFT) if "ァ" <= c <= "ヶ" else c for c in token)


def tokens(text: str, code: str) -> list[str]:
    if code in SPACELESS:
        return [c for c in text if _WORD.fullmatch(c)]
    return _WORD.findall(text)


def compare(expected: str, heard: str, code: str) -> dict:
    """Mark each written word as said, nearly said or missed."""
    want = tokens(expected, code)
    got = tokens(heard, code)
    a = [_norm(t) for t in want]
    b = [_norm(t) for t in got]
    marks = ["missed"] * len(want)
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            for i in range(i1, i2):
                marks[i] = "ok"
        elif tag == "replace":
            # Pair each written word with the next heard word that sounds alike, in order.
            next_j = j1
            for i in range(i1, i2):
                for j in range(next_j, j2):
                    if SequenceMatcher(a=a[i], b=b[j]).ratio() >= CLOSE:
                        marks[i] = "close"
                        next_j = j + 1
                        break
    words = [{"text": t, "mark": m} for t, m in zip(want, marks, strict=True)]
    if not words:
        return {"words": [], "score": 0.0}
    score = sum(1.0 if m == "ok" else 0.5 if m == "close" else 0.0 for m in marks) / len(marks)
    return {"words": words, "score": round(score, 3)}


# Hands-free review: a spoken grade in the learner's interface language.
COMMAND_LANGUAGES = {"en", "de", "fr", "hu", "it", "ja", "ko", "pl", "pt", "tr", "uk", "vi", "zh"}
COMMANDS = ("again", "hard", "good", "easy", "repeat", "stop")


def match_command(heard: str, words: dict[str, list[str]], language: str) -> str | None:
    """The command whose word was said (the first one in the sentence), near spellings allowed."""
    spaceless = language in ("ja", "zh")
    text = _norm(heard).strip()
    best: tuple[int, str] | None = None
    for command in COMMANDS:
        for word in words.get(command) or []:
            word = _norm(word).strip()
            if not word:
                continue
            if spaceless or " " in word:
                at = text.find(word)
                if at >= 0 and (best is None or at < best[0]):
                    best = (at, command)
                continue
            offset = 0
            for token in tokens(text, language):
                at = text.find(token, offset)
                offset = at + len(token)
                if token == word or (
                    len(word) > 3 and SequenceMatcher(a=token, b=word).ratio() >= 0.8
                ):
                    if best is None or at < best[0]:
                        best = (at, command)
                    break
    return best[1] if best else None


def command(audio: bytes, language: str, words: dict[str, list[str]]) -> dict:
    """Recognise a short spoken grade ("good", "again", "stop"…), biased to the given words."""
    if language not in COMMAND_LANGUAGES:
        raise ValueError("Unsupported language.")
    if not available():
        raise RuntimeError("Speech recognition is not installed on the server.")
    samples, _seconds = _samples(audio)
    vocabulary = [w for c in COMMANDS for w in (words.get(c) or [])][:40]
    parts = _worker.submit(_recognize, samples, language, ", ".join(vocabulary) + ".").result()
    text = ("" if language in ("ja", "zh") else " ").join(_collapse_repeats(parts)).strip()
    return {"text": text, "command": match_command(text, words, language)}
