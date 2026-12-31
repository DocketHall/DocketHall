# DocketHall engineering checklist

**Date:** 2026-12-22
**Reviewed revision:** `b4192d2d` (`main`)
**Scope:** engineering quality of the API, web app, tests, CI, scripts and docs. It is not a line-by-line bug review.

Work from top to bottom. Phases 1 and 2 are small and make the later ones safer. Refactors (phases 4 to 6) should not change behavior: keep each to its own pull request, separate from fixes.

Backend paths are relative to `api/app/` and frontend paths to `web/src/` unless they start with another top-level folder. Line numbers are from the reviewed revision.

**How sure each item is**

- No mark: confirmed in the code, by a measurement, or by running the function.
- **[Check]**: a lead or a judgment call. Confirm it before changing anything.

## Where things stand

Measured again on 2026-12-30.

| Measure | Now | Goal |
| --- | --- | --- |
| Backend functions over 100 lines | 9 (89 at the start) | 0 new. Split the ones that make many decisions about money, permissions or public records; leave long but simple ones |
| Longest backend function | 149 lines (741 at the start) | under 150 |
| Frontend functions over 500 lines (mostly page components) | 0 (39 at the start); ESLint refuses more than 200 lines | 0 |
| Frontend production files over 500 lines | 2 of 1,218 (46 of 213 at the start) | under 15 |
| Star imports in the backend | 0 (55 at the start) | 0 |
| App imports inside functions | 4 (527 at the start) | only where a comment gives the reason |
| Largest import cycle, counting those | none (14 modules at the start) | none |
| `ALTER TABLE` mentions outside the migration system | 0 (250 in 19 files at the start) | 0 |
| Inline `style={{` | 73 (4,260 at the start) | no new ones (`tests/rules/test_page_styles.py`) |
| Files in the frontend type check | all of `web/src` but its tests (5 files at the start) | all of `core/`, then the rest |
| Backend CI job | split between three jobs (about 12 minutes in one process at the start) | under 5 minutes |

**Already good; keep it that way:** the module registry, tenant isolation, hash-locked dependencies, pinned CI actions, image scanning, accessibility checks in CI, lazy-loaded pages, and a large suite that runs in random order. The commit before this one passed 3,307 backend, 1,145 frontend and 44 browser tests.

---

## Phase 1: Fix what is wrong today

- [x] **Read program fees one way.** Registration (`calendar_programs.py:111`) and checkout (`payments/schema.py:183`) use different parsers. "Free for 12 and under" is $12.00 at registration and $0 at checkout, so the resident is told to pay and then refused. ".50" is read as $50.00 at registration.
  - Done when: one shared parser is used, staff cannot save a fee it does not understand, and a test covers both cases through registration and checkout.
- [x] **Use the city's date, not the server's.** There are 21 uses of `date.today()` in 13 files, although `civic_time.city_today()` exists. No time zone is set in the API image or stack file, so the date can change during the city's evening. Start with the permit decision deadline (`permits/helpers.py:575`), compliance due dates (`permits/compliance.py:66`), dates printed on documents (`permits/documents.py`, `permits/fees_and_renewals.py`), and year-based case numbers (`complaints/helpers.py:644`).
  - Done when: `date.today()` is refused by a lint rule and a test runs one deadline at 11 p.m. city time.
- [x] **Repair the pre-commit hook.** `.githooks/pre-commit` runs six test files that no longer exist, so it fails for anyone who installs it.
  - Done when: it runs only fast checks (lint, types, `pytest -m "not db"`) and leaves the full suites to CI.
- [x] **Stop dropping email and webhooks.** Email, subscription mail and webhooks wait in memory. When 64 are pending, new ones are dropped with only a log line, and anything waiting is lost if the process is killed (`integrations.py:55`, `subscriptions.py:49`, `webhooks.py:294`).
  - Done when: messages are saved to a database table in the same transaction as the change that caused them, then sent with retries, and staff can see failures.
- [x] **Make slugs consistent.** Seven functions make web addresses from titles. Forms and pages keep accents ("café-hours") while the rest drop them ("caf-hours"), and forms and pages can end in a hyphen.
  - Done when: one function turns "Café" into "cafe" everywhere, and existing addresses still work.

## Phase 2: Stop it getting worse

Do this before the large refactors, so that finished work stays finished.

- [x] Turn on Ruff's complexity and function-length rules (`C901`, `PLR0912`, `PLR0915`), with today's offenders listed as exceptions. Remove names from the list; never add any.
- [x] Turn on Ruff's `UP`, `SIM`, `ARG` and `B904` rules. Many of the fixes are automatic.
- [x] Add a check that fails on new import cycles and on one feature importing another feature's private (`_name`) functions.
- [x] Add ESLint `max-lines-per-function` and `complexity` limits the same way. The limits are 200 lines and 20; today's offenders are counted per file in `web/eslint-suppressions.json`. After fixing one, run `npx eslint src --prune-suppressions` in `web/`.
- [x] Extend the frontend type check from five files to all of `core/`. `web/scripts/typecheck.mjs` lists the checked folders and ignores errors in other files that `core/` imports.
- [x] Extend the type check folder by folder. All of `web/src` but its tests is now TypeScript, checked with `strict` on.
- [x] Measure test coverage in CI for both sides. Report it first, then stop it from falling.
- [x] Add a Python type checker, starting with `payments/`, `auth.py`, `db.py` and `tenancy.py`. 1,265 of 1,989 functions already state a return type.
- [x] Run ShellCheck on `scripts/*.sh` in CI. They install, upgrade and back up live cities, and nothing lints them now.
- [x] Run the backend tests in parallel in CI, with a separate database for each worker.
- [x] Let the browser tests start without waiting for the backend tests, or split them, to shorten the 19-minute run.

## Phase 3: Remove dead and duplicate code

### Dead code

- [ ] Delete code that nothing uses:
  - [x] `_render_note_pdf` (`agenda_pdf/doc_renderers.py:501`)
  - [x] `verify_totp_code` (`auth.py:494`)
  - [x] `_resolve_public_ip` (`codification/url_discovery.py:45`)
  - [x] `COUNCIL_ACCESS_ROLES` (`agendas/schema.py:40`)
  - [x] `POST_COMMENT_OVERRIDES` and `RSS_POLICIES` (`blog_utils.py:25`)
  - [x] `RESERVATION_STATUSES` (`calendar_mod.py:51`)
  - [x] `ASSET_STATUSES` and `ASSET_CONDITIONS` (`complaints/assets.py:32`). First check whether they were meant to validate input.
  - [x] `_SAFE_INLINE_TYPES` (`complaints/schema.py:29`). First check that the download it was written for is still restricted.
  - [x] `isStaffRole` (`core/api.js:27`)
- [x] Remove code used only by tests, and test the real path instead: `_verify_pending_action`, `get_google_cloud_api_key`, `post_commit_delete`.
- [x] Decide on each endpoint the web app does not call: add a screen, document it as a supported API, or remove it. **[Check]** Decided 2026-12-22: routes the web app never called are removed unless a user should be able to do that thing; the kept ones below still need a screen.
  - [x] Billing `automation-settings`, read and update (`payments/bills.py:1122`) Kept: they drive the daily late-fee job. Set on the Automatic Late Fees page.
  - [x] Bill `transactions` (`payments/bills.py:1280`) Kept: the payment history of a bill. Needs a place on the Billing ledger.
  - [x] Utility `generate-bill` and `calculate` (`utilities.py:740`) Kept: billing one account without building a CSV file. Needs a screen.
  - [x] PDF `verapdf` upload (`pdf/check.py`) Kept: the only full PDF/UA check of an uploaded file. Needs a button on PDF Accessibility.
- [x] Remove unused function arguments that Ruff's `ARG001` reports (11), except those a framework requires.
  - [x] `_render_note_pdf` (`agenda_pdf/doc_renderers.py:501`)
  - [x] `verify_totp_code` (`auth.py:494`)
  - [x] `_resolve_public_ip` (`codification/url_discovery.py:45`)
  - [x] `COUNCIL_ACCESS_ROLES` (`agendas/schema.py:40`)
  - [x] `POST_COMMENT_OVERRIDES` and `RSS_POLICIES` (`blog_utils.py:25`)
  - [x] `RESERVATION_STATUSES` (`calendar_mod.py:51`)
  - [x] `ASSET_STATUSES` and `ASSET_CONDITIONS` (`complaints/assets.py:32`). First check whether they were meant to validate input.
  - [x] `_SAFE_INLINE_TYPES` (`complaints/schema.py:29`). First check that the download it was written for is still restricted.
  - [x] `isStaffRole` (`core/api.js:27`)
  - [x] Billing `automation-settings`, read and update (`payments/bills.py:1122`)
  - [x] Bill `transactions` (`payments/bills.py:1280`)
  - [x] Utility `generate-bill` and `calculate` (`utilities.py:740`)
  - [x] PDF `verapdf` upload (`pdf/check.py`)
- [x] Stop exporting frontend functions used only in their own file, unless a test needs them.

### Duplicates

- [ ] Money: one parser and one formatter for each side. There are three backend parsers now.
- [x] Dates: one `parse_optional_date` (five copies), one `parse_optional_timestamp` (two) and one `add_months` (two).
- [x] Email checks: one shared validator that raises the standard error, in place of the wrappers in `users.py`, `utilities.py`, `directory.py`, `payments/bills.py` and `permits/models.py`.
- [x] Coordinates: `_check_finite_coord` is written three times in `complaints/`.
- [x] Sign-in check: `my_account.py:35` repeats `auth.require_authenticated`.
- [x] PDF helpers: the restricted URL fetcher and the page-list formatter each have two copies. The fetcher is a security control, so keep exactly one.
- [x] Frontend: one `LoadError` (three versions), `changedFields` (three, with different comparisons), `fetchAllPages`, `sameSiteImageSrc`, `StatusBadge` and `hasPayableFee` (two each).
- [x] Public pages: replace raw `fetch(` calls with one public request helper. `api.js`, `publicJson.js` and `publicFetch.js` already overlap.
- [x] Combine the shared parts of `web/nginx.conf` and `web/nginx.demo.conf`, so a security header cannot be added to only one. Done: they include `nginx_http_common.conf` and `nginx_server_common.conf`. The two `security_headers*.conf` files stay separate, because the demo allows analytics.

## Phase 4: Backend structure

### Boundaries

- [x] Replace every star import with explicit names, one package at a time: `agendas`, `permits`, `complaints`, `ai_assistant`, `blog`, `codification_parser`. Then turn Ruff's `F403` and `F405` back on and delete the custom test that covers the gap (`tests/rules/test_frontend.py:227`).
- [x] Break the core import cycle. `db`, `crypto`, `civic_time`, `tenancy` and `audit` should not import features. Today they form a loop with `auth`, `payments.schema`, `permits.helpers`, `integrations` and others.
- [x] Put every package in a layer and refuse imports that go up or form a loop between packages ([layers](ARCHITECTURE.md#layers)).
- [x] Break the smaller loops: `payments` with `utilities`, the PDF modules, `permits.compliance` with `permits.reports`, and the two AI packages.
- [x] Move imports out of functions once the loops are gone. Keep any that delay a slow library, with a comment. A few others stay because at the top they loop through a package's `__init__` (`agendas` with `pdf.companions`, `payments.stripe_routes` with `permits.status_changes`); each says so.
- [x] Give each feature a small public interface. Private functions are now imported across modules 422 times. Rename the shared ones without the underscore.
- [ ] Separate three layers in new and refactored code: routes (request and permission), services (rules and transactions), queries (SQL). Start with permits and payments. `modules/spots/` is done and can serve as the example. The SQL is out of the routes in `payments/` and `users.py`; permits is next. `tests/rules/routes_with_sql.txt` lists what is left, and may only get shorter.
- [x] Have AI tools call the same services as the screens. No `*_tools.py` file runs its own `INSERT`, `UPDATE` or `DELETE`; each calls the query or service function the screen calls, and refuses what the screen's request model refuses. Where the two still follow different rules (numbering, defaults, notifications), both were kept.
- [x] Remove the lookups that appear to exist only so tests can replace functions: `_pkg_fn` (`ai_assistant/routes.py:108`) and the Stripe wrappers (`payments/stripe_routes.py:46`). Pass the client in, or patch it where it is used.

### One folder for each module

Move each feature a city can turn off into `api/app/modules/<name>/`, as `modules/spots/` and `modules/gallery/` are. The goal is that deleting the folder leaves an app that still starts. `test_module_folders_stand_alone` then keeps it so. Do them in this order, one pull request each:

- [x] Photo Gallery. Nothing imported it.
- [x] Utilities. `payments/` stays shared. It changed account balances itself; now it asks the module through `BillKind.accounts`.
- [x] Give each module its own assistant tools. `AssistantTool` also holds what `ai_assistant/proposals.py` listed for each tool by name.
- [x] Give each module its own jobs: `jobs.daily`, `jobs.minute` and `jobs.queue`. `background.py` imports no module.
- [x] Website & Communications: blog, notices, directory, forms and pages, each a package in `modules/communications/`. `subscriptions.py` stays shared, because every module can add alert topics.
- [x] Calendar, and Reservations & Rentals, a folder each. The calendar asks for what is booked through the `PublicBookings` offer. The rentals and Pick-a-Spot still use the calendar's permission, `calendar.manage`, and its choice of who is emailed.
- [x] Let one module offer something another may use, and carry on without it: `offers.py` and `registry.find_offer`. Done for agendas adopting into the City Code and archiving to records, permits adding to the agenda backlog, spots issuing permits, complaints citing the City Code and having Citations bill a fine, permits showing code cases, the calendar showing meetings and bookings, records using the department names in the directory, and licensing using the contractors and programs that permits keep.
- [x] Permits, with Licensing. `payments/`, `stripe_api.py` and `sign_in/` ask the module (`billing.fee_lines`, `billing.payment_page`, `account.email_verified`). Permits keep the contractors and compliance programs with their routes, because a permit is checked against its contractor's license. Licensing has the menus, permissions, switches and assistant tools, and uses the records through the `LicensingRecords` offer, so its screens need Permits.
- [x] City Code. Agendas adopt into it, and complaints cite it, through offers.
- [x] Complaints. They cite the City Code and have Citations bill a fine through offers.
- [x] Agendas, with the PDFs of packets and minutes (`agenda_pdf/`), and the rest of Public Records. The assistant archives an agenda item through the `RecordsArchive` offer, and saves the usual meeting time and place through `MeetingDefaults`.
- [x] Citations, with contests. `payments/` keeps every bill, and asks the module about its type through `Billing.bill_kinds`.

On the web, each module's public pages are in `web/src/modules/<name>/`, and ESLint keeps other code from importing them. Two pairs still share pages: Licensing uses those of Permits, and Reservations those of Calendar. The City Code reader was an HTML entry point of its own; since 2026-12-28 it is a page of the public site like the others.

A module that is off still has its tables, so that every city's database has the same shape, and the server still loads its code, because another city on the same server may use it.

### Before the first city, and after

Site settings and the starting schema get much harder to change once there is live data, so do those two first. Splitting the app into separate services, or adding an ORM, would add work without fixing any of these.

- [x] Move the site settings out of `agenda_preferences` into a table of their own. Time, backups and settings all read a table that the agendas feature creates.
- [x] Finish the move to migrations. Every city is made from one description of each feature's tables, and then the same migrations as an existing city. The old startup SQL, the first 14 migrations and the repairs at each start are gone. Default rows are added once. A database or backup from before is refused, and left as it is.
- [x] Store dates as dates. The 15 columns that held a date as text are DATE columns, changed by `TextToDates` migrations (`api/app/text_to_dates.py`). `scripts/deploy.sh` names text that is no date before anything changes, and an older backup still restores.
- [x] Keep rules out of route files. A route file gives away only its router, which `tests/rules/test_import_boundaries.py` checks. What the assistant and a screen both do is in a module that both call.
- [x] Break up `ai_assistant/routes.py` (about 1,000 lines): settings, the conversation, confirmations and permit reviews, which belong to Permits. The permit reviews table is no longer made while answering a request.
- [ ] Share the assistant's reads with the screens. In the modules this is done: every `list_*`, `search_*` and `get_*` tool uses a query its feature owns, so one place decides what is hidden or private. Two parts are left. Some tools that change data still look up a record with SQL of their own first, such as `create_code_section`, `push_permit_to_agenda` and `create_facility_reservation`. So do the assistant's shared tools in `ai_assistant/`: `list_users`, `list_audit_log` and the bill lookups.
- [ ] Keep the assistant's answers its own: short results, few rows, and text from residents marked as untrusted. The tool handlers are this thin layer over the shared queries. Do not give the assistant a separate API.
- [ ] Let modules describe their own bills. Payments maps bill types to modules, and the assistant holds the permission for each type. A module could supply both, as Utilities does for account balances.
- [x] Sort `web/src/core/` (about 19,000 lines, and 8,000 of tests). `core/` keeps what several modules use or the app needs to start, whole admin screens go to `web/src/admin/`, and feature code goes to its module. A lint rule keeps `core/` from importing `admin/`.
- [x] Give `CivicModule` fewer, grouped fields. It had 61; it has 30, six of them groups: `public`, `account`, `alerts`, `billing`, `files` and `jobs`. Pairs that had to agree are one value, such as a list on My Account with its totals. Menus, switches and permissions have types, and the server does not start when modules contradict themselves or each other (`module_checks.py`). A new field needs two users, or must be the only way to keep shared code from naming a module.
- [ ] Finish that work:
  - [x] Move branches that began before it to the new fields. A resident's spot reservations are on My Account through `account.items`.
  - [ ] Decide whether to keep `public.page`. Only the made-up module in the tests uses it. Look again when a second module is made for one city.
  - [x] Check at startup that a module's assistant tools have other names than the shared ones, which `module_checks.py` cannot see. `startup.py` asks `ai_assistant/catalog.py`.
- [ ] Rehearse on a real server before a pilot city: install, upgrade, recover from a failed upgrade, and restore onto a new machine, with each step timed. Then upgrade and restore every release candidate automatically, and run `scripts/load-test` on a schedule with limits.
- [x] Keep the [two-year upgrade promise](RELEASE_PROCESS.md#how-old-a-version-can-be-upgraded), starting with the first release a real city runs:
  - [x] In CI, upgrade a saved database from every supported release, and restore a backup from it, on every pull request. Both are saved, with sample data in every module, when a release is made. Until the first one, CI saves the present version and upgrades that.
  - [x] Refuse a database or backup that is too old, and name the release to install first.
  - [x] Let the server's updater install that release first.
- [ ] Give the few tables shared by all cities on a server (`platform_tenants`, rate limits, revoked platform tokens) numbered migrations too. They are made with `CREATE TABLE IF NOT EXISTS`, so a later change would not reach an existing server.
- [x] Shrink the lists of known exceptions: `tests/rules/import_cycles.txt`, `tests/rules/private_imports.txt` and the complexity exemptions. All are empty.
- [ ] Clean up old branches and worktrees (more than 60 on 2026-12-23), after checking each for work that is not merged.

### Functions to split

- [x] `execute_search_records_tool` (741 lines, 19 tools in one chain): one function per tool and a lookup table. Do the same for `execute_ops_permits_tool` (458), `execute_agendas_cms_tool` (401), `execute_admin_ext_tool` (328) and `execute_civic_ext_tool` (294).
- [x] `list_pending_notifications` (619): one function for each of its 12 numbered sections, owned by the feature it reports on.
- [x] `global_public_search` (267): one search function per feature.
- [x] `get_my_account_summary` (256): one section per feature.
- [x] `_hydrate_permits` (248) and `update_permit` (205).
- [x] `create_checkout_session` (225) and `_mark_item_paid` (184): one handler per kind of payment.
- [x] `_build_backup_zip` (228) and `_restore_archive_sync` (197).
- [x] `import_utility_csv` (231): separate reading, checking and saving.
- [x] `inspect_pdf` (254), `audit_stored_pdfs` (237), `_detect_multi_section_book` (259) and `extract_pdf_document` (230). Add sample-file tests first.
- [x] `o365_login_callback` (206). Security-sensitive: add tests for each refusal first.

### Files to split or rename

- [x] `utilities.py` (2,258 lines) into a package: accounts, rates, billing, imports, mailing, tax certification.
- [x] `auth.py` (1,569) into passwords, sessions, two-factor, platform support and routes.
- [x] `permits/helpers.py` (1,664) into fees, contractors, workflow, status changes and notices. "Helpers" says nothing about the contents.
- [x] `payments/bills.py` (1,664) into bills, imports, late fees and refunds.
- [x] `integrations.py` (1,376): separate email sending from provider settings.
- [x] Rename `calendar_mod.py`, and move it, `calendar_programs.py` and the `spots_*.py` files into a `calendar` package. Named `city_calendar`, so it cannot be mistaken for the standard library module.
- [x] Split files named for two things: `permits/imports_and_contractors.py`, `agendas/packets_and_comments.py`, `permits/fees_and_renewals.py`, `payments/pdf_and_reconciliation.py`, `backup/offsite_and_demo.py`. Done; `speakers_and_board.py` is now `live_meeting.py` and `workflow_and_inspections.py` was split too.
- [x] Merge `ai_tools_ext/` into `ai_assistant/`, and name tool files for their subject instead of `exec_*`.
- [x] Move `slugify` out of `blog_utils.py`. 28 modules import that file, so it is no longer about the blog.
- [x] Group the six `pdf_*.py` files in a `pdf` package. There were eight by the time they moved.

### Data and database

- [x] Use real migrations for every new schema change.
- [x] Freeze the starting tables, and test a later migration on an existing city as well as a new install. Tested by `tests/platform/test_schema_upgrades.py`.
- [x] Read rows by name. The backend tests fail when app code reads a row of several columns by position (`tests/support/row_reads.py`). A row of one value, such as a count, may still be read with `[0]`.
- [ ] Store money as whole cents. Many amounts are text (`amount_due TEXT`), some are `NUMERIC`, and some are integer cents. New columns use cents; convert bills first, then permits and rentals. Bills and late-fee settings are done. Still text: fee texts on permits, reservations, programs and facilities (these can hold words and more than one amount), and, because staff type words in them and nothing is charged from them, estimated costs, bond amounts and records fee estimates. Citation fines on complaints are done. Utility balances, minimum charges and fees are still `NUMERIC`.
- [x] Store `percent_fee` as an exact number instead of `DOUBLE PRECISION` (`payments/schema.py:106`).
- [ ] Compare the foreign keys and indexes with the slowest real queries, and add what is missing. The starting tables have the indexes that the queries in the code call for, and one for each foreign key. Still to do: measure on a city with real data.

### API

- [ ] Add response models. At the start no endpoint had one, so the generated API description cannot say what comes back. Start with public and payment endpoints. Done for the payment endpoints that answer JSON (`app/payments/models.py`, on the base in `app/answers.py`). Public endpoints that answer JSON have them too, checked by `tests/rules/test_answers.py`. Some staff endpoints may still have none.
- [x] Check in CI that every address the web app calls exists in the API. Frontend tests replace the API with a stand-in, so a mismatch passes today.
- [x] Page the lists that grow for ever. These returned every row: permits (which also loads details for each one), agendas, contractors, utility accounts, users, work orders, the inspection queue, the agenda backlog, an applicant's own permits, the reinspection queue, and the PDF remediation and public archive lists. All are now paged.
- [x] Use one paging style, and say in the response when a list was cut short. The style is `app/paging.py`: `limit` and `offset`, with `X-Has-More` and `X-Next-Offset` headers. The directory, city pages, outbox, My Account, a person's own complaints, council submissions, a contractor's permits, ordinance history, spot sale periods and help feedback take them too. Still capped on purpose: search boxes and pickers, "recent" lists, the blog feed and the public bill lookup.

### Errors, settings and background work

- [x] Review the 232 `except Exception` blocks. Catch the specific error or log it. Start with the 37 places that hide the error completely (`ruff --select S110,S112`), then turn those two rules back on. Every broad catch now re-raises or logs, or was narrowed.
- [x] Read settings in one place. 69 different environment variables are read in 38 files. Use one typed settings object that checks values at startup and fails with a clear message. Done in `app/env.py`.
- [x] Generate the environment variable list in `docs/SELF_HOSTING.md` from that object, or test that the two match. Tested by `tests/rules/test_settings.py`.
- [x] Define the module list once. The default list (`registry.py:99`) is written by hand, and the preset text says "All 10 municipal modules" when there are 13.
- [ ] Move scheduled jobs and slow work out of the web process into a worker. Done for daily jobs, publishing, email, text messages, webhooks and metrics: `app/worker.py`, off unless `WORKER_REPLICAS=1`. PDF work started by a request still runs in the web process ([why](decisions/0002-one-web-process.md)). The load has been measured ([results](LOAD_TEST.md)).
- [x] Move the four middleware functions out of `main.py` into their own modules, with tests. Now in `app/middleware/`.
- [x] Set time limits and a retry policy for outside services in one HTTP client. Several modules call `urlopen` directly. Done in `app/http_client.py`; mail (SMTP) and object storage keep their own clients.
- [x] Record basic numbers: request time, failed jobs, waiting messages and database pool use. Only logs and error alerts exist now. `app/metrics.py` logs them every five minutes.

## Phase 5: Frontend structure

- [x] Split the largest components. Move data loading into hooks and each tab or dialog into its own file:
  - [x] `PermitDetailWorkspace` (1,624 lines, 28 state values)
  - [x] `PdfAccessibilityPage` (1,350 lines, 44 state values)
  - [x] `CoreShell` (1,201 lines, 18 effects), changed often
  - [x] `ComplaintsManagePage` (1,130)
  - [x] `IntegrationsPage` (1,104 lines, 41 state values): one card per provider
  - [x] `BlogPublicTab` (1,000), `PermitApplyPage` (966), `PropertyProfilePage` (963), `PublicHomePage` in `home.jsx` (957), `CodeLibraryViewer` (956)
  - [x] The remaining components over 500 lines, whenever a change touches them. None is left.
- [x] Use one data-loading hook for loading, error, retry and cancel. `core/useLoad.js` covers loading, error and retry for loads that keep what is on screen, with `quiet` for screens that show a placeholder only the first time. Loads that drop late answers, page through a list, report partial failures or are also refreshed silently still write their own, because the hook would change what they do. `core/usePublicResource.js` and `core/usePagedList.js` serve public pages and paged lists.
- [x] Use one form approach for "send only what changed" and unsaved-change warnings. `core/recordForm.js` replaces `useRecordForm.js`, `useRecordEdits.js` and `editDiff.js`; every save compares through `changedFields`, and `core/unsavedChanges.js` alone warns before leaving.
- [x] Use one router. Every tab and record should have an address that survives refresh and Back. Done: only `core/router.js` listens for address changes or writes the address bar. Record views (permits and their tabs, properties, field inspections, records, blog posts and categories, gallery albums, notices, forms, complaints, spot views, import tabs, public complaint and directory sections) have addresses. Rows edited in place have `?edit=<kind>-<id>` (`core/useEditAddress.js`): events, programs, reservations, facilities, directory entries, resources, boards, FAQs, locations, pages, quick links, contractors, compliance programs, assets, work orders, citation contests, records requests, album details, photos, council proposals, document templates, spot seasons, permit categories and items, permit details, permit fees, properties, code chapters, newsletter digests, staff permissions and a resident's own addresses. One such form is open at a time on a screen; where two could be, `openInstead` asks before typing is lost. Left without an address on purpose: the help guide editor (a guide has a name, not a number), rows of a list that is saved as a whole such as custom questions, the live-edit dialogs on the public site, and dialogs that do something rather than edit a row, such as recording a payment or an inspection.
- [x] Keep `core/` independent of features. `CoreShell`, `MyAccountPage` and `fieldWork.js` import from `modules/`; the registry should be the only link. Done: the links are the `core/registry*.js` files, and ESLint refuses others.
- [x] Move `holdFocus`, `warnPdf` and `LoadError` from `modules/agendas/` to `core/`. Other features already import the first two.
- [x] Split `core/api.js`. It holds requests, session cleanup, role labels, and date and money formatting. It now only re-exports `http.js`, `session.js`, `roles.js`, `format.js`, `money.js` and `downloads.js`.
- [x] Move `core/` pages that belong to one feature, such as billing, into that feature. **[Check]** Checked 2026-12-22: none moved. Billing serves license fees, utilities and citations, and SLA rules cover records requests, complaints and permits.
- [x] Stop inline styles from growing, and replace them where a change touches the page. Removing them all is no longer a goal: most appear once, colors already follow the theme, and moving them would risk layouts that no test checks. Text sizes in pixels, which ignored a larger text size set in the browser, are gone. First cleaned: `PermitDetailWorkspace`, `PermitCatalogAdminPage` and `PermitsReportsPage`.
- [x] Replace the 860 color codes written in JSX with theme variables, so contrast and city colors are controlled in one place. Done: fixed colors are named in `web/styles/palette.css`. Left as literals: theme defaults and contrast math, the text colors offered in the editor (saved into content), canvas drawing, the pick-a-spot artwork and the Microsoft logo.
- [x] Split `web/app.css` (1,754 lines) into base, layout and component files.
- [x] Review the roughly 85 places that ignore an error. Keep the harmless ones with a comment; elsewhere tell the user what failed. The lookups left to decide (permit workspace and application, workflow staff list, parcel lists, code sections, public home widgets) now say what could not be loaded. A part of the public site the city has turned off stays silently absent.
- [x] Remove the eight `exhaustive-deps` exceptions, or explain each one. Only some have a reason now. Four were removed; the other four say why.

## Phase 6: Tests

- [x] Add direct tests for the larger untested files: `BlogSecondaryTabs`, `ProgramsPublicSection`, `ComplaintsSecondaryTabs`, `SpeakerSignupSection`, `FoiaRequestsTab`, `ReauthDialog`, `ActionMenu`, `rollCall.js`. **[Check]**
- [ ] Put money, permission, tenancy and restore code first when raising coverage.
- [x] Add a small set of browser tests for the main money and record paths: pay a permit, pay a bill, register for a program, publish an agenda, restore a backup. Payments are those staff record; online checkout has its own test, `e2e/specs/09b-online-checkout.spec.js`, against a stand-in for Stripe (`e2e/fake-stripe/`).
- [x] Remove the waits in tests (19 `time.sleep` calls), or replace them with a wait for the event.
- [x] Rename tests that carry audit numbers (`..._round15_endpoints`) for what they check, as `tests/README.md` asks.
- [x] Move backend rules out of `tests/rules/test_frontend.py`. It checks Python star imports and nginx settings.
- [x] Split `tests/features/permits/test_permits.py` (1,163 lines) by behavior.
- [x] Load-test the busiest public pages and a large agenda packet, and record the results. See [the load test](LOAD_TEST.md), which also covers Pick-a-Spot. Not run on a real server.
- [x] Let buyers who share an internet address reserve spots. New holds have a limit of 60 in 5 minutes, and the steps that follow count apart ([load test](LOAD_TEST.md)).

## Phase 7: Docs and housekeeping

- [x] Write `docs/ARCHITECTURE.md`: request flow, tenancy, modules, layers, background jobs, and where new code goes. None exists.
- [x] Add short decision notes for choices people will question, such as plain SQL, one web process, and per-city schemas.
- [x] Add `CONTRIBUTING.md` with setup, checks and naming rules, and link it from the README.
- [x] Correct stale instructions:
  - [x] `AGENTS.md` names `api/app/ai_assistant.py`, which is now a package.
  - [x] `tests/README.md` describes `test_source_checks.py` files, and none remain.
  - [x] `.github/dependabot.yml` holds back jsdom because of "Node 20 CI"; CI uses Node 26.
- [x] Clear out finished and archived reviews: `UI_REVIEW.md`, `docs/BUG_CHECKLIST.md`, `docs/CODE_REVIEW_CHECKLIST.md`, `docs/CIVIC_STOREFRONT_UI_AND_WCAG_CHECKLIST.md`, `docs/SECURITY_CHECKLIST.md` and `docs/SECURITY_ROUND57_CHECKLIST.md`. Done 2026-12-22: all six are deleted. The security list's two open items are fixed in the code, and what was still open elsewhere is under "Carried over from earlier reviews".
- [ ] Decide what to do with the untracked 2026-12-21 and 2026-12-22 review files in the working folder. They may hold open bugs that are not repeated here.
- [x] Say in `docs/ARCHITECTURE.md` that `dockethall` is the old name and still used in settings. Do not rename those settings without a compatibility plan, because installed cities use them.
- [x] Remove the one-time browser cleanup of an old permit prefill entry once old sessions have expired. **[Check]**
- [x] Split `scripts/security_guard.py` (783 lines) into one function per rule, and drop rules Ruff already covers. Done: only rule 7 (dangerous calls) was fully covered. The guard now fails when a file or function it checks is missing.
- [x] Set review dates for temporary exceptions, such as the ignored Pillow advisory in `ci.yml`.

---

## Carried over from earlier reviews

From `UI_REVIEW.md` and the archived storefront checklist, deleted on 2026-12-22. Checked then by reading and searching the code, not on screen.

- [ ] Show one button per list row and put the other actions in a menu. Only some lists do. **[Check]** Table rows now do (`core/RowActions.jsx`); card lists, such as agenda items and the code tree, still show several buttons.
- [x] Open the create form from a button in Notices and Forms, which still use a "+ Create" tab.
- [x] On phones, stop Permit Preferences and the public calendar scrolling sideways inside their cards. **[Check]** Fixed in the code; not checked on a phone.
- [x] Offer a public language choice or remove the partial translations. Removed: the public site is in English only.
- [x] Give the remaining "Loading…" messages a status role, so screen readers hear them (for example `ContractorsManagePage`, `CodeLibraryViewer`, `AgendaDetailPage`). Button labels that change to "Loading…" were left as they are. Not checked with a screen reader.
- [ ] Recheck by hand: heading levels, fields labelled only by placeholder, border contrast, and the live voting board at 320px. **[Check]** Heading levels, placeholder-only labels and control borders were checked and fixed by reading the code. Still open: the live voting board, and a check on screen.
- [ ] Decide on the unbuilt storefront ideas: fees, turnaround and requirements on every service card; a "help me choose" permit finder; facility comparison; sticky action bars on long pages; one top bar for the public site and workspace. **[Check]**
- [ ] Review what the UI review never covered: Stripe checkout, email, live meetings, offline inspection, custom color themes, hero image layout, Safari and Firefox, real devices and screen readers.

### Last: the old name

- [ ] Replace `dockethall` in settings, paths, image names and the database name. First accept both names, so existing installs keep working. Move data only in a step that can be undone.

---

## Rules for new code

- A function does one job. Past about 60 lines, look for a split.
- Name files for their subject, not `helpers`, `utils`, `mod` or `X_and_Y`.
- No star imports, and no imports of another feature's private names.
- Money is whole cents. Dates use the city's time zone.
- Read database rows by name. Change the schema only through a migration.
- Never hide an error: handle it, log it, or show it.
- Every bug fix comes with a test that fails without the fix.
- Search for an existing helper before writing one.

## Done when

- [x] The exception lists from Phase 2 are empty or have a written reason for each entry.
- [x] There are no import cycles or star imports.
- [ ] A new developer can set up, run the checks and find where a change belongs from the docs alone.
- [ ] Each rule about money, permissions and dates lives in one place, and both the screens and the AI assistant use it.
