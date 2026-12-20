"""Check the decks' false-friend links once with Claude, and apply the verdicts to the seeds.

    # On the Pi (the Claude bridge only answers there): print verdicts for unchecked links
    docker exec deepglottt python /app/scripts/audit_false_friends.py ask > verdicts.json
    # Locally: merge them into the audit file and rewrite the seeds
    python scripts/audit_false_friends.py apply verdicts.json

    # The same for false friends between the target languages (German Gericht / Dutch gedicht)
    docker exec deepglottt python /app/scripts/audit_false_friends.py ask-cross > cross.json
    python scripts/audit_false_friends.py apply cross.json

A link is "same" when the English word's ordinary meaning matches the word's meaning (Polish
*mama* and English "mama"); otherwise it stays a false friend (German *Kind* is not "kind").
"""

from __future__ import annotations

import asyncio
import gzip
import json
from pathlib import Path
import sys

from deepglottt.language_learning.false_friends import (
    AUDIT_PATH,
    CROSS_AUDIT_PATH,
    CROSS_CODES,
    CROSS_VERDICTS,
    FALSE_FRIEND,
    SAME,
    apply_audit,
    apply_cross_audit,
    audit_key,
    cross_candidates,
    load_audit,
    load_cross_audit,
)
from deepglottt.language_learning.store import SEED_DIR
from deepglottt.language_learning.tutor import claude_complete, parse_json_object

CODES = ("de", "fr", "pl", "ja", "nl")
BATCH = 25
SYSTEM = (
    "You are a lexicographer checking a language app's false-friend warnings. A false friend is "
    "a word that looks like an English word but means something clearly different. Reply with "
    "JSON only."
)


def read_seed(code: str) -> list[dict]:
    with gzip.open(SEED_DIR / f"{code}.jsonl.gz", "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def candidates(audit: dict[str, str]) -> list[dict]:
    out = []
    for code in CODES:
        for row in read_seed(code):
            glosses = "; ".join(g["text"] for g in row.get("glosses", [])[:3])
            for link in row.get("links") or []:
                if link.get("kind") != FALSE_FRIEND:
                    continue
                key = audit_key(code, row["word"], link.get("term") or "")
                if key not in audit:
                    out.append(
                        {
                            "key": key,
                            "code": code,
                            "word": row["word"],
                            "glosses": glosses,
                            "term": link["term"],
                        }
                    )
    return out


async def ask(items: list[dict]) -> dict[str, str]:
    verdicts: dict[str, str] = {}
    for start in range(0, len(items), BATCH):
        batch = items[start : start + BATCH]
        lines = [
            f'{n}. [{x["code"]}] "{x["word"]}" means: {x["glosses"]} | English look-alike: "{x["term"]}"'
            for n, x in enumerate(batch, 1)
        ]
        prompt = (
            "For each word, decide whether the English look-alike's ordinary meaning matches the "
            "word's main meaning (then it is NOT a false friend: answer same) or differs clearly "
            "(answer false_friend). Informal or rarer English senses count if a typical English "
            'speaker knows them ("mama" = mother, "super" = great, "auto" = car).\n'
            + "\n".join(lines)
            + '\n\nReturn JSON: {"verdicts": [{"n": 1, "verdict": "same" | "false_friend"}]}'
        )
        reply = await claude_complete(SYSTEM, prompt, model="sonnet") or await claude_complete(
            SYSTEM, prompt
        )
        data = parse_json_object(reply or "") or {}
        for item in data.get("verdicts") or []:
            try:
                n = int(item["n"])
            except (KeyError, TypeError, ValueError):
                continue
            if 1 <= n <= len(batch) and item.get("verdict") in {SAME, FALSE_FRIEND}:
                verdicts[batch[n - 1]["key"]] = item["verdict"]
        print(f"checked {min(start + BATCH, len(items))}/{len(items)}", file=sys.stderr)
    return verdicts


CROSS_SYSTEM = (
    "You are a lexicographer checking a language app's warnings about false friends between the "
    "languages a learner studies. Reply with JSON only."
)


async def ask_cross(items: list[dict]) -> dict[str, str]:
    verdicts: dict[str, str] = {}
    for start in range(0, len(items), BATCH):
        batch = items[start : start + BATCH]
        lines = [
            f'{n}. [{x["a"]["code"]}] "{x["a"]["word"]}": {x["a"]["glosses"]} | '
            f'[{x["b"]["code"]}] "{x["b"]["word"]}": {x["b"]["glosses"]}'
            for n, x in enumerate(batch, 1)
        ]
        prompt = (
            "Each line pairs a word with a similar-looking word in another language; the learner "
            "studies both. Answer false_friend when a learner could easily take one for the other "
            "(they look or sound alike) and their main meanings clearly differ (German Gericht "
            '"court" / Dutch gedicht "poem"); same when the main meanings match or largely '
            "overlap (German Bild / Dutch beeld); unlike when they would not be confused, or one "
            "side is a rare, dialect or obsolete word.\n"
            + "\n".join(lines)
            + '\n\nReturn JSON: {"verdicts": [{"n": 1, "verdict": "false_friend" | "same" | "unlike"}]}'
        )
        reply = await claude_complete(
            CROSS_SYSTEM, prompt, model="sonnet"
        ) or await claude_complete(CROSS_SYSTEM, prompt)
        data = parse_json_object(reply or "") or {}
        for item in data.get("verdicts") or []:
            try:
                n = int(item["n"])
            except (KeyError, TypeError, ValueError):
                continue
            if 1 <= n <= len(batch) and item.get("verdict") in CROSS_VERDICTS:
                verdicts[batch[n - 1]["key"]] = item["verdict"]
        print(f"checked {min(start + BATCH, len(items))}/{len(items)}", file=sys.stderr)
    return verdicts


def write_seed(code: str, rows: list[dict]) -> None:
    """Rewrite a seed only when its words changed (gzip stamps the time, and a new file makes
    every server import the deck again)."""
    if rows == read_seed(code):
        return
    with gzip.open(
        SEED_DIR / f"{code}.jsonl.gz", "wt", encoding="utf-8", compresslevel=9
    ) as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def save(path: Path, audit: dict[str, str]) -> None:
    path.write_text(
        json.dumps(dict(sorted(audit.items())), indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def apply(verdict_file: Path) -> None:
    """Merge verdicts (English and cross-language keys may be mixed) and rewrite the seeds."""
    new = json.loads(verdict_file.read_text(encoding="utf-8"))
    audit, cross = load_audit(), load_cross_audit()
    for key, verdict in new.items():
        (cross if key.count("|") == 3 else audit)[key] = verdict
    save(AUDIT_PATH, audit)
    save(CROSS_AUDIT_PATH, cross)
    decks = {code: read_seed(code) for code in CODES}
    for code, rows in decks.items():
        print(f"{code}: {apply_audit(code, rows, audit)} links are not false friends")
    print(f"between languages: {apply_cross_audit(decks, cross)} false-friend links")
    for code, rows in decks.items():
        write_seed(code, rows)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "ask":
        print(json.dumps(asyncio.run(ask(candidates(load_audit()))), indent=1, ensure_ascii=False))
    elif len(sys.argv) >= 2 and sys.argv[1] == "ask-cross":
        decks = {code: read_seed(code) for code in CROSS_CODES}
        found = cross_candidates(decks, load_cross_audit())
        print(json.dumps(asyncio.run(ask_cross(found)), indent=1, ensure_ascii=False))
    elif len(sys.argv) == 3 and sys.argv[1] == "apply":
        apply(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
