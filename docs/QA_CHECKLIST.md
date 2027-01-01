# DocketHall QA checklist

**Date:** 2027-01-01
**Reviewed revision:** `876035622` (`main`)
**Based on:** 30 days of commits, the last 250 failed CI runs (2026-12-24 to 2027-01-01), the two weekly planted-bug reports (#707, #828) and the security fixes of late December.

The items are in order of value. Each can be its own pull request. Items 1 and 2 come first: they cover the causes of all 12 failed CI runs on `main` since 2026-12-25.

- No mark: confirmed in the code or the CI logs.
- **[Check]**: a lead or a judgment call. Confirm it before changing anything.
- Ticked: built, and its pull request is merged or ready to merge. What is left to do or to see is noted in italics or under **State**.

| # | Item | Size | Depends on |
| --- | --- | --- | --- |
| 1 | WCAG check before merge | Medium | |
| 2 | Nightly runs on other dates | Medium | |
| 3 | Tokens refused by default | Medium | |
| 4 | Query conditions | Large, in parts | |
| 5 | Planted bugs in the web app | Medium | |
| 6 | Quick rules tests before a push | Small | |
| 7 | Smaller pull requests, and review of risky ones | Small | |
| 8 | Deployment rehearsal for each release | Medium, then repeated | |
| 9 | Flaky tests | Small, in parts | |

---

## 1. Run the WCAG check before merge

**Why:** 10 of the 12 failed runs on `main` failed in "Check every page against WCAG", which `ci.yml` skips on pull requests. After #915, 40 page checks failed at once. The step takes 10 to 12 minutes.

- [x] Move the steps of `playwright-e2e` that build the images, start the site, install Playwright and load the sample data into a composite action, such as `.github/actions/start-site/action.yml`, so that two jobs can use them. Extend `scripts/check_action_pins.py` to read that folder too: today it reads only `.github/workflows`.
- [x] Add a job `wcag` to `.github/workflows/ci.yml` that starts the site and runs `npx playwright test --project wcag --workers 4`. Do not make it wait for another job, or another job for it, so that it runs beside the planted bugs.
- [x] Run it on pull requests that change `web/`, `e2e/`, `api/` or `ci.yml`. Include `api/`, because the pages show what the API and its sample data send. Use a small first job that compares with the base branch. Do not use `paths:` on the workflow: a required check that never starts blocks the merge.
- [x] Add a job `wcag-on-changes` that always reports a result, built like `planted-bugs-in-changes`: `if: ${{ !cancelled() && github.event_name == 'pull_request' }}`. It passes when `wcag` succeeded or was not needed, and fails otherwise. A skipped job counts as passed, so it must check the result itself.
- [x] Keep the full check on `main` and by hand, in `playwright-e2e` and before the other browser tests. `release.yml` and `report-wcag-failure` rely on it.
- [ ] Remove the step "Check that the accessibility tests know every page in the menus" once the full check runs on the same pull requests. *Waits for the next step: until `wcag-on-changes` is required, this one is what stops a merge.*
- [x] Upload the results when the job fails, as `playwright-e2e` does, so that the author sees which page and criterion failed.
- [ ] After a few green pull requests, add `wcag-on-changes` to the required checks: **GitHub → Settings → Rules → Rulesets → Protect main and release branches**.
- [x] Update the text that says pull requests skip the check: `docs/RELEASE_PROCESS.md` ("Making a release"), and the comments in `ci.yml` and `release.yml`. In the ruleset table, also add `planted-bugs-in-changes`, which is already required but not listed.

**Done when:** a test pull request that removes the label of a form field cannot be merged, and one that changes only `docs/` passes without starting the site.

**State:** built in #930. Neither case has been tried on GitHub.

## 2. Run the tests on other dates every night

**Why:** the other two failures on `main` were dates. `test_a_due_date_cannot_be_moved_into_the_past` failed in the evening, when UTC is already on the next day. The renewal notice test failed on New Year's Day. `TEST_DAYS_AHEAD` in `scripts/test-docker.sh` finds the second kind, but no workflow uses it. On `main`, 98 test files hold a fixed date from 2027 on.

- [x] Run it once by hand and list what fails: `TEST_DAYS_AHEAD=35 ./scripts/test-docker.sh`, then `TEST_DAYS_AHEAD=400 ./scripts/test-docker.sh`.
- [x] Fix those tests with `day()` from `tests/support/days.py`. Where the app itself is wrong, fix the app and add a test.
- [x] Let `scripts/test-docker.sh` also take a time of day. `FAKETIME` accepts seconds (`+5400`), so add a variable such as `TEST_SECONDS_AHEAD` beside `TEST_DAYS_AHEAD`, and refuse both at once.
- [x] Pass `TEST_SHARD` into the container in `scripts/test-docker.sh`. It is not passed today, so the script cannot split the tests between jobs.
- [x] Add `.github/workflows/other-dates.yml`, with `schedule` and `workflow_dispatch`, and a matrix of four clocks and three shards:
  - 1, 35 and 400 days ahead
  - 11 p.m. in `America/Chicago` (the default city time zone), worked out as the seconds until then
- [x] Leave out, by name and with the reason, the tests that cannot pass there: `test_purging_unused_files.py` and the interrupted upgrade in `test_shared_rules.py` (they look at the age of files), and the tests that need `git` if the test image still lacks it. *Not needed: the tests of a file's age now set it themselves, and the image for other dates has `git`. Tests that need `gpg` or `pg_dump` skip themselves.*
- [x] On failure, open or update one issue, "Tests fail on another date", with the clock and the names of the tests. Copy the `report-wcag-failure` job of `ci.yml`. *Tried only with a stand-in for GitHub, since it runs only on `main`.*
- [x] **[Check]** Do the same for the web tests: run Vitest with `TZ=UTC` and `TZ=America/Chicago`, and with a later system time set in `web/src/test/setup.js`.
- [x] Describe the workflow under "Writing one" in `tests/README.md`.

**Done when:** all four clocks are green, and a test with a fixed date 20 days from now makes the 35-day run open the issue.

**State:** built in #928; all four clocks are green. The issue has not been opened by a real run.

## 3. Refuse personal access tokens by default

**Why:** tokens (#859) could act as their owner in places that nobody had listed. It took four pull requests to find them: #877, #889, #900 and #907.

Already done: `in_person()` in `api/app/auth/sessions.py`, `tests/platform/test_tokens_are_not_their_owner.py`, and a list (`OPEN_TO_ANY_TOKEN`) for the routes that need only a sign-in. What remains is every other route, where a new one can still forget the question.

- [x] In `tests/platform/route_access.txt`, state for each route what a token may do, as a mark like `+password`:
  - `+no-token`: refused to every token
  - `+token`: a token with the permission may use it, and gets nothing more because of who owns it
- [x] Read the marks in `tests/platform/test_route_access.py` (`MARKS`), and fail for a route that has neither. The message should say how to choose.
- [x] Ask every `+no-token` route with a token that has all permissions, and expect 401 or 403.
- [x] Ask every route marked "everyone" both with a token and without signing in, and expect the same answer. This is how the agenda comment got through (#900).
- [x] **[Check]** Look at each place that compares a record's owner with the user but does not call `in_person()`. Decide whether a permission of the token covers it, then add a test or the call:
  - `modules/agendas/council_submissions.py` (2) and `modules/agendas/submission_documents.py` (3)
  - `modules/complaints/messages.py` (2)
  - `modules/permits/access.py` (1)
- [x] Add a check in `tests/rules/` that refuses a new comparison with `user["id"]`, `user["username"]` or `user["email"]` outside a list of named functions. Each name in the list needs a reason.
- [x] Add the rule to `docs/decisions/0004-one-owner-per-rule.md` if it is not there, and a line on tokens to `.github/pull_request_template.md`.

**Done when:** a new route without a mark fails a test, and so does removing any one `in_person()` call.

**State:** done in #944, which also fixed two places where a token could act as its owner.

## 4. Test that a query reaches only its own record

**Why:** about a third of the planted bugs that got past were a condition dropped from a query: 56 of 170 in #707 and 35 of 112 in #828. In real use, that is a change to somebody else's record.

- [x] List the conditions in the files that came up most, at their present paths: *The SQL of five of these files has moved to `*queries.py`, so those were planted.*

  ```bash
  for f in modules/permits/fees/routes.py modules/permits/fees/totals.py modules/permits/fees/ledger.py \
           modules/permits/loading.py limits/rate_limit.py payments/bills.py payments/refunds.py \
           payments/bill_checkout.py modules/agendas/item_documents.py; do
    ./scripts/test-docker.sh plant-bugs --file "api/app/$f" --list | grep "dropped the condition"
  done
  ```

- [x] Plant them, one file at a time, to see which still get past: `./scripts/test-docker.sh plant-bugs --file api/app/<file> --minutes 20`. Many were fixed after the reports.
- [x] For each that gets past, add a test with **two** similar records: act on the second, then check that it changed and the first did not. Follow `tests/features/permits/test_changes_reach_only_one_permit.py`. Agendas and the City Code have `test_changes_reach_only_what_was_named.py`.
- [x] Add the same kind of file for payments, complaints, records and reservations.
- [x] For a condition on a state or a date (`payment_status = 'unpaid'`), use one record on each side of it instead.
- [x] Where a condition makes no difference, mark the statement `# harmless: <reason>`.
- [x] Make a dropped identity condition (`id = %s`, `<name>_id = %s`, `token_hash = %s`) stop a merge in **every** area, not only those in `BLOCKING_AREAS`. In `scripts/plant_bugs.py`, let `blocks()` look at the bug as well as its path. Add cases to `tests/platform/test_planting_bugs.py`, and update "On every pull request" in `tests/README.md`.
- [ ] Test or mark `load_agenda` in `agendas/helpers.py`: without `i.agenda_id = %s` it reads the files of every meeting, though it shows only its own.
- [ ] Plant the query files not covered yet, sign-in first: `auth/user_queries`, `auth/session_queries`, `agendas/meeting_queries`, `agendas/speaker_queries`, `agendas/comment_queries`, `permits/documents/queries`, `permits/review/queries`, the gallery, the blog and forms.

**Done when:** no dropped identity condition gets past in the files above, and a pull request that adds such a query without a test fails `planted-bugs-in-changes`.

**State:** built in #940; one condition is left (`load_agenda`). The second half is shown by unit tests, not by a trial pull request.

## 5. Plant bugs in the web app

**Why:** the weekly run covers only `api/app`. In the trial for #900, 52 of 156 small mistakes on screens went unnoticed, though most of those changed only a button's wording. The coverage floors are 78.5% for statements and 71% for branches, against 95% for the backend.

- [x] **[Check]** Try Stryker with its Vitest runner on one folder. Confirm that it works with Vitest 5, the React compiler preset and the plugins in `web/vitest.config.js`. If it does not, write a small script on the pattern of `scripts/plant_bugs.py`.
- [x] Start with what handles money, sign-in and permits: `web/src/core/billing`, `web/src/modules/permits`, and the sign-in and payment screens in `web/src/public`.
- [x] Leave out mistakes in text and class names, which were most of the noise.
- [x] Add a weekly workflow that opens one issue, like `planted-bugs.yml`. Take a part of the files each week, and stop after 30 minutes. It only reports.
- [ ] Work through the first report. Add tests for wrong amounts, for buttons shown to the wrong person, for missing questions before something that cannot be undone, and for errors that are not shown. *Done for money (12% get past) and sign-in (13% of the first week's files). Permits are at 34%: most are in `RouteMap.tsx`, `FieldPhotos.tsx`, `ParcelTileMap.tsx`, `useLoadApplication.ts` and `useFieldPhotoQueue.ts`. The sign-in and permit files of the other three weeks are not measured.*
- [x] Raise the thresholds in `web/vitest.config.js` to just under the new numbers after each round.
- [ ] After four weeks, decide whether to check the changed lines of pull requests too.

**Done when:** the weekly issue appears on its own, and under 15% of the mistakes in the first folders get past.

**State:** built in #935, #943 and #950. The issue has not appeared yet.

## 6. Run the quick rules tests before a push

**Why:** in about 24 of 137 failed backend runs, only tests in `tests/rules` failed. Each cost a full CI run. Six of these files hold 130 tests and took 17 seconds in Docker on a Mac. The whole folder did not finish in 100 seconds there, so do not run all of it.

- [x] Add `.githooks/pre-push`, which runs:

  ```bash
  pytest -q -n 4 -m "not db" tests/rules/test_import_boundaries.py tests/rules/test_routes.py tests/rules/test_answers.py \
    tests/rules/test_table_owners.py tests/rules/test_pdf_renderer.py tests/rules/test_help_guides.py
  ```

- [x] Choose the Python as `.githooks/pre-commit` does: `.venv`, then a new enough `python3`, then the `dockethall-api-test` image. Without any of them, say that CI will run the tests, and let the push go on.
- [x] Run it only when the push changes `api/`, `web/` or `tests/`.
- [x] Make the file executable, and add it to the `chmod` line of `scripts/install-hooks.sh`.
- [x] Update `AGENTS.md` and `CONTRIBUTING.md`, which say that the hooks run no tests.
- [x] **[Check]** 17 failed runs stopped at the type check, which the pre-commit hook should catch. Find out whether those commits came from a machine without the hook or without `mypy`. The hook only prints a line when `mypy` is missing. *They came from 10 mistakes. All but one are from before the hook could fall back to Docker. A computer where `./scripts/install-hooks.sh` was never run has no hooks at all.*

**Done when:** a push that adds a route without listing it is refused in under 30 seconds.

**State:** done in #932, but slower: refused in 42 seconds, and a clean push took 75, on a busy Mac.

## 7. Keep pull requests small, and review the risky ones

**Why:** 31 of the last 100 pull requests changed over 1,000 lines, and #915 changed about 114,000. Merging requires no approval. Reviews keep finding real faults: see #889, #907 and #918.

- [x] Add a CI step that counts the changed lines and writes a warning above 1,000. Leave out generated files: `web/openapi.json`, lock files, `api/requirements*.txt`, `tests/releases/`, and the saved results in `e2e/a11y/`. It should not fail.
- [x] Add to `CONTRIBUTING.md`: move code in one pull request and change what it does in another, and split a refactor by package.
- [x] Write down which changes need an independent review: `api/app/auth`, `api/app/sign_in`, `api/app/payments`, `api/app/tenancy`, `api/app/storage`, file uploads, and anything new that lets somebody in, such as a kind of token.
- [x] Say what counts as independent: another person, or a new AI session that did not write the change and sees only the diff (`/code-review` or `/security-review`).
- [x] Add a line for it to `.github/pull_request_template.md`: who or what reviewed it, and what was found.
- [ ] **[Check]** Require an approval in the ruleset only once there is a second maintainer. Nobody can approve their own pull request, and the bypass list is empty, so it would block every merge today.
- [ ] For each fault that a review finds, add a test or a rule for the whole kind, not only for the one place. *Goes on with every review.*

**Done when:** the warning shows on a large pull request, and the next three changes to the areas above name their review.

**State:** built in #933. Not seen yet on a large pull request.

## 8. Rehearse the deployment for each release

**Why:** the rehearsal for #898 found that a failed upgrade left the site down, that restoring by the guide broke two-factor sign-in and access to files, and that a second backup in a day deleted the first. The automated tests had missed all three.

- [x] Write `docs/DEPLOYMENT_REHEARSAL.md` with the steps below, each with its command and what to expect. Use throwaway servers and made-up data only.
  - [x] Install the previous release (for the first rehearsal, an earlier commit of `main`: no release is listed yet) on a new server with `scripts/install-vps.sh`. Add a city, some files, and an account with two-factor sign-in.
  - [x] Upgrade it to the new release. Sign in, open a file, take a test payment.
  - [x] Upgrade to a release that cannot start. The previous version must come back, API and web together, and the message must say so.
  - [x] Make two backups in one day with `scripts/backup-all.sh`. Both must remain.
  - [x] Restore onto a second, empty server with `scripts/restore-server.sh`. Compare the number of rows and files, sign in with two factors, and open a file.
  - [x] Try to restore a damaged backup. It must be refused, and the running site must not change.
  - [x] Stop the database. `scripts/health-check.sh` must report it and call the outside monitor. *Corrected: the script stops calling the outside monitor, and sends a message to `ALERT_WEBHOOK_URL` at the second failure.*
- [x] Include what #898 did not test: a Let's Encrypt certificate, sending real email, the published images, and an Intel/AMD server.
- [x] Add a step to "Making a release" in `docs/RELEASE_PROCESS.md`, before the tag: do the rehearsal, and record the date, the commit, the result and any issues opened.
- [x] Automate what needs no real server: a weekly or manual workflow that installs the last release's images (until there is one, those of an earlier commit), upgrades to `main`, makes a backup, restores it into an empty stack and compares the two.

**Done when:** one release has a recorded rehearsal with every step passed, and the workflow has passed once on `main`.

**State:** the guide and workflow are in #929. They found that `deploy.sh` could stop a first install, which is fixed (`e4d763f2c`). No rehearsal on real servers yet.

## 9. Flaky tests

### Database pool: "the pool is not open yet"

Three runs failed this way. The cause: a test used the database without asking for a fixture that starts the app, so it passed only when another test in the same process had started it first. Both tests are fixed: `test_who_can_check_files.py` (`b1e2059c3`) and `test_forms.py` (#887). Nothing stops the next one.

- [x] In `_isolated_database` in `tests/conftest.py`, refuse the use of the pool by a test whose `fixturenames` lack `api_app`. Replace `_raw_pool.connection` for that test with a function that fails with "Ask for `api_client`: this test uses the database". `tests/support/connections.py` already wraps that function, so put the two together.
- [x] Run the full suite once, and add the fixture to each test it names. Leave out tests that replace the pool on purpose, such as `tests/platform/test_database_login.py`.

**Done when:** a test that calls `sql()` without a fixture fails every time, in any order.

**State:** done in #931.

### Web tests that look at the focus or a dialog too soon

These failed once or more on branches that had not changed what they test. Several already wait now.

- [x] **[Check]** `RequestAccessibleVersionButton.test.jsx`, "keeps the request number on the page after the dialog is closed": it expects the dialog to be gone right after the click. Use `await waitFor(...)`. *The lead did not hold: 900 repeats passed, so the test is unchanged.*
- [x] **[Check]** `PdfAccessibilityPage.test.jsx`, "replaces a published version only after confirming": it failed on 2026-12-31 because a call had not been made yet. Wait for the call.
- [x] Look through the other `toHaveFocus()` lines: 130 in all, of which 79 have `waitFor` on the same line. Wait wherever the focus moves after a request, a dialog or a timer.
- [x] Add an ESLint rule in `web/eslint-rules` that asks for `await waitFor` around `toHaveFocus()` after an `await` or a click, with an exception for a focus that moves at once.
- [x] Repeat each changed file 20 times while the machine is busy, to confirm the fix.

### Browser test: "staff enter the office address and phone, and the city keeps them"

It is in `e2e/specs/20-publishing-tasks.spec.js`. It failed and then passed on a retry in two of the runs looked at.

- [x] **[Check]** Find the cause from the trace of a failed run. The likely one: the test types before the saved values have loaded, and they then replace what it typed. No other test of the `tasks` project opens this page, so a clash between tests is less likely. *Confirmed. The page itself was fixed in #915, and a unit test now covers it.*
- [x] If that is the cause, wait for the saved values before typing. A real clerk could lose words the same way, so fix the page too: keep what was typed, or do not show the fields until the values are there.

### Notice flaky tests sooner

- [x] `e2e/playwright.config.js` tries a failed test once more in CI, so a flaky one stays green. Add the JSON reporter, and list the tests that needed a second try in the summary of the job.
- [ ] Open an issue for a test that needed a second try twice in a week. Do not raise the number of retries.

**Done when:** two weeks pass on `main` without a failure that goes away when the same commit is run again.

**State:** the fixes are in #934, #937, #946, #949 and #950. The two weeks start when they are merged.

---

## Measure again

On 2027-02-01, compare with these numbers:

| Measure | 2027-01-01 | Goal |
| --- | --- | --- |
| Finished CI runs on `main` that failed | 12 of 44 | under 1 in 20 |
| Planted bugs that got past in the weekly run | 112 of 1,127 (10%) | under 5% |
| Of those, conditions dropped from a query | 35 | under 10 |
| Failed backend runs with only rules tests failing | about 24 of 137 | under 1 in 20 |
| Pull requests over 1,000 lines | 31 of 100 | under 10 |
| Branch coverage floor of the web app | 71% | 80% |
