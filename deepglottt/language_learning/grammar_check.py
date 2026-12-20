"""Grammar items for the intro test: one sentence, four options, ordered A1 → B2.

Vocabulary recognition alone overrates languages that share words with English
(French scores high on cognates) and underrates grammar you already have. These
items measure grammar separately; the overall level is the lower of the two.
"""

from __future__ import annotations

# (level, sentence with ___, options, answer)
GRAMMAR: dict[str, list[tuple[str, str, list[str], str]]] = {
    "de": [
        ("A1", "Ich ___ aus England.", ["bin", "bist", "ist", "sind"], "bin"),
        ("A1", "Das ist ___ Buch von Anna.", ["der", "die", "das", "den"], "das"),
        ("A2", "Gestern ___ ich ins Kino gegangen.", ["habe", "bin", "war", "hatte"], "bin"),
        ("A2", "Ich helfe ___ alten Mann.", ["der", "den", "dem", "des"], "dem"),
        (
            "A2",
            "Er sagt, dass ___.",
            ["er kommt morgen", "er morgen kommt", "kommt er morgen", "morgen er kommt"],
            "er morgen kommt",
        ),
        (
            "B1",
            "Wenn ich mehr Zeit ___, würde ich öfter reisen.",
            ["habe", "hätte", "hatte", "haben"],
            "hätte",
        ),
        (
            "B1",
            "Das ist der Mann, ___ ich gestern geholfen habe.",
            ["der", "den", "dem", "dessen"],
            "dem",
        ),
        ("B1", "Trotz ___ Regens gingen wir spazieren.", ["der", "dem", "des", "den"], "des"),
        (
            "B2",
            "Das Haus ___ letztes Jahr komplett renoviert.",
            ["wurde", "wird", "war", "hat"],
            "wurde",
        ),
        ("B2", "Er tat so, als ___ er nichts gehört.", ["hat", "hätte", "habe", "hatte"], "hätte"),
        (
            "C1",
            "Hätte ich das gewusst, ___ ich nicht gekommen.",
            ["wäre", "hätte", "würde", "bin"],
            "wäre",
        ),
        (
            "C1",
            "Das ist eine Frage, ___ Antwort niemand kennt.",
            ["deren", "dessen", "die", "der"],
            "deren",
        ),
    ],
    "fr": [
        ("A1", "Nous ___ français.", ["parlons", "parlez", "parlent", "parle"], "parlons"),
        ("A1", "C'est ___ voiture de Paul.", ["le", "la", "les", "l'"], "la"),
        ("A2", "Hier, elle ___ au cinéma.", ["est allée", "a allé", "allait", "va"], "est allée"),
        ("A2", "Pierre ? Non, je ne ___ connais pas.", ["le", "lui", "leur", "y"], "le"),
        (
            "A2",
            "Quand j'étais petit, je ___ au foot tous les jours.",
            ["jouais", "ai joué", "jouerai", "joue"],
            "jouais",
        ),
        ("B1", "Il faut que tu ___ tes devoirs.", ["fais", "fasses", "feras", "faisais"], "fasses"),
        (
            "B1",
            "Si j'avais de l'argent, j'___ une maison.",
            ["achète", "achèterai", "achèterais", "ai acheté"],
            "achèterais",
        ),
        ("B1", "Voici le livre ___ je t'ai parlé.", ["que", "dont", "qui", "où"], "dont"),
        ("B2", "Bien qu'il ___ malade, il est venu.", ["est", "soit", "était", "sera"], "soit"),
        (
            "B2",
            "Les clés ? Oui, je ___ ai données, à Marie.",
            ["les lui", "lui les", "leur les", "les leur"],
            "les lui",
        ),
        (
            "C1",
            "Quoi qu'il ___, je ne changerai pas d'avis.",
            ["dise", "dit", "dira", "disait"],
            "dise",
        ),
        (
            "C1",
            "Il est parti sans que nous ___ le temps de lui dire au revoir.",
            ["ayons eu", "avons eu", "aurions eu", "avions eu"],
            "ayons eu",
        ),
    ],
    "pl": [
        ("A1", "Ja ___ Tom.", ["jestem", "jest", "jesteś", "są"], "jestem"),
        ("A1", "To jest ___ dom.", ["mój", "moja", "moje", "mojego"], "mój"),
        ("A2", "Mam ___ i siostrę.", ["brat", "brata", "bratem", "bratu"], "brata"),
        ("A2", "Mieszkam w ___.", ["Warszawa", "Warszawie", "Warszawę", "Warszawy"], "Warszawie"),
        ("A2", "Nie mam ___.", ["kot", "kota", "kotem", "kotu"], "kota"),
        (
            "B1",
            "Jutro ___ do ciebie list.",
            ["napiszę", "piszę", "pisałem", "napisałem"],
            "napiszę",
        ),
        ("B1", "Idę do ___.", ["sklep", "sklepu", "sklepem", "sklepie"], "sklepu"),
        ("B1", "Rozmawiam z ___.", ["mama", "mamą", "mamie", "mamę"], "mamą"),
        (
            "B2",
            "Gdybym miał czas, ___ do ciebie.",
            ["przyjdę", "przyszedłbym", "przychodzę", "przyszedłem"],
            "przyszedłbym",
        ),
        ("B2", "Nie widziałem ___ od roku.", ["on", "go", "mu", "nim"], "go"),
    ],
    "nl": [
        ("A1", "Ik ___ uit Engeland.", ["ben", "bent", "is", "zijn"], "ben"),
        ("A1", "Dat is ___ huis van Anna.", ["de", "het", "die", "deze"], "het"),
        ("A2", "Gisteren ___ ik naar de bioscoop gegaan.", ["heb", "ben", "was", "had"], "ben"),
        ("A2", "Ik geef het boek aan ___.", ["hij", "hem", "zijn", "hun"], "hem"),
        (
            "A2",
            "Hij zegt dat ___.",
            ["hij morgen komt", "hij komt morgen", "komt hij morgen", "morgen hij komt"],
            "hij morgen komt",
        ),
        (
            "B1",
            "Als ik meer tijd ___, zou ik vaker reizen.",
            ["heb", "had", "hebben", "heeft"],
            "had",
        ),
        ("B1", "Het boek ___ ik nu lees, is spannend.", ["die", "dat", "wat", "wie"], "dat"),
        ("B1", "Ik sta elke dag om zeven uur ___.", ["op", "aan", "uit", "af"], "op"),
        (
            "B2",
            "Het huis ___ vorig jaar helemaal gerenoveerd.",
            ["werd", "wordt", "was", "heeft"],
            "werd",
        ),
        ("B2", "Hoeveel broers heb je? Ik heb ___ twee.", ["er", "ze", "het", "die"], "er"),
        (
            "C1",
            "Had ik het geweten, dan ___ ik niet gekomen.",
            ["was", "had", "werd", "ben"],
            "was",
        ),
        (
            "C1",
            "De man ___ ik het boek gegeven heb, is mijn buurman.",
            ["aan wie", "die", "wie", "waaraan"],
            "aan wie",
        ),
    ],
    "ja": [
        ("A1", "わたし___がくせいです。", ["は", "を", "に", "で"], "は"),
        ("A1", "パン___たべます。", ["を", "が", "に", "へ"], "を"),
        ("A2", "あした がっこう___いきます。", ["に", "を", "で", "が"], "に"),
        ("A2", "きのう えいがを___。", ["みます", "みました", "みる", "みて"], "みました"),
        (
            "B1",
            "雨が___、出かけませんでした。",
            ["降ったので", "降るのに", "降ったら", "降っても"],
            "降ったので",
        ),
        (
            "B1",
            "先生に本を___。",
            ["いただきました", "くれました", "あげました", "さしあげました"],
            "いただきました",
        ),
    ],
}

LEVEL_ORDER = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")


def grammar_items(code: str) -> list[dict]:
    return [
        {"index": i, "level": level, "prompt": prompt, "choices": choices}
        for i, (level, prompt, choices, _answer) in enumerate(GRAMMAR.get(code, []))
    ]


def grammar_level(code: str, answers: list[dict]) -> str | None:
    """Highest level reached while at least half the items at each level are right."""
    items = GRAMMAR.get(code, [])
    if not items or not answers:
        return None
    given = {a.get("index"): a.get("choice") for a in answers}
    reached = "A0"
    for level in LEVEL_ORDER[1:]:
        at_level = [i for i, item in enumerate(items) if item[0] == level]
        if not at_level:
            break
        right = sum(1 for i in at_level if given.get(i) == items[i][3])
        if right * 2 < len(at_level):
            break
        reached = level
    return reached


def lower_level(a: str, b: str) -> str:
    return min(a, b, key=LEVEL_ORDER.index)
