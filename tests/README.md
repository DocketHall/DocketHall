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

## Planted bugs

Coverage shows that a line ran, not that a test would notice if it were wrong. So once a week
[`planted-bugs.yml`](../.github/workflows/planted-bugs.yml) makes small mistakes in a copy of the app, one at a time: `<` becomes `<=`,
a refusal is skipped, a condition leaves a query. It runs the tests that use that line, and lists the mistakes that got past them.
It covers money, sign-in, who may see what, and automatic deletion. The areas are at the top of
[`plant_bugs.py`](../scripts/plant_bugs.py), which works the mistakes out from the code. Each week takes a quarter
of them, with the files taking turns. What time does not allow is counted in the summary, and comes earlier in a later round.

To try one file while you work on it (a Python file under `api/app`), with the quickest tests that cover it:

```bash
./scripts/test-docker.sh plant-bugs --file api/app/payments/late_fees.py --minutes 10
./scripts/test-docker.sh plant-bugs --file api/app/payments/late_fees.py --list      # only show the bugs
```

`--tests tests/features/payments/test_late_fees.py` uses those tests instead of the whole area's, which starts much sooner.

The result is in the summary of each job. Bugs that get past never fail the build. Instead, a weekly run or a manual run
on `main` opens an issue named for its week, such as “Planted bugs: week 105700”. It says how many got past in each area,
lists them, and names any area that did not finish. Running the same week again updates that issue while it is open. Close
it once you have dealt with the list. No issue is opened from a pull request or another branch, nor when every area
finished and nothing got past.

- **No test noticed**: add a test that fails with that change. Some changes make no difference that anyone could see; leave those.
- **No test of this area runs the line**: start there.
- **Not counted**: the app or a query broke outright, which says nothing about the tests.
- **Noticed**: a test failed, or never finished. A test that fails now and then on its own can put a bug here by mistake.
