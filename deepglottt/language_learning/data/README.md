# Seed vocabulary

`seed/<code>.jsonl.gz` are the starter decks (German, French, Polish, Japanese): the ~3,000
most frequent dictionary words per language, one JSON object per line, ranked by frequency.
Japanese starts with 92 kana cards (hiragana, then katakana).

Rebuild them with `scripts/build_language_seed.py` (see its docstring).

The builder leaves out outdated meanings when a word has a current one, slurs as side meanings, and
example sentences that are archaic or crude. Sentences and meanings judged by hand are in
`content_audit.json`.

## Sources and licences

- **Word data** (meanings, genders, IPA, word forms, examples, etymology, Japanese readings)
  comes from [Wiktionary](https://en.wiktionary.org/) via the [kaikki.org](https://kaikki.org/)
  machine-readable extracts by Tatu Ylonen (wiktextract). Wiktionary content is licensed
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) (and GFDL). These seed
  files are a derived dataset and carry the same CC BY-SA 4.0 licence.
- **Word frequencies** used for ranking come from [wordfreq](https://github.com/rspeer/wordfreq)
  by Robyn Speer (code Apache-2.0, data CC BY-SA 4.0).
- **Grammar facts** in `wals_facts.json` (cases, gender, articles, word order, aspect, the polite
  "you", yes/no questions for 26 languages) come from
  [WALS Online](https://wals.info/) (Dryer & Haspelmath, eds., 2013), licensed
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with plain-language labels and a few
  hand-checked additions marked `"source": "supplement"`. Rebuild with
  `scripts/build_wals_facts.py`.
- **Minimal pairs** in `pairs/<code>.json.gz` come from the Wiktionary pronunciations (IPA) and
  Japanese kana readings of the same extracts (CC BY-SA 4.0), ranked with wordfreq. Rebuild with
  `scripts/build_minimal_pairs.py`.
- **Look-up dictionary** in `dict/<code>.json.gz` (about 25,000 words past the starter deck and an
  index from inflected forms to words) comes from the same Wiktionary extracts (CC BY-SA 4.0),
  ranked with wordfreq. Rebuild with `scripts/build_dictionary.py`.
- **Inflection tables** in `forms/<code>.json.gz` (verb tenses, cases, adjective endings for the
  starter words) come from the same Wiktionary extracts, CC BY-SA 4.0. Rebuild with
  `scripts/build_form_tables.py`.
- **Stroke order** in `script/ja.json.gz` (kana and kanji strokes and parts) comes from
  [KanjiVG](https://kanjivg.tagaini.net/) by Ulrich Apel, licensed
  [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Kanji **meanings and readings**
  come from [KANJIDIC2](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) by the Electronic
  Dictionary Research and Development Group, licensed
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The combined file carries both
  licences. Rebuild with `scripts/build_script_data.py`.
- **Pronunciation audio** is not bundled. Cards link to files on Wikimedia Commons,
  and each file has its own free licence on its Commons page.
