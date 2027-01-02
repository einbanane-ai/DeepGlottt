# DeepGlottt

A self-hosted, multilingual language-learning platform. Read [DEEPGLOTTT.md](DEEPGLOTTT.md) for the
goals, the roadmap, the local-AI setup and how to deploy to the Pi.

- Python venv: `.venv` (Python 3.14). Activate it or call `.venv/bin/python`.
- Frontend: `cd web && npm ci && npm run build`.
- Work on `main`, the only branch. Language-learning code goes in `deepglottt/language_learning/` and
  `web/features/languages/`. The website is `docs/`; GitHub Pages publishes it on every push.
- Every new UI string goes into all 13 locales in `web/locales/*/app.json` (the i18n *keys* are the
  English source strings).
- After editing a router: `scripts/build_router_index.py`. After editing a module manifest:
  `scripts/sync_module_requirements.py`.
- Tests: `.venv/bin/python -m pytest -q -p no:cacheprovider tests -n 8 --timeout 60`;
  web: `cd web && npx tsc --noEmit -p tsconfig.json && npx vitest run`.
