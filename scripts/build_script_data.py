"""Build the Japanese script track: kana and the kanji of the starter deck, with stroke order.

Usage:

    python scripts/build_script_data.py --kanjivg ../data-cache/kanjivg/kanjivg.xml.gz \\
        --kanjidic ../data-cache/kanjidic2.xml.gz

Sources:
- KanjiVG (https://kanjivg.tagaini.net, Ulrich Apel, CC BY-SA 3.0): the strokes of every kana
  and kanji, in order, and each kanji's parts (with the radical marked).
- KANJIDIC2 (https://www.edrdg.org/wiki/index.php/KANJIDIC_Project, EDRDG, CC BY-SA 4.0):
  meanings, on and kun readings, school grade, JLPT level and frequency.

Output: ``deepglottt/language_learning/data/script/ja.json.gz``:
``{"kana": [{char, romaji, script, strokes}], "kanji": {char: {strokes, parts, meanings, on,
kun, grade, jlpt, freq}}}``. Kanji are those in the starter deck's words, plus the parts
they're built from when those are kanji themselves.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "deepglottt/language_learning/data/seed/ja.jsonl.gz"
OUT = ROOT / "deepglottt/language_learning/data/script/ja.json.gz"
KVG = "{http://kanjivg.tagaini.net}"
# Radicals in their combining shapes, which KANJIDIC only numbers.
RADICAL_NAMES = {
    "亻": "person", "⺅": "person", "𠂉": "person", "𠂊": "person", "氵": "water", "⺡": "water",
    "扌": "hand", "⺘": "hand", "忄": "heart", "⺖": "heart", "⺗": "heart", "艹": "grass",
    "⺾": "grass", "辶": "movement, road", "⻌": "movement, road", "⻍": "movement, road",
    "宀": "roof", "冫": "ice", "犭": "animal", "⺨": "animal", "礻": "altar, spirit",
    "⺭": "altar, spirit", "衤": "clothing", "阝": "hill / town", "⻖": "hill", "⻏": "town",
    "刂": "knife", "⺈": "knife", "灬": "fire", "罒": "net", "⺲": "net", "癶": "legs apart",
    "疒": "sickness", "廴": "long stride", "彳": "step", "攵": "strike", "⺙": "strike",
    "殳": "weapon", "爫": "claw", "⺤": "claw", "⺮": "bamboo", "冖": "cover", "亠": "lid",
    "勹": "wrap", "匚": "box", "厂": "cliff", "广": "building", "尸": "body", "囗": "enclosure",
    "夂": "go slowly", "彡": "hair, decoration", "⺌": "small", "⺍": "small", "丷": "eight",
    "耂": "old", "⺹": "old", "⺶": "sheep", "⺷": "sheep", "飠": "eat", "訁": "say, word",
    "釒": "metal", "龶": "life", "⺧": "cow", "牜": "cow", "⻊": "foot", "𧾷": "foot",
    "⺼": "flesh", "肀": "brush", "⺻": "brush", "⺕": "snout", "彐": "snout", "⺦": "hand",
    "マ": "katakana ma (shape)", "⺋": "seal", "⻗": "rain", "覀": "west", "⺊": "divination",
}  # fmt: skip
KANJI = re.compile(r"[一-鿿㐀-䶿々]")


def seed() -> tuple[list[dict], set[str]]:
    kana, kanji = [], set()
    with gzip.open(SEED, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["pos"] == "kana":
                script = "katakana" if "゠" <= row["word"] <= "ヿ" else "hiragana"
                kana.append(
                    {"char": row["word"], "romaji": row.get("romanization", ""), "script": script}
                )
            kanji.update(KANJI.findall(row["word"]))
    return kana, kanji


def strokes(group: ET.Element) -> list[dict]:
    """Every stroke under a group, in drawing order: its path and its KanjiVG stroke type."""
    out = []
    for path in group.iter("path"):
        out.append({"d": path.get("d", ""), "type": path.get(f"{KVG}type", "")})
    return out


def parts(root: ET.Element) -> list[dict]:
    """The kanji's top-level parts: the largest named pieces it is written with."""
    found: list[dict] = []

    def walk(group: ET.Element, depth: int) -> None:
        for child in group:
            if child.tag != "g":
                continue
            element = child.get(f"{KVG}element")
            if element and depth >= 1:
                found.append(
                    {
                        "char": element,
                        "radical": bool(child.get(f"{KVG}radical")),
                        "position": child.get(f"{KVG}position", ""),
                    }
                )
            else:
                walk(child, depth + 1)

    walk(root, 1)
    # Parts the root group names itself (日 is its own part) aren't parts.
    own = root.get(f"{KVG}element")
    return [p for p in found if p["char"] != own and not p["char"].startswith("CDP-")]


def kanjivg(path: Path) -> dict[str, ET.Element]:
    out = {}
    with gzip.open(path, "rb") as handle:
        for _event, node in ET.iterparse(handle):
            if node.tag != "kanji":
                continue
            code = node.get("id", "").removeprefix("kvg:kanji_")
            variant = "-" in code
            if variant:  # variant drawings (Kaisho...): the standard one is enough
                node.clear()
                continue
            group = next(iter(node), None)
            if group is not None:
                out[chr(int(code, 16))] = group
    return out


def kanjidic(path: Path) -> dict[str, dict]:
    out = {}
    with gzip.open(path, "rb") as handle:
        for _event, node in ET.iterparse(handle):
            if node.tag != "character":
                continue
            literal = node.findtext("literal")
            misc = node.find("misc")
            entry = {
                "meanings": [
                    m.text for m in node.iter("meaning") if m.get("m_lang") is None and m.text
                ][:5],
                "on": [
                    r.text for r in node.iter("reading") if r.get("r_type") == "ja_on" and r.text
                ][:4],
                "kun": [
                    r.text for r in node.iter("reading") if r.get("r_type") == "ja_kun" and r.text
                ][:5],
            }
            if misc is not None:
                for key in ("grade", "jlpt", "freq"):
                    value = misc.findtext(key)
                    if value and value.isdigit():
                        entry[key] = int(value)
            if literal:
                out[literal] = entry
            node.clear()
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--kanjivg", type=Path, required=True)
    parser.add_argument("--kanjidic", type=Path, required=True)
    args = parser.parse_args()
    kana, wanted = seed()
    drawings = kanjivg(args.kanjivg)
    info = kanjidic(args.kanjidic)
    for item in kana:
        group = drawings.get(item["char"])
        item["strokes"] = strokes(group) if group is not None else []
    kanji: dict[str, dict] = {}
    queue = sorted(wanted)
    while queue:
        char = queue.pop()
        if char in kanji or char not in drawings:
            continue
        group = drawings[char]
        pieces = parts(group)
        for piece in pieces:
            meanings = (info.get(piece["char"]) or {}).get("meanings") or []
            if piece["char"] in RADICAL_NAMES and (
                not meanings or meanings[0].startswith("radical")
            ):
                meanings = [RADICAL_NAMES[piece["char"]]]
            meanings = [m for m in meanings if not m.startswith("radical")]
            if meanings:
                piece["meanings"] = meanings[:3]
            if piece["char"] in info and piece["char"] in drawings and piece["char"] not in kanji:
                queue.append(piece["char"])
        kanji[char] = {
            "strokes": strokes(group),
            "parts": pieces,
            "in_deck": char in wanted,
            **info.get(char, {}),
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8") as handle:
        json.dump({"kana": kana, "kanji": kanji}, handle, ensure_ascii=False, separators=(",", ":"))
    missing = sorted(wanted - set(kanji))
    print(
        f"kana {len(kana)}, kanji {len(kanji)} ({sum(k['in_deck'] for k in kanji.values())} in the deck), "
        f"no drawing for {len(missing)}: {''.join(missing[:40])}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
