# Repository Guidelines for AI Agents

## Testing: GitHub runs it

Commit with `git commit --no-verify`, push, and open a pull request. CI runs the lint, type checks, tests and build on every pull request. **Do not run the test suites locally before committing** unless the user asks.

After pushing, check the pull request's checks and fix what fails. A branch with no pull request is not tested.

To run tests when asked, or to debug a CI failure:

```bash
./scripts/test-docker.sh          # every backend test, against a real PostgreSQL container
pytest -m "not db"                # backend tests that need no database
cd web && npm test && npm run build
```

Read `tests/README.md` before adding a test.

## Key Conventions

- **Backend (`api/app/`):** FastAPI + `psycopg` (PostgreSQL). New modules or database tables must be registered in `api/app/modules/` with `*_BACKUP_TABLES` kept in sync with SQL schemas (validated by `tests/rules/test_database.py`).
- **Frontend (`web/src/`):** React + Vite. Relative imports and JSX component references are checked by `tests/rules/test_frontend.py`.
- **AI Assistant (`api/app/ai_assistant.py`):** Update/publish actions must use `list_*` / `update_*` tools rather than creating duplicate records.
- **Python dependencies:** Edit `api/requirements*.in`, then run `./scripts/lock-requirements.sh`; never edit the hash-locked `api/requirements*.txt` by hand.
- **Local Docker Stack (`localhost:8080`):** Always redeploy/reinitialize in-place with `./scripts/deploy.sh` (which preserves `pgdata` and `records_data` volumes). Never run `./scripts/teardown.sh --purge` unless the user explicitly asks to wipe the database.
