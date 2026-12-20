"""DeepGlottt language learning: profiles, vocabulary, FSRS review.

Public surface:

- ``languages.LANGUAGES``: the supported target languages and their traits
- ``store.get_language_store()``: SQLite persistence for profiles, words, cards, reviews
- ``service``: dashboard, review queue and review actions, used by the API router
"""
