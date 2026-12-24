# Backend tests

Frontend tests live beside the code in `web/src/`; see [their README](../web/src/test/README.md).

| Folder | What goes in it |
|---|---|
| `features/<feature>/` | What a feature does, including who may use it and how it resists misuse |
| `platform/` | What every feature relies on: tenancy, storage, rate limits, demo mode, request handling |
| `rules/` | Checks that read source or deployment files, for rules that no request could show |
| `journeys/` | A few long workflows that cross features |
| `support/` | Shared helpers |
| `releases/<version>/` | The sample database and backup saved with each release, to test upgrading from it; see [the release process](../docs/RELEASE_PROCESS.md#making-a-release) |

## Running them

```bash
./scripts/test-docker.sh                                  # everything, with PostgreSQL
./scripts/test-docker.sh tests/features/payments          # one feature
PYTEST_WORKERS=0 ./scripts/test-docker.sh                 # one process, for a debugger
pytest -m "not db"                                        # quick run, no database
```

The script runs four processes at once, each with its own database (`pytest -n`).
CI also splits the files between several jobs (`TEST_SHARD=1/3`), and checks coverage once they have all run.
Tests hash passwords with far fewer rounds than the app does, so that signing in stays fast.
Anything that lives on the database server rather than in a database, such as a login, is shared by all of them.

The script's image has no `pg_dump`, so the test that saves this version for later upgrades is skipped there. CI runs it.

Tests run in random order. The seed is printed first; repeat an order with `-p randomly --randomly-seed=N`.

## Writing one

- Name the file for the behavior (`test_late_fees.py`) and the test for what should happen. Never name a file after a review, audit or ticket.
- Test what the app does: send a request or call the function, then check the result. Do not check that some text appears in the source.
- The database and stored files return to their just-installed state before every test, so create what you need and do not clean up.
- Put a permission or security test beside the feature it protects.
