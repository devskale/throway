# Contributing to throway

Thanks for your interest in contributing to **throway**!

## Architecture at a Glance

- **`store.py`** — HTTP server (`ThreadingHTTPServer`), routing, core single-file/bundle storage, and `_RequestKit` (the explicit seam passed to feature modules).
- **`throway/`** — modular feature & cross-cutting packages:
  - Namespaces: `dirs.py` (`/d`), `pics.py` (`/pics`), `browse.py` (`/browse`), `moderation.py` (`/admin`)
  - Cross-cutting: `storage.py` (atomic JSON + per-namespace locks), `guard.py` (CSP/abuse/render gate), `retain.py`, `media.py` (video/audio rings), `comments.py`, `authreg.py`, `mailer.py`, `mdrender.py`, `og.py`, `safebrowse.py`, `slugid.py`, `contract.py`, `index.py`
  - Static UI: `throway/static/` (zero build step — plain CSS & ES5/vanilla JS)

See [`CONTEXT.md`](CONTEXT.md) for the domain glossary and [`CODING_RULES.md`](CODING_RULES.md) for project invariants.

## Local Setup

```bash
git clone https://github.com/devskale/throway.git
cd throway
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt

# Run locally at http://127.0.0.1:8111/
THROWAWAY_PREFIX="" THROWAWAY_ROOT=./data STORE_PORT=8111 .venv/bin/python store.py
```

## Running Tests & Checks

Every PR must pass the full verification suite:

```bash
# 1. Behavior & unit tests (spawns real store.py subprocesses against tmp storage)
.venv/bin/python -m pytest tests/ -q

# 2. Linter (syntax + Pyflakes)
ruff check .

# 3. Contract, framing & live-flow validators
.venv/bin/python scripts/validate-matrix.py
.venv/bin/python scripts/validate-gaps.py
.venv/bin/python scripts/validate-live.py

# 4. Version, API.md freshness, atomic-write & CSS-balance checks
bash scripts/release-check.sh
```

## Guidelines

- **Keep core dependencies minimal:** the server must start cleanly on Python stdlib alone (`Pillow` / `pillow-heif` are lazy-imported inside functions).
- **Behavior tests over mocks:** test features end-to-end through HTTP against a real `store.py` subprocess (see `tests/conftest.py`).
- **Every create path needs a delete path** tested in the same commit.
- **No silent doc drift:** update `/api`, `HELP`, and `API.md` (`python scripts/gen-api-md.py`) whenever limits or endpoints change.
- **Atomic writes only:** persist JSON exclusively via `throway.storage.atomic_json` under the manifest owner's lock.
