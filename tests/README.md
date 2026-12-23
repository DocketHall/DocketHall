# Backend tests

Frontend tests live beside the code in `web/src/`; see [their README](../web/src/test/README.md).

| Folder | What goes in it |
|---|---|
| `features/<feature>/` | What a feature does, including who may use it and how it resists misuse |
| `platform/` | What every feature relies on: tenancy, storage, rate limits, demo mode, request handling |
| `rules/` | Checks that read source or deployment files, for rules that no request could show |
| `journeys/` | A few long workflows that cross features |
| `support/` | Shared helpers |

## Running them

```bash
./scripts/test-docker.sh                                  # everything, with PostgreSQL
./scripts/test-docker.sh tests/features/payments          # one feature
PYTEST_WORKERS=0 ./scripts/test-docker.sh                 # one process, for a debugger
pytest -m "not db"                                        # quick run, no database
```

The script runs four processes at once, each with its own database (`pytest -n`).
Anything that lives on the database server rather than in a database, such as a login, is shared by all of them.

Tests run in random order. The seed is printed first; repeat an order with `-p randomly --randomly-seed=N`.

## Writing one

- Name the file for the behavior (`test_late_fees.py`) and the test for what should happen. Never name a file after a review, audit or ticket.
- Test what the app does: send a request or call the function, then check the result. Do not check that some text appears in the source.
- The database and stored files return to their just-installed state before every test, so create what you need and do not clean up.
- Put a permission or security test beside the feature it protects.

`test_source_checks.py` files hold older tests that only look for text in the source. They are being replaced with behavior tests. Do not add to them; delete one only after its replacement has been seen to fail with the protection removed.
