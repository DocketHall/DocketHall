# Repository Guidelines for AI Agents

## Required Verification (Run Tests Before Finishing)

Before finishing or committing any code change in this repository, you **must** run the full test suites and verify that all checks pass:

1. **Backend & API test suite (Docker + PostgreSQL):**
   ```bash
   ./scripts/test-docker.sh
   ```
   This runs every backend test with `pytest` against a real PostgreSQL container. `pytest -m "not db"` is the quick run without a database. Read `tests/README.md` before adding a test.

2. **Frontend tests and production build:**
   ```bash
   cd web && npm test && npm run build
   ```
   This runs the Vitest unit/component suite and verifies that the Vite production bundle compiles cleanly.

## Key Conventions

- **Backend (`api/app/`):** FastAPI + `psycopg` (PostgreSQL). New modules or database tables must be registered in `api/app/modules/` with `*_BACKUP_TABLES` kept in sync with SQL schemas (validated by `tests/rules/test_database.py`).
- **Frontend (`web/src/`):** React + Vite. Relative imports and JSX component references are checked by `tests/rules/test_frontend.py`.
- **AI Assistant (`api/app/ai_assistant.py`):** Update/publish actions must use `list_*` / `update_*` tools rather than creating duplicate records.
- **Python types:** `mypy` checks the files listed under `[tool.mypy]` in `pyproject.toml`. Add to that list; never remove from it.
- **Help guides (`api/app/help_docs/`):** A change to a screen updates its guide in the same pull request. Bold is only for on-screen names (checked by `tests/rules/test_help_guides.py`).
- **Python dependencies:** Edit `api/requirements*.in`, then run `./scripts/lock-requirements.sh`; never edit the hash-locked `api/requirements*.txt` by hand.
- **Local Docker Stack (`localhost:8080`):** Always redeploy/reinitialize in-place with `./scripts/deploy.sh` (which preserves `pgdata` and `records_data` volumes). Never run `./scripts/teardown.sh --purge` unless the user explicitly asks to wipe the database.
