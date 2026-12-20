"""Build the look-up dictionary used for your own material (Kindle lookups, pasted texts,
subtitles): the words past the starter deck, and an index from inflected forms to words.

Usage (same downloaded extracts as ``build_language_seed.py``):

    python scripts/build_dictionary.py --cache ../data-cache --size 30000 de fr pl ja nl

Output: ``deepglottt/language_learning/data/dict/<code>.json.gz`` (Wiktionary content,
CC BY-SA 4.0; ranks from wordfreq): ``{"words": {word: [rank, pos, meaning, gender, reading]},
"forms": {surface: [word, ...]}}``. ``words`` holds only words ranked past the starter deck (the
deck's own words are in the seed); ``forms`` covers every ranked word, kept to the surfaces
wordfreq has seen so the file stays small.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_language_seed as seed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deepglottt/language_learning/data/dict"
DECK = ROOT / "deepglottt/language_learning/data/seed"


def deck_size(code: str) -> int:
    with gzip.open(DECK / f"{code}.jsonl.gz", "rt", encoding="utf-8") as handle:
        return sum(1 for _ in handle)


def meaning(row: dict) -> str:
    glosses = [g.get("text", "") for g in row.get("glosses") or [] if g.get("text")]
    return "; ".join(glosses[:2])[:160]


def build(code: str, cache: Path, size: int) -> dict:
    from wordfreq import get_frequency_dict

    forms: dict[str, set[str]] = {}
    rows = seed.build(code, cache, size, forms_out=forms)
    known = deck_size(code)
    words = {}
    ranked = set()
    for row in rows:
        ranked.add(row.get("key") or row["word"])
        ranked.add(row["word"])
        if row["rank"] <= known or row["pos"] == "kana":
            continue
        words[row["word"]] = [
            row["rank"],
            row["pos"],
            meaning(row),
            row.get("gender") or "",
            row.get("reading") or "",
        ]
    seen = set(get_frequency_dict(code))
    index: dict[str, list[str]] = {}
    for surface, targets in forms.items():
        if surface not in seen:
            continue
        hits = sorted(t for t in targets if t in ranked and t.lower() != surface)
        if hits:
            index[surface] = hits[:3]
    return {"words": words, "forms": index}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--size", type=int, default=30000)
    parser.add_argument("languages", nargs="+", choices=sorted(seed.KAIKKI))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for code in args.languages:
        data = build(code, args.cache, args.size)
        target = OUT / f"{code}.json.gz"
        with gzip.open(target, "wt", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        print(
            f"{code}: {len(data['words'])} words past the deck, {len(data['forms'])} forms "
            f"-> {target.relative_to(ROOT)} ({target.stat().st_size // 1024} KB)",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
