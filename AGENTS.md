# Repository Guidelines for AI Agents

[`CONTRIBUTING.md`](CONTRIBUTING.md) has setup and naming rules; [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) says where code goes.

## Testing: GitHub runs it

Run `./scripts/install-hooks.sh` once. Before each commit, a hook runs the quick checks (security guard, Ruff, `mypy`, web lint and types). Before a push that changes `api/`, `web/` or `tests/`, another runs the quick rules tests on the commits being pushed; fix what it refuses. CI runs the full lint, type checks, tests and build on every pull request.

After pushing, check the pull request's checks and fix what fails. A branch with no pull request is not tested.

To run tests when asked, or to debug a CI failure:

```bash
./scripts/test-docker.sh          # every backend test, against a real PostgreSQL container
pytest -m "not db"                # backend tests that need no database
cd web && npm test && npm run build
```

Read `tests/README.md` before adding a test.

The `planted-bugs-in-changes` check makes small mistakes in the lines of `api/app` that a pull request changes, and fails if the tests miss one in the code for money, sign-in or who sees what, or a query anywhere that loses its `id = %s`. Elsewhere it only warns. Add a test that fails with that mistake. Only where the mistake would make no difference to anyone, mark the line `# harmless: <reason>`. See "Planted bugs" in `tests/README.md`.

## Size and review

Keep a pull request under 1,000 changed lines, and move code in a different one from changing what it does. A change to sign-in, payments, tenancy, storage or uploads, or a new way to let somebody in, needs a review by a person or a new session that did not write it. Never say that your own session's check was one. See "Size and review" in `CONTRIBUTING.md`.

## Key Conventions

- **Backend (`api/app/`):** FastAPI + `psycopg` (PostgreSQL). New modules or database tables must be registered in `api/app/modules/` with `*_BACKUP_TABLES` kept in sync with SQL schemas (validated by `tests/rules/test_database.py`).
- **Frontend (`web/src/`):** React + Vite. Relative imports and JSX component references are checked by `tests/rules/test_frontend.py`. It is written in TypeScript; see [`docs/TYPESCRIPT.md`](docs/TYPESCRIPT.md).
- **Answers of the API:** A route names its answer in `response_model`. After a change to a route or a model, run `python scripts/describe_api.py` and commit `web/openapi.json`; the web app's types are made from it.
- **One owner per rule:** Before writing a check, a format, a confirmation or a status rule, look it up in [`docs/decisions/0004-one-owner-per-rule.md`](docs/decisions/0004-one-owner-per-rule.md). Call the owner; never write a second copy.
- **AI Assistant (`api/app/ai_assistant/`):** Update/publish actions must use `list_*` / `update_*` tools rather than creating duplicate records.
- **Python types:** `mypy` checks all of `api/app`.
- **Help guides (`api/app/help_docs/`, or `help_docs/` in the module's folder):** A change to a screen updates its guide in the same pull request. Bold is only for on-screen names (checked by `tests/rules/test_help_guides.py`).
- **Python dependencies:** Edit `api/requirements*.in`, then run `./scripts/lock-requirements.sh`; never edit the hash-locked `api/requirements*.txt` by hand.
- **Local Docker Stack (`localhost:8080`):** Always redeploy/reinitialize in-place with `./scripts/deploy.sh` (which preserves `pgdata` and `records_data` volumes). Never run `./scripts/teardown.sh --purge` unless the user explicitly asks to wipe the database.
