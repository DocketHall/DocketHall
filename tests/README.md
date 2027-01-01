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
TEST_DAYS_AHEAD=400 ./scripts/test-docker.sh tests/features/agendas   # as it will run in 400 days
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
- Ask for `api_client`, or a fixture that uses it, in every test that reaches the database, also when it only calls a function. Without it the test is refused a connection.
- Put a permission or security test beside the feature it protects.
- Count a day that must be in the future from today, with `day` in `support/days.py`: a meeting on a fixed day becomes short notice, and then a meeting in the past. A day that has passed can be fixed.

### On other dates

Every night [`other-dates.yml`](../.github/workflows/other-dates.yml) runs the backend and web tests as they will run in 1, 35
and 400 days, and at 11 p.m. in `America/Chicago`, when UTC is already on tomorrow. When a test fails there, it opens the issue
"Tests fail on another date", which names the test. The issue closes itself once every test passes.

To try a backend test yourself, give the days, or the seconds for another time of day:

```bash
TEST_DAYS_AHEAD=35 ./scripts/test-docker.sh tests/features/agendas
TEST_SECONDS_AHEAD=5400 ./scripts/test-docker.sh tests/features/agendas   # in an hour and a half
```

Count the day from today with `day`, or fix the app if it is the one that is wrong. A new file still gets the computer's own
time, so a test that looks at the age of one sets it with `os.utime`.

## Queries

`platform/test_queries_fit_the_tables.py` has PostgreSQL read every query in the app against the real tables. You need not list a
new query anywhere. Two failures ask for something:

- **PostgreSQL cannot read these queries**: the name or the SQL is wrong. A query built by a helper such as `update_row` is
  reported at the helper, so look for the table and column that the message names.
- **The text depends on something that only a running app has**: a table or column comes from the database, or from a list that
  modules declare. Add an example to `_examples()`. Add the function to `EXEMPT`, with the reason, only when its queries are for
  tables that the finished database does not have, as in a migration.

## Planted bugs

Coverage shows that a line ran, not that a test would notice if it were wrong. So once a week
[`planted-bugs.yml`](../.github/workflows/planted-bugs.yml) makes small mistakes in a copy of the app, one at a time: `<` becomes `<=`,
a refusal is skipped, the call of a check is removed, a condition leaves a query. It runs the tests that use that line, and lists the mistakes that got past them.
It covers money, sign-in, who may see what, automatic deletion, sales to residents, licensing, citations, what the AI assistant may do for a person and
what each of its tools does, and the parts of records, permits, complaints and agendas where a gap could lose something or show it
to the wrong person. The areas are at the top of
[`plant_bugs.py`](../scripts/plant_bugs.py), which works the mistakes out from the code. Each week takes a quarter
of them, with the files taking turns. What time does not allow is counted in the summary, and comes earlier in a later round.

The web app has [a weekly run of its own](../web/src/test/README.md#planted-bugs).

To try one file while you work on it (a Python file under `api/app`), with the quickest tests that cover it:

```bash
./scripts/test-docker.sh plant-bugs --file api/app/payments/late_fees.py --minutes 10
./scripts/test-docker.sh plant-bugs --file api/app/payments/late_fees.py --list      # only show the bugs
```

`--tests tests/features/payments/test_late_fees.py` uses those tests instead of the whole area's, which starts much sooner.
`--only "dropped the condition"` tries only the mistakes described with those words.

Each mistake is tried with the tests that run the line themselves, and then, as far as the time goes, with those whose fixtures
ran it. A constant is set before any test starts, so it is tried with the tests that run the lines that use it. Every area is also tried with `test_demo_restrictions.py`, which asks every route.

The result is in the summary of each job. In the weekly run, bugs that get past never fail the build. Instead, a weekly run or a manual run
on `main` opens an issue named for its week, such as “Planted bugs: week 105700”. It says how many got past in each area,
lists them, and names any area that did not finish. Running the same week again updates that issue while it is open. Close
it once you have dealt with the list. No issue is opened from a pull request or another branch, nor when every area
finished and nothing got past.

- **No test noticed**: add a test that fails with that change. Some changes make no difference that anyone could see; leave those.
- **No test of this area runs the line**: start there.
- **Not counted**: the app or a query broke outright, which says nothing about the tests.
- **Noticed**: a test failed, or never finished. A test that fails now and then on its own can put a bug here by mistake.

### On every pull request

[`planted-bugs-on-changes.yml`](../.github/workflows/planted-bugs-on-changes.yml) plants the same mistakes, but only in the lines
under `api/app` that the pull request changes, compared with its base branch. The check, `planted-bugs-in-changes`, **fails when
one gets past in the code for money, sign-in or who sees what**: no test noticed it, or no test runs the line. That code is
what `BLOCKING_AREAS` in `scripts/plant_bugs.py` names. In all other code it fails only when a query loses the one record it
was given (`id = %s`, `permit_id = %s`, `token_hash = %s`) and no test notices, because that changes or shows somebody else's record.
Any other mistake that gets past there is a warning on the pull request and does not stop the merge.

Add a test that fails with that change. For a query that lost its record, make two alike, act on the second, and check
that the first stayed as it was, as in `features/permits/test_changes_reach_only_one_permit.py`.

The check also fails when time ran out before every mistake that can fail it was tried: split the pull request. It starts
once the other required checks of `ci.yml`, except `wcag-on-changes`, have passed. While one of them fails, it fails too,
without planting anything.

A pull request in which no mistake could fail the check passes it within a minute, and `planted-bugs-report` then plants its
mistakes. You need not wait for it.

Some changes make no difference that anyone could see. Say why in a comment on the line, or in the comment lines just above the
line or its statement (inside a query string no comment fits, so put it above the statement):

```python
    if len(rows) > 0:  # harmless: with no rows the loop below does nothing either way
```

The reason is required: without one the mark does not count. A mark above a statement covers every mistake in that statement. The
job summary lists each mistake that a mark left out, with its reason.

- A pull request that changes no lines under `api/app`, or none that give a mistake, is done in a minute. One that only removes
  lines gives none, and neither does one that only changes or deletes tests.
- Otherwise three jobs run the whole backend suite on the unchanged app, to learn which tests run each line, and three plant the
  mistakes, those that can stop the merge first. For each, they try the tests the pull request changes first, and among those and the rest the ones named for the same part of the app.
- They start no mistake after 25 minutes, and run at most 180 seconds of tests against each. What was **not tried** elsewhere,
  and what was **not settled** because slower tests were left out, is listed in the summary and **does not fail** the check.
- A test that fails without any mistake is named in the summary. A mistake that only it could have noticed is not settled.
- A mistake that breaks the app or a query outright is not counted.

To see what a branch would be given, after committing (Python 3.15, nothing else to install):

```bash
python3.15 scripts/plant_bugs.py --changed-since origin/main --list
```
