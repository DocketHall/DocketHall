# Engineering review

**Date:** 2026-12-30
**Base:** PR 908 (`43335cad`). The review itself read an older checkout, so every finding was checked again on this base first. What PR 908 or the pull requests under it had already fixed is marked so.

A box is ticked only when the change is in the code and its checks have passed. Where the work differs from the recommendation, the item says how and why.

## 1. How changes are integrated

- [x] Clear out branches and worktrees that are not part of PR 908.
- [x] Make the pre-commit hook fast: static checks only, with the tests left to CI. Make the docs say the same.
- [x] Do not cancel CI runs on `main`.
- [x] Do not run the backend suite a second time in the release workflow.

## 2. Money, dates and bills

- [x] Store dates as dates. *Done in PR 908.*
- [x] Store every amount the app charges as whole cents: permit fees, reservations, programs, facilities and utilities.
- [x] No `float` in the calculation of an amount of money.
- [x] Give each type of bill its own table for what only it has: disputes for citations, mailing and statement details for utilities.
- [x] Join bills to utility accounts by a foreign key instead of by the text of the account number.
- [x] Add the missing foreign keys: a permit's parcel, and the fee that a payment pays.

## 3. Connections, tenants and the audit log

- [x] Stop setting and resetting the search path around every piece of work.
- [x] Look up the city, the module switches and the feature switches once for each request.
- [x] Fail when code runs without a city on a server with several, instead of using the first city.
- [x] Write an audit entry in the transaction of the change it describes, and let a failure stop the change.
- [x] Never take a second connection to build a link in an email, and make the test guard see `raw_connection`.
- [x] Give the tables shared by all cities numbered migrations.

## 4. API contract

- [x] Every JSON endpoint declares what it answers.
- [x] Generate the web app's API types from the API (`@hey-api/openapi-ts`), and fail CI when they are out of date.
- [x] An answer without a type is `unknown`, not `any`.
- [x] Check the types of the tests' stand-in answers.
- [x] Turn on the lint rules that use types.

## 5. Web app

- [x] Load and save through one query library (TanStack Query), with caching, no duplicate requests and no late answers.
- [x] One router (React Router) for the public site and the workspace, with the address as the only copy of where the person is.
- [x] Split the hooks that hand back dozens of unrelated values.
- [x] Contain an error in one page, so that the rest of the workspace stays.
- [x] Track unsaved changes from form state (React Hook Form), not by reading the page.
- [x] Dialogs, pop-ups, menus and autocomplete from an accessible library (React Aria). Tabs stay on `TabList`: it is one small, tested component, and the library's would add 23 kB to every page with tabs.
- [x] Remove the unused translations. *Done in PR 908.*
- [x] Limit the size of what the browser downloads, checked in CI.

## 6. Structure of the features

- [x] No SQL in route functions.
- [x] Rules raise errors of their own, and one place turns them into HTTP answers.
- [x] Permits: a summary for lists, a check for access and the full record, instead of the full record for everything.
- [x] Permits: one function changes a status, with a table of which changes are allowed.
- [x] Permits: packages for its parts instead of 91 files in one folder.
- [x] Fold Licensing into Permits.
- [x] Remove module fields that nothing uses. *None are left on this base: every field is set or read.*
- [x] Group the 120 files at the top of `api/app/` into packages.
- [x] Shared code reads module rules from the modules: rate limits, body limits and types of bill.

## 7. Rule tests, tooling and libraries

- [x] Import layers and loops: import-linter.
- [x] File size: remove the cap. Function length and complexity stay with Ruff and ESLint.
- [x] Remove rule tests that only repeat the text of a script or a setting.
- [x] Replace the tripwires in `security_guard.py` with tests of behavior.
- [x] Planted bugs: fail when a mistake in blocking code was not tried.
- [x] Move the accessibility evidence tools out of `scripts/`.
- [x] Check Microsoft's sign-in tokens with PyJWT.
- [x] Call Stripe, and check its webhook signatures, with Stripe's own library.
- [x] Decide whether a library can take over the background jobs and the planted bugs, with one database schema for each city. *Neither: [why](decisions/0005-libraries.md).*
- [ ] Measure branch coverage as well as line coverage.

## 8. Operations

- [x] Rename `civicdesk`. *Done under PR 908.*
- [x] Correct the sentences that the rename turned into nonsense.
- [x] A script that restores a server backup, with tests. *Done under PR 908 (`scripts/restore-server.sh`).*
- [x] Tell somebody when a nightly backup or health check fails.
- [x] Try a failed daily job again the same day, and never run one twice on one date.
- [x] A city whose upgrade fails does not stop the others.
- [x] Do not run database calls on the event loop.
- [x] Say so when stored secrets can no longer be read, and warn when they depend on the session secret.
- [x] Delete expired sessions daily, not only at a start.
- [x] Answer 503, not 500, when no database connection is free.
