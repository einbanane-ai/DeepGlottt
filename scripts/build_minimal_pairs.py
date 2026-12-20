"""Build the minimal pairs for the listening drills: real word pairs that differ in one sound the
learner's ear tends to blur (Polish sz/ś/s, French u/ou, Dutch ui/ou, German ü/u, Japanese long
vowels and small っ).

Usage (same downloaded extracts as ``build_language_seed.py``):

    python scripts/build_minimal_pairs.py --cache ../data-cache --size 20000 de fr pl ja nl

Output: ``deepglottt/language_learning/data/pairs/<code>.json.gz`` (Wiktionary pronunciations,
CC BY-SA 4.0; ranks from wordfreq): ``{contrast_id: {"label", "sounds": [..],
"pairs": [[word_a, meaning_a, sound_a, word_b, meaning_b, sound_b, rank, say_a, say_b], ...]}}``,
where ``sound_*`` index into ``sounds``, ``rank`` is the rarer word's and ``say_*`` is what the
voice reads (the kana reading in Japanese, so 様 isn't read さま; else the word).
Left out: interjections, names and affixes, vulgar words, and loans more common in English
(house, team), which a voice may read the English way. Pairs are found on the IPA:
same segments except one, swapped between two sounds of the contrast. Japanese pairs come from
the kana readings instead (one extra long-vowel kana or small っ).
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_language_seed as seed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deepglottt/language_learning/data/pairs"
PER_CONTRAST = 60

# contrast id -> (label, [(sound label, {IPA segments})...])
CONTRASTS: dict[str, dict[str, tuple[str, list[tuple[str, set[str]]]]]] = {
    "de": {
        "u-ue": ("u / ü", [("u", {"uː", "ʊ"}), ("ü", {"yː", "ʏ"})]),
        "i-ue": ("i / ü", [("i", {"iː", "ɪ"}), ("ü", {"yː", "ʏ"})]),
        "o-oe": ("o / ö", [("o", {"oː", "ɔ"}), ("ö", {"øː", "œ"})]),
        "e-oe": ("e / ö", [("e", {"eː", "ɛ"}), ("ö", {"øː", "œ"})]),
        "a-long": ("long a / short a", [("aa", {"aː"}), ("a", {"a"})]),
    },
    "fr": {
        "u-ou": ("u / ou", [("u", {"y"}), ("ou", {"u"})]),
        "u-i": ("u / i", [("u", {"y"}), ("i", {"i"})]),
        "an-on": ("an / on", [("an", {"ɑ̃"}), ("on", {"ɔ̃"})]),
        "in-an": ("in / an", [("in", {"ɛ̃"}), ("an", {"ɑ̃"})]),
        "on-o": ("on / o", [("on", {"ɔ̃"}), ("o", {"o", "ɔ"})]),
        "an-a": ("an / a", [("an", {"ɑ̃"}), ("a", {"a", "ɑ"})]),
    },
    "pl": {
        "sz-si-s": ("sz / ś / s", [("sz", {"ʂ"}), ("ś", {"ɕ"}), ("s", {"s"})]),
        "rz-zi-z": ("ż / ź / z", [("ż", {"ʐ"}), ("ź", {"ʑ"}), ("z", {"z"})]),
        "cz-ci-c": ("cz / ć / c", [("cz", {"tʂ"}), ("ć", {"tɕ"}), ("c", {"ts"})]),
        "y-i": ("y / i", [("y", {"ɨ", "ɘ"}), ("i", {"i"})]),
    },
    "nl": {
        "g-ch": ("g / ch", [("g", {"ɣ"}), ("ch", {"x"})]),
        "aa-a": ("aa / a", [("aa", {"aː"}), ("a", {"ɑ"})]),
        "ui-ou": ("ui / ou", [("ui", {"œy"}), ("ou", {"ʌu", "ɑu", "ɔu"})]),
        "ij-ee": ("ij / ee", [("ij", {"ɛi"}), ("ee", {"eː"})]),
        "uu-oe": ("uu / oe", [("uu", {"y", "yː"}), ("oe", {"u", "uː"})]),
        "u-uu": ("u / uu", [("u", {"ʏ"}), ("uu", {"y", "yː"})]),
    },
}
# Multi-character segments, longest first (tie bars are removed before splitting).
MULTI = {
    "pl": ["dʐ", "dʑ", "dz", "tʂ", "tɕ", "ts", "ɛw̃", "ɔw̃"],
    "nl": ["œy", "ʌu", "ɑu", "ɔu", "ɛi"],
    "de": ["aɪ", "aʊ", "ɔʏ", "ts", "pf"],
    "fr": [],
}
STRIP = re.compile(r"\([^)]*\)|[/\[\]ˈˌ.‿ʔ]")


def segments(ipa: str, code: str) -> list[str] | None:
    """IPA -> segments: a base letter with its diacritics and length mark."""
    ipa = unicodedata.normalize(
        "NFD", STRIP.sub("", ipa.split(",")[0]).replace("͡", "").replace("͜", "")
    )
    ipa = ipa.replace("ɡ", "g").replace(" ", "").replace("\u032f", "")  # non-syllabic mark
    if code == "de":
        ipa = ipa.replace("ʁ", "r").replace("ər", "ɐ")
    if not ipa:
        return None
    multi = [unicodedata.normalize("NFD", m) for m in MULTI.get(code, [])]
    out: list[str] = []
    i = 0
    while i < len(ipa):
        for m in multi:
            if ipa.startswith(m, i):
                seg, i = m, i + len(m)
                break
        else:
            seg, i = ipa[i], i + 1
        while i < len(ipa) and (unicodedata.combining(ipa[i]) or ipa[i] in "ːˑ"):
            seg += ipa[i]
            i += 1
        out.append(unicodedata.normalize("NFC", seg.replace("ˑ", "")))
    return out


SKIP_POS = {
    "intj",
    "name",
    "suffix",
    "prefix",
    "affix",
    "abbrev",
    "character",
    "symbol",
    "letter",
    "kana",
    "particle",
    "counter",
    "contraction",
    "punct",
}
ROUGH = re.compile(r"vulgar|offensive|derogatory|slur|obscene", re.I)


def usable(row: dict, code: str) -> bool:
    from wordfreq import zipf_frequency

    if row.get("pos") in SKIP_POS:
        return False
    glosses = " ".join(g.get("text", "") for g in row.get("glosses") or [])
    if ROUGH.search(glosses) or any(
        ROUGH.search(" ".join(g.get("tags") or [])) for g in row.get("glosses") or []
    ):
        return False
    word = row["word"]
    if code != "ja" and zipf_frequency(word, "en") > zipf_frequency(word, code):
        return False  # an English loan (house, team, cool)
    return True


def meaning(row: dict) -> str:
    glosses = [g.get("text", "") for g in row.get("glosses") or [] if g.get("text")]
    text = re.sub(r"\s*\([^)]*\)\s*", " ", "; ".join(glosses[:1])).strip(" ;,")
    return text[:60].rsplit(" ", 1)[0] + "…" if len(text) > 60 else text


def ipa_pairs(rows: list[dict], code: str) -> dict:
    found: dict[str, dict] = {}
    entries = []
    for row in rows:
        if not row.get("ipa") or not usable(row, code):
            continue
        segs = segments(row["ipa"], code)
        if segs and 2 <= len(segs) <= 12:
            entries.append((row, segs))
    for cid, (label, sounds) in CONTRASTS[code].items():
        lookup = {seg: index for index, (_name, segs) in enumerate(sounds) for seg in segs}
        buckets: dict[tuple, list[tuple[dict, int]]] = {}
        for row, segs in entries:
            for pos, seg in enumerate(segs):
                if seg in lookup:
                    key = (*segs[:pos], "_", *segs[pos + 1 :])
                    buckets.setdefault(key, []).append((row, lookup[seg]))
        pairs = {}
        for group in buckets.values():
            for a in range(len(group)):
                for b in range(a + 1, len(group)):
                    (ra, sa), (rb, sb) = group[a], group[b]
                    if sa == sb or ra["word"].lower() == rb["word"].lower():
                        continue
                    if sa > sb:
                        (ra, sa), (rb, sb) = (rb, sb), (ra, sa)
                    key = (ra["word"], rb["word"])
                    pairs[key] = [
                        ra["word"],
                        meaning(ra),
                        sa,
                        rb["word"],
                        meaning(rb),
                        sb,
                        max(ra["rank"], rb["rank"]),
                        ra["word"],
                        rb["word"],
                    ]
        ranked = sorted(pairs.values(), key=lambda p: p[6])[:PER_CONTRAST]
        if len(ranked) >= 4:
            found[cid] = {"label": label, "sounds": [name for name, _ in sounds], "pairs": ranked}
    return found


VOWEL_ROW = {}
for row_vowel, kana in {
    "a": "あかさたなはまやらわがざだばぱ",
    "i": "いきしちにひみりぎじぢびぴ",
    "u": "うくすつぬふむゆるぐずづぶぷ",
    "e": "えけせてねへめれげぜでべぺ",
    "o": "おこそとのほもよろごぞどぼぽ",
}.items():
    for k in kana:
        VOWEL_ROW[k] = row_vowel
for small, vowel in {"ゃ": "a", "ゅ": "u", "ょ": "o"}.items():
    VOWEL_ROW[small] = vowel
LENGTHENER = {"a": "あ", "i": "い", "u": "う", "e": "えい", "o": "うお"}


def ja_kind(short: str, long: str) -> str | None:
    """'long' or 'tsu' when ``long`` is ``short`` with one long-vowel kana or small っ added."""
    if len(long) != len(short) + 1:
        return None
    for i in range(len(long)):
        if long[:i] + long[i + 1 :] == short:
            extra = long[i]
            if extra == "っ" and 0 < i < len(long) - 1:
                return "tsu"
            if i > 0 and (
                extra == "ー" or extra in LENGTHENER.get(VOWEL_ROW.get(long[i - 1], ""), "")
            ):
                return "long"
            return None
    return None


def ja_pairs(rows: list[dict]) -> dict:
    by_reading: dict[str, dict] = {}
    for row in rows:
        reading = row.get("reading") or ""
        if (
            not usable(row, "ja")
            or not 2 <= len(reading) <= 8
            or len(row["word"]) < 2
            and row["word"] != reading
        ):
            continue  # a single kanji alone is read too many ways
        if reading not in by_reading or row["rank"] < by_reading[reading]["rank"]:
            by_reading[reading] = row
    found = {"long": {}, "tsu": {}}
    for reading, row in by_reading.items():
        for i in range(len(reading)):
            short = reading[:i] + reading[i + 1 :]
            other = by_reading.get(short)
            if not other or other["word"] == row["word"]:
                continue
            kind = ja_kind(short, reading)
            if kind:
                found[kind][(other["word"], row["word"])] = [
                    other["word"],
                    meaning(other),
                    0,
                    row["word"],
                    meaning(row),
                    1,
                    max(row["rank"], other["rank"]),
                    short,
                    reading,
                ]
    labels = {
        "long": ("short / long vowel", ["short", "long"]),
        "tsu": ("with or without っ", ["no っ", "っ"]),
    }
    out = {}
    for kind, pairs in found.items():
        ranked = sorted(pairs.values(), key=lambda p: p[6])[:PER_CONTRAST]
        if len(ranked) >= 4:
            out[kind] = {"label": labels[kind][0], "sounds": labels[kind][1], "pairs": ranked}
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("codes", nargs="+")
    parser.add_argument("--cache", type=Path, default=ROOT.parent / "data-cache")
    parser.add_argument("--size", type=int, default=20000)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for code in args.codes:
        rows = seed.build(code, args.cache, args.size)
        data = ja_pairs(rows) if code == "ja" else ipa_pairs(rows, code)
        path = OUT / f"{code}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        print(code, {cid: len(c["pairs"]) for cid, c in data.items()})


if __name__ == "__main__":
    main()
