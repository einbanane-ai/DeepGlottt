"""What the forms trainer teaches before it asks: the pattern in a few lines, and model words.

The words are picked to show the pattern (a regular verb of each kind, the irregular one
everybody needs), so they come in teaching order, not by frequency.
"""

from __future__ import annotations

FORM_LESSONS: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "de": {
        "present": (
            "Take -en off the verb and add -e, -st, -t, -en, -t, -en. Some verbs also change their vowel for du and er/sie/es (geben: du gibst). sein is irregular, so learn it by heart.",
            ("sein", "machen", "geben", "haben", "kommen", "sehen"),
        ),
        "perfect": (
            "Use haben or sein plus the past participle. Regular verbs make it with ge-…-t (gemacht), many common ones with ge-…-en (gesehen). Verbs of movement or change mostly take sein (ich bin gekommen).",
            ("machen", "sehen", "kommen"),
        ),
        "preterite": (
            "Regular verbs add -te (ich machte). Irregular verbs change their vowel, and ich and er/sie/es get no ending (ich kam, er kam).",
            ("sein", "machen", "kommen"),
        ),
        "imperative": (
            "To one friend, use the bare stem (komm!). To several, use the ihr form without ihr (kommt!). Verbs that change e to i keep the change with one friend (gib!).",
            ("machen", "kommen", "geben"),
        ),
        "cases": (
            "The article shows most of the case. The noun itself changes little: masculine and neuter nouns add -s or -es in the genitive singular, and most nouns end in -n in the dative plural.",
            ("Mann", "Frau", "Kind", "Haus"),
        ),
        "weak": (
            "After der, die or das there are only two endings. Use -e for every nominative singular, and for the feminine and neuter accusative singular. Use -en everywhere else.",
            ("gut", "neu"),
        ),
        "mixed": (
            "As after der, die and das, except where ein doesn't show the gender: there the adjective does. That gives -er in the masculine nominative (ein guter Mann) and -es in the neuter nominative and accusative (ein gutes Kind).",
            ("gut", "neu"),
        ),
        "strong": (
            "With no article, the adjective takes the ending the article would have shown: der becomes guter, das becomes gutes, dem becomes gutem. The exception is the masculine and neuter genitive, which take -en.",
            ("gut", "neu"),
        ),
    },
    "fr": {
        "present": (
            "Verbs in -er take -e, -es, -e, -ons, -ez, -ent. Verbs like finir take -is, -is, -it, -issons, -issez, -issent. être is irregular, so learn it by heart.",
            ("être", "parler", "finir", "avoir", "aller", "faire"),
        ),
        "passe_compose": (
            "Use avoir or être in the present plus the past participle: -er becomes -é (parlé), -ir usually becomes -i (fini). A small group such as aller takes être, and then the participle agrees with the subject.",
            ("parler", "finir", "aller"),
        ),
        "imperfect": (
            "Take the nous form of the present, drop -ons, and add -ais, -ais, -ait, -ions, -iez, -aient. Only être has a stem of its own: ét-.",
            ("parler", "finir", "être"),
        ),
        "future": (
            "Take the infinitive (without a final -e) and add -ai, -as, -a, -ons, -ez, -ont. Some common verbs have a special stem, such as ser- for être.",
            ("parler", "finir", "être"),
        ),
        "conditional": (
            "Use the stem of the future with the endings of the imperfect: -ais, -ais, -ait, -ions, -iez, -aient.",
            ("parler", "finir", "être"),
        ),
        "subjunctive": (
            "Take the ils/elles form of the present, drop -ent, and add -e, -es, -e, -ions, -iez, -ent. être is irregular.",
            ("parler", "finir", "être"),
        ),
        "agreement": (
            "Add -e for the feminine and -s for the plural. Some adjectives double their last consonant before the -e (bon, bonne).",
            ("grand", "petit", "bon"),
        ),
        "plural": (
            "Nouns in -eau and most in -eu add -x. Most in -al change to -aux, and so do a few in -ail (travail, travaux).",
            ("niveau", "jeu", "général", "travail", "lieu", "eau"),
        ),
    },
    "pl": {
        "present": (
            "The ending shows who is acting, so Polish usually leaves out ja, ty and the rest. Most verbs follow one of three patterns: -am, -asz, -a (czytać), -ię, -isz, -i (mówić) or -ę, -esz, -e (pisać). być is irregular, so learn it by heart. Perfective verbs use the same endings, but they mean the future.",
            ("być", "czytać", "mówić", "mieć", "pisać", "robić"),
        ),
        "past": (
            "Most verbs swap -ć for an ending that shows both the person and the gender: robiłem (a man speaking), robiłam (a woman speaking). In the plural, -li is for groups with a man in them and -ły is for all others.",
            ("być", "robić", "mówić"),
        ),
        "cases": (
            "The ending shows the noun's job in the sentence. In the singular, feminine nouns in -a take -ę in the accusative and -ą in the instrumental. Neuter nouns and masculine things keep the nominative form in the accusative and take -em in the instrumental.",
            ("kobieta", "dom", "miasto"),
        ),
        "adj_cases": (
            "The adjective matches its noun. The nominative is -y or -i (masculine), -a (feminine) or -e (neuter). In the genitive, masculine and neuter take -ego and feminine takes -ej.",
            ("nowy", "dobry"),
        ),
    },
    "nl": {
        "present": (
            "Use the stem for ik (ik maak), add -t for jij and hij/zij (hij maakt), and use the whole verb in the plural (wij maken). zijn is irregular, so learn it by heart.",
            ("zijn", "maken", "werken", "hebben"),
        ),
        "past": (
            "Regular verbs add -te or -ten when the stem ends in a voiceless sound such as k, p, f, s, ch or t (maakte), and -de or -den otherwise (hoorde). Strong verbs change their vowel instead (lopen, liep).",
            ("maken", "horen", "lopen", "zijn"),
        ),
        "participle": (
            "Regular verbs put ge- in front and -t or -d at the end (gemaakt, gehoord). Strong verbs usually end in -en (gelopen).",
            ("maken", "horen", "lopen", "werken", "komen", "zijn"),
        ),
        "plural": (
            "Most nouns add -en. Many that end in an unstressed -el, -er or -en add -s. The diminutive adds -je, -tje or something close, and always takes het.",
            ("vrouw", "boek", "kamer", "dag", "kind"),
        ),
        "degrees": (
            "Add -e before most nouns, -er to compare, and -st for the most. goed is irregular: beter, best.",
            ("nieuw", "groot", "goed"),
        ),
    },
    "ja": {
        "polite": (
            "る-verbs drop る and add ます (食べる, 食べます). う-verbs move their last sound to the い row first (書く, 書きます). する becomes します.",
            ("食べる", "書く", "する"),
        ),
        "plain": (
            "For “not”, る-verbs swap る for ない (食べない), and う-verbs move their last sound to the あ row (書かない). The past in た is built like the て-form (食べた, 書いた).",
            ("食べる", "書く", "する"),
        ),
        "te": (
            "る-verbs swap る for て. For う-verbs, the last sound decides: う, つ, る give って; む, ぶ, ぬ give んで; く gives いて; ぐ gives いで; す gives して. 行く is an exception: 行って.",
            ("食べる", "書く", "読む", "話す", "買う", "する"),
        ),
        "i_adj": (
            "Drop the last い and add くない for “not”, かった for the past, and くなかった for “was not”. いい (also written 良い) uses よ instead: よくない, よかった.",
            ("高い", "新しい", "良い"),
        ),
    },
}  # fmt: skip
