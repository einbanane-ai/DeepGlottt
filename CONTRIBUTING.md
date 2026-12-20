# Contributing to DeepGlottt

Thanks for helping. This guide covers setting up a development environment, the project's
conventions, and what a good change looks like.

## Setup

```bash
# Backend (Python 3.11+)
python -m venv .venv
.venv/bin/pip install -e ".[dev]" pytest-xdist pytest-timeout

# Frontend (Node 20+)
cd web && npm ci && npm run dev
```

## Where things live

- Language-learning backend: `deepglottt/language_learning/`
- Language-learning pages: `web/features/languages/`
- API routes: `deepglottt/api/routers/`
- Native apps: `apps/mac/`; deployment: `deploy/pi/`

[DEEPGLOTTT.md](DEEPGLOTTT.md) explains the goals, design decisions and the local-AI setup.

## Conventions

- **Branches:** work on a topic branch off `develop` and open a pull request into `develop`.
- **Translations:** every new UI string goes into all 13 locales in `web/locales/*/app.json`. The keys
  are the English source strings. Keep each locale's register (for example *vous* in French, *Ön* in
  Hungarian).
- **Routers:** after adding or changing a router, run `python scripts/build_router_index.py`.
- **Module manifests:** after editing one, run `python scripts/sync_module_requirements.py`.
- **Python style:** `ruff check --fix` and `ruff format`.
- **Frontend style:** `npx eslint .` from `web/`.
- **Browser storage:** go through `browserStorage` from `@/shared/storage`, never `localStorage` directly.

## Tests

All suites must pass before a change is merged:

```bash
# Python
.venv/bin/python -m pytest -q -p no:cacheprovider tests -n 8 --timeout 60

# Web
cd web
npx tsc --noEmit -p tsconfig.json
npx vitest run
npm run test:node
```

New behaviour comes with tests: Python tests in `tests/`, component tests in `web/tests/`.

## Commits and pull requests

- Write commit subjects that say what changed for the learner or the code, in the imperative
  ("Lesson tests: mark translations per grammar point").
- Keep pull requests focused on one change and fill in the template.
- Update [README.md](README.md) and [DEEPGLOTTT.md](DEEPGLOTTT.md) when a feature ships.
